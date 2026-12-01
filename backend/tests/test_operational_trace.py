from contextlib import nullcontext
from unittest.mock import Mock

from operational_trace import traced, worker_wait


def test_trusted_correlation_and_sanitized_stream_timing(monkeypatch):
    from django.db import connection

    monkeypatch.setattr(connection, 'execute_wrapper', lambda _: nullcontext())
    emitted = Mock()
    monkeypatch.setattr('operational_trace.emit', emitted)

    def application(environ, start):
        start('200 OK', [])
        yield b'private payload'

    app = traced(application, peers={'172.29.73.2'})
    for peer, expected in [('172.29.73.2', True), ('192.0.2.4', False)]:
        supplied = '1'*32
        request = {'HTTP_X_REQUEST_ID': supplied, 'REMOTE_ADDR': peer, 'REQUEST_METHOD': 'GET',
                   'PATH_INFO': '/api/v1/admin/events/private-identifier', 'HTTP_COOKIE': 'synthetic-secret'}
        start = Mock()
        token = worker_wait.set(4.125)
        try:
            assert list(app(request, start)) == [b'private payload']
        finally:
            worker_wait.reset(token)
        details = emitted.call_args.kwargs
        assert (details['request_id'] == supplied) is expected
        assert details['operation'] == 'events' and details['worker_queue_ms'] == 4.125
        assert details['completed'] and details['status'] == 200
        assert 'private' not in str(details) and 'secret' not in str(details)
        assert ('X-Request-ID', details['request_id']) in start.call_args.args[1]
