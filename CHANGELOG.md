# Changelog

All notable changes to **sr-aurum** are documented in this file.

The format is based on [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/) and this project adheres to [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.3.0] - 2026-12-15

Phase 3 — Concurrent Research Sweeper, Statistical Robustness & Interactive Reporting (`go/fase-3-research-y-sweeper`).

### Added
- **Concurrent Sweeper & Shared-Memory Worker Pool (`internal/sweeper`):**
  - Zero-copy `SharedDataset` and LRU-bounded feature cache shared read-only across concurrent worker goroutines (`pool.go`, `cache.go`).
  - Cartesian grid generator with constraint filtering, dry-run RAM estimator (`dryrun.go`), Walk-Forward / In-Sample window splitter (`split.go`), and SQLite persistence to `research.db` (`store_sqlite.go`).
  - Native `1d` CSV ingestion (`internal/storage/csv_daily.go`) supporting daily Stooq datasets alongside `1m` Binance SQLite stores.
- **Statistical Robustness, Portfolio & Reporting (`internal/research/*`):**
  - Performance & regime metrics (`internal/research/metrics`): CAGR, Effective MaxDD, Sharpe, Sortino, Calmar, Buy & Hold deflator, exposure, average hold duration, losing streaks, fees/funding drag, and deterministic `TradesHash`.
  - Orthogonal parameter plateau detection & pure-Go ML feature-importance audit (`internal/research/plateau`).
  - Monte Carlo Block Bootstrap and Sequence-of-Returns Risk simulator (`internal/research/montecarlo`).
  - Dual Momentum rotation and Multi-Sleeve portfolio orchestrator (`internal/research/portfolio`).
  - Self-contained interactive HTML research dashboard generator (`internal/research/report`) wired into `cmd/sweep report`.
- **CLI & Execution Enhancements (`cmd/sweep`, `internal/engine/exits`, `internal/runtime`):**
  - `cmd/sweep` subcommands: `plan` (dry-run), `run` (concurrent sweep + SQLite persistence), and `report` (HTML dashboard with plateau heatmap, ML audit, and Monte Carlo bootstrap).
  - Adaptive ATR initial Stop Loss and Chandelier Trailing stops (`internal/engine/exits`).
  - Configurable `risk_basis` (`CAPITAL_ROI` and `PRICE_PCT` with D6 safety cap) across config, runtime, and sweeper.
  - On-Balance Volume (`OBV` / `OBV_EMA`), Donchian, Keltner, ROC, and Supertrend indicators (`pkg/indicators`).
- **Scientific Research Journal (`docs/journal/`):**
  - Pre-registered Holdout protocols (`CAP-032`..`CAP-034`), architectural decision records (`DEC-031`..`DEC-035`), and documented negative results (`EXPERIENCIAS_FALLIDAS.md`).
- **Repository & CI Hardening:**
  - Extended `.github/workflows/go-ci.yml` to cover `./cmd/...` under `go vet`, `go test -race`, and `-benchmem`.
  - Added MIT `LICENSE`, `CHANGELOG.md`, synthetic dashboard previews in `docs/assets/`, and full English `README.md`.

### Removed
- Removed legacy Python prototype directories (`z_legacy_python/`, `z_docs_python/`) from the active branch (preserved in `archive/python-history`).
- Untracked local AI helper directories (`.MEMORY/`, `.ai/`, `.agents/`) and added them to `.gitignore`.

---

## [0.2.0] - 2026-11-15

Phase 2 — Core Backtest Engine, Zero-Alloc Indicators & Declarative YAML Runtime (`go/fase-2-motor`).

### Added
- **Deterministic Backtest Engine (`internal/engine/*`):**
  - `clock`: Historical deterministic clock with strict closed-candle causality (Invariant 1).
  - `venue`: Simulated venue (`SimVenue`) with 4-Point Path intra-candle resolution (`O->L->H->C` / `O->H->L->C`), pessimistic tie-breaking, maker/taker fee models, and slippage.
  - `ledger`: Immutable in-memory event-sourced accounting ledger enforcing bit-exact satoshi reconciliation (`Initial + RealizedPnL - Fees - Funding == Current`, Invariant 3).
  - `exits`: Composable exit stack (Stop Loss, staged Take Profit, Trailing Stop, signal exits, and ratchets).
  - `rules`: Boolean rule-tree evaluator over closed multi-timeframe features.
  - `treasury` & `loop`: Capital allocation, position sizing, and `TradingLoop` state machine achieving `0 allocs/op` in the assembled hot path.
- **Technical Indicator Library (`pkg/indicators`):**
  - 11+ core indicators (`SMA`, `WMA`, `EMA`, `RSI`, `MACD`, `Stoch`, `WillR`, `ATR`, `BBands`, `ADX`, `PSAR`) verified for numerical parity against TA-Lib (`talib_parity_test.go`) with Zero-Alloc `Into` buffer reuse.
- **Declarative Configuration & Runtime (`internal/config`, `internal/runtime`):**
  - YAML schemas for user profiles, strategy templates, and sweep manifests with strict validation.
  - Strategy compiler and zero-alloc `TradingLoop` assembler (`compiler.go`, `assembler.go`).

---

## [0.1.0] - 2026-11-07

Phase 1 — Market Data Layer, Fixed-Point Domain & Zero-Alloc Resampling (`go/fase-1-datos`).

### Added
- **Strict Domain & Fixed-Point Arithmetic (`pkg/domain`):**
  - Pointer-free 48-byte `Candle` struct and `CandleSeries` container (0 GC pressure).
  - Fixed-point `1e-8` value objects (`Price`, `Qty`, `Amount`, `Rate`) with 128-bit `MulDiv` (`math/bits`) preventing overflow and eliminating binary `float` from monetary calculations (Invariants 2 & 13).
  - Canonical `Timeframe` and `Gap` domain types.
- **Storage & Zero-Alloc Resampling (`internal/storage`, `internal/storage/sqlite`, `cmd/migrate`):**
  - Pure-Go SQLite persistence (`modernc.org/sqlite`, `CGO_ENABLED=0`) using `WITHOUT ROWID` composite primary key `(venue, symbol, open_time)`.
  - `ResampleInto` multi-timeframe aggregator (`0 B/op`, `0 allocs/op`) with strict head/tail discarding (no look-ahead) and bitwise parity against Binance klines.
  - Deterministic temporal gap detector (`gaps.go`) and `cmd/migrate` CLI.
- **CI Pipeline (`.github/workflows/go-ci.yml`):**
  - Automated `go mod verify`, `gofmt`, `go vet`, `go test -race`, Zero-Alloc benchmark suite, and secret/database leak guard.
