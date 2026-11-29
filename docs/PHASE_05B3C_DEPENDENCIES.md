# Phase 05B.3C — Dependency remediation candidate

Baseline: `caeafd012fceabb2bc92987dc11c33eb2adb885a`.

The first dependency audit (run 46234172701) reported 104 Python advisory findings across four packages and four high-severity npm findings. Counts can include overlapping advisories. The candidate pins Django 5.2.17, Django REST Framework 3.18.2, Pillow 13.0.0, pytest 9.0.3, Vite 6.4.6, PostCSS 8.5.34 and Playwright 1.55.1. These are remediation candidates from the audit evidence, not a declaration of compatibility or a clean audit.

The baseline backend run (46234172657) also had three authorization test failures caused by sending JSON to a multipart-only media endpoint. Use the existing valid multipart image fixture and retain the expected 403 and no-write contract. Do not change application authorization to accommodate an invalid test.

## Lock generation and qualification

Run `scripts/lock-dependencies.ps1` from PowerShell with Docker Desktop running. The script resolves in fresh Node 22 Alpine and Python 3.13 Linux containers, with read-only manifest mounts; no application database or local node_modules is accessed. It writes npm's integrity-bearing lock and a Python version lock after successful resolution. The previous npm lock is backed up outside the checkout. Commit both generated locks together with the manifests. Builds and functional CI use npm ci and the Python version lock; audit CI checks the committed graphs. Python lock is Linux/Python 3.13 specific, version-pinned rather than hash-pinned. Cross-platform Python locks, wheel hashes, image digests, production privileges and proxy deployment acceptance remain separate tasks.

Acceptance: both dependency audits, backend regression, frontend compilation and browser suite all pass on the same commit. Do not suppress advisories or run broad forced upgrades. Runtime qualification is pending until hosted evidence is available.
