# Examples

Real output from an actual Intent Console run — not hand-crafted. These are the two
artifacts every run produces:

- **`brief.txt`** — the human-readable brief: the cited answer, the one-line summary
  mirror you confirm or correct, the numbered sources with *why each was surfaced*,
  and the terminal `DONE` marker. This is what the CLI prints and the web UI renders.
- **`latest.json`** — the typed, machine-readable contract the web UI reads: intent,
  mode, queries, done-criterion, status, the brief + summary, sources, run stats, and
  the per-run confirmation slot. Its schema is locked by `tests/test_parity.py`.

## The example

Intent: *"What year did the Apollo 11 mission first land humans on the Moon"*

- **Mode** `informational` — auto-classified by the planner, shown on the brief.
- **Status** `answered` — 3 sources, 4 queries, ~12s end-to-end on a local model.
- The brief answers with inline citations ([1][2][3]) and a summary mirror; the
  sources include Wikipedia and NASA, each with a "why surfaced" note.

Run it yourself:

```bash
.venv/bin/python console.py "What year did the Apollo 11 mission first land humans on the Moon"
```