"""
Margen aislado, liquidacion y regla de distancia (FASE_2_DISENO.md, D8; FM.2, F4.8; 6.1).

Los numeros esperados se calculan aca, a mano, con la formula de D8 en
`Fraction` (sin pasar por el modulo): `LP = (N - s(M + cum)) / (Q (1 - s mmr))`.
"""

from __future__ import annotations

import ast
import math
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from sr_aurum.domain.money import MoneyError, Rule, money_context, quantize, ratio
from sr_aurum.domain.types import InstrumentId
from sr_aurum.venue import margin
from sr_aurum.venue.instruments import (
    InstrumentSpec,
    MarginBracket,
    load_spec_book,
    neutral_spec_book,
)
from sr_aurum.venue.margin import (
    LIQUIDATION_FACTOR,
    MAX_STOP_OF_MARGIN,
    STOP_TOLERANCE_OF_MARGIN,
    MarginError,
    StopCheck,
    bracket_for,
    check_stop,
    check_stop_config,
    isolated_margin,
    liquidation_distance,
    liquidation_fee,
    liquidation_price,
    liquidation_ratio,
    stop_rule_applies,
)

D = Decimal
LONG, SHORT = +1, -1
E8 = D("0.00000001")
REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "sr_aurum"
T_2024 = 1704067200000
MMRS = (D("0.004"), D("0.005"), D("0.0065"))  # los tres del universo (D8)


@pytest.fixture(autouse=True)
def _money():
    with money_context():
        yield


BTC_MMR, ZERO, BTC_TICK, BTC_CAP = D("0.004"), D("0"), D("0.1"), D("300000")


def perp(mmr: D = BTC_MMR, cum: D = ZERO, tick: D = BTC_TICK, cap: D = BTC_CAP, extra=()) -> InstrumentSpec:
    return InstrumentSpec(
        id=InstrumentId("usdm_perp", "BTCUSDT"),
        base="BTC",
        quote="USDT",
        tick_size=tick,
        step_size=D("0.001"),
        min_qty=D("0.001"),
        max_qty=None,
        min_notional=D("5"),
        group="crypto",
        brackets=(MarginBracket(cap, mmr, cum, 150), *extra),
        trailing=None,
        valid_from_ms=0,
        valid_to_ms=None,
        source="manual:test",
    )


def _f(x: D) -> Fraction:
    return Fraction(x)


def hand_lp(s: int, q: D, n: D, m: D, mmr: D, cum: D, tick: D) -> D:
    """D8 a mano: exacta en Fraction, y al tick hacia el lado favorable (arriba en un largo)."""
    exact = (_f(n) - s * (_f(m) + _f(cum))) / (_f(q) * (1 - s * _f(mmr)))
    k = exact / _f(tick)
    steps = math.ceil(k) if s == LONG else math.floor(k)
    return D(steps) * tick


# ---------------------------------------------------------------------------
# Precio de liquidacion
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("s", [LONG, SHORT])
@pytest.mark.parametrize("lev", [1, 2, 3, 5, 10])
@pytest.mark.parametrize("mmr", MMRS)
def test_liquidation_price_cases(s, lev, mmr):
    q, ep = D("0.149"), D("60000")
    n = q * ep
    m = isolated_margin(n, lev, E8)
    spec = perp(mmr=mmr)
    lp = liquidation_price(spec, s, q, n, m)
    assert lp == hand_lp(s, q, n, m, mmr, D(0), spec.tick_size)
    # el lado: el largo liquida debajo de la entrada, el corto encima
    assert (lp < ep) if s == LONG else (lp > ep)
    if s == LONG and lev == 1:
        assert lp == 0  # a 1x el largo no liquida
    # con cum (resta al mantenimiento): la liquidacion se aleja de la entrada
    with_cum = perp(mmr=mmr, cum=D("50"))
    lp_cum = liquidation_price(with_cum, s, q, n, m)
    assert lp_cum == hand_lp(s, q, n, m, mmr, D("50"), with_cum.tick_size)
    assert (lp_cum < lp) if s == LONG else (lp_cum > lp)


