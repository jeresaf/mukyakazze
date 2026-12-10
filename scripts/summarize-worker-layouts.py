"""Summarize matched trials while retaining failed gates as observations."""
import json
from pathlib import Path
import sys

GROUPS = ('standalone', 'mixed', 'publication_mixed', 'publication_endurance')
LABELS = ('control-first', 'alternative-second', 'alternative-first', 'control-second')


def summarize(root, alternative):
    allocation = json.loads((root / 'allocation.json').read_text())
    trials = {}
    for label in LABELS:
        file = root / f'{label}.json'
        trial = trials[label] = {'exit': int((root / f'{label}.exit').read_text()), 'groups': {}}
        if not file.exists():
            continue
        report = json.loads(file.read_text())
        groups = dict(report, standalone=report)
        server = report['server']
        executor = report.get('executor_distribution', {})
        renderer_trial = alternative in ('renderer', 'renderer-quota')
        expected = 'control' if label.startswith('control') or renderer_trial else alternative
        expected_pools = {'admin', 'transfer'} if expected.startswith('split') else {'shared'}
        trial['profile_valid'] = (
            report['source_commit'] == allocation['source_commit']
            and report['seed_occurrences'] == 50_000
            and report['concurrent_sessions'] == 50
            and server['affinity_cpu_count'] == len(allocation['affinity'])
            and server['maximum_persistent_web_connections'] == allocation['maximum_persistent_web_connections']
            and server['exploratory_layout'] == expected
            and len(report.get('pool_exits_before_cleanup', [])) == len(expected_pools)
            and all(exit_code is None for exit_code in report['pool_exits_before_cleanup'])
            and set(executor.get('pools', {})) == expected_pools
            and sum(worker['threads'] for worker in executor['workers']) == 16
            and (renderer_trial
                 or sum(worker.get('http_reused_dispatches', 0) for worker in executor['workers']) == len(expected_pools))
            and groups.get('publication_mixed', {}).get('unauthorized_receipt_status') == 404
            and groups.get('publication_endurance', {}).get('requested_duration_seconds') == 120
            and groups.get('publication_endurance', {}).get('maximum_transfer', {}).get('requests', 0) >= 2
        )
        if renderer_trial:
            https = root / f'{label}.https.json'
            counts = json.loads(https.read_text())['counts'] if https.exists() else {}
            rendering = groups.get('publication_mixed', {}).get('renderer_overlap', {})
            alternative_arm = label.startswith('alternative')
            active = alternative_arm or alternative == 'renderer-quota'
            trial['https'] = counts
            trial['renderer_overlap'] = {key: rendering.get(key) for key in ('arm', 'overlapping', 'outside')}
            trial['profile_valid'] &= (
                counts.get('upstream_reused', 0) > 0 and counts.get('downstream_reused', 0) > 0
                and counts.get('errors', 0) == 0 and rendering.get('arm') == ('active' if active else 'idle')
                and bool(rendering.get('overlapping')) == active
            )
            if alternative == 'renderer-quota':
                trial['renderer_overlap'].update({
                    key: rendering.get(key) for key in (
                        'cpu_quota', 'last_running_cgroup_samples', 'worker_phase_ms_since_entry',
                        'containers', 'timed_block_resources',
                    )
                })
                trial['profile_valid'] &= rendering.get('cpu_quota') == (1 if alternative_arm else 2)
        trial['groups'] = {
            name: {
                'correctness_passed': groups[name].get('correctness_passed', False),
                'latency_targets_met': groups[name].get('latency_targets_met', False),
                'measurements': groups[name].get('measurements', {}),
            }
            for name in GROUPS if name in groups
        }
        trial['executors'] = executor
    pairs = (('control-first', 'alternative-second'), ('control-second', 'alternative-first'))
    deltas = {}
    valid = all(trial.get('profile_valid') and trial['exit'] == 0
                and all(trial['groups'].get(group, {}).get('correctness_passed') for group in GROUPS)
                for trial in trials.values())
    if valid:
        for group in GROUPS:
            delta = deltas[group] = {}
            metrics = trials[LABELS[0]]['groups'][group]['measurements']
            for metric in metrics:
                delta[metric] = [
                    round(trials[b]['groups'][group]['measurements'][metric]['p95_ms']
                          - trials[a]['groups'][group]['measurements'][metric]['p95_ms'], 2)
                    for a, b in pairs
                ]
    result = {'alternative': alternative, 'order': LABELS, 'complete': bool(valid),
              'trials': trials, 'alternative_minus_control_p95_ms': deltas}
    (root / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    if alternative == 'renderer-quota':
        print(json.dumps({
            'source_commit': allocation['source_commit'],
            'complete': bool(valid),
            'renderer_overlap': {label: trial.get('renderer_overlap') for label, trial in trials.items()},
            'latency_targets_met': {
                label: {group: data['latency_targets_met'] for group, data in trial['groups'].items()}
                for label, trial in trials.items()
            },
            'alternative_minus_control_p95_ms': deltas,
        }))
    return bool(valid)


if __name__ == '__main__':
    root, alternative = sys.argv[1:]
    if not summarize(Path(root), alternative):
        raise SystemExit('Matched comparison incomplete, see retained experiment evidence')
