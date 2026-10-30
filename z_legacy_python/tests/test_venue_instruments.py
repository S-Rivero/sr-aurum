"""
Specs por instrumento, cuantizacion y rechazo antes de mandar (FASE_2_DISENO.md, DM1, DM2, D24, D29; 6.1).

Todo corre adentro de `money_context()`, como el motor: un float o un
redondeo sin `Rule` levanta.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from sr_aurum.domain.money import MoneyError, Rule, is_multiple, money_context
from sr_aurum.domain.types import InstrumentId
from sr_aurum.venue.instruments import (
    NEUTRAL_SOURCE,
    UNASSIGNED_GROUP,
    ExchangeInfoError,
    InstrumentSpec,
    MarginBracket,
    OrderRejected,
    RejectReason,
    SpecBook,
    SpecError,
    TrailingLimits,
    flat_after_fill,
    is_unsellable,
    load_spec_book,
    neutral_spec_book,
    parse_exchange_info,
    quantize_price,
    quantize_qty,
    validate_order,
    validate_trailing,
)

D = Decimal
REPO = Path(__file__).resolve().parents[1]
INSTRUMENTS_YAML = REPO / "config" / "venue" / "instruments.yaml"
ASSETS_YAML = REPO / "config" / "venue" / "assets.yaml"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "venue"

BTC_SPOT = InstrumentId("spot", "BTCUSDT")
BTC_PERP = InstrumentId("usdm_perp", "BTCUSDT")
T_2020 = 1577836800000  # 2020-01-01T00:00:00Z
T_CHANGE = 1698796800000  # 2023-11-01T00:00:00Z
T_2024 = 1704067200000  # 2024-01-01T00:00:00Z


@pytest.fixture(autouse=True)
def _money():
    with money_context():
        yield


@pytest.fixture(scope="module")
def book() -> SpecBook:
    with money_context():
        return load_spec_book(INSTRUMENTS_YAML, ASSETS_YAML)


def _spec(**over) -> InstrumentSpec:
    base = dict(
        id=BTC_SPOT,
        base="BTC",
        quote="USDT",
        tick_size=D("0.01"),
        step_size=D("0.00001"),
        min_qty=D("0.0001"),
        max_qty=D("9000"),
        min_notional=D("5"),
        group="crypto",
        brackets=(),
        trailing=TrailingLimits(step=D("0.0001"), minimum=D("0.0010"), maximum=D("0.2000")),
        valid_from_ms=0,
        valid_to_ms=None,
        source="manual:test",
    )
    base.update(over)
    return InstrumentSpec(**base)


def _perp(**over) -> InstrumentSpec:
    base = dict(
        id=BTC_PERP,
        tick_size=D("0.10"),
        step_size=D("0.001"),
        min_qty=D("0.001"),
        max_qty=None,
        min_notional=D("100"),
        brackets=(MarginBracket(D("300000"), D("0.004"), D("0"), 150),),
        trailing=TrailingLimits(step=D("0.001"), minimum=D("0.001"), maximum=D("0.100")),
    )
    base.update(over)
    return _spec(**base)


# ---------------------------------------------------------------------------
# F2.5: una venta cuantizada nunca pasa del saldo
# ---------------------------------------------------------------------------


_STEPS = st.sampled_from([D("1"), D("0.1"), D("0.001"), D("0.00001"), D("0.00000001"), D("0.5"), D("0.025")])
_BALANCES = st.integers(min_value=0, max_value=10**17).map(lambda n: D(n).scaleb(-8))


@pytest.mark.slow
@settings(max_examples=400, deadline=None)
@given(balance=_BALANCES, step=_STEPS)
def test_quantized_sell_never_exceeds_balance(balance, step):
    with money_context():
        spec = _spec(step_size=step, min_qty=D(0), max_qty=None, tick_size=D("0.00000001"))
        qty = quantize_qty(spec, balance)
        assert qty <= balance
        assert is_multiple(qty, step)
        assert balance - qty < step  # el mayor multiplo que entra, no uno menos


def test_quantize_qty_rounds_down_and_rejects_negative():
    spec = _spec()
    assert quantize_qty(spec, D("0.123456789")) == D("0.12345")
    assert quantize_qty(spec, D("0.00000999")) == 0
    with pytest.raises(MoneyError):
        quantize_qty(spec, D("-0.1"))


def test_quantize_price_uses_the_named_rule_and_the_tick():
    spec = _spec()
    assert quantize_price(spec, D("100.019"), Rule.LEVEL_ADVERSE, +1) == D("100.01")
    assert quantize_price(spec, D("100.011"), Rule.LEVEL_ADVERSE, -1) == D("100.02")
    assert quantize_price(spec, D("100.011"), Rule.FILL_WORSE, +1) == D("100.02")
    tick_half = _spec(tick_size=D("0.5"))
    assert quantize_price(tick_half, D("100.2"), Rule.LEVEL_FAVORABLE, +1) == D("100.5")
    with pytest.raises(MoneyError):
        quantize_price(spec, D("100.011"), Rule.LEVEL_ADVERSE, 0)


# ---------------------------------------------------------------------------
# F2.6: rechazo antes de mandar
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "qty, price, reason",
    [
        (D("0.00009"), D("60000"), RejectReason.BELOW_MIN_QTY),
        (D("0"), D("60000"), RejectReason.BELOW_MIN_QTY),
        (D("0.000105"), D("60000"), RejectReason.QTY_NOT_ON_STEP),
        (D("0.001"), D("60000.005"), RejectReason.PRICE_NOT_ON_TICK),
        (D("9000.00001"), D("60000"), RejectReason.ABOVE_MAX_QTY),
        (D("0.0001"), D("49999.99"), RejectReason.BELOW_MIN_NOTIONAL),  # 4,999999 < 5
    ],
)
def test_validate_order_rejects_before_sending(qty, price, reason):
    with pytest.raises(OrderRejected) as exc:
        validate_order(_spec(), qty, price)
    assert exc.value.reason is reason
    assert not isinstance(exc.value, ValueError)


def test_validate_order_accepts_the_borders():
    validate_order(_spec(), D("0.0001"), D("50000"))  # nocional justo 5
    validate_order(_spec(), D("9000"), D("60000"))  # justo el maximo


def test_unknown_instrument_is_an_error_with_the_known_ones(book):
    with pytest.raises(KeyError, match="BTCUSDT"):
        book.spec(InstrumentId("spot", "NOPEUSDT"), T_2024)


# ---------------------------------------------------------------------------
# DM2: filas por fecha, sin solape ni hueco
# ---------------------------------------------------------------------------


def test_spec_book_picks_the_row_by_date(book):
    assert book.spec(BTC_PERP, T_2020).min_notional == D("5")
    assert book.spec(BTC_PERP, T_CHANGE - 1).min_notional == D("5")
    assert book.spec(BTC_PERP, T_CHANGE).min_notional == D("100")  # valid_to es exclusivo
    assert book.spec(BTC_PERP, T_2024).min_notional == D("100")
    assert book.spec(BTC_SPOT, T_2020).tick_size == D("0.01")


def _two_rows(first_to: int | None, second_from: int) -> list[InstrumentSpec]:
    return [
        _perp(valid_from_ms=0, valid_to_ms=first_to, min_notional=D("5")),
        _perp(valid_from_ms=second_from, valid_to_ms=None),
    ]


@pytest.mark.parametrize(
    "first_to, second_from, match",
    [
        (T_CHANGE, T_CHANGE - 1, "solapadas"),
        (None, T_CHANGE, "solapadas"),
        (T_CHANGE, T_CHANGE + 1, "hueco"),
    ],
)
def test_overlapping_or_gapped_rows_are_rejected(first_to, second_from, match):
    from sr_aurum.domain.account import AssetBook, AssetSpec

    assets = AssetBook([AssetSpec("BTC", D("0.00000001")), AssetSpec("USDT", D("0.00000001"))])
    with pytest.raises(SpecError, match=match):
        SpecBook(_two_rows(first_to, second_from), assets, name="t", declarations=["x"])
    SpecBook(_two_rows(T_CHANGE, T_CHANGE), assets, name="t", declarations=["x"])  # contiguas: pasa


def test_date_before_the_first_row_is_an_error(book):
    with pytest.raises(KeyError, match="sin spec vigente"):
        book.spec(BTC_PERP, T_2020 - 10**12)


# ---------------------------------------------------------------------------
# El YAML real y su validacion
# ---------------------------------------------------------------------------


def test_versioned_spec_book_loads_with_the_first_bracket_of_each_perp(book):
    firsts = {
        "BTCUSDT": (D("300000"), D("0.004"), 150),
        "ETHUSDT": (D("300000"), D("0.004"), 150),
        "SOLUSDT": (D("50000"), D("0.005"), 100),
        "XRPUSDT": (D("40000"), D("0.005"), 100),
        "DOGEUSDT": (D("80000"), D("0.0065"), 75),
    }
    for symbol, (cap, mmr, lev) in firsts.items():
        spec = book.spec(InstrumentId("usdm_perp", symbol), T_2024)
        b = spec.brackets[0]
        assert (b.notional_cap, b.mmr, b.maint_amount, b.max_leverage) == (cap, mmr, D(0), lev)
        assert spec.source.startswith("manual:") and "[VERIFICAR]" in spec.source
    for instrument in book.instruments():
        spec = book.spec(instrument, T_2024)
        assert spec.source.startswith("manual:")
        assert bool(spec.brackets) == (instrument.market == "usdm_perp")
    assert book.declarations and book.name


_ROW = """\
  - id: {{market: spot, symbol: BTCUSDT}}
    base: BTC
    quote: USDT
    group: crypto
    tick_size: "{tick}"
    step_size: "{step}"
    min_qty: "{step}"
    min_notional: "5"
    valid_from: 2017-08-17T00:00:00Z
    source: "manual:test"
