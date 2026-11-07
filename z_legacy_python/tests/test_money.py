"""
Dinero en Decimal (FASE_2_DISENO.md, DM1, D16; seccion 6.1, "money y domain").

El contexto del motor, las puertas de entrada y salida, la tabla de redondeo
de DM1 fila por fila, y las precisiones por activo y la foto de una cuenta.
"""

from __future__ import annotations

import threading
from decimal import (
    ROUND_FLOOR,
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    Inexact,
    Rounded,
    getcontext,
    localcontext,
)
from fractions import Fraction

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import sr_aurum.domain.money as money
from sr_aurum.domain.account import (
    ACCOUNT_SLEEVE,
    AccountSnapshot,
    AssetBook,
    AssetSpec,
    PositionFoot,
    WalletTotal,
)
from sr_aurum.domain.money import (
    MONEY_CONTEXT,
    MoneyError,
    Rule,
    assert_clean_flags,
    from_config_number,
    from_scaled,
    from_text,
    is_multiple,
    money_context,
    quantize,
    ratio,
    require_money_context,
    split,
    to_float,
    to_scaled,
)
from sr_aurum.domain.types import InstrumentId

D = Decimal
E8 = D("0.00000001")
LONG, SHORT = +1, -1
BUY, SELL = +1, -1


def _settings_and_flags():
    ctx = getcontext()
    signals = list(ctx.traps)
    return (
        ctx.prec,
        ctx.rounding,
        tuple(bool(ctx.traps[s]) for s in signals),
        tuple(bool(ctx.flags[s]) for s in signals),
    )


# ---------------------------------------------------------------------------
# Entero del store <-> Decimal
# ---------------------------------------------------------------------------


@given(value=st.integers(-9 * 10**18, 9 * 10**18), exponent=st.sampled_from([-8, -2]))
def test_from_scaled_is_exact(value, exponent):
    got = from_scaled(value, exponent)
    assert type(got) is Decimal
    assert Fraction(got) == Fraction(value, 10**-exponent)


@pytest.mark.parametrize("value", [0, -1, 1, 10**8, -(10**8), 10**18, 9 * 10**18, -9 * 10**18])
def test_from_scaled_is_exact_at_the_borders(value):
    assert Fraction(from_scaled(value)) == Fraction(value, 10**8)
    assert to_scaled(from_scaled(value)) == value


@pytest.mark.parametrize("bad", [np.int64(5), True, 5.0, "5", D(5)])
def test_from_scaled_rejects_anything_but_int(bad):
    with pytest.raises(MoneyError):
        from_scaled(bad)


@given(
    value=st.integers(-9 * 10**18, 9 * 10**18),
    exponent=st.sampled_from([-8, -2]),
    extra=st.integers(1, 9),
)
def test_to_scaled_is_exact_or_raises(value, exponent, extra):
    assert to_scaled(from_scaled(value, exponent), exponent) == value
    finer = from_scaled(value * 10 + extra, exponent - 1)  # un digito mas que la unidad
    with pytest.raises(MoneyError):
        to_scaled(finer, exponent)


def test_to_scaled_never_truncates():
    assert to_scaled(D("100.12345678")) == 10_012_345_678
    assert to_scaled(D("100.123456780000")) == 10_012_345_678  # ceros de mas: exacto
    with pytest.raises(MoneyError):
        to_scaled(D("100.123456789"))
    with pytest.raises(MoneyError):
        to_scaled(100.12345678)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# El contexto del motor
# ---------------------------------------------------------------------------


def test_float_raises_inside_money_context():
    with money_context():
        with pytest.raises(FloatOperation):
            D(0.1)
        with pytest.raises(FloatOperation):
            D("1") < 0.5  # noqa: B015
        with pytest.raises(FloatOperation):
            D("1") > np.float64(0.5)  # noqa: B015
        with pytest.raises((TypeError, FloatOperation)):
            D("1") + np.float64(1)
        with pytest.raises((TypeError, FloatOperation)):
            D("1") + 0.5
    # Afuera del contexto del motor el mismo constructor pasa callado: el trap es del contexto.
    assert D(0.5) == D("0.5")


