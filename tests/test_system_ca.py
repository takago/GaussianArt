"""Verify the Compose system-CA mechanism without requiring a Docker daemon."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import shutil
import ssl
import subprocess
import threading

import pytest

from gaussianart import LLMConfig, OpenAIPlanner, PlannerError


@pytest.fixture
def local_certificate(tmp_path):
    openssl = shutil.which('openssl')
    if openssl is None:
        pytest.skip('openssl is required for local TLS regression')
    cert = tmp_path / 'test-ca.pem'
    key = tmp_path / 'test-key.pem'
    subprocess.run([
        openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
        '-keyout', str(key), '-out', str(cert), '-days', '1',
        '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost',
        '-addext', 'basicConstraints=critical,CA:TRUE',
    ], check=True, capture_output=True)
    return cert, key


@contextmanager
def local_gateway(cert, key):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if request['stream']:
                body = (b'data: {"choices":[{"delta":{"content":"{}"},"finish_reason":null}]}\n\n'
                        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'
                        b'data: [DONE]\n\n')
                content_type = 'text/event-stream'
            else:
                body = b'{"choices":[{"message":{"content":"{}"},"finish_reason":"stop"}]}'
                content_type = 'application/json'
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


@pytest.mark.parametrize('stream', [True, False])
def test_system_ca_and_hostname_verification(local_certificate, tmp_path, monkeypatch, stream):
    cert, key = local_certificate
    empty = tmp_path / 'empty-ca-dir'
    empty.mkdir()
    monkeypatch.setenv('SSL_CERT_DIR', str(empty))
    monkeypatch.setenv('SSL_CERT_FILE', str(tmp_path / 'missing-ca.pem'))
    with local_gateway(cert, key) as port:
        def complete(host='localhost', ca_file=None):
            config = LLMConfig(f'https://{host}:{port}/v1', 'test',
                               ca_file=ca_file, stream=stream, timeout=5)
            return OpenAIPlanner(config).complete([{'role': 'user', 'content': 'test'}])

        # The certificate is not trusted until the system bundle is configured.
        with pytest.raises(PlannerError, match='transport failed'):
            complete()
        monkeypatch.setenv('SSL_CERT_FILE', str(cert))
        assert complete() == '{}'
        # A trusted certificate for localhost must not authorize another hostname.
        with pytest.raises(PlannerError, match='transport failed'):
            complete(host='127.0.0.1')
        # Explicit CA override still takes precedence over system trust.
        with pytest.raises(PlannerError, match='TLS trust configuration'):
            complete(ca_file=str(tmp_path / 'missing-ca.pem'))
        monkeypatch.setenv('SSL_CERT_FILE', str(tmp_path / 'missing-ca.pem'))
        assert complete(ca_file=str(cert)) == '{}'


@pytest.mark.parametrize('stream', [True, False])
def test_explicit_tls_opt_out_is_local(local_certificate, tmp_path, monkeypatch, stream):
    cert, key = local_certificate
    empty = tmp_path / 'empty-ca-dir'
    empty.mkdir()
    monkeypatch.setenv('SSL_CERT_DIR', str(empty))
    monkeypatch.setenv('SSL_CERT_FILE', str(tmp_path / 'missing-ca.pem'))
    with local_gateway(cert, key) as port:
        env = {'GS_ART_LLM_BASE_URL': f'https://127.0.0.1:{port}/v1',
               'GS_ART_LLM_MODEL': 'test', 'GS_ART_LLM_STREAM': str(int(stream)),
               'GS_ART_LLM_TIMEOUT': '5'}
        messages = [{'role': 'user', 'content': 'test'}]
        default = LLMConfig.from_env(env)
        assert default.verify_tls is True
        with pytest.raises(PlannerError, match='transport failed'):
            OpenAIPlanner(default).complete(messages)
        env['GS_ART_LLM_VERIFY_TLS'] = '0'
        env['GS_ART_LLM_CA_FILE'] = str(tmp_path / 'unused-ca.pem')
        config = LLMConfig.from_env(env)
        assert config.verify_tls is False
        with pytest.warns(RuntimeWarning, match='verification disabled'):
            planner = OpenAIPlanner(config)
        assert planner.complete(messages) == '{}'
        # A separate planner still verifies certificates and hostnames.
        with pytest.raises(PlannerError, match='transport failed'):
            OpenAIPlanner(default).complete(messages)
        env.pop('GS_ART_LLM_CA_FILE')
        env['GS_ART_LLM_VERIFY_TLS'] = '1'
        assert LLMConfig.from_env(env).verify_tls is True
        with pytest.raises(PlannerError, match='transport failed'):
            OpenAIPlanner(LLMConfig.from_env(env)).complete(messages)


@pytest.mark.parametrize('value', ['false', 'yes', '', '2'])
def test_tls_verification_rejects_invalid_env(value):
    with pytest.raises(PlannerError, match='boolean'):
        LLMConfig.from_env({'GS_ART_LLM_BASE_URL': 'https://localhost/v1',
                            'GS_ART_LLM_MODEL': 'test',
                            'GS_ART_LLM_VERIFY_TLS': value})


def test_tls_verification_requires_boolean_in_python():
    with pytest.raises(PlannerError, match='TLS verification'):
        LLMConfig('https://localhost/v1', 'test', verify_tls='0')


def test_tls_verification_reads_scoped_dotenv(tmp_path, monkeypatch):
    from gaussianart.settings import read_settings
    monkeypatch.setenv('GS_ART_LLM_VERIFY_TLS', '1')
    path = tmp_path / '.env'
    path.write_text('GS_ART_LLM_VERIFY_TLS=0\n')
    assert read_settings(env_file=path)['GS_ART_LLM_VERIFY_TLS'] == '0'
    assert read_settings(no_env_file=True)['GS_ART_LLM_VERIFY_TLS'] == '1'
