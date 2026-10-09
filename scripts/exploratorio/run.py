"""
Runner del research exploratorio (EXPLORATORIO_DISENO.md, paso 11a; contrato en
la extension de 2.1 para la tanda 2, y el retorno real en la de D1 a D3, paso
11d).

SEPARA CARGAR DE CORRER
-----------------------
- `run_one(run, dfs, funding, cost, cpi=None) -> RunOutcome` corre UNA corrida
  sobre marcos ya cargados y arma `metricas`. No lee nada global, no abre bases
  y no escribe: la importa `calibrate.py` (paso 11c) con marcos sinteticos y sin
  IPC (`cagr_real` null).
- `Loader` carga, y solo por `sr_aurum.research.holdout` (la unica puerta a
  `data/`): `open_sealed`, `load_frames_sealed`, `read_daily_sealed` y
  `read_funding_sealed`. De a un instrumento por vez (paso 1c: una carga de BTC
  perp pide 1,7 GB de pico), liberando lo anterior.
- `execute` junta las dos cosas: agrupa las corridas por carga, escribe la linea
  de inicio, corre, escribe los trades y la linea de fin (`registro.py`).
  Ninguna corrida sobre datos reales sin registro.
- El IPC del retorno real (`fred:CPIAUCSL`) se carga UNA vez en `main`, por el
  mismo `Loader` (`benchmarks.load_cpi`), y va a toda corrida y a los benchmarks.

TRADE_START
-----------
Toda etapa trae `run.trade_start` como fecha, salvo crossval (paso 10b): trae
`trade_start=None` y `warmup_bars`, y `resolve_trade_start` lo resuelve como la
vela numero `warmup_bars` (contando desde 0) de la base cargada. El motor, el
funding, las metricas, los huecos y el registro usan el resuelto.

FUNDING (1.3, M8)
-----------------
Una sola variable de eventos por corrida, la misma para `run_backtest` y para
`timing_excess`. Eventos aplicados = `len(funding_events_in(eventos,
trade_start, fin))`; el hueco maximo entre eventos se mide sobre esos mismos
timestamps, con `trade_start` y `fin` como bordes: mas de 8 h 5 min es error.
Una serie vacia solo vale para un instrumento sin `serie_funding` (los de
`Preregistro.no_funding`: el pre-registro exige que sean exactamente esos); un
perpetuo sin eventos es error. `execute` ademas lo compara contra
`prereg.no_funding`.

METRICAS (forma exacta de la extension de 2.1)
----------------------------------------------
`{"total": M, "long": M, "short": M | null, "long_sin_funding": M}`, con las
claves de `registro.M_KEYS`. Todas a exposicion 1 y con el costo de la corrida.
- total: equity de la corrida (con funding) y todos los trades.
- long, short: por lado (exceso de timing, por operacion, perfil, costo de
  ruptura sobre los trades de ese lado); las de equity en null. `short` es null
  en la variante "long".
- long_sin_funding: los mismos trades del lado largo con `with_funding=False`
  (1.5): exceso de timing (con `L_comprada` tambien sin funding), por operacion
  y costo de ruptura; el perfil no depende del funding. Las de equity, solo en
  "solo largo" (en "largo y corto" el equity es uno, de los dos lados, y 1.5
  pide para esa variante solo lo por operacion y el exceso del largo: van null).
  `adverse_dd` va null: `adverse_drawdown` es siempre con funding.
- `cagr_dd20` y `cagr_dd33`: `cagr_at_target_dd` a 20% y 33% (seccion 4).
- `cagr_real` (D1, seccion 4, "Retorno real"): el `cagr` del mismo equity
  deflactado con el IPC (`sr_aurum.research.benchmarks.deflate`), a exposicion
  1. Es de equity: va donde va `cagr` y null donde las de equity van null.
  Tambien es null sin IPC (`run_one` con `cpi=None`) y cuando el IPC no tenia
  ningun valor publicado en la primera vela del equity; en ese caso la linea de
  fin lo anota en `nota` y la corrida sigue (es informativo). El IPC entra
  indexado por disponibilidad y se usa el ultimo valor ya publicado al abrir
  cada vela: nunca uno futuro. Llega revisado (FRED): se declara.
`metricas` sale ya en la forma del JSON (`registro.json_safe`): NaN es None y
`-inf` (o `inf`) es string, igual que lo lee el reporte del registro.

CLI
---
    python scripts/exploratorio/run.py [opciones] ETAPA [--centros RUTA]

ETAPA: benchmark, descubrimiento, sensibilidad, verificacion, chicas, crossval.
`--centros` (formato de `centros.json`: {"H2/long": [30, 25, 0.08] o null}) lo
piden sensibilidad, verificacion, chicas, crossval y `benchmark --solo-filtro`.
Para chicas y crossval se pasa solo lo que paso en las grandes: el runner no
decide nada. Antes de correr: arbol limpio (salvo el registro y los trades),
`holdout.yaml` y `exploratorio.yaml` iguales a HEAD; cada linea anota el
commit. `conflicts > 0` es anomalia y frena.

`--prueba` (solo para desarrollar contra bases sinteticas): acepta otro
pre-registro y otro registro, y se niega si alguna base esta dentro de `data/`
del repo o si el registro queda dentro del repo. Sin `--prueba`, pre-registro y registro son los versionados.

Codigos de salida: 0 bien; 1 una corrida fallo (queda su linea de fin con el
error) o hubo una anomalia; 2 precondicion o argumentos (arbol sucio, config
distinta de HEAD, etapa sin ventanas, centros invalidos).
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import benchmarks
import numpy as np
import pandas as pd
import registro

from sr_aurum.backtest.metrics import (
    adverse_drawdown,
    breakeven_cost,
    cagr,
    cagr_at_target_dd,
    calmar,
    longest_flat_days,
    max_drawdown,
    sharpe,
    timing_excess,
    trade_profile,
    trade_stats,
    trades_hash,
)
from sr_aurum.backtest.position import CostSpec, equity_curve, exit_fill_time, funding_events_in
from sr_aurum.backtest.simple import BacktestResult, run_backtest
from sr_aurum.config.loader import resolve
from sr_aurum.data.candles import SCALE
from sr_aurum.data.timeframes import BASE_STEP_MS, DAY_MS, timeframe_ms
from sr_aurum.research.holdout import (
    HOLDOUT_PATH,
    Holdout,
    SealedDB,
    load_frames_sealed,
    load_holdout,
    open_sealed,
    read_daily_sealed,
    read_funding_sealed,
)
from sr_aurum.research.plateau import neighbors
from sr_aurum.research.preregistro import Preregistro, Run, load_preregistro

REPO: Final = registro.REPO
PREREGISTRO_REL: Final = "config/research/exploratorio.yaml"
HOLDOUT_REL: Final = "config/research/holdout.yaml"
DEFAULT_PREREGISTRO: Final = REPO / PREREGISTRO_REL
DEFAULT_MARKET_DB: Final = REPO / "data" / "market.db"
DEFAULT_EXTERNAL_DB: Final = REPO / "data" / "external.db"

EXPOSURE: Final = 1.0
# Regla de cobertura de funding (1.3): mas que esto sin evento, en una ventana de perpetuo, es error.
FUNDING_MAX_GAP: Final = pd.Timedelta(hours=8, minutes=5)
# CAGR al DD objetivo (seccion 4): las dos, siempre.
TARGET_DD: Final = {"cagr_dd20": 0.20, "cagr_dd33": 0.33}
# Trades "junto a un hueco" (1.5): a menos de esta cantidad de velas base de un hueco.
GAP_NEIGHBORHOOD_CANDLES: Final = 3
# Etapas cuyas corridas cuentan en el N (seccion 4). Benchmarks y sensibilidad, no.
COUNTS_IN_N: Final = frozenset({"descubrimiento", "verificacion", "chicas", "crossval"})
# Validacion cruzada: solo H1 (1.5).
CROSSVAL_FAMILY: Final = "H1"
_MARKET_SOURCES: Final = frozenset({"spot", "usdm_perp"})
_EXTERNAL_SOURCES: Final = frozenset({"stooq", "fred"})
_DAY: Final = pd.Timedelta(milliseconds=DAY_MS)


# ---------------------------------------------------------------------------
# Correr una corrida sobre marcos ya cargados
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RunOutcome:
    """
    result          : el `BacktestResult` del motor.
    metricas        : {"total", "long", "short", "long_sin_funding"}, en la forma del JSON.
    eventos_funding : `len(funding_events_in(eventos, trade_start, fin))`, los de la ventana.
    """

    result: BacktestResult
    metricas: dict
    eventos_funding: int


class Anomalia(RuntimeError):
    """`conflicts > 0` (M7): imposible por construccion en las familias del pre-registro. Frena todo."""

    def __init__(self, message: str, result: BacktestResult) -> None:
        super().__init__(message)
        self.result = result


def _as_events(funding: object) -> pd.Series:
    if not isinstance(funding, pd.Series) or not isinstance(funding.index, pd.DatetimeIndex):
        raise ValueError("funding tiene que ser una pd.Series indexada por timestamps (DatetimeIndex)")
    if funding.index.tz is None:
        raise ValueError("los timestamps del funding necesitan zona horaria (UTC)")
    if not (funding.index.is_unique and funding.index.is_monotonic_increasing):
        raise ValueError("los timestamps del funding tienen que ser crecientes y sin repetir")
    return funding


def funding_coverage(events: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> tuple[int, pd.Timedelta]:
    """
    (eventos con `start <= t < end`, mayor tramo sin evento contando los bordes
    `start` y `end`). Los eventos salen de `funding_events_in`, la misma regla
    que los cobra.
    """
    inside = funding_events_in(events, start, end)
    marks = pd.DatetimeIndex([start]).append(inside.index).append(pd.DatetimeIndex([end]))
    return len(inside), (marks[1:] - marks[:-1]).max()


def resolve_trade_start(run: Run, dfs: Mapping[str, pd.DataFrame]) -> pd.Timestamp:
    """
    La primera vela que puede abrir. `run.trade_start` si es fecha; si es None
    (crossval, paso 10b), la vela numero `run.warmup_bars` (contando desde 0)
    de la base cargada. `ValueError` si falta la base o si tiene `warmup_bars`
    velas o menos (no queda ninguna para operar).
    """
    if run.trade_start is not None:
        return run.trade_start
    if run.base_tf not in dfs:
        raise ValueError(f"{run.spec.strategy_id}: falta la base {run.base_tf} en los marcos")
    index = dfs[run.base_tf].index
    if len(index) <= run.warmup_bars:
        raise ValueError(
            f"{run.spec.strategy_id}: la serie tiene {len(index)} velas de {run.base_tf} y el warmup pide "
            f"{run.warmup_bars}: no queda ninguna para operar"
        )
    return pd.Timestamp(index[run.warmup_bars])


def _check_funding(run: Run, funding: object, trade_start: pd.Timestamp) -> pd.Series:
    """
    La serie de eventos de la corrida, validada (1.3). Vacia solo si el
    instrumento no tiene `serie_funding` (el pre-registro lo exige para los de
    `no_funding` y solo para ellos); si la tiene, sin tramos de mas de 8 h 5 min
    sin evento entre `trade_start` (el resuelto) y el fin de la ventana.
    """
    events = _as_events(funding)
    _, fin = run.ventana
    if run.serie_funding is None:
        if len(events):
            raise ValueError(
                f"{run.instrumento}: no tiene serie de funding (no_funding) y llegaron {len(events)} eventos"
            )
        return events
    if len(events) == 0:
        raise ValueError(
            f"{run.instrumento} ({run.serie_funding}): serie de funding vacia. Solo se acepta para los "
            f"instrumentos de no_funding (1.3)"
        )
    _, worst = funding_coverage(events, trade_start, fin)
    if worst > FUNDING_MAX_GAP:
        inside = funding_events_in(events, trade_start, fin)
        marks = pd.DatetimeIndex([trade_start]).append(inside.index).append(pd.DatetimeIndex([fin]))
        k = int(np.argmax((marks[1:] - marks[:-1]).to_numpy()))
        raise ValueError(
            f"{run.instrumento} ({run.serie_funding}): {worst} sin eventos de funding entre {marks[k]} y "
            f"{marks[k + 1]}, dentro de la ventana [{trade_start}, {fin}); el maximo es "
            f"{FUNDING_MAX_GAP} (regla de 1.3)"
        )
    return events


def _m(
    trades: list[dict],
    index: pd.DatetimeIndex,
    opens: np.ndarray,
    closes: np.ndarray,
    events: pd.Series,
    cost: CostSpec,
    candle_hours: float,
    *,
    side: str | None,
    with_funding: bool,
    equity: pd.Series | None,
    cpi: pd.Series | None,
) -> dict:
    """
    Un M de la extension de 2.1. Con `equity=None` las de equity quedan en null.
    `cpi`: el IPC para `cagr_real` (None: va null).
    """
    m = registro.empty_m()
    if equity is not None:
        m.update(
            cagr=cagr(equity),
            cagr_real=benchmarks.real_cagr(equity, cpi),
            max_dd=max_drawdown(equity),
            calmar=calmar(equity),
            sharpe=sharpe(equity),
            longest_flat_days=longest_flat_days(equity),
            adverse_dd=adverse_drawdown(index, trades, cost, EXPOSURE) if with_funding else None,
        )
        for key, target in TARGET_DD.items():
            m[key] = cagr_at_target_dd(index, trades, cost, target, with_funding=with_funding)
    m["timing_excess"] = timing_excess(
        index, trades, cost, opens, closes, events, side=side, with_funding=with_funding
    )
    m.update(trade_stats(trades, cost, side=side, with_funding=with_funding))
    m.update(trade_profile(trades, candle_hours, side=side))
    selected = trades if side is None else [t for t in trades if t["side"] == side]
    m["breakeven_cost"] = breakeven_cost(selected, with_funding=with_funding)
    m["breakeven_cost_log"] = breakeven_cost(selected, log=True, with_funding=with_funding)
    if tuple(m) != registro.M_KEYS:
        raise AssertionError(f"M fuera de contrato: {tuple(m)}")
    return m


def build_metricas(
    variante: str,
    result: BacktestResult,
    base: pd.DataFrame,
    events: pd.Series,
    cost: CostSpec,
    candle: pd.Timedelta,
    cpi: pd.Series | None = None,
) -> dict:
    """`metricas` de una corrida (ver el docstring del modulo), ya en la forma del JSON."""
    trades = result.trades
    index = pd.DatetimeIndex(result.equity.index)
    window = base.loc[index]
    opens = window["open"].to_numpy(dtype=np.float64)
    closes = window["close"].to_numpy(dtype=np.float64)
    hours = candle / pd.Timedelta(hours=1)
    common = (trades, index, opens, closes, events, cost, hours)
    long_only = variante == "long"
    out = {
        "total": _m(*common, side=None, with_funding=True, equity=result.equity, cpi=cpi),
        "long": _m(*common, side="long", with_funding=True, equity=None, cpi=cpi),
        "short": None if long_only else _m(*common, side="short", with_funding=True, equity=None, cpi=cpi),
        "long_sin_funding": _m(
            *common,
            side="long",
            with_funding=False,
            equity=equity_curve(index, trades, cost, EXPOSURE, with_funding=False) if long_only else None,
            cpi=cpi,
        ),
    }
    return registro.json_safe(out)


def run_one(
    run: Run,
    dfs: dict[str, pd.DataFrame],
    funding: pd.Series,
    cost: CostSpec,
    cpi: pd.Series | None = None,
) -> RunOutcome:
    """
    Corre `run` sobre marcos ya cargados.

    dfs     : {timeframe: OHLCV con DatetimeIndex UTC por apertura}, con todos
              los timeframes del arbol y el warmup por delante. No se modifican
              (el motor agrega columnas a copias).
    funding : tasas (fraccion, positiva = paga el largo) indexadas por su
              timestamp real, en UTC; vacia (con DatetimeIndex) solo si
              `run.serie_funding` es None. Es la unica serie de eventos de la
              corrida: la usan el motor y el exceso de timing.
    cost    : costo por lado.
    cpi     : nivel del IPC indexado por disponibilidad (el de
              `benchmarks.load_cpi`), para `cagr_real`. None: `cagr_real` va
              null. Si no tiene valor publicado en la primera vela del equity,
              tambien va null y la corrida sigue (lo anota `execute`).

    Con `run.trade_start` None (crossval), el inicio sale de
    `resolve_trade_start`. `ValueError` si el funding no cumple 1.3, faltan
    timeframes o la base no alcanza el warmup; `Anomalia` si el motor cuenta
    `conflicts > 0`.
    """
    strategy = resolve(run.spec)
    if strategy.base_tf != run.base_tf:
        raise ValueError(f"{run.spec.strategy_id}: base_tf {strategy.base_tf} != {run.base_tf} del Run")
    missing = sorted(set(strategy.warmup_reqs) - set(dfs))
    if missing:
        raise ValueError(f"{run.spec.strategy_id}: faltan los timeframes {missing} en los marcos")
    trade_start = resolve_trade_start(run, dfs)
    events = _check_funding(run, funding, trade_start)
    _, fin = run.ventana
    frames = {tf: df.copy(deep=False) for tf, df in dfs.items()}
    result = run_backtest(strategy, frames, cost, exposure=EXPOSURE, trade_start=trade_start, funding=events)
    if result.conflicts > 0:
        raise Anomalia(
            f"{run.spec.strategy_id}: conflicts={result.conflicts} (entradas de los dos lados en la misma "
            f"vela). Imposible por construccion en las familias del pre-registro: el runner frena (M7)",
            result,
        )
    if len(result.equity) == 0:
        raise ValueError(f"{run.spec.strategy_id}: ninguna vela desde trade_start {trade_start}")
    candle = pd.Timedelta(milliseconds=timeframe_ms(run.base_tf))
    applied = len(funding_events_in(events, trade_start, fin))
    metricas = build_metricas(run.variante, result, frames[run.base_tf], events, cost, candle, cpi)
    return RunOutcome(result=result, metricas=metricas, eventos_funding=applied)


# ---------------------------------------------------------------------------
# Cargar, solo por el sello
# ---------------------------------------------------------------------------


def _ms(ts: pd.Timestamp) -> int:
    return int(pd.Timestamp(ts).value // 1_000_000)


def split_series(name: str) -> tuple[str, str]:
    """'<venue o source>:<SYMBOL>' -> (venue o source, symbol)."""
    source, sep, symbol = name.partition(":")
    if not sep or not symbol or source not in _MARKET_SOURCES | _EXTERNAL_SOURCES:
        raise ValueError(f"serie {name!r}: se espera '<venue>:<SYMBOL>' o '<source>:<symbol>'")
    return source, symbol


def _scaled(column: pd.Series) -> np.ndarray:
    """Enteros escalados (1e-8; Int64 nullable incluido) -> float, con NaN donde falta."""
    return column.astype("Float64").to_numpy(dtype=np.float64, na_value=np.nan) / SCALE


@dataclass
class Loaded:
    """Lo cargado para un grupo de corridas: marcos, huecos de 1m (None en externas) y funding."""

    frames: dict[str, pd.DataFrame]
    gaps: list | None
    funding: pd.Series


class Loader:
    """
    Cargas selladas. Abre cada base al usarla por primera vez, siempre en solo
    lectura y atada al holdout. Nada de cache entre cargas: cada una se libera
    cuando termina su grupo.
    """

    def __init__(self, market_path: Path, external_path: Path, holdout: Holdout) -> None:
        self.market_path = Path(market_path)
        self.external_path = Path(external_path)
        self.holdout = holdout
        self._market: SealedDB | None = None
        self._external: SealedDB | None = None

    @property
    def cutoff_ms(self) -> int:
        return self.holdout.cutoff_ms

    def market(self) -> SealedDB:
        if self._market is None:
            self._market = open_sealed(self.market_path, kind="market", holdout=self.holdout)
        return self._market

    def external(self) -> SealedDB:
        if self._external is None:
            self._external = open_sealed(self.external_path, kind="external", holdout=self.holdout)
        return self._external

    def close(self) -> None:
        for db in (self._market, self._external):
            if db is not None:
                db.close()
        self._market = self._external = None

    # --- Corridas ---

    def load(self, run: Run, timeframes: Sequence[str]) -> Loaded:
        """Marcos, huecos y funding de `run` sobre `run.ventana` ([inicio, fin))."""
        inicio, fin = run.ventana
        source, symbol = split_series(run.serie_precio)
        if source in _MARKET_SOURCES:
            cache = load_frames_sealed(
                self.market(), source, symbol, timeframes, _ms(inicio), _ms(fin), on_gap=run.on_gap
            )
            frames, gaps = cache.frames(timeframes), list(cache.gaps)
            del cache  # la base de 1m no hace falta mas: solo los timeframes pedidos
        else:
            if set(timeframes) != {"1d"}:
                raise ValueError(f"{run.serie_precio}: una serie externa es diaria; se piden {timeframes}")
            frames, gaps = {"1d": self.external_candles(source, symbol, inicio, fin)}, None
        return Loaded(frames=frames, gaps=gaps, funding=self.funding(run.serie_funding, inicio, fin))

    def funding(self, serie: str | None, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
        """Tasas como fraccion (rate / 1e8), indexadas por su timestamp real; vacia si `serie` es None."""
        if serie is None:
            return pd.Series([], index=pd.DatetimeIndex([], tz="UTC"), dtype=np.float64, name="rate")
        venue, symbol = split_series(serie)
        df = read_funding_sealed(self.market(), venue, symbol, _ms(start), _ms(end))
        return pd.Series(_scaled(df["rate"]), index=df.index, dtype=np.float64, name="rate")

    def external_daily(self, source: str, symbol: str, start_ms: int = 0, end_ms: int | None = None):
        """
        Barras de external.db DISPONIBLES en [start_ms, end_ms) (por defecto,
        hasta el corte), indexadas por disponibilidad, con open/high/low/close en
        float (NaN donde la fuente no da el dato) y `attrs["kind"]`.
        """
        end_ms = self.cutoff_ms if end_ms is None else end_ms
        df = read_daily_sealed(self.external(), source, symbol, start_ms, end_ms)
        out = pd.DataFrame(
            {col: _scaled(df[col]) for col in ("open", "high", "low", "close")},
            index=df.index,
        )
        out["date"] = df["date"]
        out.attrs.update(df.attrs)
        return out

    def external_candles(
        self, source: str, symbol: str, inicio: pd.Timestamp, fin: pd.Timestamp
    ) -> pd.DataFrame:
        """
        Velas diarias para el motor desde una serie externa (1.5). Se cargan las
        barras disponibles en [inicio, fin) por el sello, y cada una es la vela
        del dia que dice la fuente (etiqueta = fecha de la fuente, cierra al dia
        siguiente a las 00:00 UTC, que con `fin <= corte` queda antes del corte).
        Las de FRED solo traen cierre: O = H = L = C. Una de Stooq sin apertura,
        maximo o minimo es error (no se inventa). Solo series `kind: price`.
        """
        raw = self.external_daily(source, symbol, _ms(inicio), _ms(fin))
        if raw.attrs.get("kind") != "price":
            raise ValueError(
                f"{source}:{symbol}: kind {raw.attrs.get('kind')!r}; una corrida necesita precios"
            )
        close = raw["close"].to_numpy()
        if source == "fred":
            ohlc = {"open": close, "high": close, "low": close, "close": close}
        else:
            ohlc = {col: raw[col].to_numpy() for col in ("open", "high", "low", "close")}
            missing = int(sum(np.isnan(v).sum() for v in ohlc.values()))
            if missing:
                raise ValueError(f"{source}:{symbol}: {missing} valores OHLC faltantes; no se inventan")
        labels = pd.DatetimeIndex(raw["date"], name="ts").tz_convert("UTC")
        frame = pd.DataFrame(ohlc, index=labels, dtype=np.float64)
        frame = frame[frame.index >= inicio]
        if not (frame.index.is_unique and frame.index.is_monotonic_increasing):
            raise ValueError(f"{source}:{symbol}: fechas repetidas o desordenadas")
        if len(frame) and frame.index[-1] + _DAY > fin:  # el sello ya lo garantiza; que se vea si no
            raise ValueError(f"{source}:{symbol}: la vela {frame.index[-1]} cierra despues de {fin}")
        return frame

    # --- Benchmarks ---

    def market_daily(self, venue: str, symbol: str) -> pd.DataFrame:
        """
        Velas 1d de toda la historia pre-corte de una serie de market.db, con
        `on_gap="allow"` (1.5: series diarias de spot de los benchmarks). Se
        carga por años (bordes a medianoche UTC, que alinean el bucket diario:
        cada dia queda entero en un tramo) para no tener toda la base de 1m en
        memoria a la vez.
        """
        cutoff = self.cutoff_ms
        year_ms = 365 * DAY_MS
        parts = []
        start = 0
        while start < cutoff:
            end = min(start + year_ms, cutoff)
            cache = load_frames_sealed(self.market(), venue, symbol, ["1d"], start, end, on_gap="allow")
            daily = cache.get("1d")
            del cache
            if len(daily):
                parts.append(daily)
            start = end
            gc.collect()
        if not parts:
            raise ValueError(f"{venue}:{symbol}: no hay velas antes del corte en {self.market_path}")
        frame = pd.concat(parts)
        if not (frame.index.is_unique and frame.index.is_monotonic_increasing):
            raise ValueError(f"{venue}:{symbol}: velas diarias repetidas al juntar los tramos")
        return frame


# ---------------------------------------------------------------------------
# Ejecutar y registrar
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Job:
    """Una corrida a ejecutar, con lo que va al registro ademas del Run."""

    run: Run
    cost: CostSpec
    etapa: str
    params: dict
    nota: str | None = None
    solo_total: bool = False  # benchmark "solo_filtro": metricas = {"total": M}


def _costo(cost: CostSpec) -> dict:
    return {"fee_pct": cost.fee_pct, "slippage_pct": cost.slippage_pct, "per_side": cost.per_side}


def _join(*notes: str | None) -> str | None:
    kept = [n for n in notes if n]
    return "; ".join(kept) if kept else None


def start_fields(
    job: Job, prereg: Preregistro, user_nota: str | None, trade_start: pd.Timestamp | None
) -> dict:
    """Campos de la linea de inicio. `trade_start`: el resuelto (`resolve_trade_start`)."""
    run = job.run
    auto = None
    if run.instrumento in prereg.no_funding:
        auto = (
            f"funding vacio: {run.instrumento} esta en no_funding (sin perpetuo antes del corte, 1.3 y 1.5)"
        )
    return {
        "etapa": job.etapa,
        "familia": run.familia,
        "variante": run.variante,
        "params": job.params,
        "instrumento": run.instrumento,
        "serie_precio": run.serie_precio,
        "serie_funding": run.serie_funding,
        "tf": run.base_tf,
        "ventana": list(run.ventana),
        "trade_start": trade_start,
        "on_gap": run.on_gap,
        "costo": _costo(job.cost),
        "exposure": EXPOSURE,
        "cuenta_en_N": job.etapa in COUNTS_IN_N,
        "nota": _join(job.nota, auto, user_nota),
    }


def gap_fields(run: Run, loaded: Loaded, trades: list[dict], trade_start: pd.Timestamp) -> dict:
    """
    velas_incompletas: velas base desde `trade_start` (el resuelto) con
    `n_base` menor que el de una vela completa. trades_junto_a_hueco: trades
    cuyo tramo, de la apertura de la vela de entrada a la hora del fill de
    salida, queda a menos de 3 velas base de un hueco de 1m. Null en las series
    externas (no pasan por la deteccion de huecos de 1m).
    """
    if loaded.gaps is None:
        return {"velas_incompletas": None, "trades_junto_a_hueco": None}
    base = loaded.frames[run.base_tf]
    full = timeframe_ms(run.base_tf) // BASE_STEP_MS
    in_window = base.index >= trade_start
    incomplete = int(((base["n_base"].to_numpy() < full) & in_window).sum())
    candle = pd.Timedelta(milliseconds=timeframe_ms(run.base_tf))
    reach = GAP_NEIGHBORHOOD_CANDLES * candle
    holes = [
        (pd.Timestamp(g.start_ms, unit="ms", tz="UTC"), pd.Timestamp(g.end_ms, unit="ms", tz="UTC"))
        for g in loaded.gaps
    ]
    near = 0
    for t in trades:
        t0, t1 = t["entry_time"], exit_fill_time(t, candle)
        if any(g0 - t1 < reach and t0 - g1 < reach for g0, g1 in holes):
            near += 1
    return {"velas_incompletas": incomplete, "trades_junto_a_hueco": near}


def _load_key(run: Run) -> tuple:
    timeframes = tuple(sorted(resolve(run.spec).warmup_reqs))
    return (run.serie_precio, run.serie_funding, run.ventana, timeframes, run.on_gap)


def execute(
    jobs: Sequence[Job],
    prereg: Preregistro,
    loader: Loader,
    reg: registro.Registro,
    *,
    cpi: pd.Series | None,
    user_nota: str | None = None,
    out=sys.stdout,
) -> int:
    """
    Corre y registra `jobs`, agrupados por carga (una carga por serie y
    ventana, liberada al terminar su grupo). Una corrida que falla deja su
    linea de fin con el error y frena todo (se propaga). Devuelve cuantas corrio.
    `cpi`: el IPC de `benchmarks.load_cpi`, el mismo para todas (None:
    `cagr_real` null). Una corrida cuyo equity empieza antes del primer IPC
    publicado lo anota en la nota de su linea de fin y sigue.
    """
    for job in jobs:
        if (job.run.instrumento in prereg.no_funding) != (job.run.serie_funding is None):
            raise ValueError(f"{job.run.instrumento}: no_funding y serie_funding no coinciden")
    groups: dict[tuple, list[Job]] = {}
    for job in jobs:
        groups.setdefault(_load_key(job.run), []).append(job)
    done = 0
    for key, group in groups.items():
        serie, _, ventana, timeframes, _ = key
        print(f"carga {serie} {timeframes} [{ventana[0]}, {ventana[1]}): {len(group)} corridas", file=out)
        loaded = loader.load(group[0].run, timeframes)
        for job in group:
            run = job.run
            try:
                trade_start = resolve_trade_start(run, loaded.frames)
            except ValueError:
                trade_start = None  # run_one levanta el mismo error y queda en la linea de fin
            fields = start_fields(job, prereg, user_nota, trade_start)
            run_id = reg.inicio(**fields)
            try:
                outcome = run_one(run, loaded.frames, loaded.funding, job.cost, cpi)
            except BaseException as e:
                failed = getattr(e, "result", None)
                extra = {}
                if failed is not None:
                    extra = {
                        "conflicts": failed.conflicts,
                        "trades_hash": trades_hash(failed.trades),
                        "ruined_at": failed.ruined_at,
                    }
                error = _join(fields["nota"], f"ERROR: {type(e).__name__}: {e}")
                reg.fin(run_id, **{**fields, **extra, "nota": error})
                raise
            result = outcome.result
            metricas = {"total": outcome.metricas["total"]} if job.solo_total else outcome.metricas
            sin_ipc = None if cpi is None else benchmarks.cpi_gap(result.equity, cpi)
            reg.fin(
                run_id,
                trades=result.trades,
                **{**fields, "nota": _join(fields["nota"], sin_ipc)},
                **gap_fields(run, loaded, result.trades, trade_start),
                trades_hash=trades_hash(result.trades),
                eventos_funding=outcome.eventos_funding,
                conflicts=result.conflicts,
                ruined_at=result.ruined_at,
                metricas=metricas,
            )
            done += 1
            total = outcome.metricas["total"]
            print(
                f"  {run_id} {run.spec.strategy_id}: trades={total['n']} timing={total['timing_excess']} "
                f"funding={outcome.eventos_funding}",
                file=out,
            )
        del loaded
        gc.collect()
    return done


# ---------------------------------------------------------------------------
# Etapas
# ---------------------------------------------------------------------------


def load_centros(path: Path, prereg: Preregistro) -> dict[tuple[str, str], tuple | None]:
    """
    `centros.json` (extension de 2.1): {"H2/long": [30, 25, 0.08] o null}. Las
    listas internas (la terna del MACD) vuelven a ser tuplas. No valida que la
    celda sea de la grilla: eso lo hace `Preregistro.runs`.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{path}: se espera un objeto no vacio {{'H2/long': [..] o null}}")
    out: dict[tuple[str, str], tuple | None] = {}
    for key, cell in data.items():
        familia, sep, variante = str(key).partition("/")
        if not sep or familia not in prereg.families or variante not in ("long", "both"):
            raise ValueError(f"{path}: clave {key!r}; se espera '<familia>/<variante>' (H1..H7, long o both)")
        if cell is not None and not isinstance(cell, list):
            raise ValueError(f"{path}: {key}: una celda es una lista de valores o null, no {cell!r}")
        out[(familia, variante)] = (
            None if cell is None else tuple(tuple(v) if isinstance(v, list) else v for v in cell)
        )
    return out


