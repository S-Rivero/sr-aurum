"""
Benchmarks del exploratorio (`research/benchmarks.py`, paso 9c, seccion 4 del
diseño): alineacion diaria, cartera rebalanceada, comprar y mantener y
deflactor.

Casos armados a mano, con la cuenta en unidades de equity (cuanto vale cada
posicion, cuanto rota, cuanto se paga) y no con la formula del modulo. Costo
`c = 0,001` por lado: grande a proposito, para que se vea. Las series entran
como entran en el runner: el oro indexado por disponibilidad (un dia despues de
su fecha), el BTC por la etiqueta de su vela.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from sr_aurum.backtest.position import CostSpec
from sr_aurum.research.benchmarks import (
    align_daily,
    buy_and_hold,
    compound_discount_rate,
    deflate,
    rebalanced_portfolio,
)

COST = CostSpec(0.0008, 0.0002)  # c = 0,001
FREE = CostSpec(0.0, 0.0)


def _days(*dates: str) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(list(dates)), tz="UTC")


def _series(dates: pd.DatetimeIndex, values) -> pd.Series:
    return pd.Series(np.asarray(values, dtype=float), index=dates)


def _approx(value: float):
    return pytest.approx(value, rel=1e-12)


# ---------------------------------------------------------------------------
# align_daily
# ---------------------------------------------------------------------------


def test_align_daily_carries_gold_over_weekend_and_keeps_its_one_day_delay():
    # BTC con etiqueta D, los siete dias. Oro cotizado de lunes a viernes (6 a 10 de mayo)
    # y disponible un dia despues: martes a sabado. El viernes (100 -> 110) se conoce el sabado.
    btc = _series(pd.date_range("2024-05-07", "2024-05-13", freq="D", tz="UTC"), np.arange(1, 8))
    gold = _series(pd.date_range("2024-05-07", "2024-05-11", freq="D", tz="UTC"), [100, 101, 102, 103, 110])

    frame = align_daily({"btc": btc, "gold": gold})

    assert list(frame.columns) == ["btc", "gold"]
    assert list(frame.index) == list(btc.index)
    # El jueves figura el cierre del miercoles: el viernes todavia no se conoce.
    assert frame.loc["2024-05-10", "gold"] == 103
    # El sabado aparece el cierre del viernes; sabado, domingo y lunes lo arrastran
    # (el del lunes recien se conoce el martes).
    assert list(frame.loc["2024-05-11":"2024-05-13", "gold"]) == [110, 110, 110]
    assert list(frame["btc"]) == list(np.arange(1, 8))


def test_align_daily_has_nothing_before_the_first_datum_of_a_series():
    a = _series(_days("2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"), [1, 2, 3, 4])
    b = _series(_days("2024-01-03", "2024-01-04"), [30, 40])

    frame = align_daily({"a": a, "b": b})

    assert frame["b"].isna().tolist() == [True, True, False, False]
    assert frame["b"].tolist()[2:] == [30, 40]
    assert frame["a"].tolist() == [1, 2, 3, 4]


def test_align_daily_is_the_union_of_dates_sorted_and_does_not_touch_its_inputs():
    a = _series(_days("2024-01-01", "2024-01-05"), [1, 5])
    b = _series(_days("2024-01-03"), [3])
    before = (a.copy(), b.copy())

    frame = align_daily({"a": a, "b": b})

    assert list(frame.index) == list(_days("2024-01-01", "2024-01-03", "2024-01-05"))
    assert frame["a"].tolist() == [1, 1, 5]
    assert frame["b"].isna().tolist() == [True, False, False]
    pd.testing.assert_series_equal(a, before[0])
    pd.testing.assert_series_equal(b, before[1])


def test_align_daily_accepts_nullable_integer_series():
    # Asi llegan las velas y las series externas: enteros escalados con NA.
    ints = pd.Series(pd.array([100, 200], dtype="Int64"), index=_days("2024-01-01", "2024-01-02"))

    frame = align_daily({"x": ints})

    assert frame["x"].dtype == np.float64
    assert frame["x"].tolist() == [100.0, 200.0]


def test_align_daily_rejects_empty_dict_repeated_dates_and_unsorted_index():
    with pytest.raises(ValueError, match="no hay series"):
        align_daily({})
    repeated = _series(_days("2024-01-01", "2024-01-01"), [1, 2])
    with pytest.raises(ValueError, match="repetidas"):
        align_daily({"x": repeated})
    unsorted = _series(_days("2024-01-02", "2024-01-01"), [1, 2])
    with pytest.raises(ValueError, match="creciente"):
        align_daily({"x": unsorted})


# ---------------------------------------------------------------------------
# rebalanced_portfolio: 50/50
# ---------------------------------------------------------------------------


def _fifty_fifty_frame() -> pd.DataFrame:
    """Del 26/2 al 3/4 de 2024. BTC se duplica el 28/2 y sube 10% el 2/4. El oro no se mueve."""
    index = pd.date_range("2024-02-26", "2024-04-03", freq="D", tz="UTC")
    btc = np.where(index >= pd.Timestamp("2024-02-28", tz="UTC"), 2.0, 1.0)
    btc = np.where(index >= pd.Timestamp("2024-04-02", tz="UTC"), 2.2, btc)
    return pd.DataFrame({"btc": btc, "gold": 1.0}, index=index)


def test_fifty_fifty_pays_entry_on_the_whole_capital_and_the_rebalance_only_on_what_rotates():
    equity = rebalanced_portfolio(_fifty_fifty_frame(), {"btc": 0.5, "gold": 0.5}, COST)

    # Inicio: de caja a 50/50 rota todo el capital: 1 - 0,001 = 0,999 (0,4995 en cada una).
    assert equity.iloc[0] == _approx(0.999)
    assert equity["2024-02-27"] == _approx(0.999)
    # BTC se duplica el 28/2: 0,999 + 0,4995 = 1,4985. No se rebalancea: ni el 28/2 ni el 1/3
    # (primer dia de marzo, pero el mismo trimestre).
    assert equity["2024-02-28"] == _approx(1.4985)
    assert equity["2024-03-01"] == _approx(1.4985)
    assert equity["2024-03-31"] == _approx(1.4985)
    # 1/4, primer cierre del segundo trimestre: objetivo 0,74925 en cada una; BTC vale 0,999
    # y el oro 0,4995, asi que rotan 0,24975 + 0,24975 = 0,4995 y el costo es 0,0004995,
    # no 0,001 x 1,4985.
    assert equity["2024-04-01"] == _approx(1.4985 - 0.0004995)
    # Despues del rebalanceo cada pata vale 0,74900025; BTC sube 10% el 2/4.
    assert equity["2024-04-02"] == _approx(0.74900025 * (1.1 + 1.0))
    assert equity["2024-04-03"] == _approx(0.74900025 * 2.1)
    assert equity.name == "equity"
    assert list(equity.index) == list(_fifty_fifty_frame().index)


def test_fifty_fifty_without_cost_is_the_plain_rebalanced_product():
    equity = rebalanced_portfolio(_fifty_fifty_frame(), {"btc": 0.5, "gold": 0.5}, FREE)

    # Sin costo: 1,5 antes del rebalanceo, 0,75 en cada pata despues.
    assert equity["2024-03-31"] == _approx(1.5)
    assert equity["2024-04-01"] == _approx(1.5)
    assert equity["2024-04-03"] == _approx(0.75 * 2.1)


def test_rebalance_falls_on_the_first_available_row_of_the_quarter_across_a_year_change():
    # 1 de enero ausente: el primer cierre del trimestre es el 2/1. El 29/12 y el 2/1 son
    # trimestres distintos aunque el mes de uno sea mayor que el del otro.
    index = _days("2023-12-27", "2023-12-28", "2023-12-29", "2024-01-02", "2024-01-03")
    frame = pd.DataFrame({"btc": [1.0, 2.0, 2.0, 2.0, 2.0], "gold": 1.0}, index=index)

    equity = rebalanced_portfolio(frame, {"btc": 0.5, "gold": 0.5}, COST)

    assert equity["2023-12-28"] == _approx(1.4985)
    assert equity["2023-12-29"] == _approx(1.4985)
    assert equity["2024-01-02"] == _approx(1.4985 - 0.0004995)
    assert equity["2024-01-03"] == _approx(1.4985 - 0.0004995)


def test_lagged_gold_moves_the_portfolio_the_day_after_its_date():
    # El oro sube el viernes 10/5 y se conoce el sabado 11/5: ahi se mueve la cartera.
    btc = _series(pd.date_range("2024-05-07", "2024-05-13", freq="D", tz="UTC"), [1.0] * 7)
    gold = _series(pd.date_range("2024-05-07", "2024-05-11", freq="D", tz="UTC"), [100, 100, 100, 100, 110])

    equity = rebalanced_portfolio(align_daily({"btc": btc, "gold": gold}), {"btc": 0.5, "gold": 0.5}, FREE)

    assert equity["2024-05-10"] == _approx(1.0)
    assert equity["2024-05-11"] == _approx(0.5 + 0.5 * 1.1)
    assert equity["2024-05-12"] == _approx(1.05)  # el domingo el oro se arrastra: no mueve nada
    assert equity["2024-05-13"] == _approx(1.05)


# ---------------------------------------------------------------------------
# rebalanced_portfolio: equiponderada
# ---------------------------------------------------------------------------


def _mid_window_frame() -> pd.DataFrame:
    """A desde el 2/1; B empieza el 15/2 (5), se duplica el 1/3 y baja a 8 el 2/4. A se duplica el 1/4."""
    index = _days("2024-01-02", "2024-02-01", "2024-02-15", "2024-03-01", "2024-04-01", "2024-04-02")
    return pd.DataFrame(
        {
            "a": [1.0, 1.0, 1.0, 1.0, 2.0, 2.2],
            "b": [np.nan, np.nan, 5.0, 10.0, 10.0, 8.0],
        },
        index=index,
    )


def test_equal_weight_series_that_appears_mid_window_enters_at_the_next_rebalance():
    equity = rebalanced_portfolio(_mid_window_frame(), None, COST)

    # Solo A existe al inicio: rota todo el capital.
    assert equity["2024-01-02"] == _approx(0.999)
    # B aparece el 15/2 y se duplica el 1/3, pero todavia no se tiene: el equity no se mueve.
    assert equity["2024-02-15"] == _approx(0.999)
    assert equity["2024-03-01"] == _approx(0.999)
    # 1/4: A vale 1,998. Objetivo 0,999 y 0,999 (B existe desde el 15/2): rotan 0,999 + 0,999
    # = 1,998, costo 0,001998; queda 0,998001 en cada una.
    assert equity["2024-04-01"] == _approx(1.998 - 0.001998)
    # 2/4: A x1,1, B x0,8.
    assert equity["2024-04-02"] == _approx(0.998001 * (1.1 + 0.8))


def test_equal_weight_with_every_series_present_from_the_start_splits_evenly():
    index = _days("2024-01-02", "2024-01-03")
    frame = pd.DataFrame({"a": [1.0, 1.1], "b": [1.0, 1.0], "c": [1.0, 0.9], "d": [1.0, 1.0]}, index=index)

    equity = rebalanced_portfolio(frame, None, FREE)

    assert equity.iloc[0] == _approx(1.0)
    assert equity.iloc[1] == _approx(0.25 * (1.1 + 1.0 + 0.9 + 1.0))


def test_equal_weight_ignores_series_not_started_even_if_they_hold_nan_until_the_end():
    index = _days("2024-01-02", "2024-01-03")
    frame = pd.DataFrame({"a": [1.0, 1.1], "never": [np.nan, np.nan]}, index=index)

    equity = rebalanced_portfolio(frame, None, FREE)

    assert equity.tolist() == [_approx(1.0), _approx(1.1)]


def test_portfolio_leaves_out_columns_without_weight():
    index = _days("2024-01-02", "2024-01-03")
    frame = pd.DataFrame({"a": [1.0, 2.0], "b": [1.0, 1.0], "otra": [1.0, 100.0]}, index=index)

    equity = rebalanced_portfolio(frame, {"a": 0.5, "b": 0.5}, FREE)

    assert equity.iloc[1] == _approx(1.5)


def test_portfolio_rejects_bad_inputs():
    index = _days("2024-01-02", "2024-01-03")
    frame = pd.DataFrame({"a": [1.0, 1.0], "b": [1.0, 1.0]}, index=index)
    with pytest.raises(ValueError, match="suman 1"):
        rebalanced_portfolio(frame, {"a": 0.5, "b": 0.6}, COST)
    with pytest.raises(ValueError, match="no negativos"):
        rebalanced_portfolio(frame, {"a": 1.5, "b": -0.5}, COST)
    with pytest.raises(ValueError, match="no estan en los cierres"):
        rebalanced_portfolio(frame, {"a": 0.5, "z": 0.5}, COST)
    late = pd.DataFrame({"a": [1.0, 1.0], "b": [np.nan, 1.0]}, index=index)
    with pytest.raises(ValueError, match="primera fila"):
        rebalanced_portfolio(late, {"a": 0.5, "b": 0.5}, COST)
    holes = pd.DataFrame({"a": [1.0, np.nan, 1.0]}, index=_days("2024-01-02", "2024-01-03", "2024-01-04"))
    with pytest.raises(ValueError, match="huecos"):
        rebalanced_portfolio(holes, None, COST)
    with pytest.raises(ValueError, match="no positivos"):
        rebalanced_portfolio(pd.DataFrame({"a": [1.0, 0.0]}, index=index), None, COST)
    with pytest.raises(ValueError, match="costo"):
        rebalanced_portfolio(frame, None, CostSpec(0.5, 0.0))
    with pytest.raises(ValueError, match="vacios"):
        rebalanced_portfolio(frame.iloc[0:0], None, COST)
    with pytest.raises(ValueError, match="primera fila"):
        rebalanced_portfolio(pd.DataFrame({"a": [np.nan, 1.0]}, index=index), None, COST)


# ---------------------------------------------------------------------------
# buy_and_hold
# ---------------------------------------------------------------------------


def test_buy_and_hold_pays_one_cost_per_side():
    closes = _series(_days("2024-01-02", "2024-01-03", "2024-01-04"), [110.0, 121.0, 99.0])

    equity = buy_and_hold(100.0, closes, COST)

    # Entrada a 100: 0,999 de equity invertido. Las filas intermedias, netas solo de la entrada.
    assert equity.iloc[0] == _approx(0.999 * 1.1)
    assert equity.iloc[1] == _approx(0.999 * 1.21)
    # La ultima, ademas, de la salida sobre el nocional de salida: 0,999 x 0,999 x 0,99.
    assert equity.iloc[2] == _approx(0.998001 * 0.99)
    assert list(equity.index) == list(closes.index)


def test_buy_and_hold_matches_trade_net_of_the_engine():
    # Un trade largo de la apertura al ultimo cierre: mismo numero que `trade_net` (M2).
    from sr_aurum.backtest.position import trade_net

    closes = _series(_days("2024-01-02", "2024-01-03"), [105.0, 120.0])
    trade = {"entry_price": 100.0, "exit_price": 120.0, "gross_pct": 0.2, "funding_pct": 0.0}

    equity = buy_and_hold(100.0, closes, COST)

    assert equity.iloc[-1] == _approx(1.0 + trade_net(trade, COST))


def test_buy_and_hold_single_row_pays_both_sides_and_zero_cost_is_the_price_ratio():
    one = _series(_days("2024-01-02"), [100.0])
    assert buy_and_hold(100.0, one, COST).iloc[0] == _approx(0.998001)

    closes = _series(_days("2024-01-02", "2024-01-03"), [90.0, 150.0])
    assert buy_and_hold(100.0, closes, FREE).tolist() == [_approx(0.9), _approx(1.5)]


def test_buy_and_hold_rejects_bad_inputs():
    closes = _series(_days("2024-01-02", "2024-01-03"), [100.0, 101.0])
    with pytest.raises(ValueError, match="apertura"):
        buy_and_hold(0.0, closes, COST)
    with pytest.raises(ValueError, match="apertura"):
        buy_and_hold(float("nan"), closes, COST)
    with pytest.raises(ValueError, match="positivos"):
        buy_and_hold(100.0, _series(closes.index, [100.0, np.nan]), COST)
    with pytest.raises(ValueError, match="vacios"):
        buy_and_hold(100.0, closes.iloc[0:0], COST)
    with pytest.raises(ValueError, match="costo"):
        buy_and_hold(100.0, closes, CostSpec(0.6, 0.0))


# ---------------------------------------------------------------------------
# deflate
# ---------------------------------------------------------------------------


def test_deflate_with_constant_cpi_is_the_nominal_equity():
    equity = _series(
        pd.date_range("2024-01-01", "2024-01-06", freq="D", tz="UTC"), [1, 1.1, 1.2, 1.3, 1.4, 1.5]
    )
    cpi = _series(_days("2023-12-15"), [300.0])

    real = deflate(equity, cpi)

    assert real.tolist() == [_approx(v) for v in equity.tolist()]
    assert list(real.index) == list(equity.index)


def test_deflate_with_rising_cpi_uses_only_the_last_published_level():
    # 300 publicado el 15/12; 330 publicado el 4/1. Antes del 4/1 el nivel de precios es 300.
    equity = _series(pd.date_range("2024-01-01", "2024-01-06", freq="D", tz="UTC"), [1, 1, 1, 1, 1.1, 1.1])
    cpi = _series(_days("2023-12-15", "2024-01-04"), [300.0, 330.0])

    real = deflate(equity, cpi)

    assert real["2024-01-03"] == _approx(1.0)  # el 330 todavia no existe: no se usa
    assert real["2024-01-04"] == _approx(300.0 / 330.0)
    assert real["2024-01-05"] == _approx(1.1 * 300.0 / 330.0)
    assert real["2024-01-06"] == _approx(1.1 * 300.0 / 330.0)


def test_deflate_takes_the_base_from_the_first_row_not_from_the_first_cpi():
    # El IPC ya subio de 300 a 330 antes del primer dia del equity: la base es 330.
    equity = _series(_days("2024-02-01", "2024-02-02"), [1.0, 2.0])
    cpi = _series(_days("2023-12-15", "2024-01-15", "2024-02-02"), [300.0, 330.0, 363.0])

    real = deflate(equity, cpi)

    assert real.iloc[0] == _approx(1.0)
    assert real.iloc[1] == _approx(2.0 * 330.0 / 363.0)


def test_deflate_without_a_published_cpi_at_the_start_raises():
    equity = _series(_days("2024-01-01", "2024-01-02"), [1.0, 1.0])
    cpi = _series(_days("2024-01-02"), [300.0])  # recien se publica el 2/1

    with pytest.raises(ValueError, match="ningun valor publicado"):
        deflate(equity, cpi)


def test_deflate_rejects_bad_cpi():
    equity = _series(_days("2024-01-01", "2024-01-02"), [1.0, 1.0])
    with pytest.raises(ValueError, match="positivo"):
        deflate(equity, _series(_days("2023-12-01"), [0.0]))
    with pytest.raises(ValueError, match="positivo"):
        deflate(equity, _series(_days("2023-12-01", "2023-12-15"), [300.0, np.nan]))
    with pytest.raises(ValueError, match="vacio"):
        deflate(equity.iloc[0:0], _series(_days("2023-12-01"), [300.0]))


# ---------------------------------------------------------------------------
# compound_discount_rate
# ---------------------------------------------------------------------------


def test_compound_discount_rate_with_constant_rate_matches_the_closed_form():
    # 36 dias corridos al 3,6% anual, de a un dia: cada tramo rinde 0,036 / 360 = 1e-4.
    dates = pd.date_range("2024-03-01", periods=37, freq="D", tz="UTC")
    equity = compound_discount_rate(_series(dates, np.full(37, 3.6)))

    assert equity.iloc[0] == 1.0
    assert equity.iloc[1] == _approx(1.0001)
    assert equity.iloc[-1] == _approx((1.0 + 1e-4) ** 36)


def test_compound_discount_rate_counts_calendar_days_across_a_weekend():
    # Viernes 5 a lunes 8 de enero de 2024: el tramo son 3 dias de calendario, no 1 fila.
    rates = _series(_days("2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09"), [3.6, 7.2, 10.8, 99.0])

    equity = compound_discount_rate(rates)

    assert equity.tolist() == [
        1.0,
        _approx(1.0 + 0.036 / 360),  # jueves a viernes: 1 dia, rige la tasa del jueves
        _approx((1.0 + 0.036 / 360) * (1.0 + 0.072 * 3 / 360)),  # viernes a lunes: 3 dias, tasa del viernes
        _approx((1.0 + 0.036 / 360) * (1.0 + 0.072 * 3 / 360) * (1.0 + 0.108 / 360)),
    ]


def test_compound_discount_rate_starts_at_one_and_keeps_the_index():
    dates = _days("2024-01-02", "2024-01-03", "2024-01-05")
    equity = compound_discount_rate(_series(dates, [4.5, 4.6, 4.7]))

    assert equity.iloc[0] == 1.0
    assert list(equity.index) == list(dates)
    assert len(compound_discount_rate(_series(dates[:1], [4.5]))) == 1


def test_compound_discount_rate_has_no_lookahead():
    dates = pd.date_range("2024-01-01", periods=8, freq="D", tz="UTC")
    rates = _series(dates, [4.0, 4.2, 4.1, 3.9, 4.0, 4.3, 4.4, 4.5])

    full = compound_discount_rate(rates)

    # Agregar filas posteriores no cambia el equity ya calculado.
    for t in range(1, len(dates)):
        assert compound_discount_rate(rates.iloc[: t + 1]).tolist() == full.iloc[: t + 1].tolist()
    # La tasa de la ultima fila no rinde ningun tramo: cambiarla no cambia nada.
    changed = rates.copy()
    changed.iloc[-1] = 50.0
    assert compound_discount_rate(changed).tolist() == full.tolist()


def test_compound_discount_rate_rejects_bad_inputs():
    dates = _days("2024-01-02", "2024-01-03", "2024-01-04")
    with pytest.raises(ValueError, match="vacia"):
        compound_discount_rate(_series(dates[:0], []))
    with pytest.raises(ValueError, match="no finitos"):
        compound_discount_rate(_series(dates, [4.5, np.nan, 4.5]))
    with pytest.raises(ValueError, match="no finitos"):
        compound_discount_rate(_series(dates, [4.5, np.inf, 4.5]))
    with pytest.raises(ValueError, match="creciente"):
        compound_discount_rate(_series(dates[::-1], [4.5, 4.5, 4.5]))
    with pytest.raises(ValueError, match="repetidas"):
        compound_discount_rate(_series(dates[[0, 0, 1]], [4.5, 4.5, 4.5]))
    with pytest.raises(ValueError, match="fechas"):
        compound_discount_rate(pd.Series([4.5, 4.5]))
