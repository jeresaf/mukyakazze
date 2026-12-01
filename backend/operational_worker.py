"""Measure Gunicorn's executor handoff on its pinned gthread implementation."""
from threading import Lock
from time import monotonic, monotonic_ns
import logging

from gunicorn.glogging import Logger
from gunicorn.workers.gthread import ThreadWorker

from operational_trace import emit, milliseconds, worker_wait


class SafeDiagnostics(logging.Filter):
    def filter(self, record):
        if record.levelno >= logging.WARNING:
            record.msg, record.args = 'Gunicorn worker diagnostic', ()
            record.exc_info = record.exc_text = record.stack_info = None
        return True


class OperationalLogger(Logger):
    def setup(self, cfg):
        super().setup(cfg)
        self.error_log.addFilter(SafeDiagnostics())


logger_class = OperationalLogger


class ObservedWorker(ThreadWorker):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._guard = Lock()
        self._waiting = self._active = 0
        self._sampled = 0

    def enqueue_req(self, conn):
        conn.muk_queued_at = monotonic_ns()
        with self._guard:
            self._waiting += 1
        return super().enqueue_req(conn)

    def handle(self, conn):
        token = worker_wait.set(milliseconds(conn.muk_queued_at))
        with self._guard:
            self._waiting -= 1
            self._active += 1
        try:
            return super().handle(conn)
        finally:
            with self._guard:
                self._active -= 1
            worker_wait.reset(token)

    def notify(self):
        super().notify()
        now = monotonic()
        if now - self._sampled >= 5:
            self._sampled = now
            with self._guard:
                active, waiting = self._active, self._waiting
            emit('worker_sample', worker=self.pid, active=active, waiting=waiting)


def post_worker_init(worker):
    emit('worker', action='start')


def child_exit(server, worker):
    emit('worker', action='exit')