def test_liquidation_price_numbers_of_d8():
    # 0,149 BTC a 60.000 a 3x: LP 40.160,7; despues de 11,62 de funding pagado, 40.239,0 (D8).
    spec = perp()
    q, n = D("0.149"), D("8940")
    m = isolated_margin(n, 3, E8)
    assert m == D("2980")
    assert liquidation_price(spec, LONG, q, n, m) == D("40160.7")
    assert liquidation_price(spec, LONG, q, n, m - D("11.62")) == D("40239.0")
    # un margen menor mueve la liquidacion hacia la entrada, en los dos lados
    assert liquidation_price(spec, SHORT, q, n, m - D("100")) < liquidation_price(spec, SHORT, q, n, m)
    # Tabla de D8, mmr 0,40%: liquidacion como % del precio, largo y corto
    table = {2: ("-49.80", "49.40"), 3: ("-33.07", "32.80"), 5: ("-19.68", "19.52"), 10: ("-9.64", "9.56")}
    for lev, (long_pct, short_pct) in table.items():
        for s, pct in ((LONG, long_pct), (SHORT, short_pct)):
            lp = liquidation_price(perp(tick=E8), s, D("1"), D("100"), isolated_margin(D("100"), lev, E8))
            assert quantize(lp - D("100"), D("0.01"), Rule.SPLIT) == D(pct)
    # a 1x el corto liquida a +99,2%, no al +90% del motor semilla
    lp = liquidation_price(perp(tick=E8), SHORT, D("1"), D("100"), D("100"))
    assert quantize(lp - D("100"), D("0.1"), Rule.SPLIT) == D("99.2")


def test_liquidation_uses_the_entry_notional_not_an_average_price():
    # Dos fills: 0,001 a 60.000,1 y 0,002 a 60.000,0. N = 180,0001; el precio medio no es exacto.
    spec = perp()
    q, n = D("0.003"), D("60.0001") + D("120.0000")
    m = isolated_margin(n, 5, E8)
    assert liquidation_price(spec, LONG, q, n, m) == hand_lp(LONG, q, n, m, D("0.004"), D(0), D("0.1"))


@pytest.mark.parametrize("s", [LONG, SHORT])
def test_with_zero_margin_the_liquidation_is_past_the_entry(s):
    spec = perp()
    q, n = D("0.03"), D("1800")  # EP 60.000
    lp = liquidation_price(spec, s, q, n, D("0"))
    assert (lp > D("60000")) if s == LONG else (lp < D("60000"))
    assert lp == hand_lp(s, q, n, D(0), D("0.004"), D(0), D("0.1"))


def test_liquidation_ratio_matches_d8_and_rounds_toward_the_stop():
    # LA-V40, punto 2: a 1e-8, hacia el stop (arriba en un largo, abajo en un corto): build_strategy
    # compara en estricto y la razon nunca queda mas lejos de la entrada que la exacta.
    for mmr in MMRS:
        spec = perp(mmr=mmr)
        for lev in (1, 2, 3, 5, 10):
            for s in (LONG, SHORT):
                got = liquidation_ratio(spec, s, lev)
                exact = (1 - Fraction(s, lev)) / (1 - s * _f(mmr))
                assert abs(_f(got) - exact) < _f(E8)
                assert (_f(got) >= exact) if s == LONG else (_f(got) <= exact)
    spec = perp()
    assert liquidation_ratio(spec, LONG, 1) == 0
    assert liquidation_ratio(spec, LONG, 2) == D("0.50200804")  # 0,502008032... hacia arriba
    assert liquidation_ratio(spec, SHORT, 2) == D("1.49402390")  # 1,494023904... hacia abajo
    assert liquidation_ratio(spec, SHORT, 1) == D("1.99203187")  # +99,2%
    with pytest.raises(MarginError):
        liquidation_ratio(spec, LONG, 0)


def test_thirty_percent_written_realizes_at_most_one_tick_more():
    # LA-V40, punto 1: 30,0003% de lo puesto es a 2x (y 30,0004% a 3x), BTC con tick 0,1 cerca de 70.000.
    spec = perp()
    for lev, ep, shown in ((2, D("70000.7"), "30.0003"), (3, D("70000.1"), "30.0004")):
        q = D("0.001")
        n = q * ep
        m = isolated_margin(n, lev, E8)
        pct = ratio(MAX_STOP_OF_MARGIN, D(lev), E8, Rule.CREDIT)  # fila 13 de DM1
        level = quantize(ep * (1 - pct), spec.tick_size, Rule.LEVEL_ADVERSE, sign=LONG)
        realized = (_f(n) - _f(q) * _f(level)) / _f(m)
        assert round(realized * 100, 4) == Fraction(shown)
        assert realized <= _f(MAX_STOP_OF_MARGIN) + lev * _f(spec.tick_size) / _f(ep)
        assert check_stop(spec, LONG, lev, q, n, m, level) is StopCheck.OK


