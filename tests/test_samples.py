import hashlib
import json
import struct
from pathlib import Path

from gaussianart import QUALITY
from gaussianart.circle import STYLES
from gaussianart.schema import validate_design


def test_shipped_samples():
    root = Path(__file__).resolve().parents[1] / 'samples'
    manifest = json.loads((root/'manifest.json').read_text())
    # The shipped assets are intentionally unchanged by the TLS-only release.
    assert manifest['generator'] == '0.1.5'
    assert manifest['quality'] == 'standard'
    assert {item['id'] for item in manifest['items']} == set(STYLES) | {'lab-logo'}
    assert len(manifest['items']) == 7
    for item in manifest['items']:
        name = item['id']
        assert set(item['files']) == {name+'.glb', name+'.design.json'}
        for filename, expected in item['files'].items():
            data = (root/filename).read_bytes()
            assert expected == {'bytes':len(data), 'sha256':hashlib.sha256(data).hexdigest()}
        design = json.loads((root/(name+'.design.json')).read_text())
        validate_design(design)
        assert design['seed'] == item['seed'] == 42
        assert design['duration'] == item['duration'] == 16
        assert next(l for l in design['layers'] if l['id']=='inscription')['geometry']['text'] == item['text']
        if name == 'lab-logo':
            assert next(l for l in design['layers'] if l['id']=='center_text')['geometry']['text'] == '鷹合研究室'
        data = (root/(name+'.glb')).read_bytes()
        magic, version, length, json_len, chunk_type = struct.unpack_from('<4sIIII', data)
        assert (magic,version,length,chunk_type) == (b'glTF',2,len(data),0x4e4f534a)
        gltf = json.loads(data[20:20+json_len])
        assert gltf['asset']['generator'] == 'GaussianArt '+manifest['generator']
        assert 'KHR_gaussian_splatting' in gltf['extensionsUsed'] and gltf['animations']
        count = sum(gltf['accessors'][p['attributes']['POSITION']]['count'] for m in gltf['meshes'] for p in m['primitives'])
        assert 0 < count == item['gaussian_count'] <= QUALITY['standard']
