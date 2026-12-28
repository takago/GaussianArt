import os
from pathlib import Path
import pytest
from gaussianart import LLMConfig, cli, service
from gaussianart.settings import KEYS, read_settings

@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)

def put(path='.env', model='fresh'):
    Path(path).write_text('GS_ART_LLM_BASE_URL=https://example.test/v1\n'
                          f'GS_ART_LLM_MODEL={model}\n'
                          'GS_ART_LLM_API_KEY="test-key"\n', encoding='utf-8')

def test_reload_overrides_stale_exports_without_mutating(monkeypatch):
    monkeypatch.setenv('GS_ART_LLM_MODEL', 'stale')
    monkeypatch.setenv('GS_ART_LLM_STREAM', '1')
    put()
    assert LLMConfig.from_env().model == 'fresh'
    assert LLMConfig.from_env().stream
    put(model='second')
    assert LLMConfig.from_env().model == 'second'
    assert os.environ['GS_ART_LLM_MODEL'] == 'stale'
    assert 'GS_ART_LLM_API_KEY' not in os.environ

def test_missing_and_explicit_file(monkeypatch):
    monkeypatch.setenv('GS_ART_LLM_MODEL', 'environment')
    assert read_settings()['GS_ART_LLM_MODEL'] == 'environment'
    put('other.env')
    assert read_settings(env_file='other.env')['GS_ART_LLM_MODEL'] == 'fresh'
    assert read_settings(no_env_file=True)['GS_ART_LLM_MODEL'] == 'environment'
    with pytest.raises(ValueError, match='not found'):
        read_settings(env_file='missing.env')
    put()
    assert LLMConfig.from_env({'GS_ART_LLM_MODEL':'mapping','GS_ART_LLM_BASE_URL':'https://mapping.test/v1'}).model == 'mapping'

def test_no_shell_or_interpolation(monkeypatch):
    monkeypatch.setenv('OTHER', 'secret')
    Path('.env').write_text('GS_ART_LLM_MODEL="${OTHER}"\nGS_ART_LLM_API_KEY=\n'
                            'GS_ART_LLM_BASE_URL=https://example.test/v1\n'
                            'OTHER=changed\nIGNORED=$(touch executed)\n')
    data = read_settings()
    assert data['GS_ART_LLM_MODEL'] == '${OTHER}' and data['GS_ART_LLM_API_KEY'] == ''
    assert 'OTHER' not in data and os.environ['OTHER'] == 'secret'
    assert not Path('executed').exists()

def test_no_parent_search(tmp_path, monkeypatch):
    put()
    (tmp_path/'child').mkdir()
    monkeypatch.chdir(tmp_path/'child')
    assert read_settings() == {}

def test_cli_options_and_reload(monkeypatch):
    seen=[]
    def fake(args):
        seen.append(LLMConfig.from_env(read_settings(env_file=args.env_file, no_env_file=args.no_env_file)).model)
        return {}
    monkeypatch.setattr(cli, '_llm_generate', fake)
    monkeypatch.setenv('GS_ART_LLM_MODEL', 'exported')
    monkeypatch.setenv('GS_ART_LLM_BASE_URL', 'https://example.test/v1')
    put(); put('other.env', model='other')
    args=['generate','--prompt','art','--output','test.glb']
    assert cli.main(args)==0
    put(model='edited')
    assert cli.main(args)==0
    assert cli.main(['--env-file','other.env',*args])==0
    assert cli.main([*args,'--env-file','other.env'])==0
    assert cli.main([*args,'--no-env-file'])==0
    assert seen==['fresh','edited','other','other','exported']

def test_service_startup_snapshot(monkeypatch):
    import uvicorn
    put()
    with Path('.env').open('a') as f: f.write('GS_GENERATOR_KEY='+ 'x'*32+'\n')
    seen=[]
    monkeypatch.setattr(service,'create_app',lambda **kw: seen.append(kw['settings']) or object())
    monkeypatch.setattr(uvicorn,'run',lambda *a,**kw: None)
    service.main([])
    assert seen[0]['GS_ART_LLM_MODEL']=='fresh'
    assert seen[0]['GS_GENERATOR_KEY']=='x'*32
    put(model='edited')
    service.main([])
    assert seen[1]['GS_ART_LLM_MODEL']=='edited'
    assert seen[0]['GS_ART_LLM_MODEL']=='fresh'

def test_bad_file_and_offline_command(capsys):
    Path('.env').write_bytes(b'\xff')
    with pytest.raises(ValueError, match='UTF-8'):
        read_settings()
    assert cli.main(['fonts'])==0
    assert cli.main(['generate','--prompt','x','--output','x.glb'])==2
    assert 'UTF-8' in capsys.readouterr().err


def test_cli_real_mock_http_reloads_file(monkeypatch):
    from test_planner import mock, answer, STATIC
    monkeypatch.setenv('GS_ART_LLM_MODEL','old')
    monkeypatch.setenv('GS_ART_LLM_BASE_URL','http://localhost:1/v1')
    with mock([answer(STATIC)]) as (url, requests):
        for i, model in enumerate(('first','second')):
            Path('.env').write_text(f'GS_ART_LLM_STREAM=0\nGS_ART_LLM_BASE_URL={url}\nGS_ART_LLM_MODEL={model}\nGS_ART_LLM_API_KEY=mock-key\n')
            assert cli.main(['generate','--prompt','art','--output',f'art{i}.glb'])==0
        assert [r[2]['model'] for r in requests]==['first','second']
        assert all(r[1]=='Bearer mock-key' for r in requests)
