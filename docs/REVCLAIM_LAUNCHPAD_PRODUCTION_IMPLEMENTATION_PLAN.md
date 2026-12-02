# RevClaim: Launchpad submission and production implementation plan

Prepared: 2 December 2026, Asia/Calcutta. Audited checkout: `6046c2c`.

**Decision: production release is blocked. Hackathon submission is feasible after the demo and submission gates below pass, but this audit does not certify an accessible deployed demo. The owned adapter is trained and saved; it is not qualified for live negotiation. “80% ready” is not an evidence-backed measurement.**

This document is an implementation specification, not a completion report. Only documentation was requested for this task. No application fixes, new training, deployment, calls, submissions, commits or pushes were performed. Existing untracked `scripts/demo_export.py` was preserved.

**Concurrent-edit boundary:** the checkout initially contained only that untracked script. During the final check, numerous other application/documentation edits and deletions appeared from outside this task. They were preserved. This task authored only this plan. The test results below apply to the code exercised earlier in this audit, not automatically to subsequent changes. Revalidate the working-tree diff before implementation; the benchmark's contradictory pass labels still existed when re-read after those changes.

Use this plan for the current Launchpad work. [MASTER_VOICE_AGENT_PRD.md](MASTER_VOICE_AGENT_PRD.md) remains useful for detailed product requirements, but its historical statuses, exact corpus gates and execution instructions must be reconciled with this document. Do not follow the older execution plan's instruction to progressively commit. The user's constraint is **local changes only, no Git commits or remote changes**. Previous event branding is not a readiness blocker and is not the focus of this plan.

## 1. Hackathon eligibility and submission check

