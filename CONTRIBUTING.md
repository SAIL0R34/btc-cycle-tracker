# Contributing

Thanks for your interest in improving BTC Swing Cycle Tracker! This guide takes a
competent developer from a fresh clone to a merged pull request. For the *why*
behind the numbers, read [METHODOLOGY.md](METHODOLOGY.md) — this guide routes to
it rather than paraphrasing it (paraphrases drift).

Project vocabulary (BOS/CHoCH, legs, structure, …): the README has a plain-English
glossary in a collapsed `<details>` section — skim it once before diving in.

## Ground rules

The project's core principle is **every signal must stay auditable**:

- Weights, baselines, and track records belong **on screen**. If a user can't see
  the math behind a number, the number doesn't ship.
- **No lookahead, anywhere.** A pivot exists only after a threshold reversal
  confirms it; walk-forward evaluation only ever sees `data[: idx + 1]`.
- **Honest baselines.** Every rate is compared against a null (reversion /
  majority / drift) and carries its sample count (Laplace-smoothed).
- **Determinism where feasible.** Same inputs → same outputs. Tests never touch
  the network.

## Local setup

Requirements: Python **3.11+** and Node ≥ 22 (Vite 8 will refuse older Node).

```bash
git clone https://github.com/SAIL0R34/btc-cycle-tracker.git
cd btc-cycle-tracker

# Backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"          # runtime + pytest/ruff/mypy; ".[test]" is pytest-only

# Frontend
cd frontend && npm install && cd ..

# Run the production-style stack (builds the React app, serves FastAPI on :8010)
./serve.sh                       # add --rebuild after frontend changes
```

The dashboard is then at <http://localhost:8010>. All analytics run on public
exchange data — no API keys needed for the core experience.

`.env` (optional): copy `.env.example` for reference. The LLM gateway is optional
— the agent pane and AI reads light up when a local OpenAI-compatible endpoint is
reachable via `BTC_LLM_BASE_URL` / `BTC_LLM_MODEL` / `BTC_LLM_API_KEY`
(see README's env table). `scripts/llm_proxy.py` is a small helper gateway.

## Backend development

Package layout under `src/btc_cycle_tracker/`, following the data flow:

| Package | Role |
| --- | --- |
| `data/` | Fetching (Coinbase REST), CSV caching, normalization |
| `pivots/` | ZigZag/fractal detection, ATR + confirmation filters |
| `analytics/` | Legs, stats, structures, patterns, intelligence, decision engine + memory |
| `visualization/` | Plotly chart generation for exports |
| `export/` | CSV / JSON writers |
| `services/` | Orchestration — `AnalysisService` is the pipeline entry point (`run_analysis`); `PipelineService` batches symbols |
| `web/` | FastAPI server, `AppState`, agent chat, serializers |
| `app/` | Legacy Streamlit UI (unmaintained) |
| `cli/` | Typer commands (`analyze`, `chart`, `batch`) |

`web/state.py`'s `AppState` owns the long-lived server state: the current config
(validated, persisted to `outputs/app_config.json`), the analysis result, the
`run_lock` that serializes pipeline runs, and event emission for the agent pane.

## Frontend development

```bash
cd frontend
npm run dev        # Vite dev server on :3010, proxies /api to :8010
```

Run `./serve.sh` (or `python -m btc_cycle_tracker.web.server`) in another shell so
the proxied API answers. For production, `npm run build` emits `frontend/dist`,
which the FastAPI server mounts (the `/assets` mount in `web/server.py`);
`./serve.sh` builds it for you.

Structure: `src/App.tsx` (layout + run orchestration), `src/components/` (one file
per dashboard card), `src/api/client.ts` (axios API client + shared types),
`src/lib/` (chart helpers), `src/styles/theme.css` (design tokens).

## Testing

```bash
pytest                  # full suite — offline, synthetic data only
cd frontend && npm run build   # frontend gate: "tsc -b && vite build"
```

- Tests live in `tests/` and use synthetic data exclusively — **never** add
  live-fetch-based tests to the unit suite.
- `tests/conftest.py` registers the strict local markers (e.g. `asyncio`);
  unknown markers fail the run rather than being silently ignored.
- `npm run build` is the frontend type-check gate — there is no separate tsc step
  in CI beyond the build.

Run both gates before opening a PR; CI runs exactly these.

## Architecture: how a candle becomes a decision

```
Coinbase REST ──► data/ (fetch + CSV cache)
                     │  list[OHLCV]
                     ▼
              pivots/  ZigZag detection → confirmed pivots
                     │  (reversal-threshold confirmation; forming leg stays separate)
                     ▼
              analytics/  legs → structures → stats → patterns (vs baselines)
                     │         → intelligence (BOS/CHoCH, S/R, regime)
                     ▼
              decision engine  score_decision() — seven evidence sources,
                     │          weighted, chop-gated, banded (−100…+100)
                     ▼
              decision memory  log live call → grade at frozen horizon →
                     │          adaptive multipliers (one-shot, replay-first)
                     ▼
              web/ serializers ──► JSON API ──► React dashboard
```

Notes:

- The decision engine's weights live in `analytics/decision.py` (`WEIGHTS`);
  walk-forward replay always scores with fixed baseline weights — never adaptive
  ones — as the out-of-sample control.
- `app/` is the legacy Streamlit UI; `web/` + `frontend/` is the product.

## PR expectations

- **Tests for changed behavior.** New analytics → invariant tests on synthetic
  fixtures (`tests/scenarios.py` has seeded generators for canonical regimes).
- **Keep signals auditable.** Anything a user acts on shows its weights,
  baselines, and sample counts on screen.
- **No lookahead.** Check anything touching pivots, replay, or grading against
  METHODOLOGY.md's guarantees.
- **Determinism.** Fixed seeds, fixed anchors, no wall-clock in fixtures.
- Commit style: imperative subject line, ≤ 72 chars, no trailing period (match
  the existing history). One logical change per PR; reference the issue it closes.
- Docs-only PRs are welcome — but claims must be verified by actually running
  the commands from a fresh clone.

## Proposing new analytics / research functionality

Open an issue **first** describing:

1. the signal and what it claims to predict,
2. its baseline (what would a null model score?), and
3. how it will be validated walk-forward (no in-sample self-grading).

An evidence source that wants into the decision engine additionally needs a
weight rationale and a way to be graded by the memory loop. Small fixes and
bug reports can go straight to a PR.

## Analytics methodology constraints (non-negotiables)

Read [METHODOLOGY.md](METHODOLOGY.md) before touching analytics. In short:

- No-lookahead evaluation everywhere (`data[: idx + 1]` windows only).
- Honest baselines: reversion/majority nulls for patterns, drift benchmark for
  decision bands — every rate carries sample counts.
- One-shot grading: a decision's first verdict sticks forever; grading horizons
  are frozen at log time.
- Replay always runs on fixed baseline weights.
- Moon phases stay out of the decision engine (observational panel only).