@pytest.mark.parametrize("s", [LONG, SHORT])
def test_liquidation_distance_is_never_overstated(s):
    # |LP x Q - N| / N, a 1e-8 hacia abajo: la regla de distancia nunca ve la liquidacion mas lejos.
    spec = perp()
    q, n = D("0.003"), D("180.0001")
    m = isolated_margin(n, 3, E8)
    lp = liquidation_price(spec, s, q, n, m)
    exact = abs(_f(lp) * _f(q) - _f(n)) / _f(n)
    got = liquidation_distance(spec, s, q, n, m)
    assert _f(got) <= exact < _f(got) + _f(E8)
    assert _f(got) != exact  # el caso no es exacto: la direccion importa


def test_bracket_is_chosen_by_notional_and_its_cap_is_inclusive():
    second = MarginBracket(D("1000000"), D("0.005"), D("300"), 100)
    spec = perp(extra=(second,))
    assert bracket_for(spec, D("300000")).mmr == D("0.004")
    assert bracket_for(spec, D("300000.01")) is second
    with pytest.raises(MarginError, match="ultimo tramo"):
        bracket_for(spec, D("1000000.01"))
    spot = InstrumentSpec(
        **{
            **{f: getattr(spec, f) for f in spec.__slots__},
            "id": InstrumentId("spot", "BTCUSDT"),
            "brackets": (),
        }
    )
    with pytest.raises(MarginError, match="no tiene tramos"):
        bracket_for(spot, D("100"))


def test_isolated_margin_rounds_up_to_the_quote():
    assert isolated_margin(D("100"), 3, E8) == D("33.33333334")
    assert isolated_margin(D("8940"), 3, E8) == D("2980")
    with pytest.raises(MarginError):
        isolated_margin(D("100"), 0, E8)
    with pytest.raises(MarginError):
        isolated_margin(D("100"), True, E8)  # type: ignore[arg-type]


def test_margin_arguments_refuse_floats_and_impossible_values():
    spec = perp()
    with pytest.raises(MoneyError):
        liquidation_price(spec, LONG, 0.1, D("6000"), D("2000"))  # type: ignore[arg-type]
    with pytest.raises(MarginError):
        liquidation_price(spec, LONG, D("0.1"), D("6000"), D("-1"))
    with pytest.raises(MarginError):
        liquidation_price(spec, 0, D("0.1"), D("6000"), D("2000"))


# ---------------------------------------------------------------------------
# Regla de distancia (D8, puntos 1 a 4)
# ---------------------------------------------------------------------------


Q_ORDER = D("0.01")


def _order(spec: InstrumentSpec, s: int, lev: int, ep: D, q: D = Q_ORDER):
    n = q * ep
    return q, n, isolated_margin(n, lev, E8)


def _level_at_price_distance(ep: D, s: int, dist: D, tick: D) -> D:
    return quantize(ep * (1 - s * dist), tick, Rule.LEVEL_ADVERSE, sign=s)


