"""Collect restricted HTTPS readiness and certificate expiry evidence."""
import argparse
from datetime import UTC, datetime
import http.client
import json
import ssl
import sys

from tls import HOST
from artifacts import require


def probe(host, port, ca, minimum):
    require(HOST.fullmatch(host) and 1 <= port <= 65535 and 0 < minimum <= 31 * 86400,
            'Invalid probe policy')
    context = ssl.create_default_context(cafile=ca)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    expiry = None
    for kind, status in (('live', 'ok'), ('ready', 'ready')):
        connection = http.client.HTTPSConnection(host, port, context=context, timeout=5)
        try:
            connection.connect()
            cert = connection.sock.getpeercert()
            expiry = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert['notAfter']), UTC)
            require((expiry - datetime.now(UTC)).total_seconds() >= minimum, 'Certificate expires soon')
            connection.request('GET', f'/health/{kind}/', headers={'Cache-Control': 'no-store'})
            response = connection.getresponse()
            require(response.status == 200 and json.loads(response.read(1024)) == {'status': status},
                    'HTTPS health probe failed')
        finally:
            connection.close()
    return {'status': 'ready', 'certificate_valid_until': expiry.isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host')
    parser.add_argument('--port', type=int, default=443)
    parser.add_argument('--ca')
    parser.add_argument('--minimum-seconds', default=7 * 86400, type=int)
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.host, args.port, args.ca, args.minimum_seconds)))
    except (ValueError, OSError, KeyError, http.client.HTTPException):
        print('{"status":"degraded","check":"https_or_certificate"}')
        sys.exit(1)


if __name__ == '__main__':
    main()
