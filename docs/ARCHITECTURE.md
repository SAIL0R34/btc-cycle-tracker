# Architecture

How BTC Swing Cycle Tracker works, end to end. The methodology's *rules* live in
[METHODOLOGY.md](../METHODOLOGY.md); this document is the *plumbing*.

## Data flow

```
                ┌────────────────────────────────────────────────────────┐
                │                    AnalysisService                     │
                │                  (services/analysis_service.py)        │
                └────────────────────────────────────────────────────────┘
                                       │
        ┌──────────────┬───────────────┼────────────────┬─────────────────┐
        ▼              ▼               ▼                ▼                 ▼
   data/           pivots/         analytics/      decision engine     web/
   fetch + CSV     ZigZag +        legs, stats,    score_decision():   AppState,
   cache           confirmation    structures,     7 evidence sources, FastAPI,
   (Coinbase)      filters         patterns,       chop gate, bands    agent chat,
                                    intelligence   (−100…+100)         serializers
        │                                    │
        │                          decision memory
        │                          log → grade at frozen
        │                          horizon → adaptive
        │                          multipliers
        └──────────────► visualization/ + export/ (Plotly figures, CSV/JSON)
                                       │
                              frontend/ (React 19 + Vite)
                              consumes the JSON API, renders the dashboard
```

## Stage by stage

1. **Fetch & cache** (`data/`). `CoinbaseFetcher.fetch_ohlcv` pages the public
   Exchange REST API into `list[OHLCV]`; `loaders.py` caches to CSV so repeat
   runs don't refetch. Cross-asset context (gold/Nasdaq/oil) comes from Yahoo
   daily closes in `analytics/cross_asset.py` and is advisory only.
2. **Pivot detection** (`pivots/`). The reversal-threshold ZigZag emits
   alternating swing highs/lows. A pivot is confirmed only after price retraces
   from its extreme by the threshold — the candle that confirmed it is recorded
   (`confirmation_candle_index`). The in-progress ("forming") leg is never
   promoted into confirmed history early.
3. **Structure & analytics** (`analytics/`). `LegBuilder` turns pivot pairs into
   swing legs; `structures.py` and `stats.py` add market structure and summary
   statistics (efficiency ratio, realized vol, drawdown); `patterns.py` scores
   pattern edge **against reversion/majority baselines** with Laplace smoothing;
   `intelligence.py` derives BOS/CHoCH, S/R location, and regime momentum.
4. **Decision engine** (`analytics/decision.py`). `score_decision()` combines
   seven evidence sources (structure, BOS/CHoCH, S/R, pattern edge, regime,
   forming leg, cross-asset) with weights summing to 100, halves trend
   contributions under the choppiness gate, normalizes, clips to −100…+100, and
   maps the composite to action bands (±18, ±45). `run_decision_walk_forward()`
   replays the scorecard at historical checkpoints using only
   `data[: idx + 1]` — always at fixed baseline weights.
5. **Learning loop** (`analytics/decision_memory.py`). Live decisions are logged
   with their grading horizon frozen at log time; matured records are graded
   one-shot (first verdict sticks); `adaptive_weights()` derives per-source
   multipliers (×0.5–×1.5) from graded alignment history. Retention evicts
   oldest replay records before live ones.
6. **API & UI** (`web/`, `frontend/`). `web/server.py` exposes the JSON API and
   serves the built React app; `web/state.py`'s `AppState` holds config
   (validated pydantic `Config`, persisted to `outputs/app_config.json`), the
   latest result, the `run_lock`, and agent-pane events (SQLite-backed
   `agent_db.py`). `frontend/` is React 19 + Vite; dev mode proxies `/api` to
   the FastAPI server on :8010.
7. **Agent pane** (`web/agent_chat.py`). Optional conversational layer over a
   local OpenAI-compatible gateway; its write tools re-run the pipeline after
   user confirmation, so they share the same `run_lock`.

## Concurrency model

Pipeline runs are serialized by `AppState.run_lock` (a `threading.Lock`).
`/api/analyze` offloads `run_analysis_sync` to a worker thread via
`asyncio.to_thread`; the SSE endpoint `/api/agent/events/stream` streams
`agent_db` events to the frontend.

## Legacy UI

`src/btc_cycle_tracker/app/` is the legacy Streamlit UI, and
`scripts/streamlit-service.sh` its launcher. The React dashboard
(`frontend/` + `web/`) is the product; `./serve.sh` never touches the legacy UI.