def test_stop_rule_cap_and_exact_formula():
    # el tope escrito: 30% pasa y 30,01% no, con cualquier L
    for lev in (2, 3, 5, 10, 20):
        assert check_stop_config(lev, D("0.30")) is StopCheck.OK
        assert check_stop_config(lev, D("0.3001")) is StopCheck.OVER_CAP
        assert check_stop_config(lev, None) is StopCheck.MISSING_STOP
    assert (
        MAX_STOP_OF_MARGIN == D("0.30") and STOP_TOLERANCE_OF_MARGIN == D("0.31") and LIQUIDATION_FACTOR == 3
    )

    # con los numeros de la orden (2x, la formula no muerde): 31% realizado pasa, apenas mas da OVER_CAP
    spec = perp(tick=E8)
    q, n, m = _order(spec, LONG, 2, D("60000"))
    for s in (LONG, SHORT):
        ok = D("60000") * (1 - s * D("0.155"))  # 15,5% del precio a 2x = 31% de lo puesto
        over = D("60000") * (1 - s * D("0.15500001"))
        assert check_stop(spec, s, 2, q, n, m, ok) is StopCheck.OK
        assert check_stop(spec, s, 2, q, n, m, over) is StopCheck.OVER_CAP

    # la formula exacta: a 3x, stop maximo 11,02% del precio en el largo y 10,93% en el corto
    for s, shown in ((LONG, "0.1102"), (SHORT, "0.1093")):
        q, n, m = _order(perp(), s, 3, D("60000"))
        dist = liquidation_distance(perp(), s, q, n, m)
        assert round(_f(dist) / LIQUIDATION_FACTOR, 4) == Fraction(shown)

    # 30% escrito pasa la formula en todo el universo hasta 10x, tambien con el redondeo al tick
    book = load_spec_book(
        REPO / "config" / "venue" / "instruments.yaml", REPO / "config" / "venue" / "assets.yaml"
    )
    prices = {
        "BTCUSDT": D("60000"),
        "ETHUSDT": D("3000"),
        "SOLUSDT": D("150"),
        "XRPUSDT": D("0.5"),
        "DOGEUSDT": D("0.1"),
    }
    for symbol, ep in prices.items():
        spec = book.spec(InstrumentId("usdm_perp", symbol), T_2024)
        q = ratio(D("1000"), ep, spec.step_size, Rule.QTY)  # unos 1.000 USDT: primer tramo
        for lev in (2, 3, 5, 10):
            for s in (LONG, SHORT):
                q_, n, m = _order(spec, s, lev, ep, q)
                pct = ratio(D("0.30"), D(lev), E8, Rule.CREDIT)
                level = _level_at_price_distance(ep, s, pct, spec.tick_size)
                assert check_stop(spec, s, lev, q_, n, m, level) is StopCheck.OK, (symbol, lev, s)

    # un tramo con mmr mas alto: el tope pasa y la formula no
    high = perp(mmr=D("0.05"), tick=E8)
    q, n, m = _order(high, LONG, 3, D("100"))
    level = _level_at_price_distance(D("100"), LONG, D("0.10"), E8)  # 30% de lo puesto a 3x
    assert check_stop(high, LONG, 3, q, n, m, level) is StopCheck.TOO_CLOSE_TO_LIQUIDATION
    assert check_stop(perp(tick=E8), LONG, 3, q, n, m, level) is StopCheck.OK

    # specs neutrales (mmr 0): la distancia a la liquidacion es M / N, y la formula admite su tercio
    neutral = neutral_spec_book([(InstrumentId("usdm_perp", "BTCUSDT"), "BTC", "USDT", "crypto")]).spec(
        InstrumentId("usdm_perp", "BTCUSDT"), 0
    )
    for lev in (2, 3, 5, 10):
        q, n, m = _order(neutral, LONG, lev, D("100"))
        assert liquidation_distance(neutral, LONG, q, n, m) == ratio(m, n, E8, Rule.CREDIT)
        assert liquidation_distance(neutral, SHORT, q, n, m) == ratio(m, n, E8, Rule.CREDIT)


def test_formula_bites_at_exactly_three_times_the_stop():
    # mmr 0, N 100: la distancia a la liquidacion (en quote) es M. Con M 60 un stop a 90 pasa las dos;
    # con M 30 el mismo stop pierde 33% de lo puesto: OVER_CAP.
    flat = perp(mmr=D("0"), tick=D("0.01"))
    q, n = D("1"), D("100")
    assert liquidation_price(flat, LONG, q, n, D("30")) == D("70")
    assert check_stop(flat, LONG, 2, q, n, D("60"), D("90")) is StopCheck.OK
    assert check_stop(flat, LONG, 2, q, n, D("30"), D("90")) is StopCheck.OVER_CAP
    # mmr 10%, M 40: LP = 60 / 0,9 = 66,67 al tick (hacia la entrada); distancia 33,33. El tope deja 12,4
    # y la formula 11,11: entre los dos solo muerde la formula, y 3 x 11,11 == 33,33 justo pasa.
    spec = perp(mmr=D("0.1"), tick=D("0.01"))
    m = D("40")
    assert liquidation_price(spec, LONG, q, n, m) == D("66.67")
    assert check_stop(spec, LONG, 2, q, n, m, D("88.89")) is StopCheck.OK
    assert check_stop(spec, LONG, 2, q, n, m, D("88.88")) is StopCheck.TOO_CLOSE_TO_LIQUIDATION
    assert check_stop(spec, LONG, 2, q, n, m, D("87.60")) is StopCheck.TOO_CLOSE_TO_LIQUIDATION
    assert check_stop(spec, LONG, 2, q, n, m, D("87.59")) is StopCheck.OVER_CAP


