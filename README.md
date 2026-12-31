# sr-aurum

[![Go CI](https://github.com/S-Rivero/sr-aurum/actions/workflows/go-ci.yml/badge.svg)](https://github.com/S-Rivero/sr-aurum/actions/workflows/go-ci.yml)
[![Go Version](https://img.shields.io/badge/Go-1.23.4-00ADD8?logo=go&logoColor=white)](https://go.dev/)
[![CGO](https://img.shields.io/badge/CGO-0%20(Pure%20Go%20SQLite)-2EA44F)](https://pkg.go.dev/modernc.org/sqlite)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

High-performance quantitative trading research and backtesting engine written in **Go 1.23 (AMD64)**.

Built for deterministic multi-timeframe simulation, zero-allocation hot paths, bit-exact fixed-point (`1e-8`) accounting, and high-throughput concurrent parameter sweeps with built-in overfitting guards (orthogonal plateau detection, pure-Go ML audit, Monte Carlo Block Bootstrap, and pre-registered Holdout protocols).

> **Formal Objective:** Maximize **CAGR** subject to a hard **Maximum Drawdown** constraint, eliminating look-ahead bias, floating-point drift, and parameter-peak overfitting by construction.

---

## Research & Backtesting Previews

Interactive HTML reports generated from real historical Binance data (`BTCUSDT`, pessimistic intra-candle execution, zero look-ahead; UI currently in Spanish):

### 1. Multi-Year Backtest Equity Curve (`2018–2026` · IS / OOS / Sealed Holdout)

![8-Year BTCUSDT Equity Curve with IS, OOS, and Holdout Zones](docs/assets/01_equity_curve_is_oos_holdout.png)

### 2. Monte Carlo Risk & Parameter Plateau Sweeps

| Monte Carlo Fan Chart (100 Paths) & Sequence-of-Returns Stress | Native Go Sweeper (`cmd/sweep report` · 126 Cells, 2D Plateau Heatmap) |
| :---: | :---: |
| ![Monte Carlo Fan Chart and Sequence Risk](docs/assets/02_montecarlo_sequence_risk.png) | ![Go Sweeper Sensitivity and 2D Plateau Heatmap](docs/assets/03_sweep_plateau_heatmap.png) |

---

## Architecture & Module Map

```mermaid
flowchart LR
    A["Market Data (SQLite WITHOUT ROWID / Stooq 1d CSV)"] --> B["Zero-Alloc ResampleInto & Gap Detector"]
    B --> C["SharedDataset (Zero-Copy) & LRU Feature Cache"]
    C --> D["TradingLoop (SimVenue 4-Point Path + Ledger 1e-8 + Exits)"]
    D --> E["Concurrent Sweeper Worker Pool (research.db)"]
    E --> F["Plateau 8B + Pure-Go ML Audit + Monte Carlo Bootstrap"]
    F --> G["HTML Research Dashboard (cmd/sweep report)"]
```

### Core Capabilities by Layer (Phases 1–3)

- **Phase 1 — Data & Storage (`pkg/domain`, `internal/storage`):** Pointer-free **48-byte `Candle`** struct (cache-line friendly, zero GC pointer scanning), fixed-point `1e-8` value objects with 128-bit `MulDiv`, pure-Go SQLite (`modernc.org/sqlite`, `CGO_ENABLED=0`) using `WITHOUT ROWID` composite PK `(venue, symbol, open_time)`, causal `ResampleInto` with bitwise Binance parity, non-interpolating gap detection, and dual `1m` SQLite + `1d` Stooq CSV ingestion.
- **Phase 2 — Backtest Engine & Indicators (`pkg/indicators`, `internal/engine`, `internal/runtime`):** Deterministic `SimVenue` with **4-Point Path** intra-candle resolution (`O→L→H→C` on bullish bars, `O→H→L→C` on bearish bars) and pessimistic tie-breaking, **21 technical indicators** across 18 modules (`SMA`, `WMA`, `EMA`, `RSI`, `MACD`, `Stoch`, `WillR`, `ATR`/`ATRPct`, `BBands`, `ADX`, `PSAR`, `Donchian`, `Keltner`, `OBV`/`OBVEMA`, `ROC`, `Supertrend`, `VolumeRatio`, `VWAPRolling`/`VWAPSession`) verified for numerical parity against **TA-Lib** (`talib_parity_test.go`), composable exit stacks (ATR adaptive Stop Loss, Chandelier Trailing, staged Take Profit, ratchets), immutable event-sourced `Ledger` with bit-exact satoshi reconciliation, and a declarative YAML strategy compiler/assembler.
- **Phase 3 — Concurrent Research & Validation (`internal/sweeper`, `internal/research`, `cmd/sweep`):** Lock-free `SharedDataset`, LRU-bounded feature cache, constrained Cartesian grid + Walk-Forward splitter, orthogonal 8B plateau scoring, pure-Go ML feature-importance audit (Ridge / Logistic / KNN), Monte Carlo Block Bootstrap + Sequence-of-Returns stress testing, Dual Momentum / Multi-Sleeve portfolio orchestrator, and self-contained interactive HTML reporting.

```text
sr-aurum/
├── cmd/
│   ├── migrate/                   # Market database schema migration CLI
│   └── sweep/                     # Research CLI: plan (dry-run), run (pool), report (HTML dashboard)
├── pkg/
│   ├── domain/                    # Pointer-free 48-byte Candle, fixed-point 1e-8 types, 128-bit MulDiv
│   └── indicators/                # TA-Lib-verified indicators (EMA, RSI, ATR, BBands, ADX, OBV, etc.) — Zero-Alloc Into buffers
├── internal/
│   ├── config/                    # Declarative YAML schemas (profiles, strategies, sweeps) & dynamic path resolver
│   ├── storage/                   # Zero-Alloc multi-timeframe ResampleInto, gap detector, Stooq 1d CSV loader
│   │   └── sqlite/                # Pure-Go SQLite (modernc.org/sqlite, CGO_ENABLED=0) WITHOUT ROWID market store
│   ├── engine/
│   │   ├── clock/                 # Deterministic historical clock enforcing closed-candle causality
│   │   ├── venue/                 # SimVenue: 4-Point Path intra-candle matching, pessimistic tie-break, fees & slippage
│   │   ├── ledger/                # Immutable event-sourced accounting ledger (exact satoshi reconciliation)
│   │   ├── exits/                 # Composable exits: ATR adaptive Stop Loss, Chandelier Trailing, staged TP, ratchets
│   │   ├── rules/                 # Boolean rule-tree evaluator over closed MTF features
│   │   ├── treasury/              # Capital allocation & risk_basis sizing (CAPITAL_ROI / PRICE_PCT)
│   │   └── loop/                  # Zero-Alloc TradingLoop state machine & MTF orchestrator
│   ├── runtime/                   # Strategy YAML compiler & TradingLoop assembler
│   ├── sweeper/                   # Lock-free SharedDataset, LRU feature cache, worker pool, walk-forward splitter, research.db
│   └── research/
│       ├── metrics/               # CAGR, Effective MaxDD, Sharpe, Sortino, Calmar, regime splits, deterministic TradesHash
│       ├── plateau/               # Orthogonal parameter plateau scoring & pure-Go ML audit (Ridge / Logistic / KNN)
│       ├── montecarlo/            # Block Bootstrap fan chart (P5/P50/P95) & Sequence-of-Returns stress testing
│       ├── portfolio/             # Dual Momentum rotation & Multi-Sleeve portfolio orchestrator
│       └── report/                # Self-contained interactive HTML research dashboard generator
├── config/                        # Versioned example profiles, strategy templates & sweep manifests
├── docs/
│   ├── assets/                    # Real backtest & sweeper HTML report previews (public BTCUSDT data)
│   ├── fases/                     # Phase design blueprints & master roadmap
│   ├── journal/                   # Scientific research log, ADRs (DEC-031..035) & documented Holdout failures
│   └── INVARIANTES.md             # Full specification of the 13 hard system invariants
└── .github/workflows/go-ci.yml    # CI: go mod verify, gofmt, go vet, go test -race, -benchmem & leak guard
```

### Declarative Strategy Configuration (YAML)

Strategies are versioned, data-driven YAML templates compiled into zero-alloc execution loops by `internal/runtime` (excerpt from [`config/strategies/shared/strat_00000001@v1.yaml`](config/strategies/shared/strat_00000001@v1.yaml)):

```yaml
template_id: "strat_00000001"
version: 1
direction: "LONG"

params:
  tf_fast:    {type: "timeframe", default: "1h"}
  tf_slow:    {type: "timeframe", default: "4h"}
  ema_fast:   {type: "int",       default: 9,    min: 2,     max: 100}
  ema_slow:   {type: "int",       default: 21,   min: 5,     max: 300}
  sl_pct:     {type: "rate",      default: "0.05", min: "0.005", max: "0.30"}

constraints:
  - {left: "$ema_fast", op: "lt", right: "$ema_slow"}

features:
  - {id: "rsi_1h",      kind: "RSI", timeframe: "$tf_fast", period: "$rsi_period"}
  - {id: "ema_fast_4h", kind: "EMA", timeframe: "$tf_slow", period: "$ema_fast"}
  - {id: "ema_slow_4h", kind: "EMA", timeframe: "$tf_slow", period: "$ema_slow"}

entry_rule:
  op: "and"
  children:
    - {op: "lt",          left: "rsi_1h",      right: "$rsi_os"}
    - {op: "cross_above", left: "ema_fast_4h", right: "$ema_slow_4h"}

risk:
  fixed_stop_capital_pct: "$sl_pct"
  tp_stages:
    - {target_capital_roi: "$tp_pct", reaction: "CLOSE_100_PCT", close_pct: "1.0"}
```

---

## Core Engineering Invariants

All production code and tests enforce **13 non-negotiable invariants** (full specification in [`docs/INVARIANTES.md`](docs/INVARIANTES.md)):

1. **Zero Look-Ahead Bias (Invariant 1):** Decisions and indicators consume strictly closed candles (`[0..t]`). Multi-timeframe resampling discards incomplete heads/tails deterministically.
2. **No `float` Touches Money (Invariant 2):** Prices, quantities, balances, fees, and PnL use fixed-point `1e-8` integers (`pkg/domain`) with 128-bit intermediate `MulDiv` (`math/bits`) to prevent overflow. `float64` is isolated strictly to FPU indicator math.
3. **Bit-Exact Accounting (Invariant 3):** `InitialCapital + RealizedPnL - Fees - Funding == CurrentCapital` is asserted to the single satoshi (`1e-8`) after every ledger event; any discrepancy triggers an immediate halt.
4. **Zero-Alloc Hot Path (Memory & GC Contract):** `domain.Candle` is a flat 48-byte pointer-free struct; `ResampleInto`, indicator `Into` buffers, and the assembled `TradingLoop` execute with `0 allocs/op` to eliminate GC pauses.
5. **Zero Backtest/Live Divergence (Invariant 6):** Backtest and future live adapters share identical rule and engine interfaces with no `if isBacktest` branching.
6. **Plateaus, Not Peaks & Sealed Holdout (Invariants 7 & 8):** Parameter selection requires stable orthogonal neighborhoods rather than isolated Sharpe/Calmar spikes; pre-registered Holdout datasets are evaluated once and archived transparently—even on failure (see [`docs/journal/EXPERIENCIAS_FALLIDAS.md`](docs/journal/EXPERIENCIAS_FALLIDAS.md)).

---

## Benchmarks & Concurrency Scaling

Measured on **AMD Ryzen 5 5600G** (6C/12T, 16 MB L3) over a 5-year `1m` synthetic dataset (~2.63M candles, ~126 MB in memory via `SharedDataset`).

- **Single-strategy backtest (isolated):** ~56 ms (`0 allocs/candle` in hot path).
- **1,000-strategy sweep (12 workers, in-memory):** 17.26 s (**57.96 runs/s**).

### Worker Pool Scaling (200 strategies, 5y `1m`)

| Workers | Total Time | ms / Strategy | Throughput | Speedup |
| :--- | :---: | :---: | :---: | :---: |
| 1 (baseline) | 18.60 s | 93.0 ms | 10.75 runs/s | 1.00× |
| 4 | 5.33 s | 26.7 ms | 37.53 runs/s | 3.49× |
| 6 (physical cores) | 4.19 s | 21.0 ms | 47.68 runs/s | 4.44× |
| 12 (6C + SMT) | 3.45 s | 17.3 ms | 57.95 runs/s | **5.39×** |

### `pprof` Findings (1,000 strategies, 12 workers)

- **Zero lock contention:** `-mutexprofile` and `-blockprofile` show negligible contention (~0% worker blocking, no false sharing); 98.5% of CPU time stays inside `TradingLoop.Run`.
- **Hardware-bound scaling:** Speedup tops out at 5.39× due to RAM bandwidth (~126 MB dataset vs. 16 MB shared L3) and SMT ALU contention on `uint128` `MulDiv` arithmetic.
- **Single vs. sweep delta (56 ms → 93 ms/run):** The sweep scenario runs with higher trade exposure (more `positionPnL` evaluations) plus full post-run metrics (`ExtractTradeCycles`, daily UTC returns, Sharpe/Sortino/MaxDD).

### Micro-Benchmark Zero-Alloc Verification (`go test -run=^$ -bench=. -benchmem -count=3`)

Clean-machine medians on the same **AMD Ryzen 5 5600G** (`-count=3`, no competing `-race` load):

| Benchmark | Package | Input Size | Median Latency | Memory | Allocs |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `BenchmarkCandleSeriesAll` | `pkg/domain` | 1,000 candles | `1.80 µs/op` | `0 B/op` | **0 allocs/op** |
| `BenchmarkClosesFloatIntoZeroAlloc` | `pkg/domain` | 1,000 candles | `1.51 µs/op` | `0 B/op` | **0 allocs/op** |
| `BenchmarkBBandsInto_5Y1H_P20` | `pkg/indicators` | 5y `1h` (~43.8k candles) | `203 µs/op` | `0 B/op` | **0 allocs/op** |
| `BenchmarkWMAInto_5Y1H_P20` | `pkg/indicators` | 5y `1h` (~43.8k candles) | `57.2 µs/op` | `0 B/op` | **0 allocs/op** |
| `BenchmarkResampleInto1mTo1hZeroAlloc` | `internal/storage` | 1y `1m` (525,600 candles) | `4.03 ms/op` (~7.7 ns/candle) | `0 B/op` | **0 allocs/op** |
| `BenchmarkAssembledTradingLoop_OnMinuteCandle` | `internal/runtime` | 2,000 `1m` + MTF `1h`/`4h` | `57.3 µs/op` (~28.6 ns/candle) | `0 B/op` | **0 allocs/op** |

> *Note:* The unit-level `BenchmarkSweeper_1000Runs` in `internal/sweeper` runs 1,000 parameter combinations over a short 9-day `1m` synthetic window (~`87.1 ms/op`, **~11,487 runs/s**), whereas the 5-year `1m` scaling table above (~2.63M candles) reflects full multi-year macro throughput (**57.96 runs/s**).

---

## Engineering Quality & Test Suite

- **Codebase & Coverage:** **141 Go source files** backed by **71 dedicated test files (`*_test.go`)** spanning `pkg/`, `internal/`, and `cmd/`.
- **Concurrency & Memory Safety:** Full suite runs under Go's `-race` detector in CI alongside `-benchmem` zero-allocation verification on hot-path packages.
- **Numerical & Accounting Verification:** Indicator parity verified against **TA-Lib** (`pkg/indicators/talib_parity_test.go`); bit-exact satoshi reconciliation (`1e-8`) asserted on every ledger event; automated CI guard blocks `.db`, `.env`, and key files from entering Git.

---

## Reproducible Commands

### Prerequisites

- **Go 1.23.4+** (Windows / Linux / macOS — pure Go SQLite, `CGO_ENABLED=0` compatible).

### Validation, Race Detector & Benchmarks

```bash
# Verify module integrity
go mod verify

# Formatting and static analysis
gofmt -l pkg internal cmd
go vet ./pkg/... ./internal/... ./cmd/...

# Full test suite with race detector
go test -race ./pkg/... ./internal/... ./cmd/...

# Zero-Alloc hot-path benchmarks
go test -run=^$ -bench=. -benchmem ./pkg/... ./internal/... ./cmd/...
```

### Research Sweeper CLI (`cmd/sweep`)

```bash
# Dry-run a sweep manifest (estimates RAM & valid grid combinations without opening market.db)
go run ./cmd/sweep plan -sweep swp_00000001 -user usr_00000001

# Execute a concurrent parameter sweep and persist results to data/research.db
go run ./cmd/sweep run -sweep swp_00000001 -user usr_00000001 -workers 12

# Generate the self-contained interactive HTML research dashboard from research.db
go run ./cmd/sweep report -db data/research.db -out dashboard.html -sims 5000
```

### Market Database Migration CLI (`cmd/migrate`)

```bash
# Stream-migrate a legacy SQLite market database into the pure-Go WITHOUT ROWID schema (paths via internal/config)
go run ./cmd/migrate
```

---

## Project Roadmap

| Phase | Scope | Status |
| :---: | :--- | :---: |
| **Phase 1** | Market Data Layer, Fixed-Point Domain (`1e-8`) & Zero-Alloc Resampling (`v0.1.0`) | ✅ Complete |
| **Phase 2** | Core Backtest Engine (`SimVenue`, `Ledger`, `TradingLoop`), TA-Lib Indicators & YAML Runtime (`v0.2.0`) | ✅ Complete |
| **Phase 3** | Concurrent Sweeper, Plateau/ML Audit, Block Bootstrap, Portfolio & HTML Dashboard (`v0.3.0`) | ✅ Complete |
| **Phase 4** | Binance REST/WebSocket Live Adapter (HMAC-SHA256, deterministic `clientOrderId`, server-side stops) | 🗺️ Planned |
| **Phase 5** | Persistent ACID Ledger (`ledger.db`) & Exchange Reconciliation | 🗺️ Planned |
| **Phase 6** | Live Operations & Canary Deployment | 🗺️ Planned |

---

## Documentation & Engineering Transparency

> *Note: Deep-dive design blueprints, system invariants, and the research journal under `docs/` are written in Spanish (the author's native language).*

- [`docs/README.md`](docs/README.md) — Full technical documentation index (architecture, hardware studies, indicator dictionary, phase blueprints).
- [`CHANGELOG.md`](CHANGELOG.md) — Version history (`v0.1.0` → `v0.3.0`, Keep a Changelog + SemVer).
- [`docs/INVARIANTES.md`](docs/INVARIANTES.md) — The 13 non-negotiable domain, accounting, and security invariants.
- [`docs/fases/INDICE_FASES.md`](docs/fases/INDICE_FASES.md) — Master phase roadmap and acceptance criteria.
- [`docs/journal/README.md`](docs/journal/README.md) — Scientific research journal, ADRs (`DEC-031`..`DEC-035`), and pre-registered Holdout outcomes (including negative results in [`EXPERIENCIAS_FALLIDAS.md`](docs/journal/EXPERIENCIAS_FALLIDAS.md)).
- [`LICENSE`](LICENSE) — MIT License.
