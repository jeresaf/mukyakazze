"""Strict HTTPS deployment settings; development and CI settings are unchanged."""
import os
import re
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from .settings import *  # noqa: F403
from .magazine_operations import read_only_mount, validate, web_docker_unavailable


def require(condition, message):
    if not condition:
        raise ImproperlyConfigured(message)


host = os.getenv('MUK_ADMIN_HOST', '')
require(len(host) <= 253 and re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+', host),
        'Set an exact lowercase administrative DNS hostname')
require(not DEBUG and ALLOWED_HOSTS == [host], 'Production requires DEBUG off and exact allowed host')
require(MFA_MODE == 'enforced' and bool(MFA_KEYS), 'Production requires privileged MFA and dedicated encryption keys')
require(os.getenv('TRUST_HTTPS_PROXY') == '1' and os.getenv('TRUSTED_LOGIN_PROXY_CIDRS') == '172.29.73.2/32',
        'Production requires the isolated configured TLS proxy')
require(not SECRET_KEY.startswith('REPLACE_') and len(set(SECRET_KEY)) >= 16,
        'Provide a strong random Django secret')
require(bool(os.getenv('POSTGRES_HOST')) and bool(os.getenv('POSTGRES_PASSWORD')) and not os.environ['POSTGRES_PASSWORD'].startswith('REPLACE_'),
        'Configure external PostgreSQL credentials')
ca = Path('/run/muk-db-ca/ca.crt')
require(ca.is_file(), 'Mount the PostgreSQL trusted CA certificate')
DATABASES['default']['OPTIONS'] = {'sslmode': 'verify-full', 'sslrootcert': str(ca)}
DATABASES['default']['CONN_MAX_AGE'] = 60
DATABASES['default']['CONN_HEALTH_CHECKS'] = True
# Same-origin only; no wildcard or cross-origin trust exceptions.
CSRF_TRUSTED_ORIGINS = []
SECURE_REFERRER_POLICY = 'same-origin'
LOGGING = {'version': 1, 'disable_existing_loggers': False,
           'handlers': {'discard_request_details': {'class': 'logging.NullHandler'}},
           'loggers': {'django.request': {'handlers': ['discard_request_details'], 'propagate': False},
                       'django.security': {'handlers': ['discard_request_details'], 'propagate': False}}}

MAGAZINE_OPERATIONS, MAGAZINE_COMPONENT = validate(os.environ, root=RENDER_ARTIFACT_ROOT,
    retention_days=CUSTODY_RETENTION_DAYS, capacity_bytes=CUSTODY_CAPACITY_BYTES)
require(MAGAZINE_COMPONENT != 'web' or web_docker_unavailable(), 'Docker access is forbidden in the production web process')
require(MAGAZINE_COMPONENT != 'web' or MAGAZINE_OPERATIONS == 'disabled' or read_only_mount(RENDER_ARTIFACT_ROOT),
        'The production preview custody mount must be read-only')
