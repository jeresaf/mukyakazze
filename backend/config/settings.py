import os
from django.core.exceptions import ImproperlyConfigured
from .security import validate_allowed_hosts, parse_trusted_login_proxies
from .mfa import mfa_settings

DEBUG = os.getenv('DJANGO_DEBUG', '0') == '1'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured('DJANGO_SECRET_KEY must contain at least 50 characters')
ALLOWED_HOSTS = [x.strip() for x in os.getenv('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if x.strip()]
validate_allowed_hosts(DEBUG, ALLOWED_HOSTS)
TRUSTED_LOGIN_PROXY_NETWORKS = parse_trusted_login_proxies(os.getenv('TRUSTED_LOGIN_PROXY_CIDRS', ''))
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes', 'django.contrib.sessions', 'rest_framework', 'accounts', 'catalog', 'events', 'editorial']
MIDDLEWARE = ['accounts.middleware.AdminNoStoreMiddleware', 'django.middleware.security.SecurityMiddleware', 'django.contrib.sessions.middleware.SessionMiddleware', 'django.middleware.common.CommonMiddleware', 'django.middleware.csrf.CsrfViewMiddleware', 'django.contrib.auth.middleware.AuthenticationMiddleware', 'accounts.middleware.SessionVersionMiddleware', 'django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': os.environ['POSTGRES_DB'], 'USER': os.environ['POSTGRES_USER'], 'PASSWORD': os.environ['POSTGRES_PASSWORD'], 'HOST': os.getenv('POSTGRES_HOST', 'db'), 'PORT': os.getenv('POSTGRES_PORT', '5432')}}
AUTH_USER_MODEL = 'accounts.User'
AUTH_PASSWORD_VALIDATORS = [{'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'}, {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 12}}, {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'}, {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'}]
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'], 'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'], 'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination', 'PAGE_SIZE': 25, 'EXCEPTION_HANDLER': 'accounts.errors.api_exception_handler'}
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Africa/Kampala'
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_FAILURE_VIEW = 'accounts.errors.csrf_failure'
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
# Enable only behind a trusted proxy that overwrites this header.
if os.getenv('TRUST_HTTPS_PROXY') == '1':
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


def render_limit(name, default, maximum):
    value = os.getenv(name, str(default))
    if not value.isascii() or not value.isdecimal() or len(value) > 6 or not 1 <= int(value) <= maximum:
        raise ImproperlyConfigured(f'{name} must be between 1 and {maximum}')
    return int(value)


RENDER_ARTIFACT_ROOT = os.getenv('MUK_RENDER_ARTIFACT_ROOT', '')
RENDER_QUEUE_LIMIT = render_limit('MUK_RENDER_QUEUE_LIMIT', 20, 200)
RENDER_WORKER_LIMIT = render_limit('MUK_RENDER_WORKER_LIMIT', 1, 8)
RENDER_USER_ACTIVE_LIMIT = render_limit('MUK_RENDER_USER_ACTIVE_LIMIT', 2, 20)
RENDER_USER_HOURLY_LIMIT = render_limit('MUK_RENDER_USER_HOURLY_LIMIT', 8, 100)
RENDER_RETAINED_LIMIT = render_limit('MUK_RENDER_RETAINED_LIMIT', 40, 1000)
CUSTODY_RETENTION_DAYS = (render_limit('MUK_CUSTODY_RETENTION_DAYS', 1, 3650)
                          if os.getenv('MUK_CUSTODY_RETENTION_DAYS') else None)
CUSTODY_CAPACITY_BYTES = render_limit('MUK_CUSTODY_CAPACITY_MIB', 10240, 262144) * 1024 * 1024
MAGAZINE_SIMULATION = DEBUG and os.getenv('MUK_MAGAZINE_SIMULATION') == '1'
MFA_MODE, MFA_KEYS = mfa_settings(os.environ)

# Keep the additive application and its database triggers out of existing
# installations. The disposable adapter has no production enablement flag.
EVENT_PUBLICATION = os.getenv('MUK_EVENT_PUBLICATION', '0') == '1'
PUBLIC_MAGAZINE = os.getenv('MUK_PUBLIC_MAGAZINE', '0') == '1'
PUBLIC_MAGAZINE_PDF = PUBLIC_MAGAZINE and os.getenv('MUK_PUBLIC_MAGAZINE_PDF') == '1'
if EVENT_PUBLICATION or PUBLIC_MAGAZINE:
    import re

    prefix = 'phase09c' if PUBLIC_MAGAZINE else 'phase09b'
    if (not DEBUG or DATABASES['default']['HOST'] != '127.0.0.1'
            or not all(re.fullmatch(rf'{prefix}_[a-z0-9_]+', DATABASES['default'][field])
                       for field in ('NAME', 'USER'))):
        raise ImproperlyConfigured('Publication requires a dedicated loopback database and role for the selected phase')
    INSTALLED_APPS = [*INSTALLED_APPS, 'publishing']
