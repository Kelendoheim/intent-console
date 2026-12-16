# Intent Console

A private, local-first, intent-first interface that replaces the browser for
routine retrieval. Declare an intent (typed, later spoken); the console plans,
retrieves, extracts, and synthesizes a **cited brief**, then marks it **done**.
No feed, no tabs, no dwell metrics, no recommendations beyond the intent.

Part of the **Intent** project — see `../projects/intent.md` (concept) and
`../projects/intent-research.md` (research snapshot, 2026-12-16, 37 sources).
The rules this build is bound to live in [`CHARTER.md`](CHARTER.md).

**Repo:** https://github.com/helpful-HAL/intent-console — private, under HAL's GitHub account.

## Status

**v0 — loop-first.** Working CLI loop: intent → plan → retrieve → extract →
synthesize → cited brief → DONE. The planner also classifies the intent's **mode**
(informational / navigational / transactional / experiential) and the synthesizer
emits a one-line **summary mirror** you can confirm or correct (see below). Thin web
UI is next (v0.5); standing intents and gated write actions are v1; agent-web rails
(MCP/NLWeb client, Web Bot Auth, voice) are v2.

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
not a user-level engagement metric (charter §10). The CLI refinement loop is live; the
smoother web-UI version lands with v0.5.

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

## Dependencies

`.venv` via uv: `ddgs`, `trafilatura`, `requests`. Python 3.14. The model is
the local llama-server already used by the briefing stack's polish step.

## Layout

```
intent/
├── console.py      the v0 loop (single file)
├── CHARTER.md      binding constraints — the product's soul
├── README.md       this file
├── briefs/         output: intent-<stamp>-<slug>.txt + latest.json
└── .venv/          uv-managed
```

## Roadmap

- **v0.5 — thin UI:** single local page over `latest.json`: one intent box,
  the brief, the sources with "why surfaced", the DONE state. Nothing else.
  (No tabs, no history feed, no recommendations — charter §1–§2.)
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
- The refinement loop is CLI-only for now (thumbs-down → "what did I miss?" → re-run, up
  to 3 rounds); the web UI (v0.5) will make it smoother. A piped/scripted run simply stops
  after the brief (charter §2: done is done).