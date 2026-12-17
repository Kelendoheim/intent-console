# Intent Console

A private, local-first, intent-first interface that replaces the browser for
routine retrieval. Declare an intent (typed, later spoken); the console plans,
retrieves, extracts, and synthesizes a **cited brief**, then marks it **done**.
No feed, no tabs, no dwell metrics, no recommendations beyond the intent.

**Strongly typed IR, named:** the brief is a *typed value*; the run's status —
`answered`, `partial`, `refused` — is its *declared type*; sources are *annotations*
on the value; and reaching a terminal status is the *type-check*. Done means
type-correct, not merely stopped.

See [`examples/`](examples/) for real run output — the rendered brief and the typed
`latest.json` it produces.

Part of the **Intent** project — see `../projects/intent.md` (concept) and
`../projects/intent-research.md` (research snapshot, 2026-12-16, 37 sources).
The rules this build is bound to live in [`CHARTER.md`](CHARTER.md).

**Repo:** https://github.com/helpful-HAL/intent-console — private, under HAL's GitHub account.

## Status

**v0.5 — CLI loop + thin web UI.** Working CLI loop: intent → plan → retrieve →
extract → synthesize → cited brief → DONE. The planner classifies the intent's
**mode** (informational / navigational / transactional / experiential) and the
synthesizer emits a one-line **summary mirror** you can confirm or correct (see
below). A local, loopback-only **web UI** (`app.py` + `index.html`) renders the
brief and the confirm/refine loop. Standing intents and gated write actions are
v1; agent-web rails (MCP/NLWeb client, Web Bot Auth, voice) are v2.

## Interpretation confirmation

Strongly typed IR needs a way to check the inferred type. Two affordances, one pattern —
**show the user the agent's interpretation and let them confirm or correct it:**