def test_stop_at_exactly_30_is_not_skipped():
    # Stop escrito de 30% justo, a un precio donde el nivel cae fuera de la grilla: la entrada no se
    # saltea y la perdida realizada queda en 30% mas a lo sumo un tick.
    spec = perp(tick=D("0.1"))
    for lev, ep in ((3, D("60000.1")), (5, D("43210.7")), (10, D("12345.3"))):
        for s in (LONG, SHORT):
            q, n, m = _order(spec, s, lev, ep, D("0.002"))
            pct = ratio(D("0.30"), D(lev), E8, Rule.CREDIT)
            exact_level = ep * (1 - s * pct)
            level = _level_at_price_distance(ep, s, pct, spec.tick_size)
            assert level != exact_level  # fuera de la grilla
            assert check_stop(spec, s, lev, q, n, m, level) is StopCheck.OK
            realized = abs(_f(n) - _f(q) * _f(level)) / _f(m)
            assert Fraction(3, 10) <= realized <= Fraction(3, 10) + _f(q) * _f(spec.tick_size) / _f(m)


def test_stop_rule_does_not_apply_at_1x():
    assert stop_rule_applies(1) is False
    assert stop_rule_applies(2) is True
    assert check_stop_config(1, None) is StopCheck.NOT_APPLICABLE
    assert check_stop_config(1, D("0.9")) is StopCheck.NOT_APPLICABLE
    q, n, m = _order(perp(), SHORT, 1, D("60000"))
    assert check_stop(perp(), SHORT, 1, q, n, m, None) is StopCheck.NOT_APPLICABLE
    assert check_stop(perp(), SHORT, 1, q, n, m, D("150000")) is StopCheck.NOT_APPLICABLE
    q, n, m = _order(perp(), LONG, 2, D("60000"))
    assert check_stop(perp(), LONG, 2, q, n, m, None) is StopCheck.MISSING_STOP
    for bad in (0, -1, True, 1.0):
        with pytest.raises(MarginError):
            stop_rule_applies(bad)  # type: ignore[arg-type]


# --- El escaneo: la regla tiene un solo lugar -------------------------------

CAP_LITERALS = frozenset({"0.3", "0.30", "0.31"})
# Los modulos que deciden la regla y que la tienen que preguntar a `margin` (D8).
RULE_CLIENTS = ("config/schema.py", "engine/risk.py", "engine/validate.py", "engine/build.py")
SCANNED_PACKAGES = ("domain", "venue", "ledger", "engine", "config")
HOME = "venue/margin.py"


def _mentions_leverage(node: ast.AST) -> bool:
    return any(
        (isinstance(n, ast.Name) and "leverage" in n.id)
        or (isinstance(n, ast.Attribute) and "leverage" in n.attr)
        for n in ast.walk(node)
    )


def _is_int(node: ast.AST, values: set[int]) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) is int and node.value in values


def _leverage_against_one(node: ast.AST, ops: tuple[type, ...]) -> bool:
    """`<algo con leverage> <op> 1|2` (o al reves), con un solo operador."""
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or not isinstance(node.ops[0], ops):
        return False
    left, right = node.left, node.comparators[0]
    return (_mentions_leverage(left) or _mentions_leverage(right)) and (
        _is_int(left, {1, 2}) or _is_int(right, {1, 2})
    )


def _talks_of_stop(nodes: list[ast.AST]) -> bool:
    return any("stop" in ast.unparse(n).lower() for n in nodes)


_ORDERING = (ast.Gt, ast.GtE, ast.Lt, ast.LtE)
_EQUALITY = (ast.Eq, ast.NotEq)