def test_float_equality_leaves_a_flag_that_fails_the_run(monkeypatch):
    with money_context():
        assert (D("0.1") == 0.1) is False  # no levanta: solo deja la bandera
        with pytest.raises(MoneyError, match="FloatOperation"):
            assert_clean_flags()

    # Sin la comparacion, la corrida queda limpia aunque los helpers redondeen.
    with money_context():
        quantize(D("1.23456789"), D("0.01"), Rule.CREDIT)
        ratio(D("1"), D("3"), E8, Rule.CHARGE)
        split(D("10"), D("1"), D("3"), E8)
        assert_clean_flags()

    # La misma igualdad, adentro de un helper (en su contexto anidado), tambien llega a la corrida.
    original = money._div_round

    def comparing(num, den, direction):
        _ = D("1") == 1.0
        return original(num, den, direction)

    monkeypatch.setattr(money, "_div_round", comparing)
    for call in (
        lambda: quantize(D("1.23456789"), D("0.01"), Rule.CREDIT),
        lambda: ratio(D("1"), D("3"), E8, Rule.CHARGE),
        lambda: split(D("10"), D("1"), D("3"), E8),
    ):
        with money_context():
            call()
            with pytest.raises(MoneyError, match="FloatOperation"):
                assert_clean_flags()


def test_assert_clean_flags_needs_the_money_context():
    with pytest.raises(MoneyError):
        assert_clean_flags()


def test_inexact_raises_outside_the_helpers():
    big = D("1234567890123456789012")  # 22 digitos: el producto tiene 43
    with money_context():
        with pytest.raises(Inexact):
            big * big
        with pytest.raises(Inexact):
            D("1") / D("3")
        assert big * D("1000") == D("1234567890123456789012000")  # exacto: no levanta

    # Los helpers redondean a proposito sin ensuciar el contexto de la corrida.
    with money_context() as ctx:
        assert quantize(D("1.23456789"), D("0.01"), Rule.CREDIT) == D("1.23")
        assert ratio(D("1"), D("3"), E8, Rule.CREDIT) == D("0.33333333")
        assert split(D("10"), D("1"), D("3"), E8) == D("3.33333333")
        assert not ctx.flags[Inexact]
        assert not ctx.flags[Rounded]

    # El producto intermedio de los helpers no se redondea callado: levanta.
    with money_context():
        with pytest.raises(Inexact):
            split(big, D("98765432109876543210.987"), D("3"), E8)  # total x part: 45 digitos
        with pytest.raises(Inexact):
            ratio(D("1"), D("3"), D("1E-50"), Rule.CREDIT)  # k x step: 50 digitos
    # Tambien fuera del contexto del motor: el de los helpers es propio.
    with pytest.raises(Inexact):
        split(big, D("98765432109876543210.987"), D("3"), E8)


@pytest.mark.parametrize(
    "call",
    [
        lambda: quantize(1, E8, Rule.QTY),
        lambda: quantize(0.5, E8, Rule.QTY),
        lambda: quantize(D("1"), 1, Rule.QTY),
        lambda: quantize(D("1"), 0.01, Rule.QTY),
        lambda: quantize(np.int64(1), E8, Rule.QTY),
        lambda: ratio(1, D("3"), E8, Rule.CREDIT),
        lambda: ratio(D("1"), 3, E8, Rule.CREDIT),
        lambda: ratio(D("1"), 3.0, E8, Rule.CREDIT),
        lambda: ratio(D("1"), D("3"), 1e-8, Rule.CREDIT),
        lambda: split(10, D("1"), D("3"), E8),
        lambda: split(D("10"), 1.0, D("3"), E8),
        lambda: split(D("10"), D("1"), 3, E8),
        lambda: split(D("10"), D("1"), D("3"), 1e-8),
        lambda: is_multiple(1, E8),
    ],
)
def test_helpers_require_decimal_inputs(call):
    with pytest.raises(MoneyError):
        call()


@pytest.mark.parametrize(
    "call",
    [
        lambda: quantize(D("NaN"), E8, Rule.QTY),
        lambda: quantize(D("1"), D("0"), Rule.QTY),
        lambda: quantize(D("1"), D("-0.01"), Rule.QTY),
        lambda: quantize(D("1"), D("Infinity"), Rule.QTY),
        lambda: quantize(D("1"), E8, "QTY"),
        lambda: ratio(D("1"), D("0"), E8, Rule.CHARGE),
        lambda: ratio(D("1"), D("3"), E8, Rule.LEVEL_ADVERSE),
        lambda: split(D("10"), D("1"), D("0"), E8),
    ],
)
def test_helpers_reject_bad_arguments(call):
    with pytest.raises(MoneyError):
        call()


