"""Bounded local font raster sampling. No paths or font bytes from a design."""
from functools import lru_cache
from pathlib import Path
import math
import unicodedata
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont, TTLibError
from .schema import DesignError

# Debian/Ubuntu/Mint fonts; TTC face zero is the Japanese face in these packages.
FONT_FILES = {
    'sans': ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 0),
    'serif': ('/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf', 0),
    'mono': ('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf', 0),
    'sans_jp': ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 0),
    'serif_jp': ('/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc', 0),
}
EM = 96
MAX_GLYPH_PIXELS = 512 * 512


def font_status():
    return {name: Path(path).is_file() for name, (path, _) in FONT_FILES.items()}


@lru_cache(maxsize=5)
def _font(name):
    path, index = FONT_FILES[name]
    try:
        face = ImageFont.truetype(path, EM, index=index, layout_engine=ImageFont.Layout.BASIC)
        with TTFont(path, fontNumber=index, lazy=True) as tt:
            cmap = frozenset(k for k, v in tt.getBestCmap().items() if v != '.notdef')
        return face, cmap
    except (OSError, TTLibError, AttributeError, ValueError):
        raise DesignError(f'font {name} unavailable; install fonts-dejavu-core and fonts-noto-cjk') from None


def validate_text(g):
    text = g['text']; layout = g.get('layout', 'line')
    if not text.strip(): raise DesignError('text must contain visible characters')
    if len(text.split('\n')) > 4: raise DesignError('text supports at most four lines')
    if layout != 'line' and '\n' in text: raise DesignError('only line text accepts newlines')
    if any(c != '\n' and (unicodedata.category(c)[0] in 'CM' or unicodedata.bidirectional(c) in ('R','AL','AN')) for c in text):
        raise DesignError('text supports simple left-to-right glyphs, not control, combining or RTL characters')
    if layout != 'circular' and any(k in g for k in ('radius','start_angle_degrees','clockwise')):
        raise DesignError('radius/start_angle_degrees/clockwise require circular text')
    if layout == 'circular' and 'radius' not in g: raise DesignError('circular text requires radius')
    if layout != 'line' and any(k in g for k in ('align','line_spacing')):
        raise DesignError('align/line_spacing require line text')


def _glyph(face, cmap, ch, outline):
    if ord(ch) not in cmap: raise DesignError(f'font missing glyph U+{ord(ch):04X}; choose a supported font')
    advance = float(face.getlength(ch))
    if ch.isspace(): return advance, None
    l, t, r, b = face.getbbox(ch, anchor='ls')
    w, h = r-l, b-t
    if w <= 0 or h <= 0 or w*h > MAX_GLYPH_PIXELS or max(w,h)>512:
        raise DesignError(f'invalid glyph bounds U+{ord(ch):04X}')
    im = Image.new('L', (w+2,h+2))
    ImageDraw.Draw(im).text((1-l,1-t), ch, font=face, fill=255, anchor='ls')
    mask = np.asarray(im) >= 128
    if outline:
        inner = mask.copy()
        inner[1:-1,1:-1] &= mask[:-2,1:-1] & mask[2:,1:-1] & mask[1:-1,:-2] & mask[1:-1,2:]
        mask &= ~inner
    yy, xx = np.nonzero(mask)
    if not len(xx): raise DesignError(f'empty glyph U+{ord(ch):04X}')
    # Pixel centres, baseline coordinates, positive Y up.
    pixels = np.column_stack((xx+l-.5, -(yy+t-.5))) / EM
    return advance, pixels


