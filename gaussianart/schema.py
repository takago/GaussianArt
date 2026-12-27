"""Strict JSON and bounded structural validation before numeric compilation."""
import json
import math
import re
from importlib.resources import files
from pathlib import Path
from jsonschema import Draft202012Validator, validators

MAX_JSON = 256 * 1024
MAX_DEPTH = 20
SCHEMA = json.loads(files('gaussianart').joinpath('design.schema.json').read_text(encoding='utf-8'))
StrictValidator = validators.extend(Draft202012Validator, type_checker=Draft202012Validator.TYPE_CHECKER.redefine("integer", lambda checker, value: type(value) is int))
VALIDATOR = StrictValidator(SCHEMA)

class DesignError(ValueError):
    """Invalid or unsupported design."""

def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise DesignError(f'duplicate JSON key: {k[:80]}')
        out[k] = v
    return out

def _bad(value):
    raise DesignError(f'nonfinite JSON constant: {value}')

def load_design(path):
    with Path(path).open('rb') as f:
        raw = f.read(MAX_JSON + 1)
    return parse_design(raw)

def parse_design(raw):
    if len(raw) > MAX_JSON:
        raise DesignError('design exceeds 256 KiB')
    try:
        design = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_bad)
    except (ValueError, RecursionError, UnicodeError) as e:
        raise DesignError(f'invalid JSON: {str(e)[:160]}') from None
    validate_design(design)
    return design

def validate_design(design):
    # Also guard direct Python callers, cycles, huge ints, NaNs and deep values.
    stack = [(design, 0)]
    seen = 0
    while stack:
        value, depth = stack.pop()
        seen += 1
        if depth > MAX_DEPTH or seen > 120_000:
            raise DesignError('design structure exceeds limits')
        if type(value) is dict:
            if len(value) > 64 or any(type(k) is not str or len(k)>128 for k in value):
                raise DesignError('invalid object keys or size')
            stack.extend((x, depth+1) for x in value.values())
        elif type(value) is list:
            if len(value)>8192:
                raise DesignError('array too large')
            stack.extend((x, depth+1) for x in value)
        elif type(value) is float:
            if not math.isfinite(value): raise DesignError('nonfinite number')
        elif type(value) is int:
            if abs(value)>2**63-1: raise DesignError('integer outside limit')
        elif type(value) is str:
            if len(value)>1000: raise DesignError('string too long')
            try: value.encode('utf-8')
            except UnicodeError: raise DesignError('invalid Unicode string') from None
        elif type(value) not in (bool, type(None)):
            raise DesignError('non-JSON Python value')
    if type(design) is not dict or type(design.get('schema_version')) is not int:
        raise DesignError('schema_version must be integer 1')
    err = next(VALIDATOR.iter_errors(design), None)
    if err:
        path = '.'.join(str(x) for x in err.absolute_path) or 'design'
        raise DesignError(f'{path}: {err.message[:200]}')
    ids=set(); duration=design.get('duration',0)
    if 0 < duration < .25: raise DesignError('animated duration must be at least 0.25 s')
    for layer in design['layers']:
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}', layer['id']): raise DesignError('invalid layer id')
        if layer['id'] in ids: raise DesignError('duplicate layer id')
        ids.add(layer['id'])
        if 'animation' in layer and 'keyframes' in layer: raise DesignError('animation and keyframes are mutually exclusive')
        if 'animation' in layer or 'keyframes' in layer:
            if duration == 0: raise DesignError('motion requires positive duration')
        motions=layer.get('animation',[])
        if any('type' not in item for item in [layer['geometry'], *motions, *([layer['repeat']] if 'repeat' in layer else [])]):
            raise DesignError('geometry, repeat and animation require type discriminator')
        if len({m['type'] for m in motions}) != len(motions): raise DesignError('duplicate motion type')
        g=layer['geometry']; kind=g['type']; style=layer['style']
        if any(not re.fullmatch(r'#[0-9a-fA-F]{6}', style[k]) for k in ('color','color_end') if k in style): raise DesignError('invalid color')
        stroke=kind in ('polyline','bezier','ellipse','helix')
        if stroke and 'size' in style or not stroke and ('width' in style or 'spacing' in style):
            raise DesignError('stroke uses width/spacing; particle shapes use size')
        if kind=='bezier' and (len(g['points'])-1)%3: raise DesignError('Bezier needs 3k+1 control points')
        if kind=='ellipse' and abs(g.get('sweep_degrees',360))<.01: raise DesignError('empty ellipse sweep')
        if kind=='helix' and abs(g['turns'])<.01: raise DesignError('helix turns must be nonzero')
        if kind=='torus' and g['tube_radius']>=g['radius']: raise DesignError('torus requires tube_radius < radius')
        if kind=='disk' and g.get('inner_radius',0)>=g['radius']: raise DesignError('disk requires inner_radius < radius')
        if kind=='text':
            from .text import validate_text
            validate_text(g)
        kf=layer.get('keyframes')
        if kf:
            times=[k['time'] for k in kf]
            if times[0]!=0 or times[-1]!=duration or any(b-a<1e-5 for a,b in zip(times,times[1:])):
                raise DesignError('keyframes must strictly increase from 0 to duration')
            if 'transform' in layer: raise DesignError('keyframes use absolute TRS; omit transform')
    if duration and not any('animation' in x or 'keyframes' in x for x in design['layers']):
        raise DesignError('positive duration requires motion')
    return design