def _with_center(centros: Mapping, familias: set[str]) -> dict[tuple[str, str], tuple]:
    chosen = {k: c for k, c in centros.items() if c is not None and k[0] in familias}
    if not chosen:
        raise ValueError("ninguna variante con centro en --centros (para las familias pedidas)")
    return chosen


def build_jobs(etapa: str, prereg: Preregistro, centros: Mapping | None, familias: set[str]) -> list[Job]:
    """Las corridas de una etapa, desde el pre-registro. `ValueError` si la etapa no tiene ventanas."""

    def jobs(runs: list[Run], cost: CostSpec, etapa_registro: str) -> list[Job]:
        return [Job(r, cost, etapa_registro, dict(r.params)) for r in runs if r.familia in familias]

    if etapa == "descubrimiento":
        if centros is not None:
            raise ValueError("descubrimiento corre toda la grilla: no lleva --centros")
        return jobs(prereg.runs("descubrimiento"), prereg.cost, etapa)
    if centros is None:
        raise ValueError(f"{etapa} necesita --centros")
    chosen = _with_center(centros, familias)
    if etapa == "sensibilidad":
        prereg.runs(
            "verificacion", {k: [c] for k, c in chosen.items()}
        )  # valida que cada centro sea de la grilla
        runs = [r for r in prereg.runs("descubrimiento") if chosen.get((r.familia, r.variante)) == r.cell]
        return jobs(runs, prereg.cost_sensitivity, etapa)
    if etapa == "verificacion":
        cells = {k: [c, *neighbors(prereg.grid(k[0]), c)] for k, c in chosen.items()}
        return jobs(prereg.runs("verificacion", cells), prereg.cost, etapa)
    if etapa == "chicas":
        return jobs(prereg.runs("chicas", {k: [c] for k, c in chosen.items()}), prereg.cost, etapa)
    if etapa == "crossval":
        cells = {k: [c] for k, c in chosen.items() if k[0] == CROSSVAL_FAMILY}
        if not cells:
            raise ValueError(f"crossval: --centros no trae ninguna variante de {CROSSVAL_FAMILY} con centro")
        return jobs(prereg.runs("crossval", cells), prereg.cost, etapa)
    raise ValueError(f"etapa desconocida {etapa!r}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

ETAPAS_CLI: Final = ("benchmark", "descubrimiento", "sensibilidad", "verificacion", "chicas", "crossval")


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.py", description="Runner del exploratorio (paso 11a).")
    p.add_argument("etapa", choices=ETAPAS_CLI)
    p.add_argument("--centros", type=Path, help="centros.json: {'H2/long': [..] o null}")
    p.add_argument("--solo-filtro", action="store_true", help="benchmark: 'solo el filtro' de H3 y H4 (14b)")
    p.add_argument(
        "--familia", action="append", choices=("H1", "H2", "H3", "H4", "H5", "H6", "H7"), help="repetible"
    )
    p.add_argument("--market-db", type=Path, default=DEFAULT_MARKET_DB)
    p.add_argument("--external-db", type=Path, default=DEFAULT_EXTERNAL_DB)
    p.add_argument("--preregistro", type=Path, default=DEFAULT_PREREGISTRO)
    p.add_argument("--registro", type=Path, default=registro.DEFAULT_REGISTRO)
    p.add_argument("--nota", help="se agrega a la nota de cada linea (p. ej. el motivo de una repeticion)")
    p.add_argument("--prueba", action="store_true", help="bases sinteticas: otro pre-registro y registro")
    return p


def _preconditions(args: argparse.Namespace) -> str:
    """Modo, arbol limpio y config igual a HEAD (seccion 3). Devuelve el commit."""
    if args.prueba:
        for db in (args.market_db, args.external_db):
            if _inside(db, REPO / "data"):
                raise registro.Rechazo(f"--prueba no corre sobre {db}: esta dentro de data/ del repo")
        if _inside(args.registro, REPO):
            raise registro.Rechazo(
                f"--prueba no escribe en {args.registro}: el registro de prueba va fuera del repo"
            )
    else:
        if args.preregistro.resolve() != DEFAULT_PREREGISTRO.resolve():
            raise registro.Rechazo("sin --prueba el pre-registro es el versionado (config/research/)")
        if args.registro.resolve() != registro.DEFAULT_REGISTRO.resolve():
            raise registro.Rechazo(f"sin --prueba el registro es el versionado ({registro.REGISTRO_REL})")
    registro.check_clean_tree(REPO)
    registro.check_matches_head([HOLDOUT_REL, PREREGISTRO_REL], REPO)
    return registro.head_commit(REPO)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        commit = _preconditions(args)
        prereg = load_preregistro(args.preregistro)
        holdout = load_holdout(HOLDOUT_PATH)
        familias = set(args.familia or prereg.families)
        centros = None if args.centros is None else load_centros(args.centros, prereg)
        if args.etapa == "benchmark":
            if args.solo_filtro:
                if centros is None:
                    raise ValueError("benchmark --solo-filtro necesita --centros")
                filtro = benchmarks.solo_filtro_runs(prereg, _with_center(centros, familias))
                jobs = [
                    Job(run, prereg.cost, "benchmark", params, nota, solo_total=True)
                    for run, params, nota in filtro
                ]
            else:
                if centros is not None:
                    raise ValueError("los benchmarks fijos no llevan --centros (solo --solo-filtro)")
                jobs = None
                windows = benchmarks.windows(prereg, familias)
        else:
            if args.solo_filtro:
                raise ValueError("--solo-filtro es de la etapa benchmark")
            jobs = build_jobs(args.etapa, prereg, centros, familias)
    except (registro.Rechazo, ValueError, FileNotFoundError) as e:
        print(f"run.py: {args.etapa}: {e}", file=sys.stderr)
        return 2

    reg = registro.Registro(args.registro, commit=commit)
    loader = Loader(args.market_db, args.external_db, holdout)
    try:
        cpi = benchmarks.load_cpi(loader)  # una vez: el mismo IPC para toda corrida y todo benchmark
        print(f"IPC {':'.join(benchmarks.IPC)}: {len(cpi)} valores, disponible desde {cpi.index[0]}")
        if jobs is None:
            n = benchmarks.run_fixed(windows, prereg, loader, reg, cpi=cpi, user_nota=args.nota)
        else:
            n = execute(jobs, prereg, loader, reg, cpi=cpi, user_nota=args.nota)
    except Anomalia as e:
        print(f"run.py: ANOMALIA: {e}", file=sys.stderr)
        return 1
    finally:
        loader.close()
    print(f"{args.etapa}: {n} lineas de fin escritas en {args.registro} (commit {commit[:12]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
