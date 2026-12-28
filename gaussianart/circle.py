"""Deterministic parametric seals using the existing portable design format."""
import json
import math
from .core import QUALITY
from .geometry import plan
from .schema import DesignError, StrictValidator, _pairs, _bad
from .text import _font, _glyph, validate_text, EM

STYLES = {
    'lotus': ('#ffd36b', '#8cddff', '#f5f5ff'),
    'summoning': ('#80dfff', '#a58aff', '#ffffff'),
    'celestial': ('#ffd78a', '#71c7ff', '#fff6de'),
    'oriental': ('#ffce72', '#ed7761', '#def6e9'),
    'cyber': ('#54efff', '#407aff', '#deffff'),
    'alchemy': ('#ffb766', '#ed5b79', '#ffefc9'),
}
THEME_SCHEMA = {'type':'object','additionalProperties':False,
    'properties':{**{k:{'type':'string','pattern':'^#[0-9a-fA-F]{6}$'} for k in ('primary','secondary','accent')},
        'glow':{'type':'number','minimum':0,'maximum':1},
        'duration':{'type':'number','minimum':6,'maximum':60},
        'direction':{'type':'integer','enum':[-1,1]},
        'pulse':{'type':'number','minimum':0,'maximum':0.12}},
    'required':['primary','secondary','accent','glow','duration','direction','pulse']}


def validate_theme(theme):
    if not isinstance(theme,dict) or not StrictValidator(THEME_SCHEMA).is_valid(theme):
        raise DesignError('invalid circle theme')
    for k in ('glow','duration','pulse'):
        if isinstance(theme[k],bool) or not math.isfinite(theme[k]): raise DesignError('invalid circle theme number')
    return theme


def plan_theme(prompt, planner, style):
    """LLM controls presentation only; no geometry or lettering is accepted."""
    from .planner import _prompt_text, _progress, DesignAttemptsError, MAX_RESPONSE
    prompt=_prompt_text(prompt)
    messages=[{'role':'system','content':'Choose an artistic palette and motion for a fixed procedural magic circle. Output only JSON matching this schema. Never output text geometry, code, or other keys. Glow is a static halo; pulse is scale amplitude. '+json.dumps(THEME_SCHEMA)},
              {'role':'user','content':json.dumps({'style':style,'artistic_request':prompt,'default_palette':STYLES[style]},ensure_ascii=False)}]
    for attempt in range(1,planner.config.attempts+1):
        _progress(planner,'circle_theme',attempt,'request')
        raw=planner.complete(messages,schema=THEME_SCHEMA)
        try:
            if len(raw.encode('utf-8'))>min(MAX_RESPONSE,4096): raise ValueError()
            theme=validate_theme(json.loads(raw,object_pairs_hook=_pairs,parse_constant=_bad))
            _progress(planner,'circle_theme',attempt,'ok')
            return theme,attempt
        except (ValueError,RecursionError,UnicodeError):
            _progress(planner,'circle_theme',attempt,'invalid_theme')
    raise DesignAttemptsError('LLM circle theme failed validation; omit --prompt for offline generation')


def _metrics(text,font):
    if not isinstance(text,str) or not 1<=len(text)<=64: raise DesignError('circle text must be 1..64 characters')
    validate_text({'text':text,'layout':'circular','radius':1})
    face,cmap=_font(font)
    glyphs=[_glyph(face,cmap,c,False) for c in text]
    advance=sum(a/EM for a,_ in glyphs)+.065*max(0,len(text)-1)
    visible=sum(p is not None for _,p in glyphs)
    cursor=0.; lo=0.; hi=advance
    for a,p in glyphs:
        if p is not None:
            lo=min(lo,cursor+float(p[:,0].min())); hi=max(hi,cursor+float(p[:,0].max()))
        cursor+=a/EM+.065
    return hi-lo,visible


def _point(r,a,y=0): return [r*math.sin(a),y,-r*math.cos(a)]