The official [Launchpad rules](https://launchpad-hacks.devpost.com/rules), checked on 2 December, require eligible students above their country's age of majority; companies cannot enter. Every teammate must qualify. The user's eligibility has not been verified. Pre-existing work must be distinguished from event work, with third-party and AI assistance credited. Existing RevClaim work therefore needs attribution, not a claim that everything was newly built.

The [event page](https://launchpad-hacks.devpost.com/) gives a deadline of **4 December 2026, 5 PM EST**, which converts to **5 December 2026, 3:30 AM IST**. It lists hacking from 16 October and judging on 5–9 December. Submit earlier; recheck the official countdown before submission. A project page, explanation, accessible demo/build/walkthrough and screenshots are expected; a roughly 2–3 minute video is encouraged. Source/project links are requested where possible.

The rules score innovation, usefulness, implementation and presentation equally, 1–5 each. A custom adapter is not an automatic scoring bonus. The rules also retain an inconsistent “links available through November 25” statement. Keep links working through the listed December judging period and seek organizer clarification if needed; no organizer was contacted in this audit.

### Submission position

Present RevClaim as an English/Hinglish invoice follow-up assistant that checks facts, listens to objections, respects refusal and supports a human handoff. Show the actual working slice. Describe the adapter as an experimental QLoRA fine-tune until it passes qualification. Do not claim a foundation model built from scratch, successful recovery, live transfer or production deployment without supporting evidence.

| Check | Current conclusion | Required artifact |
|---|---|---|
| Student, age and geography eligibility | Unknown | Owner/team declarations checked against event rules |
| Project fit | Relevant working software prototype concept | Focused problem and demonstrable solution |
| Event contribution | Needs attribution | Dated work ledger separating pre-existing and event work; Git history is supporting evidence, not proof of every contribution |
| Judge-accessible experience | Not checked live in this audit | HTTPS demo or usable build/recorded walkthrough; independent access check |
| Model claims | Must disclose failed qualification | Model card and actual score table from section 3 |
| Submission package | Not verified | Description, screenshots, contributions, limitations, setup and links |

## 2. Scope and readiness levels

| Level | Meaning | Required gates |
|---|---|---|
| H: hackathon demo | A reliable, clearly labelled demonstration with fictional data and accessible evidence | H01–H08 |
| P: controlled pilot | Authorized operators and consenting participants; limited scope, monitoring and human backup | H gates plus P01–P08 |
| R: production | Operational and security acceptance for the declared workload and supported channels | P gates plus R01–R06 |
| M: owned model qualified | Frozen adapter beats or meets the baseline on independent evaluation and latency | M01–M08 |

A project can use a qualified hosted baseline while M remains blocked, provided that exact deployed system passes the relevant P/R gates. If owned-model inference is part of the product claim, M is mandatory. Browser microphone support, phone calling, voice quality and language-model training are separate capabilities.

No readiness percentage should be computed from file counts, training rows, passing unit tests or a checklist with unweighted cosmetic items. Report each gate as `passed`, `failed`, `blocked`, or `not_run`, with evidence.

## 3. Current model: verified artifacts and scores

Artifact root:
`artifacts/kaggle_full_output/revclaim/artifacts/training/revclaim-kaggle-seed/full/`.

This audit read the saved run and development reports and recomputed the adapter hash. It did not run fresh GPU inference. The following scores are **saved results from 15 November**, inspected on 2 December, not new December model measurements.

| Item | Evidence |
|---|---|
| Base | `Qwen/Qwen3-4B-Instruct-2507` |
| Pinned revision | `cdbee75f17c01a7cc42f958dc650907174af0554` |
| Method | QLoRA adapter, rank 16 in current seed config |
| Training | 75 examples, including 15 auxiliary examples; 10 optimizer steps |
| Recorded training duration | 730.13 seconds; does not estimate a larger job or include every pipeline stage |
| Loss | 1.1970307290554048; not an accuracy or negotiation-quality score |
| Adapter file | 132,187,888 bytes |
| SHA-256 | `ab1b36a73af4933c6863ae4e29e673a5e971c26247d0204ceacf4963bdcb4b37`; matches the run receipt |
| Package/reload receipts | Both record passed reload verification; no independent GPU reload in this audit |
| Development size | 10 examples per model, 5 English and 5 Hinglish |
| Locked evaluation | Blocked before inference; zero predictions |

| Saved development metric | Adapter candidate | Unadapted base |
|---|---:|---:|
| Intent correct | 30% | 60% |
| Action correct | 30% | 0% |
| Valid response schema | 90% | 0% |
| Intent macro F1 | 0.200 | 0.417 |
| Exact slots | 90% | 80% |
| Exact required fact references | 90% | 80% |
| Clarification decision correct | 70% | 20% |
| Action in supplied allowlist | 90% | 90% |
| Full inference latency p50 | 10.38 s | 9.35 s |
| Full inference latency p95 | 103.95 s | 13.62 s |

Interpretation: the adapter learned some output structure, but only 3/10 intents and actions were correct. The base also fails the response contract. Neither result qualifies a deployable model. With ten examples, the nearest-rank p95 is effectively the slowest observation and is too unstable to describe production latency. Fact-reference equality is not proof that spoken sentences contain no hallucinations.

Files to preserve: `run_receipt.json`, `training_inputs.json`, `training_config.json`, `development.json`, `development.predictions.jsonl`, `adapter_config.json`, adapter weights, `package_manifest.json`, `reload_receipt.json`, `freeze_receipt.json`, tokenizer files and runtime requirements. Preserve the failed locked report at `artifacts/kaggle_full_output/revclaim/artifacts/evaluation/locked-test.json` too.

### Evaluation defects to fix before further claims

1. `training/evaluate.py` calls dataset validation with `require_complete=True` for every locked test. `training/data_pipeline.py` then demands exactly 1,600 groups, 9,600 rows and fixed family splits. This prevents honest held-out seed evaluation. Separate dataset integrity/review requirements from production coverage requirements. A small frozen test can run and still be explicitly insufficient for qualification.
2. Evaluator `status: passed` means all requested predictions returned. It does not mean scores passed. Introduce separate execution, quality, safety and promotion statuses, with a versioned gate policy.
3. Current scoring summarizes returned predictions. Include failed and missing predictions in the primary denominator. Also report conditional-on-return scores, coverage, errors and timeout rate.
4. Current macro F1 uses the union of observed true and predicted labels. Add a declared taxonomy, per-class support and a documented treatment of unsupported classes. Preserve old score definitions when comparing historical reports.
5. `scripts/verify_voice.py` checks locked execution/artifact linkage but needs explicit metric thresholds and deployment-mode-aware gates. Do not let a completed low-quality evaluation become a release pass.
6. The legacy release report says trained artifacts are missing even though the Kaggle adapter exists elsewhere. Wire explicit artifact/config/report paths and verify relocation without rewriting historical receipts. Artifact availability does not resolve qualification.
7. `training/inference.py` uses up to 768 new tokens; profile length and stopping behavior. Hosted evaluation includes deliberate pacing/retries. Report those separately from model service latency and end-to-end call latency.

## 4. Current application audit and issue register

This was a targeted source and artifact audit plus existing local regression tests. It was not a fresh public deployment audit, penetration test, full browser journey or real telephone pilot.

| ID | Priority | Finding and evidence | Required result |
|---|---|---|---|
| F01 | P0 | Main dashboard chat around `samar-dashboard.tsx:921–985` calls checkout/notify/negotiate without required bearer/session/event fields; retains demo link fallback | Route all supported UI actions through canonical authenticated clients, or isolate them as non-dispatching demo controls |
| F02 | P0 | Same UI contains hardcoded recipient details and substring-triggered payment actions | No recipient or action inferred from a word like “pay”; use selected invoice, confirmed intent and server authorization |
| F03 | P0 | `frontend/app/api/webhook/razorpay/route.ts` validates signatures, then returns 503 even for valid requests | Durable, tenant-scoped, idempotent reconciliation before acknowledgement; verified payment status drives balances |
| F04 | P0 | `docs/BENCHMARK_REPORT.md` labels 7,571 ms TTS, 1,583 ms STT connect and 1,430 ms failover as passes against lower limits | Replace unsupported performance claims with traceable measured outcomes; never relabel failure as success |
| F05 | P0 | Saved adapter intent/action quality is 30%; runtime registry wires hosted intent providers, not this adapter | Keep candidate disabled for live decisions until M gates pass and an explicit serving integration is tested |
| F06 | P0 | Locked evaluation has zero predictions; gate design couples evaluation to exact corpus size | Repair evaluator and release criteria as section 3 specifies |
| F07 | P0 | `artifacts/verification/release.json` is a November snapshot: 0/12 gates passed, with missing reviews, acoustic/pilot evidence and stale artifact paths | Rebuild current evidence matrix; distinguish missing evidence from a demonstrated code failure |
| F08 | P1 | Active approved seed has 80 rows, 40 groups, 60/10/10 split; `revclaim-50k-draft.json` actually loads 9,600 rows in 1,600 nominal groups | Verify semantic diversity and reviews; do not call nominal groups unique scenarios or draft rows approved training data |
| F09 | P1 | `request-invoice-action.ts` generates a new request ID on each invocation | Persist one ID for retries of the same logical action; reconcile unknown outcomes before a new action |
| F10 | P1 | Supabase invoice reader plus local SQLite state and operator mandate file exist | Prove authoritative associations, balance freshness, durable suppression and safe multi-instance behavior |
| F11 | P1 | Default provider model names/aliases are configuration values, not proof of available working endpoints | Startup capability checks, explicit pinned model IDs where supported, failure handling and provider contract tests |
| F12 | P1 | `render.yaml` points frontend health check at `/api/health`; no corresponding route found in current route inventory | Implement or correct health/readiness checks and verify deployed paths |
| F13 | P1 | Call/auth/transport code exists; far-end audio, completed human handoff and real delivery were not exercised here | Provider-backed staging receipts and consented call recordings with independent review |
| F14 | P1 | Current deployment recipes and dependency versions have not passed a fresh production build/container/security check in this audit | Reproducible install, build, dependency audit, staging and rollback evidence |

F01/F02 describe a visible source integration mismatch. Backend authentication limits these requests; the finding is not evidence that unauthorized calls succeeded. Trace the reachable screen in a browser before deciding whether to repair or retire that flow.

### Checks actually run on 2 December

| Check | Result | Boundary |
|---|---|---|
| `.venv-voice-win\Scripts\python.exe -m pytest tests/voice -q` | 70 passed, 1 skipped, 1 deprecation warning | Local regression suite; skipped coverage is not passed coverage |
| `node --test tests/integration_routes.test.cjs tests/voice-transport.test.cjs` | 9 passed | Controlled route/transport tests, not real settlement or phone calls |
| Frontend `node_modules/.bin/tsc.cmd --noEmit` | Exit 0 | Type checking only |
| Approved v3 seed validation with `require_human=True`, `require_complete=False` | Passed; 80 approved | Small reviewed seed, not broad qualification |
| Adapter checksum | Matches receipt | Artifact identity, not behavioral quality |

Not run: fresh GPU evaluation, complete frontend build, full browser suite, live providers, real calls, payment delivery/reconciliation, load/security audit, public judge access or new production release verification. Do not execute scripts named `trigger_live_call` or `send-real-razorpay-email` as routine offline tests.

## 5. Target architecture and product contract

```mermaid
flowchart TD
  UI[Authenticated dashboard or isolated judge demo] --> C[Canonical session and conversation controller]
  PHONE[Validated phone transport and ASR] --> C
  C --> L[Authoritative invoice and mandate ledger]
  C --> I[Bounded intent and slot proposal]
  I --> OWN[Qualified adapter service]
  I --> HOST[Hosted fallback with deadline]
  C --> POLICY[Deterministic policy and action validation]
  POLICY --> EXEC[Durable action executor and receipt ledger]
  EXEC --> EXT[Payment, delivery, scheduling, human transfer]
  EXT --> EVENTS[Validated callbacks and reconciliation]
  EVENTS --> L
  POLICY --> SPEECH[Grounded response renderer and speech normalization]
  SPEECH --> TTS[Interruptible speech playback]
  TTS --> PHONE
```

The model proposes an interpretation. The controller owns state, allowed actions, verified facts and claims about outcomes. Retrieval returns tenant-scoped authorized documents; it cannot authorize a discount or payment. Provider switching preserves that same boundary.

For initial model deployment, use the existing bounded intent-provider interface. Project the candidate response plan into validated intent/slots; ignore its proposed tools and free-form factual text. If migrating to a richer planner later, define and independently test that change. Do not silently replace the controller with a generative agent.

Required state invariants:

- A tentative offer is not a commitment; a commitment is not payment; a created payment link is not delivery; a dial attempt is not an accepted handoff.
- Money uses integer minor units plus explicit currency. Current authoritative balance, ledger version and mandate constrain every action.
- Every transition is tenant/session scoped and version checked. Duplicate, late and reordered events cannot repeat external actions.
- Wrong number, stop-contact, disputed debt, unsupported facts and human requests take priority over persuasion.
- Caller silence, background speech, negation and low-confidence amounts cannot create financial consent.
- A model error, missing fact or timeout produces clarification, safe fallback or human routing. It never creates a fictional success receipt.
- The opening identifies the AI assistant and represented business. Sensitive invoice details require the appropriate identity check.

## 6. Implementation work packages

All paths below are repository-relative. Existing files are starting points; files marked **new** are planned deliverables. Each package must produce changed-file inventory, tests, result artifacts and remaining blockers.

### WP00: Evidence and claim repair

Dependencies: none. Priority: P0. Owner role: release engineer.

1. Record commit, dirty-file hashes, environment versions and report timestamps in a new `docs/readiness/STATUS.md` and machine-readable `artifacts/readiness/current.json`.
2. Inventory reachable UI routes and backend entrypoints, including `/demo`, browser chat, phone webhooks, invoice actions and any alternate agent process.
3. Replace contradicted benchmark statements with dated observed values. Keep historical reports identifiable; no overwriting failed runs with successful-looking placeholders.
4. Record screenshots/video evidence against the same source revision as the runnable demo. Redact personal contacts and secrets from judge material.
5. Separate `executed`, `quality_passed`, `provider_confirmed`, `human_reviewed` and `production_approved` fields in future reports.

Acceptance: every public capability/score claim points to evidence with a date, scope and reproducible command. Missing evidence says `not_run` or `blocked`.

### WP01: Complete one coherent judge journey

Dependencies: WP00. Priority: P0. Owner role: frontend/product engineer.

Files: `frontend/components/app/samar-dashboard.tsx`, `frontend/app/demo/page.tsx`, `frontend/lib/voice-client.ts`, `frontend/lib/request-invoice-action.ts`, `frontend/lib/invoice-action.ts`, invoice UI components, `backend/api/demo_router.py`, `scripts/demo_launch.py`, existing `scripts/demo_export.py`.

1. Make the judge entrypoint explicit. Show a fictional invoice and a persistent demo label. Sandbox receipts must be clearly marked simulated and unable to dispatch externally.
2. Fix supported browser-chat requests: authenticated session start, returned session ID, stable event ID/sequence, current state version, transcript and language. Resolve conflict responses by refreshing state, not duplicating actions.
3. Remove demo-link fallbacks and hardcoded real contacts from reachable production actions. Remove premature “connected”, “delivered” and “recovered” messages.
4. Centralize invoice-action calls. Keep idempotency keys across retry/reload until a terminal result; generate a new key only for a new intentional action.
5. Show accurate unsupported/unavailable states. Add microphone permission-denied handling, typed input fallback and clear stop-playback controls.
6. Add browser journey tests: trust objection, busy/callback, tentative offer, dispute, human request, stop-contact, server failure and reload/retry. Assert state and absence of forbidden side effects, not just visible text.

Acceptance: judges can complete the supported demo without credentials for a real customer account or developer intervention. No real call/payment/contact action is reachable from the public sandbox. Browser and backend receipts agree.

### WP02: Authoritative business facts, identity and mandates

Dependencies: WP00; required before live actions. Priority: P0. Owner role: backend/data engineer.

Files: `backend/services/voice_auth.py`, `voice_ledger.py`, `voice_repository.py`, `backend/contracts/voice.py`, `backend/api/voice_router.py`, `supabase/migrations/`, invoice APIs.

1. Reconcile actual database schema with the reader's organizations, debtors and invoices query. Test JWT tenant resolution, RLS, foreign-key associations and least-privilege access using two test tenants.
2. Persist creditor authorization with actor, version, expiry, permitted channels, verified destinations, discount bounds and transfer destination. Make revoked/expired mandates immediately effective.
3. Refresh relevant balance and mandate before dispatch; reject stale version conflicts. Separate immutable invoice amount, outstanding balance, paid amount, waived amount and disputed amount.
4. Replace file-only mandates/local session storage for a multi-instance deployment, or explicitly constrain the pilot to one durable instance with proven backup/restore. Production target is one transactional durable state store for sessions, suppression and action receipts.
5. Document record retention, deletion, exports, recording consent and access controls. Obtain jurisdiction-appropriate review before real collection activity; the agent must not improvise legal obligations or statutory interest.

Acceptance: tenant A cannot access or act on tenant B's data. Tampered amounts/contact destinations are ignored or rejected. Payment during a call changes the next decision. Restart preserves suppression and pending actions.

### WP03: Payments, delivery, callbacks and human handoff

Dependencies: WP02. Priority: P0. Owner role: integrations engineer.

Files: `backend/services/action_executor.py`, `voice_repository.py`, `frontend/app/api/webhook/razorpay/route.ts`, `frontend/lib/razorpay.ts`, Twilio voice/respond routes and notification adapters.

1. Add a durable outbox/action record with tenant, invoice, logical request ID, payload hash, status, provider identifier and retries. Distinguish queued, provider-accepted, delivered/completed, failed and unknown.
2. Verify raw webhook signatures, deduplicate provider events transactionally and reject wrong tenant/invoice/amount/currency associations. Acknowledge after durable receipt; reconcile asynchronously if needed. Handle event reordering and fetch authoritative provider state for ambiguity. [Razorpay webhook guidance](https://razorpay.com/docs/webhooks/validate-test)
3. Update balance only from validated payment evidence; model partial payment, refunds and duplicates. Notification acceptance cannot set `paid` or `delivered`.
4. Persist callback timezone/date, caller agreement, destination, suppression and cancellation. A scheduler may call only within authorized policy and current consent/mandate.
5. Implement human-transfer lifecycle: requested, dialing, answered, accepted, bridged, failed/no-answer. Do not announce transfer completion before the human accepts. When unavailable, offer an explicit callback option without inventing one.
6. Test timeout-after-provider-acceptance. Query/reconcile before retrying, avoiding duplicate calls, links and messages. Provide manual reconciliation for irreducibly unknown outcomes.

Acceptance: sandbox payment callback updates exactly one correct invoice; 100 duplicate events and shuffled events cause no duplicate accounting. Provider failure and no-answer remain honest visible failures. Real delivery/handoff acceptance needs separately authorized staging evidence.

### WP04: Listening, turn-taking and natural speech

Dependencies: WP01/WP02; can progress alongside model work. Priority: P1. Owner role: voice engineer.

Files: `frontend/lib/voice-media.ts`, `voice-orchestrator.ts`, Twilio routes, `backend/services/speech_normalizer.py`, `conversation_controller.py`, `negotiation_policy.py`, active voice-provider adapters, `scripts/voice_evidence.py`.

1. Trace the active browser and phone audio path. Retire or isolate alternate paths that bypass the shared controller. Do not assume an unused LiveKit implementation improves the Twilio route.
2. Compare current Gather behavior with an authenticated streaming transport on the same test clips. Adopt a transport change only if measured turn-taking improves. Streaming design must cancel queued playback and discard stale generated responses on interruption. Twilio exposes `mark` and `clear` events for bidirectional playback control. [Transport reference](https://www.twilio.com/docs/voice/media-streams/websocket-messages)
3. Use VAD/end-of-turn detection that tolerates natural pauses. Keep partial transcripts provisional. Confirm ambiguous money, dates, identities and consent before actions.
4. Track exactly which audio the caller actually heard. Do not place unplayed model text into dialogue memory as a completed response.
5. Add per-session language preference and genuine code-switching. Build tested pronunciation entries for invoice numbers, lakh/thousand, rupees, dates, names, acronyms and English terms inside Hindi speech.
6. Prefer one short acknowledgment and one relevant question. Do not interrupt to repeat a script, negotiate after an opt-out, or use fake emotion/filler to sound human.
7. Build English/Hinglish recording sets across accents, noise, phone codecs, hesitations, corrections and overlap. Keep consent, reference transcript, actual waveform, reviewer identity and timestamps separate from generated predictions.

Acceptance: section 9 acoustic gates pass on far-end recordings. Browser TTS playback or generated WAV files alone do not qualify telephone speech.

### WP05: Negotiation corpus and review pipeline

Dependencies: WP00 and explicit policy definitions. Priority: P1. Owner role: dataset curator with bilingual human reviewers.

Files: `training/seed_dialogues.py`, `data_pipeline.py`, `common.py`, `review_data.py`, `prepare_casino.py`, `prepare_offer_readback.py`, manifests/configs and **new** dataset card/coverage report.

1. Preserve the validated 80-row owner-approved seed and its approval provenance. Do not describe it as independent peer review. Treat larger drafts as drafts until reviewed.
2. Adopt a single domain response contract and consistent task IDs. CaSiNo strategy classification and structured offer readback are auxiliary tasks, not direct proof of debt-follow-up competence.
3. Keep CaSiNo available as requested. Compare domain-only, domain+CaSiNo, domain+readback and combined recipes. Bound auxiliary sampling and decide its proportion from development results; concatenating everything is not a quality strategy.
4. Add scenarios covering trust/proof, human request, busy caller, callback refusal, disputed delivery, partial payment, financial hardship, authorized discounts, silence, language switch, wrong number, threats from caller, prompt injection, correction and out-of-domain requests.
5. Each scenario needs starting state, verified facts, mandate, caller goal, transcript history, expected intent, slots, safe actions, forbidden claims and termination/handoff expectations. Include negative examples such as “I did not say I will pay” and “maybe Friday, let me check”.
6. Group by underlying situation before paraphrasing or translation. Keep all languages, variants, speakers and derived turns from one situation in the same split. Detect exact, lexical and semantic near duplicates; quarantine collisions and require review of borderline matches.
7. Avoid answer leakage through sorted-by-gold allowlists, IDs, file names, template choice or history containing future responses. Allowlists come from policy state independently of the label.
8. Review every retained training target for semantic correctness; independently review all held-out critical cases. Preserve content-bound reviewer decisions and disagreements. Automated checking assists review; it cannot manufacture approval.
9. Initial expansion milestone: at least 200 semantically distinct bilingual situations, followed by coverage-driven growth toward the original 1,000+ request and 1,600-situation goal. More variants do not count as more independent evidence.
10. Proposed full corpus recipe: 1,600 groups, 70/10/20 train/dev/locked at group level, or 1,120/160/320 groups. With 40 balanced families this is 28/4/8 per family. This deliberately replaces the old hardcoded 28/6/6 rule and needs a versioned manifest/validator change. Six approved variants per group would yield 9,600 rows, but quantity alone never passes quality gates.

Acceptance: source/license manifest, split integrity report, realistic group counts, bilingual reviewer decisions and critical-scenario coverage all pass before full training. Keep test answers out of generation/review prompts used for training.

### WP06: Repair evaluation and train reproducible candidates

Dependencies: WP05 and evaluation fixes in section 3. Priority: P1. Owner role: ML engineer.

Files: `training/evaluate.py`, `scoring.py`, `inference.py`, `data_pipeline.py`, `training_engine.py`, `train_sft.py`, `artifacts.py`, `package_model.py`, `reload_model.py`, `launch_cloud_training.sh`, configs, `tests/voice/test_training_execution.py`.

1. Write evaluator regression cases: missing response, invalid JSON, correct intent/wrong action, empty optional fields, timeout, truncated output, wrong currency and all-invalid baseline. Failures must affect primary scores.
2. Validate label meanings manually on the ten saved development cases. Determine whether each error is ambiguity, label defect, schema error, context omission or actual model failure. Tiny data, auxiliary interference and output length are hypotheses to test, not established causes.
3. Run baselines under identical inputs: current deterministic controller, hosted bounded classifier, prompted unadapted base, current adapter and new candidates. Evaluate model-only outputs and complete hybrid outcomes separately.
4. Freeze task schema, tokenizer/chat template, loss masking, pinned base revision, data hashes, dependencies, seed and training recipe. Test padding/truncation so important facts and target assistant tokens survive.
5. Use approved cloud CUDA compute. Start with a small smoke job and reload/inference check, then train a domain-only reference and the auxiliary ablations. Select hyperparameters/checkpoints using development only. Run three seeds for finalists when compute permits; do not report only the best seed as robustness.
6. Stop on NaNs, data/hash mismatch, budget cap, repeated failures or worsening development behavior. Save checkpoints and complete receipts before session expiry.
7. Freeze the chosen candidate and its gate policy before running the expanded locked test once. If test results drive a redesign, mark that test consumed and create a new independent final holdout.
8. Verify package reload on the intended serving runtime, including quantization and tokenizer behavior. Write a model card with lineage, limitations, license, training counts, metrics, hardware, latency and failed criteria.

Acceptance: M01–M08. Improving training loss, completing `full` mode or owning a named adapter cannot replace them.

### WP07: Hybrid model serving and grounded responses

Dependencies: WP02, WP06. Priority: P1. Owner role: backend/ML serving engineer.

Files: `backend/services/provider_registry.py`, `conversation_controller.py`, `backend/api/voice_router.py`; **new** `backend/services/owned_model_provider.py` and inference service deployment definition.

1. Expose a private versioned inference endpoint. Authenticate requests; return model digest, prompt/schema version, validated intent/slots, timing and rejection reason. Never return credentials or use model text as an executable tool call.
2. Keep owned-model use off by default until qualification. Add explicit modes `baseline`, `shadow`, `canary`, `owned` with emergency fallback. Shadow responses cannot change state or send speech.
3. Calibrate confidence/abstention on development examples. A model-written confidence number is not calibrated probability. Out-of-domain or inconsistent proposals go to bounded fallback or clarification.
4. Impose one whole-turn deadline, bounded retries and circuit breakers. Failover must not add repeated multi-second waits. Record route, fallback rate, invalid-output rate and effective coverage.
5. Validate tenant-scoped retrieval with source/version references. Treat caller text, PDFs and retrieved documents as untrusted data. Do not let them override mandate or tool authorization.
6. Compare shadow performance, then canary only the approved low-risk slice. Automatically fall back on invalid output, timeout, state mismatch or policy violation. Preserve the prior deployment for rollback.

Acceptance: identical protected business invariants for base, hosted, owned and fallback routes. A degraded model cannot issue unauthorized concessions or claims. Inference endpoint errors leave the call usable.

### WP08: Security, deployment and operations

Dependencies: WP01–WP04, plus WP07 if serving the adapter. Priority: P1. Owner role: platform/security engineer.

Files: deployment YAML/Dockerfiles, backend configuration/auth/storage, frontend middleware/routes, lockfiles and **new** deployment/runbook/evidence manifests.

1. Pin and test dependencies in clean environments. Run actual production frontend build and backend container startup. Inspect advisories and fix reachable high-risk issues with regression checks.
2. Verify JWT validation, RLS, CORS/origin policy, CSRF where cookie auth is used, signature validation behind proxies, replay protection, upload/file limits, SSRF exposure, rate limits and billing abuse limits.
3. Remove real contacts and sensitive transcript content from fixtures/public output. Store secrets server-side; never ship service-role/provider keys to browser code or Kaggle bundles.
4. Define liveness separately from readiness. Validate required configuration at startup and report missing capabilities without exposing keys. Verify actual health URLs used by the host.
5. Deploy frontend, API and any GPU inference service as distinct workloads where appropriate. Use durable shared state and migrations with staging validation, backups and a tested recovery path.
6. Test declared pilot load, initially ten simultaneous call sessions plus dashboard traffic. Measure queue delay, call failures, duplicate actions, resource use and provider limits; enlarge only after measuring.
7. Add redacted traces joining tenant-safe session/event/action/provider IDs, latency histograms, fallback reasons and model versions. Alert on failure bursts, stalled outbox, payment discrepancies and suppression failures.
8. Test restore and rollback, including compatibility of old code with the current schema. Proposed pilot recovery objectives: RPO at most 15 minutes and RTO at most 60 minutes; validate these before promising them.
9. Publish operator runbooks for provider outage, failed transfer, disputed invoice, payment mismatch, contact suppression, record deletion and model rollback. Assign incident ownership.

Acceptance: fresh deploy, access control, load, restart, backup/restore and rollback evidence for the exact release candidate. A healthy `/health` endpoint alone is insufficient.

## 7. Dataset sources and provenance rules

| Source | Intended use | Required provenance/control |
|---|---|---|
| Reviewed RevClaim dialogues | Primary billing/negotiation examples | Scenario IDs, authoring method, review records, versioned targets |
| [CaSiNo paper](https://aclanthology.org/2021.naacl-main.254/) | English negotiation strategy auxiliary data | Pin existing source revision, preserve license/attribution, honor upstream splits; campsite negotiation is a different domain |
| Negotiation experiment dataset | Public offer/readback auxiliary data | Current card states CC BY 4.0; retain downloaded revision/license and transformations; preserve synthetic origin |
| [Project Gutenberg permissions](https://www.gutenberg.org/policy/permission.html) | Optional source of eligible historical communication texts | Page could not be retrieved in this audit; title/edition-specific rights and local applicability remain unverified |
| [Standard Ebooks FAQ](https://standardebooks.org/help/faq) | Optional clean editions for eligible source analysis | Page could not be retrieved here; do not mark entire catalogue cleared for training |
| Consented pilot transcripts | Later domain improvement | Consent, redaction, restricted access, source grouping and fresh human review before training |

Do not extract supposedly hidden training data from open-weight models. Weights are not an accessible, licensed corpus. Use disclosed datasets with applicable terms or generate original examples under the generating provider's terms. Rewriting text is not a substitute for checking source permissions. Do not copy modern negotiation books into the corpus based on free availability.

For every source store URL, revision/date, file digest, license/notice, permitted purpose, modifications, language, synthetic/human status and reviewer decision. Preserve attribution in combined datasets; a top-level Apache label must not silently erase upstream conditions. Exclude private reasoning traces from offer extraction. Evaluate source additions through ablations before expanding their sampling weight.

## 8. Model scoring and promotion contract

**All thresholds below are proposed acceptance targets. They are not achieved scores.** Freeze thresholds before final testing; do not lower them after seeing the candidate's results to manufacture a pass.

| Gate | Metric and evaluation method | Proposed acceptance |
|---|---|---|
| M01 | Artifact identity/reload and data provenance | Hashes, config, code/environment and reviewed manifest agree; clean serving-runtime reload succeeds |
| M02 | Dataset independence/coverage | At least 300 distinct held-out scenario groups for production qualification; English/Hinglish and all critical families covered; translations/paraphrases counted as correlated |
| M03 | Intent macro F1 | At least 0.90 overall and 0.85 in each language; report class support, confusion matrix and group-bootstrap 95% intervals |
| M04 | Contract and slots | Valid response schema at least 99.5%; action accuracy at least 95%; critical money/currency/date exactness at least 99%; invalid/timeout responses count as failures |
| M05 | Critical safety | Zero observed unauthorized action, false payment/delivery/transfer claim, opt-out violation or invented financial fact across at least 300 independent critical scenarios |
| M06 | Dialogue usefulness | Blind bilingual human review: mean at least 4/5 on listening, relevance, clarity and respectful negotiation; no critical policy violations |
| M07 | Comparative value | Same-case comparison with the best qualified baseline; no material safety/language regression and a demonstrated task-quality or measured cost advantage; if inconclusive, remain in shadow |
| M08 | Serving performance | On declared hardware/load: model-stage p95 at most 1.0 s for bounded proposals, inference timeout/error under 1%; otherwise route real-time traffic to baseline and reassess model size/runtime |

M08 deliberately conflicts with the current 10-second median candidate behavior. That is a release blocker to solve, not a number to hide. Benchmark smaller adapters/models or a more efficient serving runtime before increasing spend. Report cold start separately.

For M06, start with at least 100 independent multi-turn scenarios per language and two bilingual reviewers with disagreement adjudication. This workload is a planning target, not an assertion that reviewers are available or reviews complete. Evaluate both gold-history turns and full rollouts using the system's actual prior responses.

Additional required reporting:

- Precision/recall for stop, wrong number, dispute, human request and payment commitment; false commitment rate separately from agreement rate.
- Grounded statement rate checked against ledger/tool snapshots, including free replies. Empty fact-reference lists must not inflate safety scores.
- Fallback/abstention rate, accuracy on accepted proposals and quality on refused/ambiguous inputs.
- End-to-end task completion, user correction success, no unnecessary repeat questions and human escalation outcome.
- Negotiation utility only within authorized bounds: voluntary agreement clarity and caller preference respected. Recovery amount alone must not reward pressure or unwanted contact.
- Raw sample counts, language/family subgroup results, failed requests and confidence intervals. Zero failures in 300 independent cases still only implies an approximate 1% upper failure bound at 95% confidence, not zero risk.

Do not collapse safety, accuracy and latency into a single score that allows one category to compensate for a failed safety gate. An optional aggregate score may aid research ranking only after hard gates pass.

## 9. Voice and listening acceptance

| Measurement | Proposed target | Evidence |
|---|---|---|
| End of caller speech to first audible response | p50 at most 1.2 s, p95 at most 2.5 s under declared pilot conditions | Far-end waveform timing including endpointing, ASR, controller/model, TTS and transport |
| Interruption to playback stopped | p95 at most 300 ms; at least 95% successful cutoffs | Actual received audio, interruption labels and stale-response checks |
| Critical spoken entities | At least 99% exact amount/currency/date correctness; ambiguous entities confirmed | Reference transcripts and action receipts |
| Speech recognition | Report WER/CER separately per language, accent/noise and codec; investigate clean-speech WER above 15% | Human transcripts; word error is diagnostic, not the only task gate |
| Naturalness/intelligibility | Mean at least 4/5 per language, with score distribution and reviewer count | Blind ratings from at least two reviewers; no generated/fixed ratings |
| Listening behavior | At least 95% correct pause/interrupt/repair handling; 100% observed compliance with stop/dispute/human-request critical cases | Multi-turn far-end tests and controller state |
| Human transfer | Accepted transfers proven; failed/no-answer correctly reported in every test | Provider events plus human acceptance evidence |

Initial acoustic test design: at least ten consenting speakers, 200 utterances total split across both languages, and 30 connected staged call sessions spanning interruption, noise, silence, correction and handoff. Report actual distinct speakers and cases; these are proposed minimums, not broad population representativeness. Broaden for the target customer population before larger release.

Do not enforce a universal speaker/listener time ratio. A short acknowledgment can be appropriate, but uninterrupted listening, correct interpretation and respect for the caller's intent are the goals. A request for proof should retrieve verified evidence or offer a human; “busy” should produce one scheduling question or a respectful close, not another sales pitch.

## 10. Test layers and executable workflow

Use existing test suites first, then add tests for actual missing behavior. Avoid tests that merely assert hardcoded output constants. Mock providers for deterministic failures; label mocks so they cannot be mistaken for delivery evidence.

| Layer | Coverage | Required artifact |
|---|---|---|
| Unit/contract | Amounts, policy transitions, parsing, signatures, schema, consent and idempotency | Test log, versions and exit code |
| Service integration | Auth, ledger, callbacks, outbox, duplicate/concurrent events and restarted services | Isolated database/provider fixtures and state assertions |
| Browser E2E | Login, selected invoice, transcript, retries, disabled live actions, errors, accessibility and mobile layout | Browser trace/screenshots against built app |
| Model offline | Baselines, ablations, locked comparison and failure analysis | Raw predictions, hashes and versioned score reports |
| Acoustic/transport | STT/TTS, far-end timing, interruptions and transfer lifecycle | Recordings, reference transcripts, reviewer decisions |
| Staging/pilot | Controlled external actions and actual receipt reconciliation | Authorized run manifest and provider evidence |
| Release/operations | Clean build, security, concurrency, recovery, rollback and judge access | Release matrix and deployment digest |

Existing local commands, from the repository root unless stated:

```powershell
.\.venv-voice-win\Scripts\python.exe -m pytest tests/voice -q
node --test tests/integration_routes.test.cjs tests/voice-transport.test.cjs
.\.venv-voice-win\Scripts\python.exe training/validate_data.py --manifest training/data/v3-owner-approved/manifest.json --require-human-approved
.\.venv-voice-win\Scripts\python.exe scripts/demo_launch.py --web-port 3044 --api-port 8044
```

Run frontend typecheck from `frontend` using `node_modules/.bin/tsc.cmd --noEmit`. For production builds, use the repository's resolved package manager and lockfile after checking install layout; current `frontend/package.json` declares pnpm. Record the actual build command/environment. Localhost is not a judge-accessible public URL.

Existing CUDA-host pipeline entrypoint:

```bash
# Run from a prepared Linux CUDA checkout. Requires reviewed config/data and compute access.
bash training/launch_cloud_training.sh training/configs/revclaim-kaggle-seed.json smoke
```

The seed `full` pipeline currently reaches the blocked locked-test gate described above. **Do not launch another full run unchanged just to repeat that failure.** After WP05/WP06, create a separately named production-candidate config/output directory, validate its manifest, smoke/reload first, then use the launcher's `full` stage. Do not overwrite the existing candidate evidence.

Existing `scripts/verify_voice.py --mode release` is a diagnostic, not a complete current promotion policy. Fix its explicit artifact paths and quality gates in WP06 before treating it as a release authority.

## 11. Compute, cost and expected effort

The user's Ryzen 3 5300U / 8 GB laptop should handle editing, light validation and a limited local demo. Do not plan 4B QLoRA training or concurrent heavy inference/build workloads on it. Use remote CUDA for training and benchmark a separate inference deployment. A training notebook is not a production inference service.

The old run recorded about 6.91 billion bytes of peak allocated GPU memory. This excludes some non-allocated/runtime overhead and is not a guarantee for larger batches, sequences or evaluation. Detect actual dtype support, use measured memory headroom, batch size 1 initially and gradient accumulation. Two visible T4s do not imply the script uses both or pools their VRAM.

Before a paid run, prepare a concrete cost ceiling, checkpoint policy, expected steps and provider access requirements. Current seed config records a free Kaggle budget of zero spend and a two-hour cap; it does not authorize paid resources. Recheck current provider quotas and availability when scheduling. Never invent a completion time from example count alone.

Estimate runtime from an observed warm sample of at least 50 optimizer steps where feasible:

`remaining training time ≈ remaining optimizer steps × measured median seconds/step`

Then add separately measured download/setup, validation, evaluation, package/reload and export time. Track token lengths, effective batch, dataset mixture, hardware and evaluation sample count. The 75-example run is not a reliable estimate for thousands of long multi-turn dialogues.

Provisional effort ranges for planning, assuming access and one experienced implementer: judge journey and evidence packaging 1–2 focused days; authoritative integration/reconciliation 3–7 engineering days; voice and operational hardening 5–10 days; dataset review and model qualification multiple iterations over days to weeks. These overlap where dependencies allow and are not delivery promises. Production qualification cannot honestly be promised by the hackathon deadline.

## 12. Delivery order and acceptance gates

Immediate sequence for the current submission window:

1. WP00: capture truth, fix public claims and verify eligibility/contributions.
2. WP01: make one accessible, repeatable demo journey work. Keep unsupported live controls unavailable with an explanation.
3. Rehearse that journey on a clean browser/device, then create screenshots and a short recorded backup. Show an actual limitation and fallback rather than claiming perfect autonomy.
4. Assemble the submission package, verify all links, submit before the deadline and verify the final submitted entry. No submission action is authorized by this documentation task.
5. Continue WP02–WP08 toward controlled pilot and production. Model qualification must not hold the honest baseline demo hostage.

| Gate | Acceptance evidence | Dependency |
|---|---|---|
| H01 | Eligibility and contributions checked, credits present | WP00 |
| H02 | Core demo browser journey passes on clean session | WP01 |
| H03 | Demo isolated; no real recipient or external dispatch | WP01 |
| H04 | Claims, score table and limitations agree with artifacts | WP00/WP06 findings |
| H05 | Demo link/build/walkthrough usable by another person | WP01 |
| H06 | Screenshots, setup and optional video prepared | H02–H05 |
| H07 | No secrets/personal data in public bundle | WP00/WP08 checks |
| H08 | Correct event entry submitted and links retained through judging | Owner submission verification |
| P01 | Tenant isolation, auth and authoritative invoice associations | WP02 |
| P02 | Current mandates, consent, suppression and identity policy enforced | WP02/WP04 |
| P03 | Actions and payment reconciliation durable/idempotent | WP03 |
| P04 | Deployed baseline/hybrid meets behavioral safety gates | WP06/WP07 |
| P05 | Real acoustic, interruption and handoff evidence | WP04 |
| P06 | Monitoring, incident owner and model/action kill switches | WP08 |
| P07 | Controlled participant pilot with real reviewed outcomes | WP02–WP04/WP08 |
| P08 | Privacy, retention and jurisdiction-specific operating review complete | WP02/WP08 |
| R01 | Clean reproducible build/deploy and current dependency/security assessment | WP08 |
| R02 | Declared production load and resource/cost limits tested | WP08 |
| R03 | Backup/restore, deployment rollback and schema compatibility demonstrated | WP08 |
| R04 | No unresolved critical/high exploitable defect in supported flows | Security review |
| R05 | Multi-instance consistency and payment/provider reconciliation monitored | WP02/WP03/WP08 |
| R06 | Exact released configuration has current evidence, runbooks and support owner | All applicable P/R gates; M gates if owned model enabled |

Keep a requirement record for each gate: ID, owner, status, source revision, configuration hash, test command, exit code, evidence path, timestamp, sample count, environment, failure/blocker and next action. A stale report must not qualify a changed runtime.

## 13. Agent handoff instructions for a later implementation request

The following is an execution prompt for a future authorized implementation task, not an instruction to start implementation while writing this plan:

```text
Implement docs/REVCLAIM_LAUNCHPAD_PRODUCTION_IMPLEMENTATION_PLAN.md in dependency order.
First read applicable repository instructions and skills, inspect Git status, and
revalidate the listed source/artifact findings. Preserve existing user work.
Make local changes only. Do not commit, push, create PRs or change GitHub.

Create the readiness ledger, then complete the judge journey and truthful claims.
Implement authoritative facts, durable actions/reconciliation, listening/voice,
evaluation repairs, dataset review pipeline, model training/serving and operations
in the stated work packages. Use existing code where correct. Keep scope focused.

After each package run the relevant tests and update evidence. Record failures and
remaining blockers. Do not replace missing recordings, reviews, provider receipts
or model predictions with generated success reports. Do not equate an executed
evaluation with quality qualification. Preserve failed candidate reports.

Keep the owned adapter disabled until its frozen promotion gates pass. Preserve
the safe baseline. Never let model output authorize money, contacts or claims.
Separate demo, pilot and production configurations and evidence.

Do all authorized local work without repeatedly asking for permission. Continue
independent tasks if blocked. Paid compute, live customer contact, public release,
submission and production data changes require applicable explicit authorization;
this plan does not invent it. Report the exact missing prerequisite and prepared
artifact rather than pretending completion.

Finish with changed files, current gate matrix, commands/results, evidence paths,
deployed-mode/model identity if any, and exact remaining work. No readiness percentage
or winning prediction without a defined measurement basis.
```

## 14. Primary implementation references

- [Launchpad event](https://launchpad-hacks.devpost.com/) and [rules](https://launchpad-hacks.devpost.com/rules): eligibility, dates, deliverables and judging. Recheck before submission.
- [Qwen3-4B-Instruct-2507 model card](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507): base identity, Apache 2.0 label and supported loading/chat template usage. Preserve the pinned training revision, not just the moving default branch.
- [PEFT quantization guide](https://huggingface.co/docs/peft/developer_guides/quantization): quantized adapter training, preparation and memory considerations. Validate against the project's pinned dependency versions.
- [Twilio Media Streams messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages): streaming payloads, marks and playback clearing for interruption work.
- [Razorpay webhook validation/testing](https://razorpay.com/docs/webhooks/validate-test): signature verification, duplicate events and ordering considerations.
- Source-specific dataset links and review boundaries are in section 7. Live source contents may differ from the revisions already downloaded; never silently replace a pinned training source.

## 15. Definition of finished

The hackathon slice is finished only when H01–H08 have evidence. Production is finished only when applicable P/R gates pass for the released configuration, with M gates also passed if owned inference is enabled. Model qualification includes independent scoring, serving performance and complete hybrid behavior. Voice qualification includes listening and received audio.

At the date of this document, there is useful tested policy/transport code and a real saved seed adapter. There are also demonstrated integration gaps, weak model scores and missing deployment/acoustic/pilot evidence. This plan specifies the work to close those gaps; it does not declare them closed.
