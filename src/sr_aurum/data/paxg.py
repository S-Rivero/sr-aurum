"""
Mediciones de PAXG (F1.11, F1.12). Medicion, no research: ningun numero de
aca elige parametros ni decide que se opera.

Funciones puras sobre frames; `paxg_report` arma el informe en markdown y el
CLI (`paxg-report`) lo escribe.

- `premium_vs_gold`: premio de PAXGUSDT contra el oro spot, solo en dias con
  los dos. PAXG cotiza 24/7 y el oro 24/5: el sabado y el domingo no hay oro
  y esos dias NO existen en la salida. Nada de `ffill`.
- `pair_comparison`: liquidez de PAXGUSDT contra PAXGUSDC por dia.
- `effective_spread`: spread EFECTIVO por hora desde `aggTrades` (los klines
  no traen spread y Data Vision no publica `bookTicker` de spot). El
  muestreo en vivo de `bookTicker` esta fuera de alcance.
- `weekend_profile`: ventana fija en UTC, viernes 21:00 a domingo 22:00, sin
  DST: se usa el `DatetimeIndex` UTC del frame; cualquier `tz_convert` es un
  error (seccion 10 del diseño, error 13).

Disponibilidad (invariante 1, aunque sea medicion): el oro de `read_daily`
esta indexado por disponibilidad (`fecha + publication_lag_days`) y trae la
fecha de la fuente en `date`. Las comparaciones contemporaneas (el cierre del
oro del dia `d` contra PAXG del dia `d`) se aparean por esa fecha, que es lo
que significa "premio del dia `d`", y cada fila lleva `available_at`: el
primer instante en que TODOS sus insumos existen. Quien use una fila para
decidir no la puede usar antes.

Floats: `read_candles` ya entrega PAXG en float. El oro (`read_daily`) y los
`aggTrades` (`parse_agg_trades`) llegan como enteros escalados (1e-8); se
dividen por `SCALE` en dos lugares nombrados: `_gold_prices` y el final de
`effective_spread`. Las diferencias de precio del spread se acumulan en
enteros y se dividen una sola vez.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from sr_aurum.data.candles import SCALE, read_candles, series_bounds
from sr_aurum.data.download import DumpRef, dump_path, local_checksum_state, parse_agg_trades
from sr_aurum.data.external import read_daily
from sr_aurum.data.resample import resample
from sr_aurum.data.timeframes import BASE_STEP_MS, DAY_MS, fmt_ms

HOUR_MS: Final = 3_600_000
HOUR_US: Final = HOUR_MS * 1000  # aggTrades llega en µs (`parse_agg_trades`)
MINUTES_PER_DAY: Final = DAY_MS // BASE_STEP_MS

VENUE: Final = "spot"
PAXG_USDT: Final = "PAXGUSDT"
PAXG_USDC: Final = "PAXGUSDC"
GOLD: Final = ("stooq", "XAUUSD")  # role gold_validation en config/data/external.yaml

# Ventana del fin de semana, fija en UTC (D: seccion 8, DST del oro). El cierre
# del viernes del oro cae entre 20:00 y 22:00 UTC segun la epoca y la reapertura
# del domingo entre 21:00 y 23:00: la ventana es generosa a proposito.
WEEKEND_START: Final = pd.Timedelta(hours=21)  # desde la medianoche UTC del viernes
WEEKEND_END: Final = pd.Timedelta(days=2, hours=22)  # domingo 22:00 UTC
WEEK_START: Final = pd.Timedelta(days=-5, hours=22)  # domingo anterior 22:00 UTC

SPREAD_METHOD: Final = (
    "efectivo, desde aggTrades: alternancia comprador/vendedor (isBuyerMaker), ventanas de 1 h UTC"
)


# ---------------------------------------------------------------------------
# Validacion de entradas y bordes de conversion
# ---------------------------------------------------------------------------


def _check_utc_index(df: pd.DataFrame, what: str) -> None:
    idx = df.index
    if not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or str(idx.tz) != "UTC":
        raise ValueError(f"{what}: se necesita DatetimeIndex en UTC (sin conversion a hora local)")
    if not idx.is_monotonic_increasing or not idx.is_unique:
        raise ValueError(f"{what}: el indice tiene que ser creciente y sin duplicados")


def _gold_prices(gold_daily: pd.DataFrame) -> pd.DataFrame:
    """
    Borde de conversion del oro: de `read_daily` (enteros escalados, indice
    `available_at`) a float por `SCALE`, indexado por la fecha de la fuente.

    Devuelve `open` y `close` float (`open` NaN si la fuente no lo trae) y
    `available_at`, que se conserva para que nadie use la fila antes.
    """
    missing = [c for c in ("date", "open", "close") if c not in gold_daily.columns]
    if missing:
        raise ValueError(f"oro: faltan columnas {missing}; se espera el frame de read_daily")
    kind = gold_daily.attrs.get("kind")
    if kind is not None and kind != "price":
        raise ValueError(f"oro: la serie es de kind {kind!r}, no un precio")
    _check_utc_index(gold_daily, "oro")
    dates = pd.DatetimeIndex(gold_daily["date"], name="date")
    if not dates.is_unique:
        raise ValueError("oro: fechas de la fuente duplicadas")
    return pd.DataFrame(
        {
            "open": gold_daily["open"].astype("Float64").to_numpy(dtype=float, na_value=np.nan) / SCALE,
            "close": gold_daily["close"].to_numpy(dtype=np.int64) / SCALE,
            "available_at": gold_daily.index,
        },
        index=dates,
    )


# ---------------------------------------------------------------------------
# Premio contra el oro (F1.11)
# ---------------------------------------------------------------------------


def premium_vs_gold(paxg_daily: pd.DataFrame, gold_daily: pd.DataFrame) -> pd.DataFrame:
    """
    Premio de PAXG contra el oro spot, por dia: `paxg_close`, `gold_close`,
    `premium_pct` (`paxg / oro - 1`, en %) y `available_at`.

    `paxg_daily`: velas 1d etiquetadas por apertura (00:00 UTC), como las da
    `resample(read_candles(...), "1d")`; su cierre es el de las 24:00 UTC.
    `gold_daily`: el frame de `read_daily` (indice por disponibilidad, fecha
    de la fuente en `date`).

    Solo dias con los dos: inner join por fecha. Un dia sin oro (fin de
    semana, feriado) no existe en la salida; jamas se compara contra el oro
    del viernes. El cierre del oro (20:00 a 22:00 UTC) y el de la vela diaria
    de PAXG (24:00 UTC) no son simultaneos: el informe lo declara.

    `available_at` = max(cierre de la vela de PAXG, disponibilidad del oro).
    """
    _check_utc_index(paxg_daily, "PAXG diario")
    if (paxg_daily.index != paxg_daily.index.normalize()).any():
        raise ValueError("PAXG diario: el indice tiene que ser la apertura del dia (00:00 UTC)")
    gold = _gold_prices(gold_daily)
    paxg = pd.DataFrame({"paxg_close": paxg_daily["close"].astype(float)}, index=paxg_daily.index)
    out = paxg.join(gold[["close", "available_at"]], how="inner").rename(columns={"close": "gold_close"})
    out.index.name = "date"
    out["premium_pct"] = (out["paxg_close"] / out["gold_close"] - 1.0) * 100.0
    paxg_closed_at = pd.Series(out.index + pd.Timedelta(days=1), index=out.index)
    gold_at = out["available_at"]
    out["available_at"] = gold_at.where(gold_at > paxg_closed_at, paxg_closed_at)
    return out[["paxg_close", "gold_close", "premium_pct", "available_at"]]


# ---------------------------------------------------------------------------
# PAXGUSDT contra PAXGUSDC (F1.11)
# ---------------------------------------------------------------------------

_PAIR_STATS: Final = ("quote_volume", "trades", "zero_volume_min", "missing_min")


def _daily_liquidity(df_1m: pd.DataFrame, what: str) -> pd.DataFrame:
    if df_1m.empty:
        return pd.DataFrame(columns=list(_PAIR_STATS), index=pd.DatetimeIndex([], tz="UTC", name="date"))
    _check_utc_index(df_1m, what)
    day = df_1m.index.floor("D")
    g = df_1m.groupby(day)
    out = pd.DataFrame(
        {
            "quote_volume": g["quote_volume"].sum(),
            "trades": g["trades"].sum(),
            "zero_volume_min": g["volume"].agg(lambda v: int((v == 0).sum())),
            "missing_min": MINUTES_PER_DAY - g["close"].count(),
        }
    )
    out.index.name = "date"
    return out


def pair_comparison(usdt_1m: pd.DataFrame, usdc_1m: pd.DataFrame) -> pd.DataFrame:
    """
    Liquidez por dia UTC de cada par: `<par>_quote_volume`, `<par>_trades`,
    `<par>_zero_volume_min` (velas presentes con volumen 0) y
    `<par>_missing_min` (minutos del dia sin vela: Binance puede omitir los
    minutos sin trades en vez de emitir una vela vacia, seccion 11).

    Un dia en que un par no tiene ninguna vela queda en NaN para ese par, no
    en 0: antes del listado no hay nada que comparar. Si `usdc_1m` esta vacio
    (PAXGUSDC no existe), todas sus columnas son NaN. El primer y el ultimo
    dia de cada serie pueden ser parciales y cuentan sus minutos faltantes.
    """
    a = _daily_liquidity(usdt_1m, PAXG_USDT).add_prefix("usdt_")
    b = _daily_liquidity(usdc_1m, PAXG_USDC).add_prefix("usdc_")
    out = a.join(b, how="outer").astype(float)
    out.index.name = "date"
    return out


# ---------------------------------------------------------------------------
# Spread efectivo (F1.11, con la correccion de la seccion 3 del diseño)
# ---------------------------------------------------------------------------


def effective_spread(agg_trades: pd.DataFrame) -> pd.DataFrame:
    """
    Spread efectivo por hora UTC desde `aggTrades` (`parse_agg_trades`).

    `is_buyer_maker = True` es un trade iniciado por el vendedor (pego contra
    el bid); `False`, por el comprador (pego contra el ask). Dentro de cada
    hora, cada par de trades consecutivos de lados distintos da una muestra
    `precio del lado comprador - precio del lado vendedor`. El movimiento del
    precio entre los dos trades entra como ruido de media cero (un cambio
    comprador->vendedor y uno vendedor->comprador lo restan con signos
    opuestos). Es lo que paga un taker de ida y vuelta, no el spread cotizado.

    Columnas: `trades`, `buys`, `sells`, `switches` (muestras), `mean_price`,
    `spread` (en unidades de precio) y `spread_bps` (sobre `mean_price`).
    Una hora sin alternancia queda con `spread` NaN y `switches = 0`.
    Indice: apertura de la hora (`DatetimeIndex` UTC). `attrs["method"]`
    nombra el metodo para el informe.
    """
    missing = [c for c in ("ts_us", "price", "is_buyer_maker") if c not in agg_trades.columns]
    if missing:
        raise ValueError(f"aggTrades: faltan columnas {missing}")
    # Orden de los trades: por tiempo y, a igualdad, por `agg_trade_id`, que
    # crece estrictamente. El tiempo es en µs (`ts_us`): los dumps en ms ya
    # vienen multiplicados por 1000, asi que la hora UTC es la misma.
    order = ["ts_us", "agg_trade_id"] if "agg_trade_id" in agg_trades.columns else ["ts_us"]
    df = agg_trades.sort_values(order, kind="stable")
    ts = df["ts_us"].to_numpy(dtype=np.int64)
    price = df["price"].to_numpy(dtype=np.int64)
    # +1 comprador agresor (paga el ask), -1 vendedor agresor (cobra el bid).
    side = np.where(df["is_buyer_maker"].to_numpy(dtype=bool), -1, 1)
    hour = ts // HOUR_US * HOUR_US

    switch = np.zeros(len(df), dtype=bool)
    sample = np.zeros(len(df), dtype=np.int64)
    if len(df) > 1:
        switch[1:] = (hour[1:] == hour[:-1]) & (side[1:] != side[:-1])
        sample[1:] = (price[1:] - price[:-1]) * side[1:]
    sample = np.where(switch, sample, 0)

    work = pd.DataFrame(
        {
            "hour": hour,
            "price": price,
            "buy": side == 1,
            "sell": side == -1,
            "switch": switch,
            "sample": sample,
        }
    )
    g = work.groupby("hour", sort=True)
    switches = g["switch"].sum().astype("int64")
    sum_samples = g["sample"].sum()  # entero exacto, unidades 1e-8
    sum_price = g["price"].sum()
    trades = g["price"].count().astype("int64")
    # Borde de conversion: una sola division por SCALE.
    mean_price = sum_price.to_numpy(dtype=float) / trades.to_numpy(dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        spread_scaled = np.where(switches > 0, sum_samples / switches.replace(0, 1), np.nan)
    out = pd.DataFrame(
        {
            "trades": trades.to_numpy(),
            "buys": g["buy"].sum().astype("int64").to_numpy(),
            "sells": g["sell"].sum().astype("int64").to_numpy(),
            "switches": switches.to_numpy(),
            "mean_price": mean_price / SCALE,
            "spread": spread_scaled / SCALE,
            "spread_bps": spread_scaled / mean_price * 1e4,
        },
        index=pd.DatetimeIndex(
            pd.to_datetime(switches.index.to_numpy(np.int64), unit="us", utc=True), name="hour"
        ),
    )
    out.attrs["method"] = SPREAD_METHOD
    return out


# ---------------------------------------------------------------------------
# Fin de semana (F1.12)
# ---------------------------------------------------------------------------

_WEEKEND_COLS: Final = (
    "end",
    "paxg_ret_pct",
    "gold_ret_pct",
    "gap_pct",
    "rv_weekend_pct_h",
    "rv_week_pct_h",
    "qvol_weekend_h",
    "qvol_week_h",
    "available_at",
)


def _window_stats(ts: np.ndarray, close: np.ndarray, qvol: np.ndarray, start: int, end: int) -> tuple:
    """
    (precio en `start`, precio en `end`, volatilidad realizada por hora en %,
    volumen quote por hora) de la ventana `[start, end)`.

    El precio en un instante T es el cierre de la ultima vela cerrada a T o
    antes (apertura <= T - 1m): nunca una vela que cierra despues de T.
    """
    i0 = int(np.searchsorted(ts, start - BASE_STEP_MS, side="right")) - 1  # ultima con ts <= start - 1m
    i1 = int(np.searchsorted(ts, end - BASE_STEP_MS, side="right")) - 1
    p0, p1 = close[i0], close[i1]
    hours = (end - start) / HOUR_MS
    path = close[i0 : i1 + 1]  # p0 y los cierres de las velas que cierran dentro de la ventana
    r = np.diff(np.log(path))
    rv = float(np.sqrt(np.sum(r * r) / hours) * 100.0)
    lo = int(np.searchsorted(ts, start, side="left"))
    hi = int(np.searchsorted(ts, end, side="left"))
    return float(p0), float(p1), rv, float(qvol[lo:hi].sum()) / hours


def weekend_profile(paxg_1m: pd.DataFrame, gold_daily: pd.DataFrame) -> pd.DataFrame:
    """
    Un renglon por fin de semana, indexado por el viernes 21:00 UTC:

    - `paxg_ret_pct`: retorno de PAXG de vie 21:00 UTC a dom 22:00 UTC.
    - `gold_ret_pct`: retorno del oro del cierre del viernes a la apertura del
      lunes (la barra del lunes de Stooq abre el domingo a la noche, UTC). NaN
      si falta el viernes o el lunes (feriado): nunca el jueves ni el martes.
    - `gap_pct`: `paxg_ret_pct - gold_ret_pct`.
    - `rv_weekend_pct_h`, `rv_week_pct_h`: volatilidad realizada de los
      log-retornos de 1m, normalizada por hora (`sqrt(sum r^2 / horas)`, en
      %), del fin de semana y de la semana anterior (dom 22:00 a vie 21:00).
    - `qvol_weekend_h`, `qvol_week_h`: volumen quote por hora de las dos.
    - `available_at`: cuando existen todos los insumos (fin de la ventana y
      disponibilidad de la barra del lunes del oro).

    La ventana es fija en UTC sobre el indice del frame, que tiene que estar
    en UTC: no hay DST. Solo entran fines de semana cubiertos por la serie
    (hay vela antes del inicio y la serie llega al final); la semana anterior
    sin cubrir deja sus columnas en NaN.
    """
    _check_utc_index(paxg_1m, "PAXG 1m")
    for c in ("close", "quote_volume"):
        if c not in paxg_1m.columns:
            raise ValueError(f"PAXG 1m: falta la columna {c!r}")
    gold = _gold_prices(gold_daily)
    out_index = pd.DatetimeIndex([], tz="UTC", name="fri_21utc")
    if paxg_1m.empty:
        return pd.DataFrame(columns=list(_WEEKEND_COLS), index=out_index)

    ts = paxg_1m.index.as_unit("ms").asi8
    close = paxg_1m["close"].to_numpy(dtype=float)
    qvol = paxg_1m["quote_volume"].to_numpy(dtype=float)
    first, last = int(ts[0]), int(ts[-1])

    days = pd.date_range(paxg_1m.index[0].floor("D"), paxg_1m.index[-1].floor("D"), freq="D")
    fridays = days[days.dayofweek == 4]
    rows: list[dict] = []
    starts: list[pd.Timestamp] = []
    for fri in fridays:
        start, end, week_start = fri + WEEKEND_START, fri + WEEKEND_END, fri + WEEK_START
        s_ms, e_ms, w_ms = (int(t.value // 1_000_000) for t in (start, end, week_start))
        if first > s_ms - BASE_STEP_MS or last < e_ms - BASE_STEP_MS:
            continue  # la serie no cubre el fin de semana
        p0, p1, rv_we, qv_we = _window_stats(ts, close, qvol, s_ms, e_ms)
        if first <= w_ms - BASE_STEP_MS:
            _, _, rv_wk, qv_wk = _window_stats(ts, close, qvol, w_ms, s_ms)
        else:
            rv_wk = qv_wk = np.nan
        monday = fri + pd.Timedelta(days=3)
        has_gold = fri in gold.index and monday in gold.index
        gold_ret = (gold.at[monday, "open"] / gold.at[fri, "close"] - 1.0) * 100.0 if has_gold else np.nan
        available = max(end, gold.at[monday, "available_at"]) if has_gold else end
        paxg_ret = (p1 / p0 - 1.0) * 100.0
        rows.append(
            {
                "end": end,
                "paxg_ret_pct": paxg_ret,
                "gold_ret_pct": gold_ret,
                "gap_pct": paxg_ret - gold_ret,
                "rv_weekend_pct_h": rv_we,
                "rv_week_pct_h": rv_wk,
                "qvol_weekend_h": qv_we,
                "qvol_week_h": qv_wk,
                "available_at": available,
            }
        )
        starts.append(start)
    if not rows:
        return pd.DataFrame(columns=list(_WEEKEND_COLS), index=out_index)
    return pd.DataFrame(rows, index=pd.DatetimeIndex(starts, name="fri_21utc"))[list(_WEEKEND_COLS)]


# ---------------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------------


def _stats_row(name: str, s: pd.Series, fmt: str = "{:.3f}") -> str:
    s = s.dropna().astype(float)
    if s.empty:
        return f"| {name} | 0 | - | - | - | - | - | - |"
    q = s.quantile([0.05, 0.5, 0.95])
    vals = [s.mean(), q[0.5], q[0.05], q[0.95], s.min(), s.max()]
    return f"| {name} | {len(s)} | " + " | ".join(fmt.format(v) for v in vals) + " |"


_STATS_HEADER: Final = (
    "| Medida | n | media | mediana | p5 | p95 | min | max |",
    "|---|---|---|---|---|---|---|---|",
)


def _load_1m(conn: sqlite3.Connection, symbol: str) -> pd.DataFrame:
    bounds = series_bounds(conn, VENUE, symbol)
    if bounds is None:
        return read_candles(conn, VENUE, symbol, 0, 0)
    return read_candles(conn, VENUE, symbol, bounds[0], bounds[1] + BASE_STEP_MS)


def _series_line(name: str, df: pd.DataFrame) -> str:
    if df.empty:
        return f"- {name} 1m: sin velas en market.db."
    first = int(df.index[0].value // 1_000_000)
    last = int(df.index[-1].value // 1_000_000)
    return f"- {name} 1m: {len(df)} velas, {fmt_ms(first)} a {fmt_ms(last)} (UTC)."


def _load_gold(external_conn: sqlite3.Connection, usdt: pd.DataFrame) -> pd.DataFrame | None:
    if usdt.empty:
        return None
    start = int(usdt.index[0].value // 1_000_000) - 7 * DAY_MS
    end = int(usdt.index[-1].value // 1_000_000) + 14 * DAY_MS
    try:
        return read_daily(external_conn, *GOLD, start, end)
    except KeyError:
        return None


class AggTradesOverlap(ValueError):
    """
    Dos dumps de `aggTrades` contienen los mismos trades (un mensual y los
    diarios de ese mes, o una copia del mismo archivo con otro nombre).
    Contar los dos duplicaria horas e inflaria el spread en silencio.
    """


# Nombre de un dump de aggTrades de PAXGUSDT (`DumpRef.filename`, mensual o
# diario). Un zip con otro nombre (una copia a mano, el "(1)" del navegador) no
# entra al informe: se lista como ignorado (A8 del security-reviewer v0.1).
_AGG_NAME_RE: Final = re.compile(rf"{PAXG_USDT}-aggTrades-\d{{4}}-\d{{2}}(?:-\d{{2}})?\.zip")
_AGG_NAME_PATTERN: Final = f"{PAXG_USDT}-aggTrades-AAAA-MM[-DD].zip"


def _agg_trades_dir(raw_dir: Path) -> Path:
    # El layout es el de dump_path (D10); se deriva de ahi para no duplicarlo.
    ref = DumpRef(VENUE, PAXG_USDT, "aggTrades", None, "2020-01", "monthly")
    return dump_path(ref, raw_dir).parent


def _hourly_spread_by_file(zips: list[Path]) -> list[pd.DataFrame]:
    """
    `effective_spread` de cada zip, despues de verificar que ningun par de
    archivos comparte trades. `agg_trade_id` es creciente por simbolo, asi que
    dos dumps de periodos distintos tienen rangos de ids disjuntos; un rango
    que se pisa con otro es el mismo periodo contado dos veces, se llame como
    se llame el archivo. No se elige uno: se falla nombrando los dos.
    """
    hourly: list[pd.DataFrame] = []
    ranges: list[tuple[int, int, str]] = []
    for z in zips:
        trades = parse_agg_trades(z)
        if not trades.empty:
            ids = trades["agg_trade_id"]
            ranges.append((int(ids.min()), int(ids.max()), z.name))
        hourly.append(effective_spread(trades))
    ranges.sort()
    pairs: list[str] = []
    for i, (lo, hi, name) in enumerate(ranges):
        for lo2, hi2, name2 in ranges[i + 1 :]:
            if lo2 > hi:
                break
            pairs.append(f"{name} (ids {lo} a {hi}) y {name2} (ids {lo2} a {hi2})")
    if pairs:
        raise AggTradesOverlap(
            "aggTrades superpuestos: el mismo periodo se contaria dos veces. Dejar uno solo de cada "
            "par en la carpeta: " + "; ".join(pairs)
        )
    return hourly


def _spread_section(raw_dir: Path) -> list[str]:
    folder = _agg_trades_dir(raw_dir)
    found = sorted(folder.glob("*.zip")) if folder.is_dir() else []
    zips = [z for z in found if _AGG_NAME_RE.fullmatch(z.name)]
    ignored = [z.name for z in found if not _AGG_NAME_RE.fullmatch(z.name)]
    lines = ["## Spread de PAXGUSDT", "", f"Metodo: {SPREAD_METHOD}.", ""]
    lines.append(
        "No es el spread cotizado: los klines no lo traen y Data Vision no publica `bookTicker` "
        "de spot. El muestreo en vivo de `bookTicker` queda fuera de este informe; si se hace, "
        "se reporta aparte declarando su metodo."
    )
    lines.append("")
    if ignored:
        names = ", ".join(f"`{n}`" for n in ignored)
        lines += [f"Ignorados ({len(ignored)}), nombre fuera de `{_AGG_NAME_PATTERN}`: {names}.", ""]
    if not zips:
        lines.append(f"**No medido**: no hay dumps `aggTrades` en `{folder}`.")
        return lines
    hourly = pd.concat(_hourly_spread_by_file(zips))
    measured = hourly[hourly["switches"] > 0]
    first, last = hourly.index[0], hourly.index[-1]
    lines.append(
        f"Fuente: {len(zips)} archivos (`{zips[0].name}` a `{zips[-1].name}`); "
        f"{len(hourly)} horas con trades entre {first:%Y-%m-%d %H:%M} y {last:%Y-%m-%d %H:%M} UTC, "
        f"{len(measured)} con al menos una alternancia."
    )
    lines.append("")
    # Un zip sin .CHECKSUM al lado, o que no coincide, entra igual, pero se dice (A8).
    states = {z.name: local_checksum_state(z) for z in zips}
    bad = {name: state for name, state in states.items() if state != "ok"}
    lines.append(f"Verificacion: {len(zips) - len(bad)} de {len(zips)} con `.CHECKSUM` que coincide.")
    if bad:
        lines.append("")
        lines += [f"- **Sin verificar**: `{name}` ({state})" for name, state in bad.items()]
    lines.append("")
    weekend = measured.index.dayofweek >= 5
    lines += [
        *_STATS_HEADER,
        _stats_row("spread por hora, bps (todas)", measured["spread_bps"]),
        _stats_row("spread por hora, bps (lun-vie UTC)", measured["spread_bps"][~weekend]),
        _stats_row("spread por hora, bps (sab-dom UTC)", measured["spread_bps"][weekend]),
        _stats_row("trades por hora", hourly["trades"], "{:.0f}"),
    ]
    return lines


def _premium_section(usdt: pd.DataFrame, gold: pd.DataFrame | None, gold_lag: int | None) -> list[str]:
    lines = ["## Premio contra el oro spot", ""]
    if usdt.empty:
        return [*lines, "**No medido**: no hay velas de PAXGUSDT."]
    if gold is None:
        return [*lines, f"**No medido**: la serie `{GOLD[0]}:{GOLD[1]}` no esta en external.db."]
    prem = premium_vs_gold(resample(usdt, "1d"), gold)
    lines += [
        f"PAXG: cierre de la vela diaria (24:00 UTC). Oro: cierre diario de `{GOLD[0]}:{GOLD[1]}` "
        f"(20:00 a 22:00 UTC), lag de publicacion {gold_lag} dia(s). Los dos cierres no son "
        "simultaneos: hay 2 a 4 horas entre uno y otro.",
        "",
        "Solo dias con los dos precios. PAXG cotiza 24/7 y el oro 24/5: los fines de semana y "
        "feriados del oro no entran (no se arrastra el oro del viernes).",
        "",
    ]
    if prem.empty:
        return [*lines, "**Sin dias comunes.**"]
    lines += [
        f"{len(prem)} dias comunes, {prem.index[0]:%Y-%m-%d} a {prem.index[-1]:%Y-%m-%d}.",
        "",
        *_STATS_HEADER,
        _stats_row("premio, %", prem["premium_pct"]),
        _stats_row("premio absoluto, %", prem["premium_pct"].abs()),
    ]
    return lines


def _pair_section(usdt: pd.DataFrame, usdc: pd.DataFrame) -> list[str]:
    lines = ["## PAXGUSDT contra PAXGUSDC", ""]
    if usdc.empty:
        return [
            *lines,
            "**No comparable**: PAXGUSDC no tiene velas en market.db (el par no existe en spot o "
            "todos sus dumps dieron 404).",
        ]
    if usdt.empty:
        return [*lines, "**No comparable**: no hay velas de PAXGUSDT."]
    pairs = pair_comparison(usdt, usdc)
    common = pairs.dropna()
    lines += [
        f"{len(common)} dias con velas de los dos pares. `missing_min`: minutos del dia sin vela "
        "(Binance puede omitir los minutos sin trades); `zero_volume_min`: velas con volumen 0.",
        "",
        *_STATS_HEADER,
    ]
    for stat, fmt in (
        ("quote_volume", "{:.0f}"),
        ("trades", "{:.0f}"),
        ("zero_volume_min", "{:.0f}"),
        ("missing_min", "{:.0f}"),
    ):
        for pair in ("usdt", "usdc"):
            lines.append(_stats_row(f"{pair} {stat} por dia", common[f"{pair}_{stat}"], fmt))
    return lines


def _weekend_section(usdt: pd.DataFrame, gold: pd.DataFrame | None) -> list[str]:
    lines = [
        "## Fin de semana",
        "",
        "Ventana fija en UTC: viernes 21:00 a domingo 22:00, sin DST. El oro se compara del cierre "
        "del viernes a la apertura del lunes (ventanas, no puntos: el oro no cotiza en el medio). "
        "La semana de comparacion va del domingo anterior 22:00 al viernes 21:00 UTC.",
        "",
    ]
    if usdt.empty:
        return [*lines, "**No medido**: no hay velas de PAXGUSDT."]
    if gold is None:
        gold = pd.DataFrame(
            {"date": pd.DatetimeIndex([], tz="UTC"), "open": [], "close": []},
            index=pd.DatetimeIndex([], tz="UTC", name="available_at"),
        )
        lines += ["Sin oro en external.db: solo la parte de PAXG.", ""]
    prof = weekend_profile(usdt, gold)
    if prof.empty:
        return [*lines, "**Ningun fin de semana cubierto por la serie.**"]
    ratio_rv = prof["rv_weekend_pct_h"] / prof["rv_week_pct_h"]
    ratio_vol = prof["qvol_weekend_h"] / prof["qvol_week_h"]
    lines += [
        f"{len(prof)} fines de semana, {int(prof['gold_ret_pct'].notna().sum())} con oro del viernes "
        "y del lunes.",
        "",
        *_STATS_HEADER,
        _stats_row("retorno PAXG, %", prof["paxg_ret_pct"]),
        _stats_row("retorno oro, %", prof["gold_ret_pct"]),
        _stats_row("PAXG - oro, %", prof["gap_pct"]),
        _stats_row("|PAXG - oro|, %", prof["gap_pct"].abs()),
        _stats_row("vol. realizada por hora, finde / semana", ratio_rv),
        _stats_row("volumen quote por hora, finde / semana", ratio_vol),
    ]
    return lines


def paxg_report(market_conn: sqlite3.Connection, external_conn: sqlite3.Connection, *, raw_dir: Path) -> str:
    """
    Informe markdown de F1.11 y F1.12. Lee las velas 1m de PAXGUSDT y
    PAXGUSDC de `market_conn`, el oro de `external_conn` y los `aggTrades` de
    PAXGUSDT de `raw_dir` (layout de `dump_path`). Nunca falla por un insumo
    ausente: la seccion dice que no se midio y por que (PAXGUSDC sin velas:
    "no comparable"). Si falla con `AggTradesOverlap` cuando dos zips de
    `aggTrades` comparten trades: elegir uno en silencio cambiaria el numero.
    """
    usdt = _load_1m(market_conn, PAXG_USDT)
    usdc = _load_1m(market_conn, PAXG_USDC)
    gold = _load_gold(external_conn, usdt)
    gold_lag = None if gold is None else gold.attrs.get("publication_lag_days")
    lines = [
        "# PAXG: premio, spread, USDT contra USDC y fin de semana (F1.11, F1.12)",
        "",
        "Generado por `python -m sr_aurum.data paxg-report`. Es medicion, no research: ningun "
        "numero de aca elige parametros.",
        "",
        "## Fuentes",
        "",
        _series_line(PAXG_USDT, usdt),
        _series_line(PAXG_USDC, usdc),
        (
            f"- Oro: `{GOLD[0]}:{GOLD[1]}`, {len(gold)} dias en el rango, lag de publicacion {gold_lag}."
            if gold is not None
            else f"- Oro: `{GOLD[0]}:{GOLD[1]}` ausente de external.db."
        ),
        "",
        *_premium_section(usdt, gold, gold_lag),
        "",
        *_spread_section(Path(raw_dir)),
        "",
        *_pair_section(usdt, usdc),
        "",
        *_weekend_section(usdt, gold),
    ]
    return "\n".join(lines) + "\n"