- **Mode** — the planner classifies the intent (informational / navigational /
  transactional / experiential, per Broder's taxonomy) and shows it on the brief.
  Auto-detected, not a forced gate; the user can override. Mode routes behavior:
  informational → answer, transactional → answer + (v1) gated action,
  navigational/experiential → hand off to a real browser.
- **Summary mirror + thumbs up/down** — the synthesizer echoes back one line: what it
  understood the intent to be, plus the core answer. People articulate better when their
  idea is repeated back. In the CLI this is a `[Y/n]` prompt after the brief (skipped when
  piped; `--no-confirm` disables it). The response is stored per-brief in `latest.json`
  (`confirmation.confirmed`). **A thumbs-down opens the refinement loop:** the console asks
  "what did I miss?", folds your clarification into the intent, and re-runs (up to 3 rounds)
  until you confirm or stop — never a dead end.

This is a per-run quality signal about the tool's *output* (did I understand and answer?),
not a user-level engagement metric (charter §10). The refinement loop is live in both the
CLI and the web UI.

## How it runs

```
intent declared
   │
   ▼
┌─────────┐   2–4 search queries + done-criterion (JSON)
│  plan   │◀── local llama-server (loopback :19435, OpenAI-compatible)
└────┬────┘
     ▼
┌─────────┐   DuckDuckGo (ddgs, DDG-Lite fallback), dedupe + per-domain cap
│retrieve │
└────┬────┘
     ▼
┌─────────┐   requests + trafilatura (stdlib fallback), thin pages dropped
│ extract │
└────┬────┘
     ▼
┌───────────┐  cited brief, strict JSON: status + brief + per-source "why"
│synthesize │  prompt-injection hardened; refuse-over-guess; no-citation-no-claim
└────┬──────┘
     ▼
   brief → briefs/intent-<stamp>-<slug>.txt + briefs/latest.json → ✓ DONE
```

Degraded paths (best-effort, never a dead end): planning failure → raw intent
as the single query; synthesis failure → raw source list marked DEGRADED;
ddgs failure → DDG Lite scraper; trafilatura missing → stdlib text extractor.

## Architecture

The loop lives in the `intent_console` package; each stage is its own module, so
the code mirrors the pipeline it implements:

```
intent → planning → retrieval → extraction → synthesis → brief → DONE
```

- `config.py` — paths, model endpoint, retrieval limits (all env-overridable).
- `model.py` — the only module that talks to the LLM (`chat`, key/model
  resolution, tolerant JSON parsing).
- `planning.py` · `retrieval.py` · `extraction.py` · `synthesis.py` — the four
  pipeline stages, each independently testable.
- `brief.py` — rendering (terminal text) and storage (dated `.txt` + typed
  `latest.json`).
- `confirmation.py` — the CLI's interactive confirm/refine prompts.
- `pipeline.py` — orchestration + the refinement loop.
- `cli.py` — argument parsing; the root `console.py` is a thin wrapper over it.

Design rules: stages take their limits as parameters (no module-level mutable
state); every external effect (model, search, fetch) is isolated in one module
and mocked in tests; the `latest.json` schema is a contract, locked by
`tests/test_parity.py`.

## Usage

```bash
cd ~/hermes-workspace/intent
.venv/bin/python console.py "cheap x86 VPS for a Valheim dedicated server in 2026"
.venv/bin/python console.py                 # interactive
.venv/bin/python console.py --json "..."    # machine-readable (future UI)
.venv/bin/python console.py --max-sources 5 "..."
.venv/bin/python console.py --no-confirm "..."   # skip the summary confirmation prompt
```

Environment overrides: `INTENT_MODEL_URL` (default `http://127.0.0.1:19435`),
`INTENT_API_KEY` / `INTENT_API_KEY_FILE` (default
`~/.hermes/runtimes/llamacpp/.api_key`), `INTENT_MAX_SOURCES`,
`INTENT_PER_QUERY`, `HAL_WORKSPACE`.

### Web UI (v0.5)

```bash
cd ~/hermes-workspace/intent
.venv/bin/python app.py        # serves http://127.0.0.1:8420
```

Loopback-only by design (charter §1). From another machine, tunnel in with
`ssh -L 8420:127.0.0.1:8420 <host>`, then open `http://localhost:8420`. The page
drives the same `console.py` loop and renders the brief, the summary mirror, the
👍/👎 confirmation, and the refine loop — nothing else (no tabs, no feed).

## Dependencies

`.venv` via uv: `ddgs`, `trafilatura`, `requests`, `flask` (pinned in
`requirements.txt`). Python 3.14. The model is the local llama-server already used
by the briefing stack's polish step. Dev/test extra: `pytest`.

## Tests

Offline and fast (~0.2s) — everything that touches the network, the model, or the
filesystem is mocked. 83 tests cover the pipeline stages, the model client, the
confirmation prompts, and the web backend:

```bash
cd ~/hermes-workspace/intent
.venv/bin/python -m pytest tests/        # or: pip install -e ".[dev]" && pytest
```

- `tests/test_units.py` — the charter invariants: mode/status validation, source
  hygiene (dedupe + per-domain cap), JSON tolerance, honest degradation.
- `tests/test_extraction.py` — the HTML→text fallback, the DDG Lite result parser
  (incl. the sibling-snippet regression), and `fetch_and_extract`'s content-type /
  thin-content / truncation rules.
- `tests/test_orchestration.py` — the CLI entry point and the pipeline loop: stage
  ordering, `max_sources` threading, the degradation path, and the refinement loop.
- `tests/test_model.py` — the LLM client: key resolution (env → file), model
  discovery + fallback, and the chat call's shape / error handling.
- `tests/test_confirmation.py` — the CLI confirm/refine prompts: the TTY gate,
  Y/n/q handling, and the per-run write-back into `latest.json`.
- `tests/test_web_ui.py` — the `app.py` endpoints via Flask's test client:
  validation, the already-running guard, the refine fold-in, the confirm write-back.
- `tests/test_parity.py` — the typed `latest.json` contract and the CLI surface, so
  refactors can't silently change them.

A GitHub Actions workflow runs the suite on every push and pull request (Python 3.12).

## Layout

```
intent/
├── console.py            thin CLI wrapper (python console.py "...")
├── app.py                web UI (Flask, loopback-only) driving console.py
├── index.html            the single-page UI (vanilla JS over the JSON API)
├── intent_console/       the package (one module per pipeline stage)
│   ├── config.py         paths, model endpoint, limits (env-overridable)
│   ├── model.py          LLM client: chat, key/model resolution, JSON parsing
│   ├── planning.py       step 1 — mode, queries, done-criterion
│   ├── retrieval.py      step 2 — search, dedupe, source-hygiene caps
│   ├── extraction.py     step 3 — fetch + readable-text extraction
│   ├── synthesis.py      step 4 — cited brief + summary mirror
│   ├── brief.py          step 5 — render + save (.txt + latest.json)
│   ├── confirmation.py   CLI confirm/refine prompts
│   ├── pipeline.py       orchestration + refinement loop
│   └── cli.py            argparse + interactive prompt
├── tests/                pytest suite (offline — units, stages, CLI, web UI)
├── .github/workflows/    CI — runs the test suite on push/PR
├── examples/             real run output (brief.txt + latest.json + README)
├── pyproject.toml        packaging (pip install -e ".[dev]")
├── CHARTER.md            binding constraints — the product's soul
├── README.md             this file
├── requirements.txt      runtime deps
├── briefs/               output (gitignored)
└── .venv/                uv-managed
```

## Roadmap

- ~~**v0.5 — thin UI**~~ **done:** single local page over `latest.json` — one
  intent box, the brief, sources with "why surfaced", the 👍/👎 confirm + refine
  loop. Nothing else (no tabs, no history feed, no recommendations — charter §1–§2).
- **v1 — standing intents:** durable goals ("track X until Y") delivered as
  digests, reusing the daily-briefing plumbing. Gated write actions behind
  human approval (charter §8), observe-then-act style.
- **v2 — the agent-web client:** MCP/NLWeb `/ask` endpoints as first-class
  sources, Web Bot Auth / 402 metering handled, voice input, source-hygiene
  weighting against synthetic-consensus domains.

## Known limits (v0, honest)

- Retrieval is search-API quality; no headless browser yet for JS-heavy or
  interactive targets (v0.5+).
- No paywall/login handling — the console reads what is publicly fetchable.
  Metered/licensed web (402 era) is a v2 problem.
- The refinement loop (thumbs-down → "what did I miss?" → re-run) is live in the CLI
  (up to 3 rounds) and the web UI. A piped/scripted CLI run simply stops after the
  brief (charter §2: done is done).

## License

MIT — see [LICENSE](LICENSE).