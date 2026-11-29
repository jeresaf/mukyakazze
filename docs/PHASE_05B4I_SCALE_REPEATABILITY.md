# Phase 05B.4I — Independent scale confirmation

Candidate selection is based on commit `c2c739140a5d7691abe5be8c5caee2fcc4edaa7d`, workflow run 46245695944. All four configurations passed correctness at 50,000 seeded occurrences / 50 concurrent sessions, but only 4x4 and 8x2 met all six latency budgets. Their search p95 was 488.11 ms and 493.36 ms respectively, leaving little margin against 500 ms. Runner variability prevents selection from one sample.

The temporary matrix runs three independent jobs per candidate on ubuntu-24.04, each with a fresh PostgreSQL service and the unchanged scale workload, worker configuration, and thresholds. Artifact names include configuration, replicate, and attempt. No failure is ignored; fail-fast is disabled so every result is retained. Scale remains the push default during this confirmation. Manual smoke dispatch is not scale evidence.

Acceptance: one configuration must pass all correctness checks and all six original p95 budgets in each of its three new independent scale runs on the same commit. Inspect all results even if another candidate fails and the overall experimental workflow is red. Do not pool samples or pick the fastest run. Prefer 4x4 if both candidates qualify and resource consumption is not otherwise demonstrated to favor 8x2. If neither qualifies, retain evidence and profile under controlled hardware; no lowering thresholds. Restore routine smoke checks only after selection, retain a strict scale release gate, and qualify the production deployment separately. This is not a production SLA or a sustained mixed-workload test.

Evidence: https://github.com/jeresaf/mukyakazze/actions/runs/46245695944