"""


def _write_book(tmp_path: Path, rows: str) -> tuple[Path, Path]:
    inst = tmp_path / "instruments.yaml"
    inst.write_text(f'name: "t"\ndeclares: ["x"]\ninstruments:\n{rows}', encoding="utf-8")
    assets = tmp_path / "assets.yaml"
    assets.write_text(
        'assets:\n  BTC: {precision: "0.00000001"}\n  USDT: {precision: "0.00000001"}\n'
        '  ETH: {precision: "0.00000001"}\n',
        encoding="utf-8",
    )
    return inst, assets


def test_real_spec_book_requires_tick_times_step_in_quote_precision(tmp_path):
    inst, assets = _write_book(tmp_path, _ROW.format(tick="0.01", step="0.000001"))  # 1e-8: pasa
    assert load_spec_book(inst, assets).spec(BTC_SPOT, T_2024).step_size == D("0.000001")
    inst, assets = _write_book(tmp_path, _ROW.format(tick="0.001", step="0.000001"))  # 1e-9
    with pytest.raises(SpecError, match="multiplo de la precision"):
        load_spec_book(inst, assets)


@pytest.mark.parametrize(
    "edit, match",
    [
        (lambda r: r.replace('min_notional: "5"', "min_notional: 5"), "entre comillas"),
        (lambda r: r.replace('min_notional: "5"', 'min_notional: "0"'), "min_notional positivo"),
        (lambda r: r.replace("    group: crypto\n", ""), "faltantes"),
        (lambda r: r + "    color: rojo\n", "desconocidas"),
        (lambda r: r.replace("2017-08-17T00:00:00Z", "2017-08-17"), "zona UTC"),
        (lambda r: r.replace('source: "manual:test"', 'source: "de memoria"'), "empezar con"),
        (lambda r: r.replace("group: crypto", f"group: {UNASSIGNED_GROUP}"), "asignar uno"),
        (lambda r: r.replace("symbol: BTCUSDT}", "symbol: BTCUSDT}\n    brackets: []"), "brackets"),
        (lambda r: r.replace("quote: USDT", "quote: EUR"), "sin precision"),
        (
            lambda r: r + '    trailing: {step: "0.001", minimum: "0.0015", maximum: "0.1"}\n',
            "no es multiplo",
        ),
        (
            lambda r: r + '    trailing: {step: "0.001", minimum: "0.2", maximum: "0.1"}\n',
            "minimum",
        ),
    ],
)
def test_spec_book_yaml_is_validated(tmp_path, edit, match):
    inst, assets = _write_book(tmp_path, edit(_ROW.format(tick="0.01", step="0.00001")))
    with pytest.raises(SpecError, match=match):
        load_spec_book(inst, assets)


def test_perp_rows_need_brackets_and_spot_rows_refuse_them(tmp_path):
    row = _ROW.format(tick="0.1", step="0.001").replace("market: spot", "market: usdm_perp")
    inst, assets = _write_book(tmp_path, row)
    with pytest.raises(SpecError, match="exige tramos"):
        load_spec_book(inst, assets)
    with pytest.raises(SpecError, match="no tiene tramos"):
        _spec(brackets=(MarginBracket(D("1000"), D("0.004"), D("0"), 10),))


def test_real_brackets_need_a_positive_mmr(tmp_path):
    row = _ROW.format(tick="0.1", step="0.001").replace("market: spot", "market: usdm_perp")
    bracket = (
        '    brackets_source: "manual:test"\n    brackets:\n'
        '      - {{notional_cap: "300000", mmr: "{mmr}", maint_amount: "0", max_leverage: 125}}\n'
    )
    inst, assets = _write_book(tmp_path, row + bracket.format(mmr="0.004"))
    assert load_spec_book(inst, assets).spec(BTC_PERP, T_2024).brackets[0].mmr == D("0.004")
    inst, assets = _write_book(tmp_path, row + bracket.format(mmr="0"))
    with pytest.raises(SpecError, match="mmr positivo"):
        load_spec_book(inst, assets)  # mmr 0 es solo de las specs neutrales (D24)


def test_brackets_must_increase():
    b1 = MarginBracket(D("50000"), D("0.004"), D("0"), 125)
    b2 = MarginBracket(D("50000"), D("0.005"), D("50"), 100)
    with pytest.raises(SpecError, match="crecientes"):
        _perp(brackets=(b1, b2))


# ---------------------------------------------------------------------------
# D24: specs neutrales, solo explicitas
# ---------------------------------------------------------------------------


def test_missing_spec_is_an_error_not_neutral(book):
    eth_spot_missing = InstrumentId("spot", "DOGEUSDT")  # el perpetuo existe; el spot no
    with pytest.raises(KeyError):
        book.spec(eth_spot_missing, T_2024)
    assert NEUTRAL_SOURCE not in {book.spec(i, T_2024).source for i in book.instruments()}


def test_neutral_spec_book_is_explicit_and_neutral():
    gold = InstrumentId("spot", "XAUUSD")
    book = neutral_spec_book([(BTC_PERP, "BTC", "USDT", "crypto"), (gold, "XAU", "USD", "gold")])
    assert book.name == NEUTRAL_SOURCE and book.declarations
    perp = book.spec(BTC_PERP, -(10**13))  # tambien antes de 1970
    assert (perp.tick_size, perp.step_size, perp.min_notional) == (D("1E-8"), D("1E-8"), D(0))
    assert len(perp.brackets) == 1 and perp.brackets[0].mmr == 0
    assert perp.trailing is None and perp.source == NEUTRAL_SOURCE
    assert book.spec(gold, 0).brackets == ()
    for asset in ("BTC", "USDT", "XAU", "USD"):
        assert book.assets.precision(asset) == D("1E-8")
    with pytest.raises(KeyError):
        book.spec(InstrumentId("spot", "ETHUSDT"), 0)


# ---------------------------------------------------------------------------
# F2.7: exchangeInfo
# ---------------------------------------------------------------------------


def _payload(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _bytes(body: object) -> bytes:
    return json.dumps(body).encode()


def test_parse_exchange_info_reads_the_synthetic_payloads():
    spot = parse_exchange_info(_bytes(_payload("exchange_info_spot.json")), "spot", source="snapshot:x.json")
    btc, paxg = spot
    assert btc.id == BTC_SPOT and (btc.base, btc.quote) == ("BTC", "USDT")
    assert (btc.tick_size, btc.step_size, btc.min_qty) == (D("0.01"), D("0.00001"), D("0.00001"))
    assert (btc.max_qty, btc.min_notional) == (D("9000"), D("5"))
    assert btc.trailing == TrailingLimits(D("0.0001"), D("0.0010"), D("0.2000"))
    assert paxg.trailing == TrailingLimits(D("0.0001"), D("0.0020"), D("0.1500"))  # la interseccion
    assert btc.valid_from_ms == 1791504000000 and btc.valid_to_ms is None
    assert btc.group == UNASSIGNED_GROUP and btc.source == "snapshot:x.json" and btc.brackets == ()
    perp, doge = parse_exchange_info(_bytes(_payload("exchange_info_usdm.json")), "usdm_perp", source="s:y")
    assert perp.id == BTC_PERP and (perp.tick_size, perp.min_notional) == (D("0.10"), D("100"))
    assert doge.tick_size == D("0.00001") and doge.step_size == D("1")
    assert perp.trailing is None and perp.brackets == ()


def _break(name: str, path: tuple, value=None, delete=False) -> bytes:
    body = _payload(name)
    target = body
    for key in path[:-1]:
        target = target[key]
    if delete:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return _bytes(body)


def _drop_filter(name: str, kind: str) -> bytes:
    body = _payload(name)
    sym = body["symbols"][0]
    sym["filters"] = [f for f in sym["filters"] if f["filterType"] != kind]
    return _bytes(body)


SPOT, USDM = "exchange_info_spot.json", "exchange_info_usdm.json"
S0, U0 = ("symbols", 0), ("symbols", 0)


@pytest.mark.parametrize(
    "market, payload, match",
    [
        ("spot", lambda: _break(SPOT, (*S0, "quoteAsset"), delete=True), "quoteAsset"),
        ("spot", lambda: _break(SPOT, ("serverTime",), delete=True), "serverTime"),
        ("spot", lambda: _break(SPOT, (*S0, "filters", 1, "stepSize"), 0.00001), "float"),
        ("spot", lambda: _break(SPOT, (*S0, "filters", 0, "tickSize"), None), "NoneType"),
        ("spot", lambda: _break(SPOT, (*S0, "filters", 0, "tickSize"), "1e-2"), "plano"),
        ("spot", lambda: _break(SPOT, ("serverTime",), True), "bool"),
        ("spot", lambda: _break(SPOT, (*S0, "filters", 4, "maxTrailingAboveDelta"), "2000"), "str"),
        ("spot", lambda: _drop_filter(SPOT, "NOTIONAL"), "NOTIONAL"),
        ("spot", lambda: _drop_filter(SPOT, "TRAILING_DELTA"), "TRAILING_DELTA"),
        ("spot", lambda: _drop_filter(SPOT, "LOT_SIZE"), "LOT_SIZE"),
        ("usdm_perp", lambda: _drop_filter(USDM, "MIN_NOTIONAL"), "MIN_NOTIONAL"),
        ("usdm_perp", lambda: _break(USDM, (*U0, "contractType"), "CURRENT_QUARTER"), "PERPETUAL"),
        ("usdm_perp", lambda: _break(USDM, (*U0, "filters", 5, "notional"), 100), "int"),
        ("spot", lambda: _break(SPOT, ("symbols",), []), "sin simbolos"),
        ("spot", lambda: b"", "vacia"),
        ("spot", lambda: b"   ", "vacia"),
        ("spot", lambda: b"{not json", "JSON"),
        ("spot", lambda: b"[]", "objeto"),
    ],
)
def test_parse_exchange_info_fails_loud(market, payload, match):
    with pytest.raises(ExchangeInfoError, match=match):
        parse_exchange_info(payload(), market, source="snapshot:x.json")


def test_spot_payload_parsed_as_perp_fails_loud():
    with pytest.raises(ExchangeInfoError, match="contractType|MIN_NOTIONAL"):
        parse_exchange_info(_bytes(_payload("exchange_info_spot.json")), "usdm_perp", source="snapshot:x")


# ---------------------------------------------------------------------------
# Polvo y "plana": una sola definicion de cada una (4.2, D29, DR-B5, C30, C32)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "qty, price, unsellable",
    [
        (D("0"), D("60000"), True),
        (D("0.000009"), D("60000"), True),  # bajo el paso: al paso es cero
        (D("0.00001"), D("60000"), True),  # en el paso, bajo la cantidad minima (0.0001)
        (D("0.000099"), D("60000"), True),  # al paso 0.00009, bajo la minima
        (D("0.0001"), D("60000"), False),  # justo la minima, nocional 6
        (D("0.0001"), D("49999.99"), True),  # minima, pero nocional 4,999999 bajo 5
        (D("0.0001"), D("50000"), False),  # justo en el nocional minimo
        (D("0.000109"), D("50000"), False),  # al paso 0.0001: lo que sobra del paso no cuenta
        (D("0.0001099"), D("45500"), True),  # al paso 0.0001 -> nocional 4,55
    ],
)
def test_is_unsellable_cases(qty, price, unsellable):
    spec = _spec()
    assert is_unsellable(spec, qty, price) is unsellable
    # spot: "plana" es exactamente is_unsellable al precio del fill
    assert flat_after_fill(spec, qty, price) is unsellable


def test_flat_after_fill_cases():
    perp = _perp()
    # USD-M: plana si y solo si la cantidad es cero, aunque lo que quede sea invendible
    assert flat_after_fill(perp, D("0"), D("60000")) is True
    assert flat_after_fill(perp, D("0.001"), D("60000")) is False  # nocional 60 < 100: igual no es plana
    assert flat_after_fill(perp, D("-0.001"), D("60000")) is False  # corta, con signo
    assert is_unsellable(perp, D("0.001"), D("60000")) is True
    # spot: un remanente sobre el paso y bajo el nocional minimo al precio del fill es plana; justo en el no
    spot = _spec(min_qty=D("0.00001"))
    assert flat_after_fill(spot, D("0.00008"), D("60000")) is True  # 4,8 < 5
    assert flat_after_fill(spot, D("0.00009"), D("60000")) is False  # 5,4
    assert flat_after_fill(spot, D("0.0001"), D("50000")) is False  # justo 5
    # el precio que cuenta es el del fill: el mismo saldo a otro precio cambia la respuesta
    assert flat_after_fill(spot, D("0.0001"), D("49999.99")) is True
    with pytest.raises(MoneyError):
        flat_after_fill(spot, D("-0.0001"), D("50000"))  # un saldo spot no es negativo


def test_flat_after_fill_on_the_versioned_specs(book):
    spot, perp = book.spec(BTC_SPOT, T_2024), book.spec(BTC_PERP, T_2024)
    assert flat_after_fill(spot, D("0.00007"), D("60000")) is True  # polvo de una comision en base
    assert flat_after_fill(perp, D("0.001"), D("60000")) is False


# ---------------------------------------------------------------------------
# D18, D29: la unica regla del trailing
# ---------------------------------------------------------------------------


def test_validate_trailing_is_the_single_rule():
    spec = _perp()
    validate_trailing(spec, D("0.001"))
    validate_trailing(spec, D("0.100"))
    validate_trailing(spec, D("0.05"))
    for distance in (D("0.0015"), D("0.0101")):  # fuera de la grilla
        with pytest.raises(OrderRejected) as exc:
            validate_trailing(spec, distance)
        assert exc.value.reason is RejectReason.TRAILING_OUT_OF_RANGE
    for distance in (D("0"), D("0.101"), D("0.2")):  # fuera del rango
        with pytest.raises(OrderRejected) as exc:
            validate_trailing(spec, distance)
        assert exc.value.reason is RejectReason.TRAILING_OUT_OF_RANGE
    with pytest.raises(OrderRejected) as exc:  # sin limites en la spec: no admite trailing
        validate_trailing(_perp(trailing=None), D("0.01"))
    assert exc.value.reason is RejectReason.UNSUPPORTED_ORDER_TYPE
    neutral = neutral_spec_book([(BTC_PERP, "BTC", "USDT", "crypto")]).spec(BTC_PERP, 0)
    with pytest.raises(OrderRejected) as exc:
        validate_trailing(neutral, D("0.01"))
    assert exc.value.reason is RejectReason.UNSUPPORTED_ORDER_TYPE


def test_spec_types_refuse_floats_and_bad_values():
    with pytest.raises(MoneyError):
        _spec(tick_size=0.01)
    with pytest.raises(SpecError):
        _spec(tick_size=D("0"))
    with pytest.raises(SpecError):
        MarginBracket(D("1000"), D("1"), D("0"), 10)
    with pytest.raises(SpecError):
        _spec(valid_from_ms=10, valid_to_ms=10)
    with pytest.raises(KeyError, match="Validos"):
        _spec(id=InstrumentId("tradfi_perp", "XAUUSD"))  # type: ignore[arg-type]