def single_home_scan(source: str, *, rule_client: bool) -> list[tuple[int, str]]:
    """
    Fuera de margin.py: ni el literal del tope (0.3, 0.30, 0.31, como texto o
    como numero) ni un `x 3` / `3 x`. En los modulos que deciden la regla,
    ademas: ninguna comparacion del apalancamiento contra 1 o 2 por orden
    (`> 1`, `>= 2`, `<= 1`...), y ninguna igualdad contra 1 en la misma rama
    de decision que un stop: la condicion o el cuerpo (o el `else`) del `if`
    cuya condicion la contiene, o la misma expresion booleana. La igualdad de
    "spot no tiene apalancamiento" (schema) no es la regla: su `if` no habla de
    stops, aunque otra parte de la funcion si.
    """
    tree = ast.parse(source)
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            text = node.value if isinstance(node.value, str) else repr(node.value)
            if type(node.value) in (str, float) and text in CAP_LITERALS:
                hits.append((node.lineno, f"literal del tope {text!r}"))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            if _is_int(node.left, {3}) or _is_int(node.right, {3}):
                hits.append((node.lineno, "factor 3"))
    if not rule_client:
        return hits
    rule = "apalancamiento contra 1: preguntar a margin.stop_rule_applies"
    for node in ast.walk(tree):
        if _leverage_against_one(node, _ORDERING):
            hits.append((node.lineno, rule))
        # La rama de decision: un `if` (o una condicional) con la igualdad en su condicion.
        if isinstance(node, ast.If | ast.IfExp | ast.While):
            branch = [node.test]
            branch += node.body if isinstance(node.body, list) else [node.body]
            branch += node.orelse if isinstance(node.orelse, list) else [node.orelse]
            for cmp in ast.walk(node.test):
                if _leverage_against_one(cmp, _EQUALITY) and _talks_of_stop(branch):
                    hits.append((cmp.lineno, rule))
        # La misma expresion booleana, tambien fuera de un `if` (un `return`, una asignacion).
        if isinstance(node, ast.BoolOp) and _talks_of_stop([node]):
            for cmp in ast.walk(node):
                if _leverage_against_one(cmp, _EQUALITY):
                    hits.append((cmp.lineno, rule))
    return sorted(set(hits))


# La forma real de `StrategySpec._reject_impossible_combinations` (config/schema.py, paso 8): la igualdad
# de spot en su propio `if`, y en otro `if` de la misma funcion algo que habla de stops. No es la regla.
_SCHEMA_SHAPE = """\
def _reject_impossible_combinations(self):
    if self.market == "spot":
        if self.direction == "short":
            raise ValueError("spot no permite short")
        if self.leverage != 1:
            raise ValueError(f"spot no tiene leverage (recibido {self.leverage})")
    if isinstance(self.entry, LadderSpec) and any(e.kind == "stop" for e in self.exits or []):
        raise ValueError("con escalera, el stop va en la escalera, no suelto en exits")
    return self
"""


@pytest.mark.parametrize(
    "source, client, flagged",
    [
        ('CAP = Decimal("0.30")', False, True),
        ("CAP = 0.31", False, True),
        ("d = stop_dist * 3", False, True),
        ("d = 3 * stop_dist", False, True),
        ("def f(spec):\n    if spec.leverage > 1:\n        need_stop()", True, True),
        ("def f(leverage):\n    return leverage >= 2", True, True),
        ("def f(s):\n    if s.leverage == 1 and s.stop is None:\n        pass", True, True),
        ("def f(s):\n    if s.leverage != 1:\n        require(s.stop_pct)", True, True),  # en el cuerpo
        ("def f(s):\n    if s.leverage == 1:\n        pass\n    else:\n        check(s.stop)", True, True),
        ("def f(s):\n    return s.leverage != 1 and s.stop is None", True, True),  # misma expresion
        ("def f(s):\n    x = s.stop if s.leverage != 1 else None", True, True),
        # lo que tiene que dejar pasar
        (
            "def f(s):\n    if s.leverage != 1:\n        raise ValueError('spot sin apalancamiento')",
            True,
            False,
        ),
        ("def f(s):\n    if s.leverage > 1:\n        pass", False, False),  # no es un modulo de la regla
        (_SCHEMA_SHAPE, True, False),  # la igualdad de spot, con un stop en otro `if`
        (_SCHEMA_SHAPE.replace('raise ValueError(f"spot no tiene', 'raise ValueError(f"stop'), True, True),
        ("x = margin.stop_rule_applies(spec.leverage)", True, False),
        ("x = a * 2 + 0.25", False, False),
    ],
)
def test_single_home_scan_sees_what_it_must(source, client, flagged):
    assert bool(single_home_scan(source, rule_client=client)) is flagged


