"""Measure Gunicorn's executor handoff on its pinned gthread implementation."""
from threading import Lock
from time import monotonic, monotonic_ns
import logging
import os

from gunicorn.glogging import Logger
from gunicorn.workers.gthread import ThreadWorker

from operational_trace import emit, milliseconds, worker_observation, worker_wait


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
        self._occupancy = os.getenv('PERF_OPS_OCCUPANCY') == '1'

    def enqueue_req(self, conn):
        conn.muk_queued_at = monotonic_ns()
        with self._guard:
            self._waiting += 1
            if self._occupancy:
                conn.muk_admission = (self._active, self._waiting)
        return super().enqueue_req(conn)

    def handle(self, conn):
        token = worker_wait.set(milliseconds(conn.muk_queued_at))
        with self._guard:
            self._waiting -= 1
            self._active += 1
            observation = ({'active_at_enqueue': conn.muk_admission[0], 'queued_at_enqueue': conn.muk_admission[1],
                            'active_at_service': self._active, 'threads': self.cfg.threads} if self._occupancy else None)
        if observation is not None:
            started = monotonic_ns()
            measurement = worker_observation.set(observation)
        try:
            return super().handle(conn)
        finally:
            if observation is not None and 'request_type' in observation:
                emit('fixture_occupancy', request_type=observation['request_type'], status=observation.get('status', 0),
                     occupancy_ms=milliseconds(started), **{key: observation[key] for key in ('active_at_enqueue', 'queued_at_enqueue')})
            with self._guard:
                self._active -= 1
            if observation is not None:
                worker_observation.reset(measurement)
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
