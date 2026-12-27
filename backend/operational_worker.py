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
        self._queue_detail = self._occupancy and os.getenv('PERF_QUEUE_DETAIL') == '1'
        self._pool = os.getenv('PERF_WORKER_POOL', 'shared')

    def enqueue_req(self, conn):
        conn.muk_queued_at = monotonic_ns()
        if self._queue_detail:
            conn.muk_dispatches = getattr(conn, 'muk_dispatches', 0) + 1
        with self._guard:
            self._waiting += 1
            if self._occupancy:
                conn.muk_admission = (self._active, self._waiting)
        return super().enqueue_req(conn)

    def handle(self, conn):
        admitted = monotonic_ns()
        if self._queue_detail:
            queued = conn.muk_queued_at
            dispatches = conn.muk_dispatches
            reused = getattr(conn, 'muk_http_handled', False)
        queue_ms = (admitted - conn.muk_queued_at) / 1e6
        token = worker_wait.set(queue_ms)
        with self._guard:
            self._waiting -= 1
            self._active += 1
            observation = ({'active_at_enqueue': conn.muk_admission[0], 'queued_at_enqueue': conn.muk_admission[1],
                            'active_at_service': self._active, 'threads': self.cfg.threads,
                            'thread_enter_ns': admitted} if self._occupancy else None)
        if observation is not None:
            started = monotonic_ns()
            measurement = worker_observation.set(observation)
        try:
            return super().handle(conn)
        finally:
            if self._queue_detail:
                # A selector wake can deliver EOF or defer the first read.
                # Count HTTP reuse only when another request reaches WSGI.
                served = 'request_type' in observation
                conn.muk_http_handled = reused or served
                emit('fixture_executor', worker=self.pid, pool=self._pool, threads=self.cfg.threads,
                     queued=queued, admitted=admitted, finished=monotonic_ns(),
                     redispatched=dispatches > 1, reused=reused and served,
                     post_http_unparsed=reused and not served, route=observation.get('request_type', 'unparsed'))
            if observation is not None and 'request_type' in observation:
                emit('fixture_occupancy', worker=self.pid, queue_ms=round(queue_ms, 3),
                     request_type=observation['request_type'], status=observation.get('status', 0),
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

    def run(self):
        if self._queue_detail:
            self._executor_lifecycle('online')
        try:
            super().run()
        finally:
            if self._queue_detail:
                self._executor_lifecycle('offline')

    def _executor_lifecycle(self, action):
        emit('fixture_executor_worker', worker=self.pid, pool=self._pool, threads=self.cfg.threads,
             action=action, tick=monotonic_ns())


def post_worker_init(worker):
    emit('worker', action='start')


def child_exit(server, worker):
    emit('worker', action='exit')
