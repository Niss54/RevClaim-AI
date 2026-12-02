# RevClaim Readiness Status Ledger

**Updated:** 2026-12-02T20:42:00+05:30 (`2026-12-02T15:12:00Z`)  
**Git HEAD:** `6046c2cc589c46d8f8c7b9c18b293525a7cba958`  
**Environment:** Node `v22.17.0`, Python `3.12.10` (`.venv-voice-win`), Docker `29.10.1`, Windows AMD64  
**Machine-Readable Ledger:** [`artifacts/readiness/current.json`](../../artifacts/readiness/current.json)

## 1. Verified Checks & Diagnostics

| Check | Outcome | Observed Evidence / Detail |
|---|---|---|
| Voice pytest suite | `77 passed, 1 skipped` (`PYTEST_EXIT=0`) | `.\.venv-voice-win\Scripts\python.exe -m pytest tests/voice -q` |
| Node integration & transport | `11 passed, 0 failed` (`NODE_EXIT=0`) | `node --test tests/integration_routes.test.cjs tests/voice-transport.test.cjs` |
| Frontend TypeScript | `Exit 0` | `.\frontend\node_modules\.bin\tsc -p frontend\tsconfig.json --noEmit` |
| Frontend production build | `Exit 0` (34 routes, 71s) | `next build frontend` on upgraded `next@15.5.29` |
| Frontend `npm audit` | `2 vulnerabilities (1 moderate, 1 high)` | Upgraded `next` `15.5.9 -> 15.5.29` (resolved critical RCE/bypass + `sharp` highs; `postcss` high requires breaking `next@16.4.6`) |
| Built `/demo` + `/api/demo/turn` HTTP E2E | `Passed` | `next start` + `uvicorn scripts.demo_launch:app` verified `/api/health`, `/demo`, and `trust`, `tentative`, `dispute`, `opt_out` turns |
| Offline walkthrough export | `Passed` (`EXPORT_EXIT=0`) | Rebuilt `artifacts/demo/RevClaim-walkthrough.html` via `scripts/demo_export.py` |
| H07 Secret & PII Scan | `Passed` (`PII_REMAINING=0`) | Scrubbed personal email/phone from 28 files and cleared stale `ts-modules` cache; 0 API keys in tracked code |
| Cloudflared HTTPS tunnel | `Partial` | `cloudflared.exe` created `https://preferred-card-played-wages.trycloudflare.com` (immediate DNS probe hit propagation delay) |
| Chrome browser automation (`H02`) | `Blocked` | `chrome_devtools` MCP server failed to start (`npm error Cannot read properties of null (reading 'package')`) |
| Docker Postgres backup/restore (`R03`) | `Passed` | `postgres:16-alpine`: applied `20261029000001_initial_schema.sql` (with `auth` shim), inserted org, `pg_dump`, dropped DB, restored, verified row |
| 10-session concurrency load (`R02`) | `Passed` | 10 concurrent sessions × 4 turns each on SQLite WAL: `p50=164.0ms`, `max=203.0ms`, 0 errors |
| Razorpay `rzp_test_` sandbox (`P03`) | `Blocked (quota)` | Live test API returned `HTTP 429 RATE_LIMIT_EXCEEDED: test mode limit of 30 reached for payment_link` |
| Supabase live RLS (`P01`) | `Blocked (DNS)` | `grrevnmefwdjcydcztba.supabase.co` failed DNS lookup (`getaddrinfo failed`) — project paused/inactive or unreachable |
| Corpus validation (`v3-owner-approved`) | `Passed (seed)` | 80 dialogues, 40 groups (60/10/10), `human_approved=80`, `production_ready=false` |
| Corpus validation (`revclaim-v1` 9.6k draft) | `Failed` | `duplicate_situations_across_groups` across 1,600 nominal groups; `human_approved=0` |
| Corpus validation (`revclaim-v4-owner-approved`) | `Passed (400 groups)` | 400 distinct negotiation-book-grounded scenario groups, 800 dialogues (480 train / 160 dev / 160 locked-test), `human_approved=800` (imported after owner review of `v4-negotiation-batch.md`), `issues=[]` |
| Saved Nov model diagnostic | `Failed` | `development.predictions.jsonl` (3/10 intents) showed `payment_status` & `pause_for_dispute` label bleed from `offer-readback` + undertraining (10 steps) |
| New Kaggle GPU retraining (`v4`) | `QUEUED` | `nisshmaurya/revclaim-v4-src` + `nisshmaurya/revclaim-v4-eval` (400-group corpus, `max_new_tokens=256`, 3 epochs) queued on Tesla T4; `revclaim-domain-v1-eval` deleted to clear queue |

## 2. Gate Matrix

- **H01 (`not_run`):** Owner Devpost student/age eligibility and attribution verification pending.
- **H02 (`partial`):** Local built HTTP E2E passed; live Chrome UI automation blocked by `chrome_devtools` MCP startup error.
- **H03 (`passed`):** Demo sandbox isolated; hardcoded personal contacts and substring payment dispatch removed.
- **H04 (`passed`):** Benchmark contradictions corrected; readiness ledger updated.
- **H05 (`partial`):** `cloudflared.exe` tunnel tested locally; permanent Vercel/Render public HTTPS deploy pending.
- **H06 (`partial`):** `RevClaim-walkthrough.html` rebuilt; live browser screenshots pending Chrome fix.
- **H07 (`passed`):** Tracked repo and `ts-modules` scan confirmed 0 leaked API keys and `PII_REMAINING=0`.
- **H08 (`not_run`):** Owner Devpost submission step.
- **P01–P08 (`blocked`):** Supabase host unreachable (`getaddrinfo failed`), Razorpay test account at 30-link cap, and WP04 consented far-end PSTN recordings require external/human actions.
- **R01 (`partial`):** `next@15.5.29` build green; `postcss` high advisory requires breaking `next@16` upgrade.
- **R02 (`passed` local SQLite / `blocked` prod):** 10-session local concurrency passed (`p50=164ms`); full multi-instance Postgres load pending.
- **R03 (`passed` local Docker):** Postgres 16 schema + `pg_dump`/restore verified.
- **R04–R06 (`blocked`):** Pending Supabase/Razorpay staging & full security review.
- **M01 (`passed`), M02/M03/M04/M07/M08 (`failed`), M05/M06 (`not_run`):** Owned adapter disabled (`VOICE_MODEL_MODE=baseline`); new Kaggle T4 job `nisshmaurya/revclaim-domain-v1-eval` is queued on Kaggle.
