# Phase 09C operational magazine publication

Phase 09C extends the disposable integration from baseline `f9fee33ff724fd2dbc2e2cf92f995d6d7b39332c`. It uses invented issues and events, a locally generated renderer image and separate public publication authority. Q05, applicable Q06/Q07, production Q08 and Phase 07F remain open. [Integration plan](PHASE_09A_OPERATIONAL_INTEGRATION_PLAN.md) · [09B event integration](PHASE_09B_OPERATIONAL_EVENT_PUBLICATION.md) · [06G renderer qualification](PHASE_06G_END_TO_END_QUALIFICATION.md)

## Source, review and authority

The application accepts a successful Phase 06 publication-purpose attempt. The existing compiler revalidates the exact issue revision, approval, fingerprint, requester authority and compiled digest. The custody service verifies the attempt inventory and every artifact against immutable evidence, including the generated PDF and PNG. The existing gateway and isolated renderer produce the artifacts through the original bundle and layout engine. Private releases and named-recipient grants use their existing routes and authority.

The public candidate maps cover copy into the semantic reading contract. It exposes delivery UUIDs, slug, date, title, summary, reading sections and a revision-bound cover descriptor. It excludes editorial contacts, ticket links, notes, directory internals and private artifacts. A separately stored static RGB PNG is encoded from the verified rendered cover with metadata stripped. The reviewer can inspect the exact cover and reading copy in the staff lane, alongside rights, privacy, redistribution and accessibility references and the binary and DTO digests. Automated text rejection supplements visual review. It cannot detect arbitrary information embedded in pixels. HTML is the primary reading format. The operational profile offers no PDF because the private source PDF has no separate exact-byte public review or sanitization evidence.

Django staff use **Public magazine publication** and the existing session, CSRF and fresh MFA step-up. Four scoped permissions grant preparation, independent authorization, release and withdrawal, and emergency control. Editorial and private-publication permissions grant no public rights by themselves. The preparer, issue creator, contributors, editorial approver and render requester are excluded from public authorization. Release requires a separate operator, current approval and the same active predecessor. One delivery revision can be current. Release atomically supersedes the prior active revision. PostgreSQL stores append-only revisions, decisions and outbox entries. Reused request IDs return the original decision only for the exact actor and command.

## Transport, invalidation and recovery

The magazine adapter uses `operational-magazine`, Phase 09C HMAC domains, canonical JSON and a dedicated key, Django outbox and checkpoint, Node receiver on loopback port 3195, SQLite projection and trusted anchor. Phase 09B events retain their separate receiver and proof. The receiver checks chain order, digest, signed wall freshness and a boot-bound monotonic 30-second lease. Readers deny access on stale or mismatched proof. Withdrawals emit tombstones. The checked-in hosted lane measures withdrawal against 60 seconds and exercises independent reader failures and an older projection restore.

Export takes the existing custody and directory fences, conservative PostgreSQL table locks and a magazine stream lock. It revalidates the active authorizer's account and permission epoch, current source and custody evidence, approved derivative and rights horizon. Positive invalidation emits a tombstone. Unresolved errors stop fresh export. The permission epoch deliberately invalidates approvals after grant-table changes, including revocation followed by regrant. The lease can expire naturally if the source or synchronization service becomes unavailable.

The whole-source fence, full custody digest scan, single current edition and append-only retention are disposable engineering choices. A target design needs selective dependency invalidation, evidence caching with tamper detection, verified ACLs and quota, abandoned derivative cleanup, storage capacity measurements and qualified recovery. A failed transaction can leave an unreachable derivative file for later cleanup. Individual logout fences commands that use that session. Published decisions continue to depend on account generation and current permission.

## Disposable operating commands

The [hosted workflow](../.github/workflows/operational-magazine-publication-qualification.yml) runs the Phase 06G browser and pinned isolated renderer against a new Compose project on the runner, then enables the Phase 09C app in the host qualification process. The guard requires DEBUG, loopback PostgreSQL and a `phase09c_` database and role. The switch defaults off. The workflow checks identities before migration, qualifies additive migration from the 09B schema and retains only sanitized evidence.