def circle_design(style,text,*,center_text=None,quality='high',seed=42,repeat=None,motion='animated',theme=None):
    if style not in STYLES or quality not in QUALITY or motion not in ('static','animated'): raise DesignError('invalid circle options')
    if type(seed) is not int or not 0<=seed<=2**63-1: raise DesignError('invalid seed')
    font='serif_jp' if style!='cyber' else 'sans_jp'
    advance,visible=_metrics(text,font)
    center_metrics=_metrics(center_text,font) if center_text is not None else None
    primary,secondary,accent=STYLES[style]
    theme=validate_theme(theme if theme is not None else dict(primary=primary,secondary=secondary,accent=accent,glow=.38,duration=16,direction=1,pulse=.045))
    primary,secondary,accent=(theme[k] for k in ('primary','secondary','accent'))
    glow=theme['glow']; sign=theme['direction']; layers=[]; radius=1.59; tau=2*math.pi
    # Fit entire phrases, not isolated characters. Leave a small seam between copies.
    if repeat is None: repeat=max(1,min(64,round(tau*radius/(.32*(advance+.16)))))
    if type(repeat) is not int or not 1<=repeat<=64: raise DesignError('repeat must be 1..64')
    em=tau*radius/repeat/(advance+.16)
    if not .02<=em<=.43 or visible*repeat>192:
        raise DesignError('circle text does not fit the band; change --repeat or shorten text')
    def add(name,g,color,*,width=.012,spacing=.018,count=None,copies=1,turns=0,opacity=.9,halo=True,transform=None,pulse=False):
        s=dict(color=color,opacity=opacity,glow=glow if halo else 0.)
        if g['type'] in ('ellipse','polyline','bezier','helix'): s.update(width=width,spacing=spacing)
        elif g['type']!='text': s['size']=width
        if count is not None: g['count']=count
        l=dict(id=name,geometry=g,style=s)
        if copies>1:l['repeat']=dict(type='radial',count=copies)
        if transform:l['transform']=transform
        if motion=='animated':
            anim=[]
            if turns:anim.append(dict(type='spin',turns=turns*sign))
            if pulse and theme['pulse']>0:anim.append(dict(type='pulse',amplitude=theme['pulse'],cycles=2))
            if anim:l['animation']=anim
        layers.append(l)
    def ring(name,r,color,**kw): add(name,dict(type='ellipse',radius=r),color,**kw)
    def poly(name,pts,color,closed=False,**kw): add(name,dict(type='polyline',points=pts,closed=closed),color,**kw)
    def star(name,n,step,r,color,**kw):
        # Caller uses coprime n/step; triangles are separate layers.
        poly(name,[_point(r,tau*i*step/n) for i in range(n)],color,True,**kw)
    for name,r,col,w in [('rim_outer',1.98,primary,.019),('rim_fine',1.92,accent,.008),('script_outer',1.83,primary,.013),('script_inner',1.35,primary,.014),('inner_fine',1.28,secondary,.009)]:
        ring(name,r,col,width=w,turns=1)
    poly('ticks',[_point(1.94,0),_point(1.87,0)],accent,copies=48,turns=1,halo=False,width=.008)
    poly('diamonds',[_point(1.94,0),_point(1.89,.025),_point(1.84,0),_point(1.89,-.025)],primary,True,copies=12,turns=1,width=.011)
    add('inscription',dict(type='text',text=text,font=font,layout='circular',plane='xz',radius=radius,size=em,tracking=.065,depth=.008,sampling='fill'),primary,count=max(visible,visible*130),copies=repeat,turns=1)
    ring('inner_halo',1.16,secondary,width=.015,turns=-1)
    ring('heart_rim',.37 if center_text else .19,accent,width=.012,turns=-1)
    if style=='lotus':
        base=.38 if center_text else 0.
        for name,r,spread,n,col in [('lotus_outer',1.09,.38,12,secondary),('lotus_inner',.76,.27,8,accent)]:
            pts=[[0,0,-base],[-spread,0,-(base+(r-base)*.42)],[-spread*.55,0,-(base+(r-base)*.78)],[0,0,-r],[spread*.55,0,-(base+(r-base)*.78)],[spread,0,-(base+(r-base)*.42)],[0,0,-base]]
            add(name,dict(type='bezier',points=pts,closed=True),col,copies=n,turns=-1,width=.014)
    elif style=='summoning':
        for i in range(2):
            poly('triangle_'+str(i),[_point(1.12,tau*j/3+i*math.pi) for j in range(3)],secondary,True,turns=-1,width=.018)
        star('inner_hexagon',6,1,.65,accent,turns=-1)
        poly('rays',[_point(.86,0),_point(1.12,0)],accent,copies=12,turns=-1)
    elif style=='celestial':
        for i,axis in enumerate(([1,0,0],[0,0,1],[1,0,1])):
            # Rotate the base XZ plane around a horizontal axis; spin locally around Y.
            tr={'rotation':{'axis':axis,'degrees':55+10*i}}
            ring('orbital_'+str(i),.91+i*.08,secondary if i!=1 else accent,width=.016,turns=(-1 if i%2 else 1),transform=tr)
            add('orbit_beads_'+str(i),dict(type='polyline',points=[_point(.88+i*.08,0),_point(.94+i*.08,0)]),accent,width=.026,copies=8,turns=(-1 if i%2 else 1),transform=tr)
        star('celestial_star',8,3,.77,primary,turns=-1)
    elif style=='oriental':
        ring('yin_yang_outline',.68,accent,turns=-1,width=.017)
        # S-shaped separator built from two cubic Beziers.
        if center_text is None: add('yin_yang_curve',dict(type='bezier',points=[[0,0,-.68],[.45,0,-.68],[.45,0,0],[0,0,0],[-.45,0,0],[-.45,0,.68],[0,0,.68]]),secondary,width=.022)
        for i in range(2 if center_text is None else 0): add('yin_dot_'+str(i),dict(type='sphere',radius=.065,count=100),primary if i else secondary,width=.012,transform={'translation':[0,0,(-1)**i*.34]},turns=0)
        for i in range(8):
            a=i*tau/8
            for bit in range(3):
                r=.87+bit*.085; w=.13/r
                intervals=[(-w,w)] if (i>>bit)&1 else [(-w,-w*.23),(w*.23,w)]
                for j,(lo,hi) in enumerate(intervals):poly(f'trigram_{i}_{bit}_{j}',[_point(r,a+lo),_point(r,a+hi)],primary,width=.017,halo=False)
    elif style=='cyber':
        for i in range(3):add('segments_'+str(i),dict(type='ellipse',radius=.68+i*.16,start_degrees=5+i*9,sweep_degrees=31),secondary if i%2 else accent,copies=8,turns=(-1 if i%2 else 1),width=.023)
        poly('circuit',[_point(.48,0),_point(.62,0),_point(.74,.13),_point(1.11,.13)],accent,copies=8,turns=-1)
    else:
        star('pentagram',5,2,1.10,secondary,turns=-1,width=.02)
        star('pentagon',5,1,1.10,primary,turns=-1)
        star('inner_decagon',10,1,.56,accent,turns=-1)
        poly('alchemy_marks',[_point(.94,0),_point(1.12,.08),_point(1.12,-.08)],accent,True,copies=10,turns=-1)
    if center_text is not None:
        a,v=center_metrics; size=min(.42,.56/a)
        if size<.02: raise DesignError('center text too long')
        add('center_text',dict(type='text',text=center_text,font=font,plane='xz',size=size,depth=.024),accent,count=max(v,v*230),pulse=True)
    else:
        add('core',dict(type='sphere',radius=.075,count=160),accent,width=.012,pulse=True)
    add('stardust',dict(type='disk',radius=1.24,inner_radius=.42,count=400),secondary,width=.006,turns=-1,opacity=.45,halo=False)
    # Preserve geometry and glyphs while fitting the exact engine budget. Scale
    # curve spacing AND width together (plan uses the minimum of both).
    budget=QUALITY[quality]
    if quality=='draft':
        layers=[l for l in layers if l['id'] not in ('rim_fine','inner_fine','ticks','diamonds','stardust')]
    else:
        # Higher qualities spend additional samples on strokes and glyphs, not larger halos.
        total=sum(plan(l).total_count for l in layers)
        density=max(1.,budget*.90/total)
        for l in layers:
            g,s=l['geometry'],l['style']
            if 'count' in g:g['count']=min(100000,int(g['count']*density))
            else:s['spacing']=max(.001,min(s['spacing'],s['width']*1.15)/density)
    for _ in range(18):
        total=sum(plan(l).total_count for l in layers)
        if total<=budget:break
        factor=max(1.08,total/budget*1.025)
        for l in layers:
            g,s=l['geometry'],l['style']
            if 'count' in g:
                minimum=sum(not c.isspace() for c in g['text']) if g['type']=='text' else 1
                g['count']=max(minimum,int(g['count']/factor))
            else:
                s['spacing']=min(.2,s['spacing']*factor); s['width']=min(.3,s['width']*factor)
    else: raise DesignError('circle cannot fit Gaussian budget')
    return dict(schema_version=1,title=f'{style.title()} seal',description='Parametric circle; literal inscription preserved.',seed=seed,duration=theme['duration'] if motion=='animated' else 0,layers=layers)


def build_circle(style, text, *, planner=None, prompt=None, check=None, **options):
    """Common CLI/service path. Only the optional theme uses the LLM."""
    from time import perf_counter
    from .core import compile_design
    from .planner import PlannerError
    check = check or (lambda: None)
    check()
    design = circle_design(style, text, **options)
    report = {'model':None, 'attempts':0, 'llm_seconds':0.}
    if prompt is not None:
        if planner is None: raise PlannerError('LLM configuration required for circle theme')
        check()
        start = perf_counter()
        theme, attempts = plan_theme(prompt, planner, style)
        report.update(model=planner.config.model, reasoning_effort=planner.config.reasoning_effort,
                      attempts=attempts, llm_seconds=round(perf_counter()-start,6), prompt=prompt, theme=theme)
        check()
        design = circle_design(style, text, theme=theme, **options)
    check()
    start = perf_counter()
    scene = compile_design(design, options.get('quality','high'))
    check()
    report['compile_seconds'] = round(perf_counter()-start,6)
    return design, scene, report
