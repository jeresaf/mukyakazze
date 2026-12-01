import os
from django.core.wsgi import get_wsgi_application
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
application = get_wsgi_application()
if os.getenv('MUK_OPS_TELEMETRY') == '1':
    from operational_trace import traced

    application = traced(application, peers={'172.29.73.2'})
