"""Bounded WSGI telemetry. No URL, SQL text, cookies, account or client address is emitted."""
from contextvars import ContextVar
from hashlib import sha256
import json
import os
import re
from time import monotonic_ns, thread_time_ns, time
from uuid import uuid4

worker_wait = ContextVar('worker_wait', default=None)
worker_observation = ContextVar('worker_observation', default=None)
REQUEST_ID = re.compile(r'[0-9a-f]{32}\Z')
METHOD = {'GET', 'HEAD', 'POST', 'PATCH', 'PUT', 'DELETE', 'OPTIONS'}
ROUTE = re.compile(r'/api/v1/admin/(events|reports|issues|auth|artifact-custody)(?:/|$)')


def milliseconds(start):
    return round((monotonic_ns() - start) / 1e6, 3)


def request_class(path):
    match = ROUTE.match(path)
    if match:
        return match[1]
    if path.startswith('/health/'):
        return 'health'
    if path.startswith('/api/v1/magazine-receipts/'):
        return 'receipt'
    return 'other'


def emit(event, **fields):
    try:
        os.write(1, (json.dumps({'muk': event, 'at': int(time()), **fields}, separators=(',', ':')) + '\n').encode())
    except OSError:
        pass


def job_link(job, action, environ=None):
    if os.getenv('MUK_OPS_TELEMETRY') != '1':
        return
    reference = sha256(job.bytes).hexdigest()[:24]
    if environ is None:
        emit('render', action=action, job_reference=reference)
    elif request_id := environ.get('muk.request_id'):
        emit('render', action=action, job_reference=reference, request_id=request_id)


def traced(application, *, peers):
    from django.db import connection

    def call(environ, start_response):
        start, cpu = monotonic_ns(), thread_time_ns()
        supplied = environ.get('HTTP_X_REQUEST_ID', '')
        request_id = supplied if environ.get('REMOTE_ADDR') in peers and REQUEST_ID.fullmatch(supplied) else uuid4().hex
        method = environ.get('REQUEST_METHOD')
        operation = request_class(environ.get('PATH_INFO', ''))
        environ['muk.request_id'] = request_id
        sql_ns, statements, status, header_ms = 0, 0, 500, None
        wait = worker_wait.get()

        def sql(execute, statement, params, many, context):
            nonlocal sql_ns, statements
            tick = monotonic_ns()
            try:
                return execute(statement, params, many, context)
            finally:
                sql_ns += monotonic_ns() - tick
                statements += 1

        def headers(code, values, exc_info=None):
            nonlocal status, header_ms
            status = int(code.split(None, 1)[0])
            header_ms = milliseconds(start)
            return start_response(code, [*values, ('X-Request-ID', request_id)], exc_info)

        def response():
            complete = False
            try:
                with connection.execute_wrapper(sql):
                    body = application(environ, headers)
                    try:
                        yield from body
                        complete = True
                    finally:
                        if hasattr(body, 'close'):
                            body.close()
            finally:
                emit('request', request_id=request_id, method=method if method in METHOD else 'other',
                     operation=operation, status=status, completed=complete, worker_queue_ms=wait,
                     wsgi_headers_ms=header_ms, total_ms=milliseconds(start), sql_ms=round(sql_ns/1e6, 3),
                     sql_count=statements, thread_cpu_ms=round((thread_time_ns()-cpu)/1e6, 3))

        return response()

    return call
