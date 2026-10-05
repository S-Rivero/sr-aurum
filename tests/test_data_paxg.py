"""
Mediciones de PAXG (F1.11, F1.12) sobre frames sinteticos. Sin red y sin
bases reales: el informe y el CLI corren sobre bases temporales.

El oro de las pruebas unitarias tiene la forma exacta de `read_daily`: indice
por disponibilidad (`fecha + lag`), fecha de la fuente en `date`, enteros
escalados. El informe lo lee de verdad de una `external.db` temporal.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from sr_aurum.data.candles import SCALE, Candle, insert_candles
from sr_aurum.data.cli import main
from sr_aurum.data.download import DumpFormatError, DumpRef, dump_path, parse_agg_trades
from sr_aurum.data.external import DailyBar, insert_daily
from sr_aurum.data.manifest import ExternalSeries
from sr_aurum.data.paxg import (
    SPREAD_METHOD,
    AggTradesOverlap,
    effective_spread,
    pair_comparison,
    paxg_report,
    premium_vs_gold,
    weekend_profile,
)
from sr_aurum.data.schema import open_external_db, open_market_db
from sr_aurum.data.timeframes import day_ms

from .test_data_download import FakeHttp

_MIN = pd.Timedelta(minutes=1)


def _ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def _gold(bars: dict[str, tuple[float | None, float]], lag: int = 1) -> pd.DataFrame:
    """Frame con la forma de `read_daily`: {fecha: (open, close)} en USD."""
    dates = pd.DatetimeIndex([_ts(d) for d in bars], dtype="datetime64[ns, UTC]")
    opens = [None if o is None else round(o * SCALE) for o, _ in bars.values()]
    closes = [round(c * SCALE) for _, c in bars.values()]
    df = pd.DataFrame(
        {
            "date": dates,
            "open": pd.array(opens, dtype="Int64"),
            "high": pd.array(opens, dtype="Int64"),
            "low": pd.array(opens, dtype="Int64"),
            "close": pd.array(closes, dtype="int64"),
        },
        index=pd.DatetimeIndex(dates + pd.Timedelta(days=lag), name="available_at"),
    )
    df.attrs["kind"] = "price"
    df.attrs["publication_lag_days"] = lag
    return df


def _paxg_daily(closes: dict[str, float]) -> pd.DataFrame:
    idx = pd.DatetimeIndex([_ts(d) for d in closes], name="ts")
    return pd.DataFrame({"close": list(closes.values())}, index=idx)


def _minutes(start: str, end: str, close=None, *, qvol: float = 1.0, volume: float = 1.0) -> pd.DataFrame:
    """Velas 1m en `[start, end)`; `close(ts)` da el cierre de la vela que abre en ts."""
    idx = pd.date_range(_ts(start), _ts(end), freq="1min", inclusive="left", name="ts")
    c = np.array([close(t) for t in idx], dtype=float) if close else np.full(len(idx), 100.0)
    return pd.DataFrame(
        {
            "open": c,
            "high": c,
            "low": c,
            "close": c,
            "volume": np.full(len(idx), volume),
            "quote_volume": np.full(len(idx), qvol),
            "trades": np.ones(len(idx), dtype=np.int64),
        },
        index=idx,
    )


# ---------------------------------------------------------------------------
# premium_vs_gold
# ---------------------------------------------------------------------------

_WEEK = [f"2024-01-{d:02d}" for d in range(8, 15)]  # lunes 8 a domingo 14


def test_premium_uses_only_common_days():
    """
    Sabado y domingo no hay oro: no existen en la salida. Con `ffill` del oro
    del viernes aparecerian con un premio del 5% (2100 contra 2000).
    """
    paxg = _paxg_daily({d: (2100.0 if d >= "2024-01-13" else 2002.0) for d in _WEEK})
    gold = _gold({d: (2000.0, 2000.0) for d in _WEEK[:5]})
    out = premium_vs_gold(paxg, gold)
    assert list(out.index) == [_ts(d) for d in _WEEK[:5]]
    assert out["premium_pct"].to_numpy() == pytest.approx([0.1] * 5)
    assert out["gold_close"].to_numpy() == pytest.approx([2000.0] * 5)
    assert not (out["premium_pct"].round(6) == 5.0).any()


def test_premium_skips_a_day_without_gold():
    """Feriado del oro en un dia habil: el dia no existe; no se usa el oro del dia anterior."""
    paxg = _paxg_daily({d: 2010.0 for d in _WEEK[:5]})
    gold = _gold({"2024-01-08": (1.0, 2000.0), "2024-01-09": (1.0, 1000.0), "2024-01-11": (1.0, 2010.0)})
    out = premium_vs_gold(paxg, gold)
    assert list(out.index) == [_ts("2024-01-08"), _ts("2024-01-09"), _ts("2024-01-11")]
    assert out["premium_pct"].to_numpy() == pytest.approx([0.5, 101.0, 0.0])


@pytest.mark.parametrize("lag", [1, 3])
def test_premium_row_is_available_only_when_both_inputs_exist(lag):
    """
    Se aparea por la fecha de la fuente (premio del dia d), pero la fila no
    esta disponible antes del cierre de la vela de PAXG (d + 1) ni de la
    disponibilidad del oro (d + lag).
    """
    paxg = _paxg_daily({"2024-01-08": 2000.0})
    out = premium_vs_gold(paxg, _gold({"2024-01-08": (1.0, 2000.0)}, lag=lag))
    assert out.index[0] == _ts("2024-01-08")
    assert out["available_at"].iloc[0] == _ts("2024-01-08") + pd.Timedelta(days=max(1, lag))


def test_premium_rejects_non_daily_or_non_utc_paxg_and_non_price_gold():
    gold = _gold({"2024-01-08": (1.0, 2000.0)})
    with pytest.raises(ValueError, match="00:00 UTC"):
        premium_vs_gold(_paxg_daily({"2024-01-08 21:00": 2000.0}), gold)
    local = _paxg_daily({"2024-01-08": 2000.0}).tz_convert("America/Argentina/Buenos_Aires")
    with pytest.raises(ValueError, match="UTC"):
        premium_vs_gold(local, gold)
    gold.attrs["kind"] = "yield"
    with pytest.raises(ValueError, match="kind"):
        premium_vs_gold(_paxg_daily({"2024-01-08": 2000.0}), gold)


# ---------------------------------------------------------------------------
# pair_comparison
# ---------------------------------------------------------------------------


def test_pair_comparison_counts_volume_trades_and_empty_minutes():
    usdt = _minutes("2024-01-08", "2024-01-10", qvol=2.0)
    usdt = usdt.drop(usdt.index[[10, 11]])  # dos minutos sin vela el lunes
    usdt.loc[_ts("2024-01-09 05:00"), "volume"] = 0.0  # una vela vacia el martes
    usdc = _minutes("2024-01-09", "2024-01-10", qvol=0.5)
    out = pair_comparison(usdt, usdc)
    mon, tue = _ts("2024-01-08"), _ts("2024-01-09")
    assert out.loc[mon, "usdt_quote_volume"] == pytest.approx(2.0 * 1438)
    assert out.loc[mon, "usdt_trades"] == 1438
    assert out.loc[mon, "usdt_missing_min"] == 2
    assert out.loc[mon, "usdt_zero_volume_min"] == 0
    assert out.loc[tue, "usdt_zero_volume_min"] == 1
    assert out.loc[tue, "usdt_missing_min"] == 0
    assert out.loc[tue, "usdc_quote_volume"] == pytest.approx(0.5 * 1440)
    # El lunes PAXGUSDC no tiene velas: NaN, no cero.
    assert out.loc[mon, ["usdc_quote_volume", "usdc_trades", "usdc_missing_min"]].isna().all()


def test_pair_comparison_without_usdc_leaves_its_columns_nan():
    """PAXGUSDC puede no existir: la comparacion no falla, sus columnas quedan NaN."""
    usdt = _minutes("2024-01-08", "2024-01-09")
    empty = usdt.iloc[0:0]
    out = pair_comparison(usdt, empty)
    assert len(out) == 1
    assert out.filter(like="usdc_").isna().all().all()
    assert out["usdt_trades"].iloc[0] == 1440


# ---------------------------------------------------------------------------
# effective_spread
# ---------------------------------------------------------------------------


def _trades(start: str, mids: np.ndarray, spread: float, seed: int) -> pd.DataFrame:
    """Un trade por segundo: el comprador agresor paga mid + s/2, el vendedor cobra mid - s/2."""
    rng = np.random.default_rng(seed)
    seller = rng.random(len(mids)) < 0.5  # is_buyer_maker: el agresor es el vendedor
    price = np.where(seller, mids - spread / 2, mids + spread / 2)
    t0 = _ts(start).value // 1_000_000
    return pd.DataFrame(
        {
            "agg_trade_id": np.arange(len(mids), dtype=np.int64),
            "price": np.round(price * SCALE).astype(np.int64),
            "qty": np.full(len(mids), SCALE, dtype=np.int64),
            "ts_us": t0 * 1000 + 1_000_000 * np.arange(len(mids), dtype=np.int64),
            "is_buyer_maker": seller,
        }
    )


def test_effective_spread_from_synthetic_trades():
    """
    Hora 1: mid fijo 2000 y spread 0,50: se recupera exacto. Hora 2: mid en
    random walk y spread 1,00: se recupera con el ruido del movimiento. Con el
    signo de isBuyerMaker invertido saldria negativo.
    """
    flat = _trades("2024-01-08 10:00", np.full(3000, 2000.0), 0.50, seed=1)
    walk_mid = 2000.0 + np.cumsum(np.random.default_rng(2).normal(0, 0.02, 3000))
    walk = _trades("2024-01-08 11:00", walk_mid, 1.00, seed=3)
    walk["agg_trade_id"] += 10_000
    out = effective_spread(pd.concat([flat, walk], ignore_index=True))
    assert list(out.index) == [_ts("2024-01-08 10:00"), _ts("2024-01-08 11:00")]
    h1, h2 = out.iloc[0], out.iloc[1]
    assert h1["spread"] == pytest.approx(0.50, abs=1e-9)
    assert h1["spread_bps"] == pytest.approx(0.50 / h1["mean_price"] * 1e4)
    assert h1["buys"] + h1["sells"] == h1["trades"] == 3000
    assert h1["switches"] > 1000
    assert h2["spread"] == pytest.approx(1.00, abs=0.01)
    assert out.attrs["method"] == SPREAD_METHOD


def test_effective_spread_without_alternation_is_nan_and_never_crosses_hours():
    """
    Una hora con un solo lado no da muestra. Un vendedor a las 10:59:59 y un
    comprador a las 11:00:00 tampoco: la muestra no cruza la ventana.
    """
    t = _ts("2024-01-08 10:59:59").value // 1_000_000
    trades = pd.DataFrame(
        {
            "agg_trade_id": [1, 2, 3],
            "price": [100 * SCALE, 101 * SCALE, 101 * SCALE],
            "ts_us": [t * 1000, (t + 1000) * 1000, (t + 2000) * 1000],
            "is_buyer_maker": [True, False, False],
        }
    )
    out = effective_spread(trades)
    assert list(out["switches"]) == [0, 0]
    assert out["spread"].isna().all()
    assert list(out["trades"]) == [1, 2]


def test_effective_spread_orders_by_time_before_pairing():
    """Filas desordenadas dan el mismo resultado: la alternancia es en el orden de los trades."""
    trades = _trades("2024-01-08 10:00", np.full(200, 2000.0), 0.50, seed=4)
    shuffled = trades.sample(frac=1.0, random_state=5)
    pd.testing.assert_frame_equal(effective_spread(shuffled), effective_spread(trades))


_T_SPREAD = 1_704_708_000_000_000  # 2024-01-08 10:00:00 UTC, en µs


def _three_trades(rows: list[tuple[int, int, float, bool]]) -> pd.DataFrame:
    """Filas (agg_trade_id, segundos desde las 10:00, precio, is_buyer_maker), en el orden dado."""
    return pd.DataFrame(
        {
            "agg_trade_id": [r[0] for r in rows],
            "price": [int(r[2] * SCALE) for r in rows],
            "ts_us": [_T_SPREAD + r[1] * 1_000_000 for r in rows],
            "is_buyer_maker": [r[3] for r in rows],
        }
    )


def _spread_row(trades: pd.DataFrame) -> tuple[int, int, int, int, float]:
    (row,) = effective_spread(trades).itertuples(index=False)
    return (row.trades, row.buys, row.sells, row.switches, row.spread)


def test_effective_spread_orders_by_time_not_by_id():
    """
    P1: el orden de los trades es por tiempo. Tres trades, calculados a mano,
    donde el id 2 es ANTERIOR en el tiempo al id 1:

      por tiempo: venta 100 (id 2), compra 101 (id 1), venta 100,5 (id 3)
        -> 2 cambios de lado: (101 - 100) y (101 - 100,5); spread medio 0,75
      por id:     compra 101, venta 100, venta 100,5
        -> 1 cambio de lado: (101 - 100); spread 1,0
    """
    trades = _three_trades([(1, 1, 101.0, False), (2, 0, 100.0, True), (3, 2, 100.5, True)])
    assert _spread_row(trades) == (3, 1, 2, 2, 0.75)


def test_effective_spread_breaks_time_ties_by_agg_trade_id():
    """
    P1b: tres trades en el MISMO microsegundo, entregados fuera de orden de id.
    A igualdad de tiempo manda `agg_trade_id`, que crece estrictamente:

      por id:        venta 100 (1), compra 101 (2), venta 100,5 (3) -> 2 cambios, spread 0,75
      como vinieron: venta 100,5 (3), venta 100 (1), compra 101 (2) -> 1 cambio, spread 1,0
    """
    trades = _three_trades([(3, 0, 100.5, True), (1, 0, 100.0, True), (2, 0, 101.0, False)])
    assert _spread_row(trades) == (3, 1, 2, 2, 0.75)


def _us_rows(ms_rows: list[str], offsets: list[int]) -> list[str]:
    """Las mismas filas con `transact_time` en µs mas un resto sub-milisegundo (spot desde 2025-01)."""
    out = []
    for row, off in zip(ms_rows, offsets, strict=True):
        f = row.split(",")
        f[5] = str(int(f[5]) * 1000 + off)
        out.append(",".join(f))
    return out


def test_effective_spread_groups_the_same_hours_from_a_ms_and_a_us_dump(tmp_path):
    """
    Los mismos trades, un dump en ms y otro en µs con resto sub-milisegundo
    (que no cambia ni el milisegundo ni el orden), dan el mismo spread por
    hora. Incluye un trade a las 10:59:59.999 y uno a las 11:00:00.000: el
    resto en µs no los cambia de hora.
    """
    t = day_ms(date(2025, 1, 6)) + 10 * 3_600_000
    times = [t + 1000, t + 2000, t + 2000, t + 3_599_999, t + 3_600_000, t + 3_601_000, t + 3_602_000]
    ms_rows = [
        f"{100 + i},{2010.25 if i % 2 else 2009.75},0.01,{i},{i},{ts},{str(i % 2 == 0)},True"
        for i, ts in enumerate(times)
    ]
    us_rows = _us_rows(ms_rows, [378, 830, 999, 999, 0, 401, 281])
    folder = tmp_path / "agg"
    folder.mkdir()
    zips = []
    for name, rows in (("ms.zip", ms_rows), ("us.zip", us_rows)):
        with zipfile.ZipFile(folder / name, "w") as zf:
            zf.writestr(name.removesuffix(".zip") + ".csv", "\n".join(rows) + "\n")
        zips.append(folder / name)
    from_ms, from_us = (effective_spread(parse_agg_trades(z)) for z in zips)
    pd.testing.assert_frame_equal(from_ms, from_us)
    assert list(from_us.index) == [_ts("2025-01-06 10:00"), _ts("2025-01-06 11:00")]
    assert list(from_us["trades"]) == [4, 3]


# ---------------------------------------------------------------------------
# weekend_profile
# ---------------------------------------------------------------------------


def _hourly_price(fri: str):
    """Cierre = 100 + horas enteras desde la medianoche UTC del viernes: cada hora es distinta."""
    origin = _ts(fri)
    return lambda t: 100.0 + (t - origin) // pd.Timedelta(hours=1)


@pytest.mark.parametrize(
    "fri",
    # invierno, verano, y los fines de semana de cambio de DST de EE.UU. y de la UE
    ["2024-01-12", "2024-07-12", "2024-03-08", "2024-10-25"],
)
def test_weekend_window_is_utc_fri_21_to_sun_22(fri):
    """
    El precio de inicio es el de las 21:00 UTC del viernes (cierre de la vela
    de 20:59, 100 + 20) y el final el de las 22:00 UTC del domingo (vela de
    21:59, 100 + 69). Cualquier corrimiento de una hora, por DST local o por
    leer otra zona, cambia los dos numeros.
    """
    f = _ts(fri)
    paxg = _minutes(fri, str((f + pd.Timedelta(days=3)).date()), _hourly_price(fri))
    out = weekend_profile(paxg, _gold({}))
    assert list(out.index) == [f + pd.Timedelta(hours=21)]
    assert out["end"].iloc[0] == f + pd.Timedelta(days=2, hours=22)
    assert out["paxg_ret_pct"].iloc[0] == pytest.approx((169.0 / 120.0 - 1) * 100)


def test_weekend_rejects_a_non_utc_index():
    paxg = _minutes("2024-01-12", "2024-01-15")
    with pytest.raises(ValueError, match="UTC"):
        weekend_profile(paxg.tz_convert("America/New_York"), _gold({}))


def test_weekend_gold_is_friday_close_to_monday_open():
    """Oro: cierre del viernes a apertura del lunes. available_at espera la barra del lunes."""
    paxg = _minutes("2024-01-12", "2024-01-15")
    gold = _gold(
        {
            "2024-01-11": (1.0, 1.0),
            "2024-01-12": (1990.0, 2000.0),
            "2024-01-15": (2010.0, 2050.0),
            "2024-01-16": (3000.0, 3000.0),
        },
        lag=1,
    )
    out = weekend_profile(paxg, gold)
    assert out["gold_ret_pct"].iloc[0] == pytest.approx(0.5)
    assert out["gap_pct"].iloc[0] == pytest.approx(0.0 - 0.5)
    assert out["available_at"].iloc[0] == _ts("2024-01-16")


def test_weekend_without_monday_gold_is_nan_not_tuesday():
    """Lunes feriado: el retorno del oro queda NaN; nunca se toma el martes ni el jueves."""
    paxg = _minutes("2024-01-12", "2024-01-15")
    gold = _gold({"2024-01-11": (1.0, 1.0), "2024-01-12": (1.0, 2000.0), "2024-01-16": (2100.0, 2100.0)})
    out = weekend_profile(paxg, gold)
    assert np.isnan(out["gold_ret_pct"].iloc[0])
    assert out["available_at"].iloc[0] == _ts("2024-01-14 22:00")


def test_weekend_compares_against_the_previous_week():
    """Semana: dom 22:00 a vie 21:00 UTC. Volumen por hora y volatilidad realizada de cada ventana."""
    # Desde la vela de 21:59: su cierre es el precio del domingo a las 22:00.
    week = _minutes("2024-01-07 21:59", "2024-01-12 21:00", qvol=6.0)
    week["close"] = np.where(np.arange(len(week)) % 2 == 0, 100.0, 101.0)  # vaiven de 1m
    weekend = _minutes("2024-01-12 21:00", "2024-01-15", qvol=1.0)  # quieto en 100
    paxg = pd.concat([week, weekend])
    out = weekend_profile(paxg, _gold({})).iloc[0]
    # 7140 velas de semana (119 h); la de 21:59 da el precio inicial pero su volumen no entra.
    assert out["qvol_week_h"] == pytest.approx(6.0 * 60)
    assert out["qvol_weekend_h"] == pytest.approx(1.0 * 60)
    assert out["rv_week_pct_h"] == pytest.approx(np.sqrt(7140 * np.log(101 / 100) ** 2 / 119) * 100)
    assert out["rv_weekend_pct_h"] == pytest.approx(0.0)


def test_weekend_not_covered_by_the_series_is_skipped():
    """Serie que empieza el sabado o termina el domingo a la tarde: el fin de semana no entra."""
    assert weekend_profile(_minutes("2024-01-13", "2024-01-15"), _gold({})).empty
    assert weekend_profile(_minutes("2024-01-12", "2024-01-14 21:00"), _gold({})).empty
    # Uno cubierto y la semana anterior no: sus columnas de semana quedan NaN.
    out = weekend_profile(_minutes("2024-01-12", "2024-01-15"), _gold({}))
    assert len(out) == 1 and np.isnan(out["rv_week_pct_h"].iloc[0])


# ---------------------------------------------------------------------------
# paxg_report y CLI, sobre bases temporales
# ---------------------------------------------------------------------------


def _store_candles(conn, symbol: str, start: str, days: int, price: float) -> None:
    t0 = day_ms(date.fromisoformat(start))
    p = round(price * SCALE)
    candles = [Candle(t0 + i * 60_000, p, p, p, p, SCALE, p, 1, 0, 0) for i in range(days * 1440)]
    insert_candles(conn, "spot", symbol, candles)


def _store_gold(path, closes: dict[str, float]) -> None:
    conn = open_external_db(path)
    meta = ExternalSeries(source="stooq", symbol="XAUUSD", name="Oro", kind="price", role="gold_validation")
    bars = [DailyBar(day_ms(date.fromisoformat(d)), *([round(c * SCALE)] * 4)) for d, c in closes.items()]
    insert_daily(conn, bars, meta=meta, file_sha256=None, fetched_at_ms=0, rows_discarded=0)
    conn.close()


def _agg_zip(raw_dir, period: str, rows: list[str]) -> None:
    ref = DumpRef("spot", "PAXGUSDT", "aggTrades", None, period, "daily")
    path = dump_path(ref, raw_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(ref.filename.removesuffix(".zip") + ".csv", "\n".join(rows) + "\n")


@pytest.fixture
def stores(tmp_path):
    """PAXGUSDT del jueves 11 al martes 16 de enero de 2024 a 2010; oro a 2000 de lunes a viernes."""
    market = tmp_path / "market.db"
    conn = open_market_db(market)
    _store_candles(conn, "PAXGUSDT", "2024-01-11", 5, 2010.0)
    conn.close()
    external = tmp_path / "external.db"
    _store_gold(external, {d: 2000.0 for d in ("2024-01-10", "2024-01-11", "2024-01-12", "2024-01-15")})
    raw = tmp_path / "raw"
    t = day_ms(date(2024, 1, 12)) + 10 * 3_600_000
    _agg_zip(
        raw,
        "2024-01-12",
        [
            # impares: comprador agresor a 2010,25; pares: vendedor agresor a 2009,75
            f"{i},{2010.25 if i % 2 else 2009.75},1.0,{i},{i},{t + i * 1000},{str(i % 2 == 0).lower()},true"
            for i in range(10)
        ],
    )
    return {"market": market, "external": external, "raw": raw, "tmp": tmp_path}


def _report_args(stores, *extra: str) -> list[str]:
    return [
        "paxg-report",
        "--market-db",
        str(stores["market"]),
        "--external-db",
        str(stores["external"]),
        "--raw",
        str(stores["raw"]),
        *extra,
    ]


def test_cli_paxg_report_smoke(stores):
    """Bases temporales, sin red: escribe el informe, PAXGUSDC 'no comparable', codigo 0."""
    out_file = stores["tmp"] / "docs" / "RESULTADO_PAXG.md"
    http = FakeHttp({})
    out = io.StringIO()
    code = main(_report_args(stores, "--out", str(out_file)), http=http, out=out)
    assert code == 0
    assert http.calls == []
    assert "reporte escrito en" in out.getvalue()
    text = out_file.read_text(encoding="utf-8")
    assert "# PAXG" in text
    # Dias completos de PAXG: 11 a 15 (el 16 ya no esta). Con oro: 11, 12 y 15.
    assert "3 dias comunes, 2024-01-11 a 2024-01-15." in text
    assert "| premio, % | 3 | 0.500 |" in text
    assert SPREAD_METHOD in text
    assert "| spread por hora, bps (todas) | 1 |" in text
    assert "**No comparable**: PAXGUSDC no tiene velas" in text
    assert "1 fines de semana, 1 con oro del viernes y del lunes." in text


def test_paxg_report_with_usdc_compares_the_pairs(stores):
    conn = open_market_db(stores["market"])
    _store_candles(conn, "PAXGUSDC", "2024-01-12", 2, 2010.0)
    conn.close()
    market = open_market_db(stores["market"], read_only=True)
    external = open_external_db(stores["external"], read_only=True)
    text = paxg_report(market, external, raw_dir=stores["raw"])
    market.close()
    external.close()
    assert "No comparable" not in text
    assert "2 dias con velas de los dos pares." in text
    assert "| usdc trades por dia | 2 | 1440 |" in text


def test_paxg_report_says_what_was_not_measured(tmp_path):
    """Sin oro, sin aggTrades y sin PAXGUSDC: el informe lo dice en vez de fallar."""
    market = open_market_db(tmp_path / "m.db")
    _store_candles(market, "PAXGUSDT", "2024-01-11", 5, 2010.0)
    external = open_external_db(tmp_path / "e.db")
    text = paxg_report(market, external, raw_dir=tmp_path / "raw")
    market.close()
    external.close()
    assert "la serie `stooq:XAUUSD` no esta en external.db" in text
    assert "**No medido**: no hay dumps `aggTrades`" in text
    assert "**No comparable**" in text
    assert "Sin oro en external.db: solo la parte de PAXG." in text
    assert "1 fines de semana, 0 con oro" in text


def test_paxg_report_on_empty_databases(tmp_path):
    market = open_market_db(tmp_path / "m.db")
    external = open_external_db(tmp_path / "e.db")
    text = paxg_report(market, external, raw_dir=tmp_path / "raw")
    market.close()
    external.close()
    assert "PAXGUSDT 1m: sin velas" in text
    assert text.count("**No medido**") >= 2


# ---------------------------------------------------------------------------
# aggTrades superpuestos: el mismo periodo no se cuenta dos veces
# ---------------------------------------------------------------------------


def _agg_rows(day: str, first_id: int, n: int = 10) -> list[str]:
    """`n` trades alternados a las 10:00 UTC de `day`, con ids desde `first_id`."""
    t = day_ms(date.fromisoformat(day)) + 10 * 3_600_000
    return [
        f"{i},{2010.25 if i % 2 else 2009.75},1.0,{i},{i},{t + (i - first_id) * 1000},"
        f"{str(i % 2 == 0).lower()},true"
        for i in range(first_id, first_id + n)
    ]


def _agg_file(raw_dir, name: str, rows: list[str]) -> None:
    folder = dump_path(DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2024-01", "monthly"), raw_dir).parent
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(folder / name, "w") as zf:
        zf.writestr(name.split(".zip")[0] + ".csv", "\n".join(rows) + "\n")


def _report(stores) -> str:
    market = open_market_db(stores["market"], read_only=True)
    external = open_external_db(stores["external"], read_only=True)
    try:
        return paxg_report(market, external, raw_dir=stores["raw"])
    finally:
        market.close()
        external.close()


def test_paxg_report_rejects_a_monthly_and_a_daily_of_the_same_month(stores):
    """El mensual de enero contiene los trades del diario del 12: contar los dos duplica horas."""
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01.zip", _agg_rows("2024-01-12", 0))
    with pytest.raises(AggTradesOverlap) as exc:
        _report(stores)
    msg = str(exc.value)
    assert "PAXGUSDT-aggTrades-2024-01.zip" in msg
    assert "PAXGUSDT-aggTrades-2024-01-12.zip" in msg


def test_paxg_report_rejects_the_same_trades_under_another_valid_name(stores):
    """Un archivo con nombre valido pero con los trades de otro dia es el mismo periodo dos veces."""
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01-13.zip", _agg_rows("2024-01-12", 0))
    with pytest.raises(AggTradesOverlap) as exc:
        _report(stores)
    msg = str(exc.value)
    assert "PAXGUSDT-aggTrades-2024-01-13.zip" in msg
    assert "PAXGUSDT-aggTrades-2024-01-12.zip" in msg


@pytest.mark.parametrize(
    "name",
    [
        "PAXGUSDT-aggTrades-2024-01-12 (1).zip",  # descarga repetida del navegador
        "copia.zip",
        "PAXGUSDC-aggTrades-2024-01-12.zip",
        "PAXGUSDT-1m-2024-01-12.zip",
        "PAXGUSDT-aggTrades-2024-1-12.zip",
    ],
)
def test_paxg_report_ignores_zips_outside_the_name_pattern_and_lists_them(stores, name):
    """A8: solo entran los zips con nombre de dump de aggTrades de PAXGUSDT; el resto se lista."""
    _agg_file(stores["raw"], name, _agg_rows("2024-01-12", 0))
    text = _report(stores)
    assert "Fuente: 1 archivos (`PAXGUSDT-aggTrades-2024-01-12.zip`" in text
    assert f"Ignorados (1), nombre fuera de `PAXGUSDT-aggTrades-AAAA-MM[-DD].zip`: `{name}`." in text


def _agg_checksum(raw_dir, name: str, *, sha: str | None = None) -> None:
    folder = dump_path(DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2024-01", "monthly"), raw_dir).parent
    zip_path = folder / name
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest() if sha is None else sha
    (folder / (name + ".CHECKSUM")).write_text(f"{digest}  {name}\n", encoding="utf-8")


def test_paxg_report_says_which_zips_are_not_verified(stores):
    """A8: sin .CHECKSUM al lado, o uno que no coincide, el informe lo dice por archivo."""
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01-13.zip", _agg_rows("2024-01-13", 10))
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01-14.zip", _agg_rows("2024-01-14", 20))
    _agg_checksum(stores["raw"], "PAXGUSDT-aggTrades-2024-01-13.zip")
    _agg_checksum(stores["raw"], "PAXGUSDT-aggTrades-2024-01-14.zip", sha="0" * 64)
    text = _report(stores)
    assert "Verificacion: 1 de 3 con `.CHECKSUM` que coincide." in text
    assert "- **Sin verificar**: `PAXGUSDT-aggTrades-2024-01-12.zip` (sin .CHECKSUM)" in text
    assert "- **Sin verificar**: `PAXGUSDT-aggTrades-2024-01-14.zip` (no coincide)" in text
    assert "`PAXGUSDT-aggTrades-2024-01-13.zip` (" not in text


def test_paxg_report_accepts_consecutive_days(stores):
    """Ids contiguos (9 y 10) en dias distintos no son superposicion: cuentan las dos horas."""
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01-13.zip", _agg_rows("2024-01-13", 10))
    text = _report(stores)
    assert "Fuente: 2 archivos" in text
    assert "| spread por hora, bps (todas) | 2 |" in text


def test_paxg_report_rejects_two_dumps_that_share_exactly_one_trade(stores):
    """
    P2: el ultimo `agg_trade_id` de un dump (9) es el primero del otro. Un solo
    trade compartido ya es el mismo trade contado dos veces: los rangos de ids
    de dos dumps distintos son disjuntos, no contiguos con un extremo en comun.
    """
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01-13.zip", _agg_rows("2024-01-13", 9))
    with pytest.raises(AggTradesOverlap) as exc:
        _report(stores)
    msg = str(exc.value)
    assert "PAXGUSDT-aggTrades-2024-01-12.zip (ids 0 a 9)" in msg
    assert "PAXGUSDT-aggTrades-2024-01-13.zip (ids 9 a 18)" in msg


def test_paxg_report_compares_id_ranges_in_id_order_not_in_name_order(stores):
    """
    P7: un archivo que por nombre va ANTES (el 11) y por ids va despues (20 a
    29, contra 0 a 9 del 12). No comparten ningun trade: no es superposicion.
    """
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01-11.zip", _agg_rows("2024-01-11", 20))
    text = _report(stores)
    assert "Fuente: 2 archivos" in text
    assert "| spread por hora, bps (todas) | 2 |" in text


def test_paxg_report_reads_a_ms_dump_and_a_us_dump_together(stores):
    """
    Un mes en ms (antes de 2025) y otro en µs con resto sub-milisegundo (desde
    2025-01, la corrida real fallaba ahi): los dos entran y cada uno cae en
    su hora UTC.
    """
    us = _us_rows(_agg_rows("2024-01-13", 10), [378, 830, 401, 281, 230, 999, 1, 0, 500, 777])
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01-13.zip", us)
    text = _report(stores)
    assert "Fuente: 2 archivos" in text
    assert "entre 2024-01-12 10:00 y 2024-01-13 10:00 UTC" in text
    assert "| spread por hora, bps (todas) | 2 |" in text


def test_cli_paxg_report_overlap_exits_1_naming_the_files(stores):
    _agg_file(stores["raw"], "PAXGUSDT-aggTrades-2024-01.zip", _agg_rows("2024-01-12", 0))
    out_file = stores["tmp"] / "RESULTADO_PAXG.md"
    out = io.StringIO()
    code = main(_report_args(stores, "--out", str(out_file)), http=FakeHttp({}), out=out)
    assert code == 1
    assert "PAXGUSDT-aggTrades-2024-01.zip" in out.getvalue()
    assert "PAXGUSDT-aggTrades-2024-01-12.zip" in out.getvalue()
    assert not out_file.exists()


def _bad_agg_zip(raw_dir, name: str, kind: str) -> None:
    folder = dump_path(DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2024-01", "monthly"), raw_dir).parent
    folder.mkdir(parents=True, exist_ok=True)
    csv_name = name.removesuffix(".zip") + ".csv"
    with zipfile.ZipFile(folder / name, "w") as zf:
        if kind == "dos-csv":  # nombres distintos: no son copias identicas
            zf.writestr(csv_name, "\n".join(_agg_rows("2024-01-13", 10)) + "\n")
            zf.writestr("otro.csv", "\n".join(_agg_rows("2024-01-13", 10)) + "\n")
        elif kind == "no-utf8":
            zf.writestr(csv_name, b"10,2010.25,1.0,10,10,1705140000000,\xff\xfe,true\n")
        else:  # columnas de mas
            zf.writestr(csv_name, "1,2,3\n")


@pytest.mark.parametrize("kind", ["dos-csv", "no-utf8", "columnas"])
def test_cli_paxg_report_bad_zip_exits_1_without_traceback(stores, kind):
    """
    Corrida real del paso 17: un DumpFormatError en un zip de --raw salia como
    traceback. Tiene que ser FALLA y codigo 1, como el solapamiento, sin informe.
    """
    _bad_agg_zip(stores["raw"], "PAXGUSDT-aggTrades-2024-01-13.zip", kind)
    out_file = stores["tmp"] / "RESULTADO_PAXG.md"
    out = io.StringIO()
    code = main(_report_args(stores, "--out", str(out_file)), http=FakeHttp({}), out=out)
    assert code == 1
    assert out.getvalue().startswith("FALLA: PAXGUSDT-aggTrades-2024-01-13.zip")
    assert not out_file.exists()


def test_cli_paxg_report_failure_never_prints_a_query_string(stores, monkeypatch):
    """
    CL3: defensa en profundidad. Hoy ningun mensaje de `paxg-report` lleva una
    URL; si alguno la lleva, `FALLA:` sale sin el query (la firma, en la Fase 2).
    """
    import sr_aurum.data.cli as cli

    def broken(market, external, *, raw_dir):
        raise DumpFormatError("x.zip: bajado de https://fapi.binance.com/x?signature=SECRETO&timestamp=1")

    monkeypatch.setattr(cli, "paxg_report", broken)
    out = io.StringIO()
    assert main(_report_args(stores), http=FakeHttp({}), out=out) == 1
    assert out.getvalue() == "FALLA: x.zip: bajado de https://fapi.binance.com/x?<redactado>\n"


def test_cli_paxg_report_lets_an_unexpected_error_propagate(stores, monkeypatch):
    """
    CL6: `FALLA:` y codigo 1 son para un insumo inconsistente o un zip ilegible.
    Un error inesperado (un bug) se propaga con su traceback: no se disfraza de
    falla de datos.
    """
    import sr_aurum.data.cli as cli

    def buggy(market, external, *, raw_dir):
        raise RuntimeError("bug inesperado")

    monkeypatch.setattr(cli, "paxg_report", buggy)
    out = io.StringIO()
    with pytest.raises(RuntimeError, match="bug inesperado"):
        main(_report_args(stores), http=FakeHttp({}), out=out)
    assert out.getvalue() == ""


def test_paxg_report_counts_an_undecodable_checksum_as_not_matching(stores):
    """Un .CHECKSUM que no es UTF-8 no es un traceback: el zip queda "no coincide"."""
    folder = dump_path(
        DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2024-01", "monthly"), stores["raw"]
    ).parent
    (folder / "PAXGUSDT-aggTrades-2024-01-12.zip.CHECKSUM").write_bytes(b"\xff\xfe  x\n")
    text = _report(stores)
    assert "- **Sin verificar**: `PAXGUSDT-aggTrades-2024-01-12.zip` (no coincide)" in text


# ---------------------------------------------------------------------------
# paxg-aggtrades: descarga por comando (fetcher falso, sin red)
# ---------------------------------------------------------------------------

_DEC = DumpRef("spot", "PAXGUSDT", "aggTrades", None, "2023-12", "monthly")
_FEB_1 = lambda: datetime(2024, 2, 1, 3, 0, tzinfo=UTC)  # noqa: E731  hoy UTC = 2024-02-01


def _served_agg_month(period: str, rows: list[str]) -> dict:
    ref = DumpRef("spot", "PAXGUSDT", "aggTrades", None, period, "monthly")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(ref.filename.removesuffix(".zip") + ".csv", "\n".join(rows) + "\n")
    data = buf.getvalue()
    return {ref.url: data, ref.checksum_url: f"{hashlib.sha256(data).hexdigest()}  {ref.filename}\n".encode()}


def test_cli_paxg_aggtrades_then_report_reads_what_was_downloaded(stores):
    """Diciembre en 404 (antes del listado), enero bajado y verificado, febrero en curso no se pide."""
    raw = stores["tmp"] / "raw_bajado"
    routes = _served_agg_month("2024-01", _agg_rows("2024-01-12", 0))
    http = FakeHttp(routes)
    out = io.StringIO()
    args = ["paxg-aggtrades", "--since", "2023-12-01", "--raw", str(raw)]
    assert main(args, http=http, clock=_FEB_1, out=out) == 0
    assert "1 bajados, 0 ya en disco, 1 meses previos al listado, 0 faltantes" in out.getvalue()
    assert not any("2024-02" in url or "/daily/" in url for url in http.calls)

    http = FakeHttp(routes)
    out = io.StringIO()
    assert main(args, http=http, clock=_FEB_1, out=out) == 0
    assert "0 bajados, 1 ya en disco" in out.getvalue()
    # Enero ya esta verificado en disco: solo se vuelve a preguntar por el mes no listado.
    assert http.calls == [_DEC.checksum_url, _DEC.url]

    out = io.StringIO()
    report = [a if a != str(stores["raw"]) else str(raw) for a in _report_args(stores)]
    assert main(report, http=FakeHttp({}), out=out) == 0
    text = out.getvalue()
    assert "Fuente: 1 archivos (`PAXGUSDT-aggTrades-2024-01.zip`" in text
    assert "Verificacion: 1 de 1 con `.CHECKSUM` que coincide." in text
    assert "| spread por hora, bps (todas) | 1 |" in text


def test_cli_paxg_aggtrades_bad_checksum_exits_1_and_writes_nothing(tmp_path):
    routes = _served_agg_month("2024-01", _agg_rows("2024-01-12", 0))
    url = next(u for u in routes if u.endswith(".zip"))
    routes[url] += b"x"
    out = io.StringIO()
    code = main(
        ["paxg-aggtrades", "--since", "2024-01-01", "--raw", str(tmp_path / "raw")],
        http=FakeHttp(routes),
        clock=_FEB_1,
        out=out,
    )
    assert code == 1
    assert "spot PAXGUSDT: ChecksumMismatch" in out.getvalue()
    assert not any(p.suffix == ".zip" for p in tmp_path.rglob("*"))


def test_cli_paxg_aggtrades_lists_missing_months(tmp_path):
    routes = _served_agg_month("2023-11", _agg_rows("2023-11-10", 0))  # diciembre en 404
    out = io.StringIO()
    code = main(
        ["paxg-aggtrades", "--since", "2023-11-01", "--raw", str(tmp_path / "raw")],
        http=FakeHttp(routes),
        clock=_FEB_1,
        out=out,
    )
    assert code == 0
    assert "faltante: PAXGUSDT-aggTrades-2023-12.zip" in out.getvalue()


def test_cli_paxg_aggtrades_rejects_since_after_today(tmp_path):
    http = FakeHttp({})
    with pytest.raises(SystemExit) as exc:
        main(["paxg-aggtrades", "--since", "2024-02-02", "--raw", str(tmp_path)], http=http, clock=_FEB_1)
    assert exc.value.code == 2
    assert http.calls == []