def test_money_context_is_local():
    # Un contexto de afuera con valores que no son los de nadie: la corrida no los toca.
    with localcontext(Context(prec=17, rounding=ROUND_FLOOR, traps=[DivisionByZero])):
        before = _settings_and_flags()
        with money_context() as ctx:
            assert getcontext() is ctx
            assert ctx.prec == 40
            with pytest.raises(Inexact):
                D("1") / D("3")
            assert ctx.flags[Inexact]
        assert _settings_and_flags() == before
        assert getcontext().prec == 17
    assert not any(MONEY_CONTEXT.flags[s] for s in MONEY_CONTEXT.flags)

    # Dos hilos a la vez: uno adentro del contexto del motor y otro afuera.
    barrier = threading.Barrier(2)
    seen: dict[str, int] = {}

    def inside():
        with money_context():
            barrier.wait()
            seen["inside"] = getcontext().prec
            barrier.wait()

    def outside():
        barrier.wait()
        seen["outside"] = getcontext().prec
        barrier.wait()

    threads = [threading.Thread(target=inside), threading.Thread(target=outside)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert seen == {"inside": 40, "outside": 28}


def test_require_money_context():
    with pytest.raises(MoneyError):
        require_money_context()
    with money_context():
        require_money_context()
        getcontext().traps[Inexact] = False
        with pytest.raises(MoneyError):
            require_money_context()


# ---------------------------------------------------------------------------
# La tabla de DM1, fila por fila
# ---------------------------------------------------------------------------

TICK = D("0.5")  # un paso que no es potencia de 10


def _row01_order_qty():
    # Cantidad de una orden, compra o venta: hacia abajo, al stepSize.
    assert quantize(D("1.2349"), D("0.001"), Rule.QTY) == D("1.234")
    assert quantize(D("1.9"), TICK, Rule.QTY) == D("1.5")
    assert quantize(D("1.5"), TICK, Rule.QTY) == D("1.5")


def _row02_quote_order_qty():
    # Monto de una compra spot por monto: hacia abajo, a la precision del quote.
    assert quantize(D("100.123456789"), E8, Rule.CREDIT) == D("100.12345678")
    assert quantize(D("100.9"), TICK, Rule.CREDIT) == D("100.5")


def _row03_fill_quote_qty():
    # quote_qty = cantidad x precio: exacto si entra; si no, compra hacia arriba y venta hacia abajo.
    with money_context():
        exact = D("0.001") * D("50000.10")
        inexact = D("0.001") * D("12345.678912345")
    assert quantize(exact, E8, Rule.CHARGE) == quantize(exact, E8, Rule.CREDIT) == exact
    assert quantize(inexact, E8, Rule.CHARGE) == D("12.34567892")  # compra
    assert quantize(inexact, E8, Rule.CREDIT) == D("12.34567891")  # venta
    assert quantize(D("10.2"), TICK, Rule.CHARGE) == D("10.5")
    assert quantize(D("10.2"), TICK, Rule.CREDIT) == D("10.0")


def _row04_commission():
    # Comision: hacia arriba, a la precision del activo de la comision.
    with money_context():
        fee = D("12.34567891") * D("0.001")
    assert quantize(fee, E8, Rule.CHARGE) == D("0.01234568")
    assert quantize(D("0.1"), TICK, Rule.CHARGE) == D("0.5")


def _row05_funding():
    # Funding: pagado hacia arriba, cobrado hacia abajo; el signo se pone despues.
    magnitude = D("0.123456785")
    paid = -quantize(magnitude, E8, Rule.CHARGE)
    received = quantize(magnitude, E8, Rule.CREDIT)
    assert paid == D("-0.12345679")
    assert received == D("0.12345678")
    assert -quantize(D("1.2"), TICK, Rule.CHARGE) == D("-1.5")
    assert quantize(D("1.2"), TICK, Rule.CREDIT) == D("1.0")


def _row06_initial_margin():
    # Margen inicial quote_qty / L: hacia arriba.
    assert ratio(D("100.00000001"), D("3"), E8, Rule.CHARGE) == D("33.33333334")
    assert ratio(D("100"), D("3"), TICK, Rule.CHARGE) == D("33.5")
    assert ratio(D("100"), D("4"), E8, Rule.CHARGE) == D("25")  # exacto: no sube


def _row07_split():
    # Parte proporcional: mitad al par; el cierre total se lleva lo que queda.
    assert split(D("10"), D("1"), D("3"), E8) == D("3.33333333")
    assert split(D("0.00000005"), D("1"), D("2"), E8) == D("0.00000002")  # 2,5 -> 2 (par)
    assert split(D("0.00000007"), D("1"), D("2"), E8) == D("0.00000004")  # 3,5 -> 4 (par)
    assert split(D("0.00000006"), D("1"), D("3"), E8) == D("0.00000002")
    assert split(D("2.5"), D("1"), D("2"), TICK) == D("1.0")  # 1,25 = 2,5 ticks -> 2 ticks
    assert split(D("3.5"), D("1"), D("2"), TICK) == D("2.0")  # 1,75 = 3,5 ticks -> 4 ticks
    total = D("10.12345678")
    assert split(total, D("0.3"), D("0.3"), E8) is total


def _row08_usdm_realized_pnl():
    # PnL realizado de USD-M: sin redondeo propio, resta de dos montos ya cuantizados.
    with money_context() as ctx:
        q_reduce = D("12.34567891")
        b_assigned = D("12.00000003")
        assert LONG * (q_reduce - b_assigned) == D("0.34567888")
        assert SHORT * (q_reduce - b_assigned) == D("-0.34567888")
        assert not ctx.flags[Inexact]


def _row09_stop_level():
    # Stop, piso, trinquete, stop de escalera y disparo del trailing: hacia el lado adverso a la posicion.
    assert quantize(D("100.3"), TICK, Rule.LEVEL_ADVERSE, sign=LONG) == D("100.0")
    assert quantize(D("100.3"), TICK, Rule.LEVEL_ADVERSE, sign=SHORT) == D("100.5")
    assert quantize(D("95.123"), D("0.01"), Rule.LEVEL_ADVERSE, sign=LONG) == D("95.12")
    assert quantize(D("95.123"), D("0.01"), Rule.LEVEL_ADVERSE, sign=SHORT) == D("95.13")
    # Un piso sobre la entrada (largo en 100) redondea hacia el lado adverso: hacia la entrada.
    entry = D("100")
    floor_long = quantize(D("101.3"), TICK, Rule.LEVEL_ADVERSE, sign=LONG)
    assert entry < floor_long == D("101.0") < D("101.3")
    floor_short = quantize(D("98.7"), TICK, Rule.LEVEL_ADVERSE, sign=SHORT)
    assert D("98.7") < floor_short == D("99.0") < entry


def _row10_take_profit():
    # Take profit, escalon de la reaccion C, activacion del trailing: hacia el lado favorable.
    assert quantize(D("105.3"), TICK, Rule.LEVEL_FAVORABLE, sign=LONG) == D("105.5")
    assert quantize(D("94.7"), TICK, Rule.LEVEL_FAVORABLE, sign=SHORT) == D("94.5")


def _row11_liquidation_price():
    # Liquidacion: hacia el lado favorable (hacia la entrada): dispara un tick antes.
    assert quantize(D("80.3"), TICK, Rule.LEVEL_FAVORABLE, sign=LONG) == D("80.5")
    assert quantize(D("119.7"), TICK, Rule.LEVEL_FAVORABLE, sign=SHORT) == D("119.5")


def _row12_fill_with_slippage():
    # Fill de mercado con slippage, stop o trailing empeorado: contra la orden.
    with money_context():
        buy_raw = D("100.05") * D("1.0005")  # 100.100025
        sell_raw = D("100.05") * D("0.9995")  # 99.999975
    assert quantize(buy_raw, D("0.1"), Rule.FILL_WORSE, sign=BUY) == D("100.2")
    assert quantize(sell_raw, D("0.1"), Rule.FILL_WORSE, sign=SELL) == D("99.9")
    # La compra con slippage sube; un LEVEL_ADVERSE con el signo de la compra la bajaria.
    assert quantize(buy_raw, D("0.1"), Rule.LEVEL_ADVERSE, sign=BUY) == D("100.1")
    assert quantize(D("100.2"), TICK, Rule.FILL_WORSE, sign=BUY) == D("100.5")
    assert quantize(D("100.2"), TICK, Rule.FILL_WORSE, sign=SELL) == D("100.0")


def _row13_pct_over_leverage():
    # Un % sobre lo puesto a precio (pct / L), a 1e-8: abajo para un stop, arriba para lo demas.
    assert ratio(D("0.3"), D("7"), E8, Rule.CREDIT) == D("0.04285714")
    assert ratio(D("0.3"), D("7"), E8, Rule.CHARGE) == D("0.04285715")
    assert ratio(D("0.3"), D("3"), E8, Rule.CREDIT) == ratio(D("0.3"), D("3"), E8, Rule.CHARGE) == D("0.1")


def _row14_units():
    # Cuotas de un aporte hacia abajo y de un retiro hacia arriba, a 1e-18.
    step = D("1E-18")
    with money_context():
        numerator = D("100") * D("1000")
    equity = D("1100.5")
    issued = ratio(numerator, equity, step, Rule.CREDIT)
    redeemed = ratio(numerator, equity, step, Rule.CHARGE)
    exact = Fraction(100 * 1000) / Fraction(equity)
    assert Fraction(issued) < exact < Fraction(redeemed)
    assert Fraction(redeemed) - Fraction(issued) == Fraction(step)
    assert is_multiple(issued, step) and is_multiple(redeemed, step)


def _row15_ladder_entry_level():
    # Escalon de entrada de una escalera a la baja: hacia el lado adverso a la posicion que abriria.
    assert quantize(D("95.3"), TICK, Rule.LEVEL_ADVERSE, sign=LONG) == D("95.0")
    assert quantize(D("104.7"), TICK, Rule.LEVEL_ADVERSE, sign=SHORT) == D("105.0")


DM1_ROWS = [
    _row01_order_qty,
    _row02_quote_order_qty,
    _row03_fill_quote_qty,
    _row04_commission,
    _row05_funding,
    _row06_initial_margin,
    _row07_split,
    _row08_usdm_realized_pnl,
    _row09_stop_level,
    _row10_take_profit,
    _row11_liquidation_price,
    _row12_fill_with_slippage,
    _row13_pct_over_leverage,
    _row14_units,
    _row15_ladder_entry_level,
]


@pytest.mark.parametrize("row", DM1_ROWS, ids=lambda f: f.__name__.lstrip("_"))
def test_dm1_rounding_table_row_by_row(row):
    row()


def test_dm1_has_one_case_per_row():
    assert len(DM1_ROWS) == 15


@pytest.mark.parametrize("rule", [Rule.QTY, Rule.CHARGE, Rule.CREDIT])
def test_magnitude_rules_reject_negatives(rule):
    with pytest.raises(MoneyError):
        quantize(D("-0.894000001"), E8, rule)
    with pytest.raises(MoneyError):
        ratio(D("-1"), D("3"), E8, rule)
    with pytest.raises(MoneyError):
        ratio(D("1"), D("-3"), E8, rule)
    assert quantize(D("0"), E8, rule) == 0


@pytest.mark.parametrize("rule", [Rule.LEVEL_ADVERSE, Rule.LEVEL_FAVORABLE, Rule.FILL_WORSE])
@pytest.mark.parametrize("sign", [None, 0, 2, True, 1.0])
def test_signed_rules_require_a_sign(rule, sign):
    with pytest.raises(MoneyError):
        quantize(D("1"), TICK, rule, sign=sign)


@pytest.mark.parametrize("rule", [Rule.QTY, Rule.CHARGE, Rule.CREDIT, Rule.SPLIT])
@pytest.mark.parametrize("sign", [1, -1])
def test_unsigned_rules_reject_a_sign(rule, sign):
    with pytest.raises(MoneyError):
        quantize(D("1"), TICK, rule, sign=sign)


@pytest.mark.slow
@settings(max_examples=200, deadline=None)
@given(
    total_units=st.integers(0, 10**14),
    sizes=st.lists(st.integers(1, 10**10), min_size=1, max_size=12),
)
def test_split_parts_sum_exactly(total_units, sizes):
    total = from_scaled(total_units)
    whole = from_scaled(sum(sizes))
    remaining_total, remaining_qty = total, whole
    parts = []
    for size in sizes:
        q = from_scaled(size)
        exact = Fraction(remaining_total) * Fraction(q) / Fraction(remaining_qty)
        b = split(remaining_total, q, remaining_qty, E8)
        assert is_multiple(b, E8)
        assert abs(Fraction(b) - exact) <= Fraction(E8) / 2
        parts.append(b)
        with money_context():
            remaining_total -= b
            remaining_qty -= q
    assert remaining_qty == 0
    assert remaining_total == 0
    with money_context():
        assert sum(parts, D(0)) == total


# ---------------------------------------------------------------------------
# Texto, config y salida
# ---------------------------------------------------------------------------


def test_config_number_goes_through_repr():
    assert from_config_number(0.05) == D("0.05")
    assert from_config_number(0.05) != D(0.05)
    assert from_config_number(0.1) + from_config_number(0.2) == D("0.3")
    assert from_config_number(1e-05) == D("0.00001")
    assert from_config_number("0.05") == D("0.05")
    assert from_config_number(3) == D(3)
    for bad in (True, np.float64(0.05), float("nan"), float("inf"), D("0.05"), None, "1e-5"):
        with pytest.raises(MoneyError):
            from_config_number(bad)


def test_from_text_accepts_plain_decimals_only():
    got = from_text("0.00100000")
    assert got == D("0.001") and str(got) == "0.00100000"
    assert from_text("-12") == D(-12)
    assert from_text("+3.5") == D("3.5")
    for bad in ("NaN", "nan", "Infinity", "inf", "1E+3", "1e-8", " 1", "1 ", "", "1.", ".5", "0x10", "1_000"):
        with pytest.raises(MoneyError):
            from_text(bad)
    with pytest.raises(MoneyError):
        from_text(1)  # type: ignore[arg-type]


def test_to_float_is_the_only_exit():
    assert to_float(D("0.5")) == 0.5
    assert type(to_float(D("0.5"))) is float
    for bad in (0.5, 1, D("NaN")):
        with pytest.raises(MoneyError):
            to_float(bad)


def test_is_multiple():
    assert is_multiple(D("1.5"), TICK)
    assert not is_multiple(D("1.25"), TICK)
    assert is_multiple(D("-3"), TICK)
    assert is_multiple(D("0"), E8)
    assert is_multiple(D("0.00100000"), D("0.001"))
    assert not is_multiple(D("0.000000001"), E8)


def test_money_error_is_not_a_value_error():
    assert not issubclass(MoneyError, ValueError)


# ---------------------------------------------------------------------------
# Precisiones por activo y foto de la cuenta
# ---------------------------------------------------------------------------


def test_asset_book_has_no_default():
    book = AssetBook([AssetSpec("USDT", E8), AssetSpec("BTC", E8)])
    assert book.precision("USDT") == E8
    assert book.assets() == frozenset({"USDT", "BTC"})
    with pytest.raises(KeyError, match="BTC"):  # el mensaje lista los conocidos
        book.precision("BNB")
    assert not hasattr(book, "get")


def test_asset_book_rejects_bad_specs():
    with pytest.raises(ValueError, match="repetido"):
        AssetBook([AssetSpec("USDT", E8), AssetSpec("USDT", D("0.01"))])
    with pytest.raises(MoneyError):
        AssetSpec("USDT", 1e-8)  # type: ignore[arg-type]
    with pytest.raises(MoneyError):
        AssetSpec("USDT", D("0"))
    with pytest.raises(ValueError):
        AssetSpec("", E8)


def test_account_snapshot_carries_decimals_only():
    btc = InstrumentId("usdm_perp", "BTCUSDT")
    snap = AccountSnapshot(
        at=0,
        wallets=(WalletTotal("usdm_perp", "USDT", D("1000")),),
        positions=(PositionFoot(btc, D("-0.002"), D("33.4"), D("100.2")),),
    )
    assert snap.positions[0].qty < 0
    with pytest.raises(MoneyError):
        WalletTotal("spot", "USDT", 1000.0)  # type: ignore[arg-type]
    with pytest.raises(MoneyError):
        PositionFoot(btc, D("1"), D("1"), 1)  # type: ignore[arg-type]
    assert ACCOUNT_SLEEVE == "cuenta"
