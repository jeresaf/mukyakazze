"""Reduce disposable executor traces to anonymous, per-pool measurements."""
from collections import Counter, defaultdict
import json


def executor_evidence(log):
    log.seek(0)
    jobs, lifecycle = [], []
    for raw in log:
        if raw.startswith(b'{"muk":"fixture_executor",'):
            jobs.append(json.loads(raw))
        elif raw.startswith(b'{"muk":"fixture_executor_worker",'):
            lifecycle.append(json.loads(raw))
    return reduce_executor_events(jobs, lifecycle)


def reduce_executor_events(jobs, lifecycle):
    from performance_qualification import summarize

    events = [(row['tick'], row['action'], row['worker'], None) for row in lifecycle]
    workers = {row['worker']: (row['pool'], row['threads']) for row in lifecycle}
    for index, row in enumerate(jobs):
        worker = row['worker']
        for field, action in (('queued', 'queue'), ('admitted', 'start'), ('finished', 'finish')):
            events.append((row[field], action, worker, index))
    # Half-open execution intervals. Tie ordering cannot contribute elapsed time.
    priority = {action: rank for rank, action in enumerate(('online', 'queue', 'start', 'finish', 'offline'))}
    events.sort(key=lambda item: (item[0], priority[item[1]]))
    online, active, waiting, transfers = set(), Counter(), Counter(), Counter()
    potential, local_transfer = Counter(), Counter()
    queued_at, queue_samples = {}, defaultdict(list)
    counts, workloads, peaks = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    previous = events[0][0] if events else 0
    for tick, action, worker, index in events:
        elapsed = tick - previous
        if elapsed:
            idle_pools = Counter(workers[peer][0] for peer in online
                                 if active[peer] < workers[peer][1] and waiting[peer] == 0)
            for owner in online:
                pool, capacity = workers[owner]
                if waiting[owner] and transfers[owner]:
                    local_transfer[owner] += elapsed
                if waiting[owner] and active[owner] >= capacity and idle_pools[pool]:
                    potential[owner] += elapsed
        previous = tick
        if action == 'online':
            online.add(worker)
        elif action == 'offline':
            online.discard(worker)
        elif action == 'queue':
            waiting[worker] += 1
            peaks[worker]['waiting'] = max(peaks[worker]['waiting'], waiting[worker])
            queued_at[index] = (potential[worker], local_transfer[worker])
        elif action == 'start':
            active[worker] += 1
            waiting[worker] -= 1
            row = jobs[index]
            route = row['route']
            transfers[worker] += int(route == 'publication_download')
            workloads[worker][route] += 1
            counts[worker].update(first_dispatches=int(not row['redispatched']),
                                  socket_redispatches=int(row['redispatched']),
                                  http_reused_dispatches=int(row['reused']),
                                  post_http_unparsed_dispatches=int(row['post_http_unparsed']))
            prior_peer, prior_transfer = queued_at.pop(index)
            queue_samples[(workers[worker][0], route)].append((
                (tick - row['queued']) / 1e6,
                (potential[worker] - prior_peer) / 1e6,
                (local_transfer[worker] - prior_transfer) / 1e6,
            ))
        else:
            active[worker] -= 1
            transfers[worker] -= int(jobs[index]['route'] == 'publication_download')

    routes = defaultdict(dict)
    for (pool, route), samples in sorted(queue_samples.items()):
        routes[pool][route] = {
            'queue_p95_ms': summarize([(200, row[0]) for row in samples])['p95_ms'],
            'dispatches': len(samples),
            'with_idle_peer_while_local_full': sum(row[1] > 0 for row in samples),
            'total_wait_with_idle_peer_ms': round(sum(row[1] for row in samples), 2),
            'with_transfer_in_same_worker': sum(row[2] > 0 for row in samples),
            'total_wait_with_local_transfer_ms': round(sum(row[2] for row in samples), 2),
        }
    return {
        'pools': dict(routes),
        'workers': [
            {'pool': pool, 'threads': threads, 'peak_waiting': peaks[worker]['waiting'],
             **counts[worker], 'route_dispatches': dict(workloads[worker])}
            for worker, (pool, threads) in sorted(workers.items())
        ],
    }
