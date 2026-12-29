"""Compare retained synthetic 07ER report timings without rerunning a workload."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys

GROUPS = ('publication_mixed', 'publication_endurance')
ARMS = ('candidate-first', 'candidate-second')
TIMESTAMP = re.compile(r'^\S+Z ')


def read_pair(path):
    rows = {}
    summary = None
    for line in path.read_text().splitlines():
        line = TIMESTAMP.sub('', line)
        if line.startswith('{"trial": "candidate-'):
            entry = json.loads(line)
            key = entry['trial'], entry['phase']
            if key in rows:
                raise ValueError(f'duplicate trial report: {key}')
            rows[key] = entry['report_latency']
        elif line.startswith('{"baseline":'):
            if summary is not None:
                raise ValueError('duplicate paired summary')
            summary = json.loads(line)
    if summary is None or rows.keys() != {(arm, group) for arm in ARMS for group in GROUPS}:
        raise ValueError('expected one complete paired diagnostic')

    for arm in ARMS:
        for group in GROUPS:
            evidence = rows[arm, group]
            pressure = evidence['queue_pressure']['report']
            sample = evidence['matched_reads']['report']
            gate = summary['latency_gates'][arm][group]['measurements']['report']
            p95 = gate['p95_ms']
            if (gate['budget_p95_ms'] != 500 or pressure['budget_ms'] != 500
                    or type(p95) not in (int, float) or not 0 <= p95 < float('inf')
                    or p95 != pressure['p95_ms'] or p95 != sample['wall-ms']
                    or gate['budget_met'] is not (p95 < 500)
                    or gate['budget_met'] is not pressure['budget_met']
                    or pressure['observed'] != pressure['requests']
                    or pressure['wall_at_or_over'] != pressure['queue_known_for_slow']):
                raise ValueError(f'unreconciled report evidence: {arm} {group}')
            yield (summary['candidate'], arm, group, p95, gate['budget_met'],
                   sample.get('worker-queue-ms'), sample.get('directory-lock-acquire-ms'),
                   sample.get('issue-lock-acquire-ms'), pressure['requests'], pressure['wall_at_or_over'],
                   pressure['queue_alone_at_or_over'], pressure['remainder_at_or_over'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', nargs='+', type=Path, help='saved paired-performance (07er) job logs')
    args = parser.parse_args()
    try:
        # Validate every input before emitting a partial comparison.
        rows = [row for path in args.logs for row in read_pair(path)]
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    writer = csv.writer(sys.stdout)
    writer.writerow(('candidate', 'order', 'phase', 'report_p95_ms', 'budget_met', 'queue_ms',
                     'directory_lock_acquire_ms', 'issue_lock_acquire_ms', 'requests', 'slow_requests',
                     'queue_alone_over_budget', 'nonqueue_alone_over_budget'))
    writer.writerows(rows)


if __name__ == '__main__':
    main()
