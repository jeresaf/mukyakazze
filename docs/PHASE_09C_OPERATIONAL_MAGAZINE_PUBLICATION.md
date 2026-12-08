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

The candidate workflow uploads the exact source SHA, renderer image identity, private custody manifest and artifact hashes, public DTO and PNG hashes, and measured withdrawal time. Hosted results belong to the exact candidate workflow run. Local Chromium is unavailable and no local browser pass is claimed. Manual assistive-technology review, external hosting, eligible public PDF delivery, and target-scale qualification remain open.

## Phase 09D

The next milestone can coordinate the event and magazine staff queues, common synchronization and recovery visibility, and the actual operational duties from the Phase 09A plan. Its acceptance should exercise both engines in one staff workflow with independently recoverable streams, current role coverage and clear health and revocation evidence. Keep production cutover and the existing acceptance gates subject to their separate approvals.
