"""Identify synthetic or local notification routes without persisting webhook labels."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
from time import time

NAMES = {'https_unavailable', 'tls_expiry', 'monitor_silence', 'queue_age', 'stale_attempt', 'render_failures',
         'custody_integrity', 'custody_capacity', 'backup_freshness', 'restore_drill_age', 'application_errors',
         'resource_exhaustion', 'sustained_latency', 'failed_startup', 'database_contention', 'pipeline_heartbeat',
         'backup_integrity'}
ROUTES = {'/operations': 'warning', '/escalation': 'critical', '/heartbeat': 'heartbeat'}


def entries(path, request):
    tier = ROUTES[path]
    alerts = request['alerts']
    if not 1 <= len(alerts) <= 10:
        raise ValueError('Invalid alert group size')
    result = []
    for alert in alerts:
        name = alert['labels']['alertname']
        status = alert['status']
        if (name not in NAMES or tier != alert['labels']['severity'] or status not in ('firing', 'resolved')
                or (tier == 'heartbeat') != (name == 'pipeline_heartbeat')):
            raise ValueError('Unexpected alert')
        result.append({'alert': name, 'severity': tier, 'status': status, 'received_at': int(time())})
    return result


def store(root, rows):
    if rows[0]['severity'] == 'heartbeat':
        staging = root / '.heartbeat'
        staging.write_text(str(rows[0]['received_at']), encoding='ascii')
        staging.replace(root / 'heartbeat')
        return
    journal = root / 'alerts.jsonl'
    if journal.exists() and journal.stat().st_size >= 1024**2:
        previous = root / 'alerts.previous.jsonl'
        journal.replace(previous)
    with journal.open('a', encoding='ascii') as handle:
        for row in rows:
            handle.write(json.dumps(row, separators=(',', ':'))+'\n')
        handle.flush()
        os.fsync(handle.fileno())


class Receiver(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def do_POST(self):
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 65536:
                raise ValueError('Unexpected request size')
            event = entries(self.path, json.loads(self.rfile.read(size)))
            store(self.server.root, event)
        except OSError:
            self.send_error(503)
            return
        except (ValueError, KeyError, TypeError):
            self.send_error(400)
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


def heartbeat(path, maximum):
    try:
        age = time() - int(path.read_text(encoding='ascii'))
        return 0 <= age <= maximum
    except (ValueError, OSError):
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--check-heartbeat', type=int)
    a = p.parse_args()
    os.umask(0o077)
    if a.check_heartbeat is not None:
        if not heartbeat(a.root / 'heartbeat', a.check_heartbeat):
            p.exit(1, 'Monitoring pipeline heartbeat is stale or missing.\n')
        return
    with HTTPServer(('0.0.0.0', 9111), Receiver) as server:
        server.root = a.root
        server.serve_forever()


if __name__ == '__main__':
    main()
