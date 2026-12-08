import { performance } from 'node:perf_hooks';
import { leaseMs } from '../connector/protocol.ts';

export function syncClock(wallTime = Date.now, monotonicTime = () => performance.now()) {
  let wall = wallTime();
  let monotonic = monotonicTime();
  let resumeAt = monotonic;
  return () => {
    const now = wallTime();
    const elapsed = monotonicTime();
    const correction = now - wall - (elapsed - monotonic);
    if (Math.abs(correction) > 2000) {
      wall = now;
      monotonic = elapsed;
      // Forward corrections only shorten wall deadlines. The projection
      // also has an immutable monotonic deadline for every signed issuance.
      if (correction < 0 || elapsed < resumeAt) resumeAt = elapsed + leaseMs;
    }
    if (elapsed < resumeAt) throw new Error('Clock uncertain');
    return now;
  };
}