For a separately provisioned disposable rehearsal, set `MUK_PUBLIC_MAGAZINE=1`, `MUK_PUBLIC_MAGAZINE_ENV=phase09c-<identity>`, and absolute paths in `MUK_PUBLIC_MAGAZINE_KEY` and `MUK_PUBLIC_MAGAZINE_DERIVATIVES`. The key is a unique 32-byte regular file with mode 0600. Supply matching `PUBLIC_WEB_OPER_MAGAZINE_ENV`, `PUBLIC_WEB_OPER_MAGAZINE_KEY`, `PUBLIC_WEB_OPER_MAGAZINE_PROJECTION` and `PUBLIC_WEB_OPER_MAGAZINE_ANCHOR` to the receiver. Keep the projection and anchor in separate directories. Use `PUBLIC_WEB_OPER_MAGAZINE_BOOTSTRAP=1` only on first initialization. Give the public server only the environment, projection, anchor and `PUBLIC_WEB_OPER_MAGAZINE_DERIVATIVES` with `PUBLIC_WEB_MODE=operational-projection`. Preserve the projection initialization marker and trusted anchor together.

```sh
python backend/manage.py migrate --noinput
node --experimental-strip-types apps/public-web/operational/receive.ts magazine
python backend/manage.py dispatch_public_magazine
```

## Qualification evidence

| Lane | Evidence and status |
| --- | --- |
| Phase 06 offline contract and layout | Local run passed 21 snapshot canonicalization, bundle validation, layout and nonbrowser export tests. Three browser-dependent export cases were deselected. The input was invented, and the tests exercised deterministic output, tampered bundles, escaping, output protection and caption handling. |
| Phase 06 custody and Phase 09C PNG | A temporary local POSIX custody store verified a generated fixture PNG against its inventory. Phase 09C produced a separately stored 640 × 800 PNG, stripped its private metadata, rejected a private text canary and preserved the source bytes. The custody reader rejected a same-size byte mutation. The fixture used in-memory inventory, so this does not establish PostgreSQL adoption or custody of real renderer output. |
| Public and staff integration | Both frontend type checks and the magazine, operational wire and recovery test files passed. A disposable SQLite magazine replay passed release, an environment mismatch check, lease expiry and withdrawal. Django system checks passed with the feature disabled and with both disposable streams enabled. Migration model consistency reported no drift against the model state. PostgreSQL migration history verification was unavailable locally. |
| Genuine Phase 06 through the public website | Passed in hosted CI on `5d6dcf103b4ab6e6b3db2464f8759193c95ab21a`. The run exercised Django editorial approval, compilation, bundle production, the pinned isolated renderer, PDF and PNG custody verification, independent public approval and release, public Chromium and axe checks, withdrawal and projection recovery. |

### Passing hosted evidence

