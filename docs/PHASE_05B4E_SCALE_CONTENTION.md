# Phase 05B.4E — scale contention remediation candidate

Baseline `e0815e8c0821d00440da302193bbc5c9f7c55655`, run 46239085652: correctness passed, 50,000 occurrences, 50 concurrent sessions. p95 (ms): statistics 758.28, listing 1214.61, search 1914.81, date filter 1239.77, report 1842.71, creation 835.00. Earlier runs vary; no attribution of all latency to SQL is justified yet.

- PostgreSQL pg_trgm GIN expression index on uppercase title, candidate occurrence IDs via union and existing FK indexes; preserve scoped membership and case-insensitive substring matching. Requires extension availability and migration-role permission; reverse drops the index but leaves the extension. Existing historical migrations unchanged.
- Combine cancelled and active statistics counts into one grouped query.
- Reports acquire the same transaction advisory lock in shared mode, excluding exclusive writers. Reports with issue readiness take a separate exclusive report-only lock before row locks, preserving serialization of potentially overlapping readiness scans. Issue creation and metadata edits now acquire the original exclusive directory lock before touching issue rows, aligning their lock order with other editorial writes and fencing report cohort changes. No write locks removed. Verify lock compatibility and existing report tests.
- Measure isolated in-process wall/SQL approximate durations without recording SQL or sensitive values. Scale now fails its job on unmet original latency budgets after publishing measurements. Smoke remains observational. This still measures the development HTTP server on shared hosted hardware, not a production SLA. If targets fail, use controlled repeat runs and production WSGI deployment profiling; do not lower thresholds or bypass security.
- Recovery workflow uses double-quoted Docker health command to avoid argument splitting seen in run 46239085694.

Hosted runtime qualification pending. Require full functional suite, migration, security audits, backup restore and full scale correctness plus latency. Extension install and index creation may require a qualified maintenance window. No changes to dependencies, production database or proxy settings.