def test_stop_rule_has_a_single_home():
    hits = []
    for pkg in SCANNED_PACKAGES:
        for path in sorted((SRC / pkg).rglob("*.py")):
            rel = path.relative_to(SRC).as_posix()
            if rel == HOME or "__pycache__" in path.parts:
                continue
            for line, what in single_home_scan(
                path.read_text(encoding="utf-8"), rule_client=rel in RULE_CLIENTS
            ):
                hits.append(f"{rel}:{line}: {what}")
    assert hits == [], "la regla de distancia fuera de venue/margin.py:\n" + "\n".join(hits)
    assert (SRC / "config" / "schema.py").is_file()  # el escaneo vio al menos al cliente que ya existe
    assert margin.MAX_STOP_OF_MARGIN == D("0.30")


# ---------------------------------------------------------------------------
# Liquidacion: se pierde exactamente el margen que queda
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("s", [LONG, SHORT])
@pytest.mark.parametrize("lev", [1, 2, 3, 5, 10])
@pytest.mark.parametrize("mmr", MMRS)
def test_liquidation_loses_exactly_the_remaining_margin(s, lev, mmr):
    if s == LONG and lev == 1:
        return  # a 1x el largo no liquida (LP = 0)
    spec = perp(mmr=mmr)
    q, n = D("0.149"), D("8940")
    for m in (isolated_margin(n, lev, E8), isolated_margin(n, lev, E8) - D("11.62")):
        lp = liquidation_price(spec, s, q, n, m)
        quote_qty, pnl, fee = liquidation_fee(spec, s, q, n, m, lp, E8)
        assert pnl == s * (quote_qty - n)
        assert pnl - fee == -m
        assert fee >= 0


def test_liquidation_with_the_margin_eaten_by_funding_has_positive_pnl():
    # D8: largo 5x de 0,03 BTC a 60.000; con margen 5,40 la liquidacion es 60.060,3, PnL +1,809 y cargo 7,209;
    # con margen cero, 60.241,0, PnL +7,23 y cargo 7,23. El PnL positivo es valido.
    spec = perp()
    q, n = D("0.03"), D("1800")
    for m, lp_expected, pnl_expected in (
        (D("5.40"), D("60060.3"), D("1.809")),
        (D("0"), D("60241.0"), D("7.23")),
    ):
        lp = liquidation_price(spec, LONG, q, n, m)
        assert lp == lp_expected
        quote_qty, pnl, fee = liquidation_fee(spec, LONG, q, n, m, lp, E8)
        assert pnl == pnl_expected and pnl > 0
        assert fee == m + pnl and pnl - fee == -m


def test_liquidation_fee_quote_qty_goes_against_the_position():
    spec = perp(tick=E8)
    q, n, m = D("0.12345678"), D("1000"), D("200")
    lp = liquidation_price(spec, LONG, q, n, m)
    quote_qty, _, _ = liquidation_fee(spec, LONG, q, n, m, lp, E8)
    assert quote_qty <= q * lp and q * lp - quote_qty < E8  # el largo vende: hacia abajo
    lp = liquidation_price(spec, SHORT, q, n, m)
    quote_qty, _, _ = liquidation_fee(spec, SHORT, q, n, m, lp, E8)
    assert quote_qty >= q * lp and quote_qty - q * lp < E8  # el corto compra: hacia arriba


def test_liquidation_fee_refuses_a_price_past_the_liquidation():
    # Cerrar a 30.000 un largo de N 6.000 y margen 2.000 pierde 3.000: mas que el margen. No es el LP.
    spec = perp()
    with pytest.raises(MarginError, match="negativo"):
        liquidation_fee(spec, LONG, D("0.1"), D("6000"), D("2000"), D("30000"), E8)
    liquidation_fee(spec, LONG, D("0.1"), D("6000"), D("2000"), D("40000"), E8)  # pierde justo el margen
