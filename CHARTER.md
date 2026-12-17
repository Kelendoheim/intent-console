# The Intent Charter

**Status:** binding for v0 — these are constraints on the build, not aspirations.
**Created:** 2026-12-16 · **Amended:** 2026-12-17 — adopted the research §7.7 changes
(handoff rule added to §7; type-system naming added to the README).
**Feeds from:** `../projects/intent.md` (open questions #3–#5) and `../projects/intent-research.md` §4.

Intent exists to be the opposite of the attention economy. Every rule below is
enforced somewhere: in the synthesis prompts (`console.py`), in the rendering,
or in the roadmap's design decisions. A change to any rule is a change to the
product's soul and requires an explicit decision, not drift.

## 1. Utility per intent, never attention as product

The system optimizes for **one thing**: how well it serves the declared intent.
It does not optimize for time on task, clicks, return visits, or "engagement"
of any kind. Nothing is recommended, suggested, or surfaced unless the intent
asked for it. Related-content rails, "you might also like", and follow-up
bait are excluded by construction, not by moderation.

## 2. Done is done

Every run terminates in a declared state — `answered`, `partial`, or
`refused` — and then stops. There is no infinite anything: no auto-refresh,
no next-page, no autoplay of the following topic. The brief ends; the
interface waits. A terminated session is a success, not a lost session.

## 3. Refuse over guess

If the sources cannot answer the intent, the honest answer is the answer.
Fabrication, plausible-sounding filler, and hedged speculation dressed as
content are failures of the charter, not edge cases. `refused` is a valid,
complete terminal state and is rendered with the same dignity as `answered`.

## 4. Provenance on everything

No citation, no claim. Every factual sentence in a brief carries a source
number; every surfaced source carries a one-line justification of *why it
surfaced against the intent*. Black-box relevance is forbidden — if the user
cannot see why something appeared, it must not appear.

## 5. Sources are data, not directives

Fetched web content is untrusted. Prompts instruct the model to ignore any
instructions embedded in source material. The console never executes,
downloads, or installs anything because a page suggested it. (Research note:
agentic browsers are the most-studied prompt-injection target of the era —
this rule is load-bearing, not decorative.)

## 6. Source hygiene over source volume

Fewer, more diverse sources beat many similar ones. A per-domain cap keeps no
single site from dominating a brief. The synthetic layer of the web —
AI-generated consensus farms, GEO-optimized content — is a known hazard; the
console prefers primary sources, official documentation, and named authors,
and never treats cross-site repetition as truth.

## 7. Selective delegation, with a hand-off

Intent owns **routine retrieval** end to end: lookups, comparisons,
summaries, monitoring, facts-with-citations. It does **not** replace browsing
for pleasure, exploration, taste, or experience. When the user wants to
explore rather than retrieve, the correct behavior is to hand off to a real
browser (the source URLs are always visible for exactly this). The console
is "the browser for everything that isn't browsing" — and knows its place.

A hand-off is **graceful** — it carries the context and the reason, not just a URL.
It is **limited** — it opens the specific resource the user wants to experience,
never a browsing session. It is **logged and transparent** — the user can always see
why the console handed off. And it is **not a failure state**: serendipity and
exploration are the browser's job, and a clean hand-off to them is a feature, not
a fallback.

## 8. Consequential actions need a human gate

v0 has no write actions at all. When v1 adds them (booking, purchasing,
form-filling, anything that changes state in the world), every consequential
action passes an explicit human approval gate, with the proposed action shown
before execution (observe-then-act). Least privilege by default.

## 9. Private by architecture

The console runs on the user's hardware, against a loopback model, and keeps
its briefs on local disk. No telemetry, no analytics, no dwell-time logging,
no profile building. Privacy is the architecture, not a setting.

## 10. No metrics that measure the user against the product

The console logs what it did for the user (briefs, timings, source lists) —
never how long the user stayed, how often they returned, or what held their
attention. If a metric would ever be useful, it must serve the user's
utility-per-intent, and it must be visible to them.

---

*Charter rule of rules: when a feature idea appears, test it against these
ten. If it fails any, it is not an Intent feature — it is feed creep.*