The dedicated job passed on 9 December 2026 in Nairobi time. The verified ZIP contains `acceptance.json` and `operational-magazine.json`, both bound to the exact delivered SHA. Phase 06G verified 11 event occurrences and two six-page renders. The operational run used the second render, validated its private PDF and PNG, and checked independent MFA-backed approval, explicit release, public browsing and HTML reading at a mobile viewport, zero axe WCAG 2 A/AA violations, guarded PNG delivery and private-text exclusion. It also verified independent stream availability, supersession, suspension and resumption, restore from an older projection, corruption denial and withdrawal after permission revocation. Measured withdrawal was **28 ms** against the 60-second objective. [Passing workflow](https://github.com/jeresaf/mukyakazze/actions/runs/48147043378/job/147763719502) · [Evidence archive](https://github.com/jeresaf/mukyakazze/actions/runs/48147043378/artifacts/16209691127)

| Evidence | Exact value |
| --- | --- |
| Renderer image | `sha256:73def99681a38d14b3ef56366f35599564fb4b992852321f58d6ab53a39cfad9` |
| Source editorial snapshot | `101447ed4a65082ef67714f60f58f5f0664b9c81948244c56d0c2a27634cb4d8` |
| Source custody manifest | `727727603e0619de3a1d9db51e44d7063ba2d0cf1090c6bf8859546c54925a5c` |
| Source private PDF | `af872dbdc11bca8dd2c2cac1f32d4bf99551fdf6746ea532dc5431e298e5425b` |
| Source private PNG | `78deac21b1f7a11731592a2eeb14d1510b0afb181029064968608349ee10733e` |
| Public snapshot | `fe8aa9a1d35c67383bbd5e44084390780ca1e385a306566674a1576a9b0dd66a` |
| Public cover | `2eca6f01b092f54582f5b0d20499c11fb189d0b4579def7448bb776c2a816ff2` |
| Evidence ZIP SHA-256 | `bf6aa71fcd09b33f9bbc69316ba09d48fe9d5994f122bcce9053f9bca98d3492` |

All twenty push-triggered workflows completed on the delivered SHA. Eighteen passed, including the standalone Phase 06G and the Phase 09B event workflows. The administrative performance baseline failed one 4×4 scale-latency repetition. Operational reliability failed the 15-minute and both 60-minute jobs. Those jobs reported scale latency or publication endurance failures. Their thresholds and earlier failures remain in force. Manual assistive-technology review, external hosting, eligible public PDF delivery, and target-scale qualification remain open. [Delivered commit checks](https://github.com/jeresaf/mukyakazze/commit/5d6dcf103b4ab6e6b3db2464f8759193c95ab21a/checks) · [Administrative performance](https://github.com/jeresaf/mukyakazze/actions/runs/48147043346) · [Operational reliability](https://github.com/jeresaf/mukyakazze/actions/runs/48147042934)

All nineteen existing workflow definitions are preserved byte-for-byte. The dedicated twentieth workflow opts into the Phase 09C extension of the Phase 06G harness. The original performance thresholds and historical misses remain in the existing records. [Performance evidence](PHASE_07E_R_REMEDIATION.md#preserved-performance-failures)

## Delivery status

The first delivered SHA, `352eef1bf3d2635cf0d0043a7d368732292dda8f`, triggered all twenty workflows. The dedicated job built the reader and renderer images and brought up disposable PostgreSQL and the admin stack. It stopped before fixture creation because the Phase 06G entry point recognized only its original database name. The follow-up admits the exact Phase 09C hosted database identity for fixture creation and verification. The Phase 06G restore path retains its own database identity. [First hosted attempt](https://github.com/jeresaf/mukyakazze/actions/runs/48114663327)

On `4834a23bf1fe099b69dcd898cdc92d5afe379a39`, nineteen workflows passed. The dedicated Phase 09C run passed the genuine Phase 06 browser scenario and custody verification, then stopped before public approval because the editor login used the Phase 09B fixture password. The follow-up uses the existing run-scoped Phase 06G fixture password for that editor. The original candidate's two administrative scale latency failures remain recorded at the existing thresholds. [Second magazine attempt](https://github.com/jeresaf/mukyakazze/actions/runs/48115748379) · [Original administrative performance run](https://github.com/jeresaf/mukyakazze/actions/runs/48114663192)

On `9d470254a6d8f83807a485b8417a277abb772c97`, the dedicated run passed the genuine Phase 06 browser scenario, custody verification and disposable publication migrations. It reached independent public approval and release, verified the public metadata and PNG, and used Chromium to read the public edition. The accessibility scan stopped because axe requires an explicit Playwright browser context. The correction changes the test setup and preserves the WCAG assertions. The access-control and recovery assertions after that scan still need a complete hosted run. [Third magazine attempt](https://github.com/jeresaf/mukyakazze/actions/runs/48146097867)

The reviewed baseline implementation was delivered to `codex/phase-05-admin-production` through a scoped workspace approval. The earlier upload rejection and the local handoff remain recorded. The corrected candidate was delivered through scoped workspace approval and passed the dedicated Phase 09C workflow.

## Phase 09D

- [x] Record the genuine Phase 09C compiler, renderer, custody, independent authorization and public Chromium pass on the exact delivered SHA.
- [ ] Define a combined staff queue for both operational engines with role-based actions, source version, synchronization state and revocation status.
- [ ] Keep event and magazine transport keys, projections, anchors and recovery procedures separate. Verify that each remains available when the other stream is unavailable.
- [ ] Define and exercise a disposable staff scenario covering case routing, separate approval, release, supersession, withdrawal, recovery and observable synchronization for both engines.
- [ ] Preserve the unresolved administrative performance failures and existing thresholds in the Phase 09D qualification record. Keep production readiness and deployment under their existing approval gates.
