import json
import struct
import tomllib
from pathlib import Path

from gaussianart import __version__, compile_design, load_design
from gaussianart.export import glb_bytes


def test_release_metadata():
    root = Path(__file__).resolve().parents[1]
    config = tomllib.loads((root / 'pyproject.toml').read_text())
    assert config['tool']['setuptools']['dynamic']['version']['attr'] == 'gaussianart._version.__version__'
    assert __version__ == '0.1.1'
    data = glb_bytes(compile_design(load_design(root / 'examples' / 'burst-study.json')))
    length = struct.unpack_from('<I', data, 12)[0]
    assert json.loads(data[20:20+length])['asset']['generator'] == f'GaussianArt {__version__}'
