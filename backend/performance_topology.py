"""Loopback-only worker layouts for the disposable performance experiment."""
from dataclasses import dataclass
import os
import re


@dataclass(frozen=True)
class Pool:
    name: str
    port: int
    workers: int
    threads: int
    connections: int = 1000


PRIMARY_PORT = 8091
TRANSFER_PORT = 8092
LAYOUTS = {
    'control': (Pool('shared', PRIMARY_PORT, 4, 4),),
    'admission': (Pool('shared', PRIMARY_PORT, 4, 4, 12),),
    'distribution': (Pool('shared', PRIMARY_PORT, 8, 2, 500),),
    'split2': (Pool('admin', PRIMARY_PORT, 2, 7, 1333), Pool('transfer', TRANSFER_PORT, 1, 2, 1333)),
    'split4': (Pool('admin', PRIMARY_PORT, 3, 4), Pool('transfer', TRANSFER_PORT, 1, 4)),
}
TRANSFER_ROUTE = re.compile(r'/api/v1/magazine-receipts/[0-9a-f-]{36}/artifacts/[^/?]+/\Z')


def configured_layout():
    name = os.getenv('PERF_R2_LAYOUT')
    if name is None:
        return None
    from performance_qualification import guard, require

    guard()
    require(name in LAYOUTS and os.getenv('PERF_PROFILE') == 'scale'
            and os.getenv('PERF_SERVER_CONFIG') == '4x4'
            and all(os.getenv(flag) == '1' for flag in (
                'PERF_OPS_COMPARISON', 'PERF_OPS_ATTRIBUTION', 'PERF_OPS_OCCUPANCY', 'PERF_QUEUE_DETAIL',
                'PERF_PUBLICATION_MIXED', 'PERF_PUBLICATION_ENDURANCE',
            )), 'Worker layout requires dedicated exploratory qualification')
    return LAYOUTS[name]


def fixture_port(layout, method, path):
    if layout and len(layout) == 2 and method == 'GET' and TRANSFER_ROUTE.fullmatch(path):
        return layout[1].port
    return PRIMARY_PORT
