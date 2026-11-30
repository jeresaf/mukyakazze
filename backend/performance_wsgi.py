"""Qualification-only WSGI entrypoint; never use for real deployment."""
import os
from performance_qualification import guard

guard()
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
from django.conf import settings
from django.core.wsgi import get_wsgi_application

# Bound persistent connections by the worker/thread configuration (32 HTTP threads).
settings.DATABASES['default']['CONN_MAX_AGE'] = 60
settings.DATABASES['default']['CONN_HEALTH_CHECKS'] = True
from performance_diagnostics import instrument_wsgi

application = instrument_wsgi(get_wsgi_application())
