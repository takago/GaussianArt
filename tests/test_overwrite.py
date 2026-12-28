import json
from pathlib import Path
from copy import deepcopy
import pytest
from gaussianart.cli import main
from gaussianart.settings import KEYS
from test_planner import mock, answer, STATIC

@pytest.fixture(autouse=True)
def local(monkeypatch,tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in KEYS: monkeypatch.delenv(key,raising=False)
    Path('design.json').write_text(json.dumps(STATIC))

def configure(value):
    Path('.env').write_text('GS_ART_OVERWRITE='+value+'\n')

def test_offline_overwrite_and_precedence():
    args=['generate','--design','design.json','--output','art.glb']
    assert main(args)==0
    Path('art.glb').write_bytes(b'old')
    assert main(args)==0
    assert Path('art.glb').read_bytes()[:4]==b'glTF'
    configure('1')
    assert main([*args,'--no-overwrite'])==2
    assert main(args)==0
    assert Path('art.glb').read_bytes()[:4]==b'glTF'
    configure('0')
    assert main(args)==2
    assert main([*args,'--force'])==0

def test_env_file_and_inherited(monkeypatch):
    args=['generate','--design','design.json','--output','art.glb']
    monkeypatch.setenv('GS_ART_OVERWRITE','1')
    configure('0')
    Path('art.glb').write_bytes(b'old')
    assert main(args)==2
    Path('other.env').write_text('GS_ART_OVERWRITE=1\n')
    assert main([*args,'--env-file','other.env'])==0
    assert main([*args,'--no-env-file'])==0
    configure('typo')
    assert main(args)==2

def test_protect_nonregular_and_input():
    configure('1')
    args=['generate','--design','design.json','--output']
    Path('directory.glb').mkdir()
    Path('linked.glb').symlink_to('design.json')
    original=Path('design.json').read_bytes()
    assert main([*args,'directory.glb'])==2
    assert main([*args,'linked.glb'])==2
    assert Path('design.json').read_bytes()==original
    Path('input.glb').write_bytes(original)
    assert main(['generate','--design','input.glb','--output','input.glb'])==2
    assert Path('input.glb').read_bytes()==original

def test_llm_overwrite_and_failed_generation_preserves_outputs():
    revised=deepcopy(STATIC); revised['title']='New title'
    revised['layers'][0]['style']['color']='#abcdef'
    with mock([answer(STATIC),answer(revised),answer('{}')]) as (url,requests):
        Path('.env').write_text(f'GS_ART_LLM_STREAM=0\nGS_ART_LLM_BASE_URL={url}\nGS_ART_LLM_MODEL=m\nGS_ART_LLM_ATTEMPTS=1\nGS_ART_OVERWRITE=1\n')
        args=['generate','--prompt','first','--output','art.glb']
        paths=[Path('art.glb'+suffix) for suffix in ('','.design.json','.report.json')]
        assert main(args)==0
        old=[p.read_bytes() for p in paths]
        assert main([*args,'--no-overwrite'])==2 and len(requests)==1
        assert main(['generate','--prompt','second','--output','art.glb'])==0
        current=[p.read_bytes() for p in paths]
        assert all(a!=b for a,b in zip(old,current))
        assert json.loads(current[1])['title']=='New title'
        assert json.loads(current[2])['prompt']=='second'
        assert main(args)==2
        assert [p.read_bytes() for p in paths]==current
        assert main(['revise','--design','art.glb.design.json','--prompt','revise','--output','art.glb'])==2
        assert len(requests)==3