def _placed(g):
    face, cmap = _font(g.get('font','sans_jp'))
    layout = g.get('layout','line'); tracking = g.get('tracking',.05)
    outline = g.get('sampling','fill') == 'outline'
    rows = [[_glyph(face,cmap,c,outline) for c in row] for row in g['text'].split('\n')]
    placed=[]
    for j, row in enumerate(rows):
        advances = [a/EM for a,_ in row]
        width = sum(advances)+tracking*max(0,len(row)-1)
        cursor = 0.
        for a, (_,pixels) in zip(advances,row):
            if pixels is not None:
                p=pixels.copy()
                if layout=='vertical':
                    p -= (p.min(axis=0)+p.max(axis=0))/2
                    p[:,1] -= cursor
                elif layout=='circular':
                    p[:,0] += cursor
                else:
                    align=g.get('align','center'); shift={'left':0.,'center':-width/2,'right':-width}[align]
                    p[:,0] += cursor+shift
                    p[:,1] -= j*g.get('line_spacing',1.25)
                placed.append(p)
            cursor += (1. if layout=='vertical' else a)+tracking
    if not placed: raise DesignError('text has no ink')
    lo=np.min([p.min(axis=0) for p in placed],axis=0); hi=np.max([p.max(axis=0) for p in placed],axis=0)
    for p in placed:
        p[:,1]-=(lo[1]+hi[1])/2
        if layout=='vertical': p[:,0]-=(lo[0]+hi[0])/2
    if layout=='circular':
        # Arc length at the specified radius. Every pixel follows the annular strip.
        radius=g['radius']; size=g['size']
        if max(width,hi[0])-min(0.,lo[0]) > 2*math.pi*radius/size:
            raise DesignError('circular text exceeds circumference; reduce size/tracking or increase radius')
        direction = 1 if g.get('clockwise', True) else -1
        if radius+min((direction*p[:,1]).min() for p in placed)*size <= size/EM:
            raise DesignError('circular text crosses its centre; increase radius or reduce size')
    return placed


def sample_text(g, style, n, rng):
    """Return positions and axis-aligned sigmas; one layer, no runtime text asset."""
    placed=_placed(g); sizes=np.array([len(p) for p in placed],dtype=np.int64)
    if n<len(sizes): raise DesignError('text count must be at least the number of visible glyphs')
    # Reserve one sample per glyph; distribute remainder by ink area/edge length.
    exact=(n-len(sizes))*sizes/sizes.sum(); counts=1+np.floor(exact).astype(int)
    counts[np.argsort(-(exact-np.floor(exact)),kind='stable')[:n-counts.sum()]]+=1
    xyz=[]; scales=[]; em=g['size']; depth=g.get('depth',0.); outline=g.get('sampling','fill')=='outline'
    for p,k in zip(placed,counts):
        # Seeded stratified selection in raster scan order; every glyph is represented.
        indices=np.minimum(len(p)-1,((np.arange(k)+rng.random(k))*len(p)/k).astype(int))
        xy=(p[indices]+rng.uniform(-.45/EM,.45/EM,(k,2)))*em
        if g.get('layout','line')=='circular':
            direction=1 if g.get('clockwise',True) else -1
            angle=math.radians(g.get('start_angle_degrees',0))+direction*xy[:,0]/g['radius']
            r=g['radius']+direction*xy[:,1]
            xy=np.column_stack((r*np.sin(angle),r*np.cos(angle)))
        z=np.zeros(k) if depth==0 else ((rng.permutation(k)+rng.random(k))/k-.5)*depth
        # Automatic spacing from raster ink measure, with a conservative em-relative cap.
        area=len(p)*(em/EM)**2
        spacing=(area/k)**.5 if not outline else len(p)*em/EM/k
        if depth>0: spacing=max(spacing,(area*depth/k)**(1/3))
        sigma=style.get('size',float(np.clip(.65*spacing,em/EM*.45,em*.09)))
        thickness=min(sigma,max(em/EM*.25,depth*.2)) if depth else sigma*.4
        xyz.append(np.column_stack((xy,z))); scales.append(np.tile([sigma,sigma,thickness],(k,1)))
    pos=np.concatenate(xyz); sig=np.concatenate(scales)
    if g.get('plane','xy')=='xz':
        pos=pos[:,[0,2,1]]; pos[:,2]*=-1
        sig=sig[:,[0,2,1]]
    return pos,sig
