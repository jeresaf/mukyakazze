"""Production magazine configuration and local web/worker isolation checks."""
import os
from pathlib import PurePosixPath
import re
import shutil

from django.core.exceptions import ImproperlyConfigured

WEB_CUSTODY = '/run/muk-render-artifacts'
DOCKER_SOCKETS = ('/var/run/docker.sock', '/run/docker.sock')
MIN_CUSTODY_BYTES = 257 * 1024**2


def require(condition, message):
    if not condition:
        raise ImproperlyConfigured(message)


def absolute_path(value):
    path = PurePosixPath(value)
    return path.is_absolute() and str(path) == value and value not in ('/', '//') and '..' not in path.parts


def validate(env, *, root, retention_days, capacity_bytes):
    require(env.get('MUK_MAGAZINE_SIMULATION', '') in ('', '0'),
            'Magazine simulation settings are forbidden in production')
    require(not env.get('DOCKER_HOST') and not env.get('DOCKER_CONTEXT'),
            'Production components require local engine isolation')
    mode = env.get('MUK_MAGAZINE_OPERATIONS', 'disabled')
    component = env.get('MUK_MAGAZINE_COMPONENT', 'web')
    require(mode in ('disabled', 'preview') and component in ('web', 'dispatcher', 'backup'),
            'Invalid production magazine operations mode or component')
    scratch, runner = env.get('MUK_RENDER_SCRATCH', ''), env.get('MUK_RENDER_RUNNER', '')
    if mode == 'disabled':
        require(component == 'web' and not any((root, scratch, runner)),
                'Disabled magazine operations require an unmounted web instance')
        return mode, component
    require(absolute_path(root) and bool(env.get('MUK_CUSTODY_RETENTION_DAYS')) and retention_days is not None
            and bool(env.get('MUK_CUSTODY_CAPACITY_MIB')) and capacity_bytes >= MIN_CUSTODY_BYTES,
            'Preview operations require a canonical root and an explicit custody retention and capacity policy')
    if component == 'web':
        require(root == WEB_CUSTODY, 'Use the dedicated preview custody mount in the web process')
    if component == 'dispatcher':
        require(absolute_path(scratch) and root != scratch
                and not PurePosixPath(root).is_relative_to(scratch) and not PurePosixPath(scratch).is_relative_to(root)
                and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}', runner),
                'The dispatcher requires a separate scratch root and a runner identity')
    else:
        require(not scratch and not runner, 'Dispatcher configuration is forbidden in this component')
    return mode, component


def web_docker_unavailable():
    return not any(os.path.lexists(path) for path in DOCKER_SOCKETS) and shutil.which('docker') is None


def read_only_mount(path):
    try:
        return bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    except (OSError, AttributeError):
        return False
