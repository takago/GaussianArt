"""Read a fresh, scoped dotenv snapshot without executing shell code."""
import argparse
import io
import os
from pathlib import Path

# Do not let a project configuration file modify unrelated process variables.
KEYS = frozenset('GS_ART_LLM_' + suffix for suffix in (
    'BASE_URL', 'MODEL', 'API_KEY', 'RESPONSE_MODE', 'REASONING_EFFORT',
    'TIMEOUT', 'ATTEMPTS', 'ALLOW_HTTP', 'CA_FILE', 'MAX_TOKENS', 'TOKEN_FIELD',
    'PLANNING_MODE', 'TRACE', 'STREAM', 'STREAM_USAGE', 'VERIFY_TLS',
)) | {'GS_GENERATOR_KEY', 'GS_ART_OVERWRITE'}
MAX_ENV_BYTES = 64 * 1024


def read_settings(*, env_file=None, no_env_file=False):
    """File values win over inherited variables; absent keys use the environment.

    Default lookup is exactly cwd/.env, never a parent or home directory.
    An explicit path is required to exist. No process environment mutation.
    """
    settings = {key: os.environ[key] for key in KEYS if key in os.environ}
    if no_env_file:
        return settings
    from dotenv import dotenv_values
    path = Path('.env') if env_file is None else Path(env_file)
    try:
        with path.open('rb') as f:
            raw = f.read(MAX_ENV_BYTES + 1)
    except FileNotFoundError:
        if env_file is None:
            return settings
        raise ValueError('explicit .env file not found') from None
    except OSError:
        raise ValueError('cannot read .env file') from None
    if len(raw) > MAX_ENV_BYTES:
        raise ValueError('.env file exceeds 64 KiB')
    try:
        values = dotenv_values(stream=io.StringIO(raw.decode('utf-8-sig')), interpolate=False)
    except UnicodeError:
        raise ValueError('.env file must be UTF-8') from None
    for key, value in values.items():
        if key in KEYS and value is not None:
            settings[key] = value
    return settings


def add_env_options(parser, *, suppress_defaults=False):
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--env-file', type=Path, default=argparse.SUPPRESS if suppress_defaults else None,
                       help='read this dotenv file instead of ./.env')
    group.add_argument('--no-env-file', action='store_true', default=argparse.SUPPRESS if suppress_defaults else False,
                       help='use inherited environment only')
