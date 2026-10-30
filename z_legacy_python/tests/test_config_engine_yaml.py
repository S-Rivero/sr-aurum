"""
Config del motor: salidas, tamaño, escalera, cartera y corrida (FASE_2_DISENO.md, paso 8).

Como `test_config_yaml.py`, sobre todo RECHAZO: una config imposible muere al
cargarse con un mensaje que dice que esta mal. Y compatibilidad: los YAML
existentes y cada celda del pre-registro del exploratorio 1 cargan igual y dan
el mismo `ResolvedStrategy` (4.5, 6.5).

Lo que depende de las specs, de los costos o de los datos (la regla del stop
con apalancamiento, el tamaño declarado, los arboles del corto, la geometria
de la escalera) no se valida aca: es de `engine.validate`.
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import time
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from sr_aurum.config.loader import (
    STRATEGY_CONFIG_ADAPTER,
    load_strategy,
    load_strategy_config,
    resolve,
)
from sr_aurum.config.portfolio import PortfolioSpec
from sr_aurum.config.run import RunSpec, load_run
from sr_aurum.config.schema import (
    LadderSpec,
    SignalExitSpec,
    SizingSpec,
    StopExitSpec,
    StrategySpec,
    TakeProfitSellSpec,
    TakeProfitStepsSpec,
)
from sr_aurum.domain.account import ACCOUNT_SLEEVE
from sr_aurum.domain.types import InstrumentId
from sr_aurum.research.preregistro import load_preregistro

REPO = Path(__file__).resolve().parents[1]
SMOKE_YAML = REPO / "config" / "strategies" / "dev_smoke.yaml"
PREREGISTRO_YAML = REPO / "config" / "research" / "exploratorio.yaml"

BUY = {"rule": "rsi_oversold", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 30}}
SELL = {"rule": "rsi_overbought", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_ob": 55}}
SHORT_ENTRY = {"rule": "rsi_overbought", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_ob": 70}}
SHORT_EXIT = {"rule": "rsi_oversold", "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 45}}
DD_30 = {"rule": "drawdown_below", "params": {"timeframe": "1d", "dd_window": 365, "dd_pct": 0.30}}
SMA_200 = {"rule": "sma_above", "params": {"timeframe": "1d", "sma_period": 200}}

# La escalera de la tabla de D37 (4.5).
LADDER = {
    "kind": "ladder",
    "step_pct": "0.02",
    "step_multiplier": "1.5",
    "max_rungs": 5,
    "initial_order": "10",
    "rung_order": "10",
    "size_multiplier": "1.5",
    "stop_pct": "0.30",
}


def _signal(**overrides) -> dict:
    raw = {"strategy_id": "s", "asset": "BTC", "buy": BUY, "sell": SELL}
    raw.update(overrides)
    return raw


def _perp(**overrides) -> dict:
    return _signal(market="usdm_perp", **overrides)


def _portfolio(**overrides) -> dict:
    raw = {
        "kind": "portfolio",
        "strategy_id": "cartera",
        "market": "spot",
        "quote": "USDT",
        "weights": {"BTCUSDT": "0.5", "PAXGUSDT": "0.5"},
        "rebalance": {"every": "quarter"},
    }
    raw.update(overrides)
    return raw


def _run(strategies: list[dict] | None = None, **overrides) -> dict:
    raw = {
        "run_id": "r",
        "account": {"quote": "USDT", "initial": "1000"},
        "sleeves": {"default": {"weight": "1", "wallets": {"spot": "1"}}},
        "venue": {
            "spec_book": "neutral",
            "cost_scenario": "reproduccion",
            "fill_model": {"kind": "optimistic"},
            "resolution": {"default": "base_bar"},
            "participation": None,
        },
        "risk": {"max_complements": 3, "exposure_caps": [{"group": "crypto", "max_fraction": "1"}]},
        "window": {"trade_start": "2019-01-01T00:00:00Z", "end": "2023-10-01T00:00:00Z"},
        "strategies": strategies if strategies is not None else [_portfolio()],
    }
    raw.update(overrides)
    return raw


def _config(raw: dict):
    return STRATEGY_CONFIG_ADAPTER.validate_python(raw)


# ---------------------------------------------------------------------------
# 1. Compatibilidad: lo que existe carga igual
# ---------------------------------------------------------------------------

# Campos que el paso 8 suma a StrategySpec; afuera de ellos, el modelo es el de antes.
NEW_FIELDS = frozenset({"kind", "exits", "sizing", "priority", "sleeve", "instrument_symbol"})
# sha256 de lo que daba el codigo de antes del paso 8 (commit 582c923) para `dev_smoke.yaml`
# y las 510 estrategias distintas del descubrimiento del pre-registro: strategy_id, la
# config (sin los campos nuevos), base_tf, pipeline_reqs y warmup_reqs. Si cambia, cambio
# lo que corre el exploratorio 1.
RESOLVED_DIGEST = "9a245cfacde90e99775a413c8431dfff2d4695d93a400599b2b2935e7a99f236"


def _existing_resolved() -> list:
    out = [load_strategy(SMOKE_YAML)]
    seen: set[str] = set()
    for run in load_preregistro(PREREGISTRO_YAML).runs("descubrimiento"):
        if run.spec.strategy_id not in seen:
            seen.add(run.spec.strategy_id)
            out.append(resolve(run.spec))
    return out


def test_existing_yamls_resolve_unchanged():
    resolved = _existing_resolved()
    assert len(resolved) == 511
    rows = []
    for r in resolved:
        spec = r.spec
        # Los campos nuevos quedan en su valor de "ausente": ningun default nuevo cambia nada.
        assert spec.kind == "signal"
        assert spec.exits is None
        assert spec.sizing is None  # D36: sin tamaño silencioso
        assert (spec.priority, spec.sleeve, spec.instrument_symbol) == (0, "default", None)
        # `entry` sigue siendo el TEXTO "single": el motor semilla compara `spec.entry != "single"`.
        assert type(spec.entry) is str and spec.entry == "single"
        assert r.buy is not None and r.sell is not None
        dump = {k: v for k, v in spec.model_dump().items() if k not in NEW_FIELDS}
        rows.append([r.strategy_id, dump, r.base_tf, r.pipeline_reqs, r.warmup_reqs])
    blob = json.dumps(rows, sort_keys=True, default=repr).encode()
    assert hashlib.sha256(blob).hexdigest() == RESOLVED_DIGEST


def test_existing_yaml_loads_as_a_signal_config():
    """`load_strategy_config` sobre un YAML sin `kind` da la misma StrategySpec que `load_strategy`."""
    config = load_strategy_config(SMOKE_YAML)
    assert isinstance(config, StrategySpec)
    assert config == load_strategy(SMOKE_YAML).spec


def test_schema_still_builds_what_the_seed_tests_build():
    """
    6.5: `test_unsupported_axes_are_rejected` construye estas specs FUERA de su
    `pytest.raises`. Las reglas "con apalancamiento, stop" y "solo corto, sus
    arboles" son de `validate_run`, no del schema.
    """
    levered = StrategySpec(**_perp(leverage=3))
    assert levered.leverage == 3 and levered.exit_specs() == (SignalExitSpec(kind="signal"),)
    short = StrategySpec(**_perp(direction="short"))
    assert short.direction == "short" and short.short_entry is None
    ladder = StrategySpec(**_signal(entry=LADDER))
    assert isinstance(ladder.entry, LadderSpec) and ladder.entry != "single"
    both_ladder = StrategySpec(
        **_perp(direction="both", short_entry=SHORT_ENTRY, short_exit=SHORT_EXIT, entry=LADDER)
    )
    assert isinstance(both_ladder.entry, LadderSpec)


def test_resolve_handles_a_short_only_strategy():
    spec = StrategySpec(
        **{k: v for k, v in _perp(direction="short").items() if k not in ("buy", "sell")},
        short_entry=SHORT_ENTRY,
        short_exit=SHORT_EXIT,
    )
    resolved = resolve(spec)
    assert resolved.buy is None and resolved.sell is None
    assert resolved.short_entry is not None and resolved.short_exit is not None
    assert resolved.base_tf == "1h"


@pytest.mark.parametrize("direction", ["long", "both"])
@pytest.mark.parametrize("missing", [("buy",), ("sell",), ("buy", "sell")])
def test_long_trees_are_still_required_with_long_and_both(direction, missing):
    raw = _perp(direction=direction)
    if direction == "both":
        raw.update(short_entry=SHORT_ENTRY, short_exit=SHORT_EXIT)
    for side in missing:
        del raw[side]
    with pytest.raises(ValidationError, match="exige 'buy' y 'sell'"):
        StrategySpec(**raw)


# ---------------------------------------------------------------------------
# 2. Numeros de dinero: Decimal sin pasar dos veces por float (D16)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", [0.15, "0.15", Decimal("0.15")])
def test_money_numbers_enter_as_decimal_without_float(value):
    spec = StrategySpec(**_signal(sizing={"kind": "fixed_fraction", "fraction": value}))
    assert type(spec.sizing.fraction) is Decimal
    assert spec.sizing.fraction == Decimal("0.15")  # Decimal(0.15) seria 0.1499999999999999944...


def test_yaml_floats_become_their_shortest_decimal():
    raw = yaml.safe_load(
        "strategy_id: s\nasset: BTC\nmarket: usdm_perp\nleverage: 3\n"
        "exits:\n  - {kind: stop, pct: 0.1}\n"
        "  - {kind: take_profit, mode: step_stop, levels: [0.15, 0.3, 0.45]}\n"
        "  - {kind: signal, on_profit: {ratchet_offset_pct: 0.01}}\n"
    )
    spec = StrategySpec(**raw, buy=BUY, sell=SELL)
    stop, steps, signal = spec.exits
    assert stop.pct == Decimal("0.1")
    assert steps.levels == [Decimal("0.15"), Decimal("0.3"), Decimal("0.45")]
    assert signal.on_profit.ratchet_offset_pct == Decimal("0.01")
    assert all(type(x) is Decimal for x in (stop.pct, *steps.levels, signal.on_profit.ratchet_offset_pct))


@pytest.mark.parametrize("bad", [True, "1e-2", "NaN", " 0.1", float("nan"), float("inf"), Decimal("NaN")])
def test_money_numbers_reject_what_is_not_a_plain_number(bad):
    with pytest.raises(ValidationError, match="sizing"):
        StrategySpec(**_signal(sizing={"kind": "fixed_fraction", "fraction": bad}))


def test_exits_derived_from_the_legacy_risk_block():
    """Sin `exits`: `sl_pct` -> stop, `tp_pct` -> take profit `exit`, mas la señal; en Decimal por `repr`."""
    spec = StrategySpec(**_signal(risk={"sl_pct": 0.05, "tp_pct": 0.1}))
    assert spec.exits is None
    assert spec.exit_specs() == (
        StopExitSpec(kind="stop", pct=Decimal("0.05")),
        TakeProfitSellSpec(kind="take_profit", mode="exit", pct=Decimal("0.1")),
        SignalExitSpec(kind="signal"),
    )
    only_sl = StrategySpec(**_signal(risk={"sl_pct": 0.03}))
    assert only_sl.exit_specs() == (
        StopExitSpec(kind="stop", pct=Decimal("0.03")),
        SignalExitSpec(kind="signal"),
    )
    assert StrategySpec(**_signal()).exit_specs() == (SignalExitSpec(kind="signal"),)


# ---------------------------------------------------------------------------
# 3. Rechazo de configs de estrategia imposibles (D18, D28, D36, D37)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("risk", [{"sl_pct": 0.05}, {"tp_pct": 0.1}, {"sl_pct": 0.05, "tp_pct": 0.1}])
def test_risk_and_exits_are_mutually_exclusive(risk):
    with pytest.raises(ValidationError, match="'risk' .* y 'exits' a la vez"):
        StrategySpec(**_signal(risk=risk, exits=[{"kind": "signal"}]))
    # Cada uno solo, vale.
    StrategySpec(**_signal(risk=risk))
    StrategySpec(**_signal(exits=[{"kind": "stop", "pct": "0.05"}, {"kind": "signal"}]))


def test_empty_exits_are_rejected():
    with pytest.raises(ValidationError, match="'exits' no puede estar vacio"):
        StrategySpec(**_signal(exits=[]))


@pytest.mark.parametrize(
    "sizing, match",
    [
        ({"kind": "risk", "fraction": "0.1"}, "'fixed_fraction'"),
        ({"kind": "fixed_amount", "amount": "100"}, "'fixed_fraction'"),
        ({"kind": "fixed_fraction", "fraction": "0"}, "greater than 0"),
        ({"kind": "fixed_fraction", "fraction": "-0.1"}, "greater than 0"),
        ({"kind": "fixed_fraction"}, "fraction"),
        ({"kind": "fixed_fraction", "fraction": "0.1", "risk_pct": "0.01"}, "risk_pct"),
        ({"fraction": "0.1"}, "kind"),
    ],
)
def test_sizing_has_a_single_form(sizing, match):
    with pytest.raises(ValidationError, match=match):
        StrategySpec(**_signal(sizing=sizing))
    ok = StrategySpec(**_signal(sizing={"kind": "fixed_fraction", "fraction": "0.1"}))
    assert ok.sizing == SizingSpec(kind="fixed_fraction", fraction=Decimal("0.1"))


def test_spot_only_leverage_1():
    with pytest.raises(ValidationError, match="spot no tiene leverage"):
        StrategySpec(**_signal(market="spot", leverage=2))
    with pytest.raises(ValidationError, match="spot no tiene leverage"):
        StrategySpec(**_signal(market="spot", leverage=3, entry=LADDER))
    assert StrategySpec(**_perp(leverage=3)).leverage == 3


@pytest.mark.parametrize(
    "entry", ["dca", "ladder", "Single", {"kind": "dca", **{k: v for k, v in LADDER.items() if k != "kind"}}]
)
def test_entry_text_is_only_single(entry):
    with pytest.raises(ValidationError):
        StrategySpec(**_signal(entry=entry))
    assert StrategySpec(**_signal(entry="single")).entry == "single"


@pytest.mark.parametrize(
    "change, match",
    [
        ({"max_rungs": 0}, "max_rungs"),
        ({"step_pct": "0"}, "step_pct"),
        ({"step_pct": "-0.02"}, "step_pct"),
        ({"step_multiplier": "0"}, "step_multiplier"),
        ({"initial_order": "0"}, "initial_order"),
        ({"rung_order": "-10"}, "rung_order"),
        ({"size_multiplier": "0"}, "size_multiplier"),
        ({"stop_pct": "0"}, "stop_pct"),
        ({"stop_pct": None}, "stop_pct"),
        ({"step_pct": None}, "step_pct"),
        ({"unit": "price"}, "unit"),
    ],
)
def test_ladder_spec_is_validated(change, match):
    ladder = {k: v for k, v in {**LADDER, **change}.items() if v is not None}
    with pytest.raises(ValidationError, match=match):
        StrategySpec(**_signal(entry=ladder))


def test_ladder_weights_do_not_have_to_sum_anything():
    spec = StrategySpec(**_signal(entry={**LADDER, "initial_order": "1", "rung_order": "250"}))
    assert spec.entry.initial_order == Decimal("1") and spec.entry.rung_order == Decimal("250")
    assert spec.entry.max_rungs == 5 and spec.entry.stop_pct == Decimal("0.30")


@pytest.mark.parametrize(
    "extra",
    [
        {"exits": [{"kind": "stop", "pct": "0.1"}, {"kind": "signal"}]},
        {"risk": {"sl_pct": 0.1}},
    ],
)
def test_ladder_rejects_a_loose_stop_piece(extra):
    with pytest.raises(ValidationError, match="con escalera el stop es 'entry.stop_pct'"):
        StrategySpec(**_signal(entry=LADDER, **extra))
    # Con take profit y señal, sin stop suelto, vale.
    StrategySpec(**_signal(entry=LADDER, exits=[{"kind": "take_profit", "mode": "exit", "pct": "0.04"}]))


@pytest.mark.parametrize(
    "pieces",
    [
        [
            {"kind": "take_profit", "mode": "exit", "pct": "0.03"},
            {"kind": "take_profit", "mode": "trailing", "pct": "0.09", "trail_pct": "0.01"},
        ],
        [
            {"kind": "take_profit", "mode": "exit", "pct": "0.03"},
            {"kind": "take_profit", "mode": "exit", "pct": "0.05"},
        ],
        [
            {"kind": "take_profit", "mode": "trailing", "pct": "0.03", "trail_pct": "0.01"},
            {"kind": "take_profit", "mode": "trailing", "pct": "0.05", "trail_pct": "0.02"},
        ],
    ],
)
def test_two_resting_favorable_exits_are_rejected(pieces):
    with pytest.raises(ValidationError, match="mas de una orden en reposo del lado favorable"):
        StrategySpec(**_perp(exits=[{"kind": "stop", "pct": "0.05"}, *pieces]))
    # Las que solo mueven el stop (B, C) conviven con una en reposo.
    StrategySpec(
        **_perp(
            exits=[
                pieces[0],
                {"kind": "take_profit", "mode": "lock_stop", "pct": "0.02"},
                {"kind": "take_profit", "mode": "step_stop", "levels": ["0.01", "0.02"]},
            ]
        )
    )


@pytest.mark.parametrize(
    "levels", [[], ["0.3", "0.15"], ["0.15", "0.15"], ["0.15", "0.3", "0.2"], ["0", "0.1"], ["-0.1", "0.1"]]
)
def test_step_levels_must_increase(levels):
    with pytest.raises(ValidationError, match="levels"):
        StrategySpec(**_perp(exits=[{"kind": "take_profit", "mode": "step_stop", "levels": levels}]))
    ok = StrategySpec(
        **_perp(exits=[{"kind": "take_profit", "mode": "step_stop", "levels": ["0.15", "0.30", "0.45"]}])
    )
    assert ok.exits == [
        TakeProfitStepsSpec(
            kind="take_profit", mode="step_stop", levels=[Decimal("0.15"), Decimal("0.30"), Decimal("0.45")]
        )
    ]


@pytest.mark.parametrize(
    "piece",
    [
        {"kind": "stop", "pct": "0.05", "unit": "price"},
        {"kind": "take_profit", "mode": "exit", "pct": "0.03", "unit": "margin"},
        {
            "kind": "take_profit",
            "mode": "trailing",
            "pct": "0.09",
            "trail_pct": "0.01",
            "trail_unit": "price",
        },
        {"kind": "signal", "on_profit": {"ratchet_offset_pct": "0.01", "unit": "price"}},
    ],
)
def test_exits_have_no_unit_field(piece):
    """D28: la unidad de cada porcentaje la fija la tabla, no la config."""
    with pytest.raises(ValidationError, match="unit"):
        StrategySpec(**_perp(exits=[piece]))
    with pytest.raises(ValidationError, match="unit"):
        StrategySpec(**_perp(unit="margin"))


@pytest.mark.parametrize(
    "piece, match",
    [
        (
            {"kind": "trailing", "pct": "0.01"},
            "does not match any of the expected tags: 'stop', 'take_profit', 'signal'",
        ),
        (
            {"kind": "take_profit", "mode": "sell", "pct": "0.01"},
            "'exit', 'lock_stop', 'step_stop', 'trailing'",
        ),
        ({"kind": "take_profit", "pct": "0.01"}, "mode"),
        ({"pct": "0.01"}, "kind"),
        ({"kind": "stop"}, "pct"),
        ({"kind": "stop", "pct": "0"}, "greater than 0"),
        ({"kind": "take_profit", "mode": "trailing", "pct": "0.09"}, "trail_pct"),
    ],
)
def test_unknown_exit_kind_rejected(piece, match):
    with pytest.raises(ValidationError, match=match):
        StrategySpec(**_perp(exits=[piece]))


def test_section_4_5_signal_examples_load():
    """Los ejemplos de estrategias de señales de la seccion 4.5, tal como estan escritos."""
    combined = yaml.safe_load(
        """
strategy_id: rsi_rebote_tp
asset: BTC
quote: USDT
market: usdm_perp
direction: both
sizing: {kind: fixed_fraction, fraction: "1"}
exits:
  - {kind: stop, pct: "0.05"}
  - {kind: take_profit, mode: exit, pct: "0.03"}
  - {kind: signal}
"""
    )
    spec = StrategySpec(**combined, buy=BUY, sell=SELL, short_entry=SHORT_ENTRY, short_exit=SHORT_EXIT)
    assert [type(e).__name__ for e in spec.exit_specs()] == [
        "StopExitSpec",
        "TakeProfitSellSpec",
        "SignalExitSpec",
    ]
    steps = yaml.safe_load(
        """
market: usdm_perp
leverage: 3
sizing: {kind: fixed_fraction, fraction: "1"}
exits:
  - {kind: stop, pct: "0.15"}
  - {kind: take_profit, mode: step_stop, levels: ["0.15", "0.30", "0.45"]}
  - {kind: signal}
"""
    )
    assert StrategySpec(**_signal(**steps)).exits[1].levels[-1] == Decimal("0.45")
    ladder = yaml.safe_load(
        """
market: usdm_perp
leverage: 3
sizing: {kind: fixed_fraction, fraction: "0.15"}
entry:
  kind: ladder
  step_pct: "0.02"
  step_multiplier: "1.5"
  max_rungs: 5
  initial_order: "10"
  rung_order: "10"
  size_multiplier: "1.5"
  stop_pct: "0.30"
exits:
  - {kind: take_profit, mode: exit, pct: "0.04"}
  - {kind: signal}
"""
    )
    spec = StrategySpec(**_signal(**ladder))
    assert spec.entry == LadderSpec(**LADDER)
    assert spec.sizing.fraction == Decimal("0.15")


# ---------------------------------------------------------------------------
# 4. La union de tipos de estrategia y la cartera (DM3, FM.4)
# ---------------------------------------------------------------------------


def test_strategy_config_dispatches_by_kind():
    assert isinstance(_config(_signal()), StrategySpec)
    assert isinstance(_config(_signal(kind="signal")), StrategySpec)
    assert isinstance(_config(_portfolio()), PortfolioSpec)
    with pytest.raises(ValidationError, match="expected tags: 'signal', 'portfolio'"):
        _config(_signal(kind="dca"))
    with pytest.raises(ValidationError, match="expected tags: 'signal', 'portfolio'"):
        _config({**_portfolio(), "kind": "drawdown_buy"})


def test_load_strategy_config_reads_both_kinds(tmp_path):
    path = tmp_path / "cartera.yaml"
    path.write_text(yaml.safe_dump(_portfolio()), encoding="utf-8")
    config = load_strategy_config(path)
    assert isinstance(config, PortfolioSpec)
    assert config.weights["BTCUSDT"].weight == Decimal("0.5")
    with pytest.raises(ValidationError):
        load_strategy(path)  # load_strategy es solo de señales


def test_section_4_5_portfolio_examples_load():
    reserve = yaml.safe_load(
        """
kind: portfolio
strategy_id: cartera_btc_oro_reserva20
market: spot
quote: USDT
sleeve: default
weights:
  BTCUSDT: "0.4"
  PAXGUSDT: "0.4"
rebalance: {every: quarter, max_buy_retries: 3}
reserve:
  fraction: "0.2"
  tranches:
    - name: btc_caida_30
      symbol: BTCUSDT
      fraction_of_reserve: "0.5"
      trigger: {rule: drawdown_below, params: {timeframe: "1d", dd_window: 365, dd_pct: 0.30}}
      fires: once_per_rebalance
    - name: btc_caida_50
      symbol: BTCUSDT
      fraction_of_reserve: "0.5"
      trigger: {rule: drawdown_below, params: {timeframe: "1d", dd_window: 365, dd_pct: 0.50}}
      fires: once_per_rebalance
    - name: oro_goteo
      symbol: PAXGUSDT
      fraction_of_reserve: "0.125"
      trigger: {rule: drawdown_below, params: {timeframe: "1d", dd_window: 365, dd_pct: 0.20}}
      fires: {every_days: 7}
on_deposit: invest_by_weights
"""
    )
    config = _config(reserve)
    assert isinstance(config, PortfolioSpec)
    assert {s: w.weight for s, w in config.weights.items()} == {
        "BTCUSDT": Decimal("0.4"),
        "PAXGUSDT": Decimal("0.4"),
    }
    assert config.reserve.fraction == Decimal("0.2")
    assert [t.fires for t in config.reserve.tranches][:2] == ["once_per_rebalance"] * 2
    assert config.reserve.tranches[2].fires.every_days == 7
    assert config.rebalance.max_buy_retries == 3 and config.on_deposit == "invest_by_weights"
    filtro = yaml.safe_load(
        """
kind: portfolio
strategy_id: filtro_sma200
market: spot
weights:
  BTCUSDT:  {weight: "0.5", when: {rule: sma_above, params: {timeframe: "1d", sma_period: 200}}}
  PAXGUSDT: {weight: "0.5", when: {rule: sma_above, params: {timeframe: "1d", sma_period: 200}}}
rebalance: {every: quarter, also_on_filter_change: true}
"""
    )
    config = _config(filtro)
    assert config.weights["BTCUSDT"].when.rule == "sma_above"
    assert config.rebalance.also_on_filter_change is True


@pytest.mark.parametrize("market", ["usdm_perp", "tradfi_perp"])
def test_portfolio_market_is_spot_only(market):
    """DM3: una cartera con `market: usdm_perp` no carga."""
    with pytest.raises(ValidationError, match="Input should be 'spot'"):
        _config(_portfolio(market=market))


@pytest.mark.parametrize(
    "weights, reserve",
    [
        ({"BTCUSDT": "0.6", "PAXGUSDT": "0.5"}, None),
        ({"BTCUSDT": "1.01"}, None),
        ({"BTCUSDT": "0.4", "PAXGUSDT": "0.4"}, "0.21"),
    ],
)
def test_portfolio_weights_sum_at_most_1(weights, reserve):
    extra = {}
    if reserve is not None:
        extra["reserve"] = {
            "fraction": reserve,
            "tranches": [
                {
                    "name": "t",
                    "symbol": "BTCUSDT",
                    "fraction_of_reserve": "1",
                    "trigger": DD_30,
                    "fires": "once_per_rebalance",
                }
            ],
        }
    with pytest.raises(ValidationError, match="pasan de 1"):
        _config(_portfolio(weights=weights, **extra))
    # Exactamente 1, y menos de 1 (el resto en caja), valen.
    _config(_portfolio(weights={"BTCUSDT": "0.4", "PAXGUSDT": "0.6"}))
    _config(_portfolio(weights={"BTCUSDT": "0.3"}))


@pytest.mark.parametrize(
    "field, value",
    [
        ("buy", BUY),
        ("sell", SELL),
        ("exits", [{"kind": "signal"}]),
        ("sizing", {"kind": "fixed_fraction", "fraction": "1"}),
        ("leverage", 1),
        ("direction", "long"),
        ("entry", "single"),
        ("risk", {"sl_pct": 0.05}),
        ("asset", "BTC"),
    ],
)
def test_portfolio_rejects_signal_fields(field, value):
    with pytest.raises(ValidationError, match=field):
        _config(_portfolio(**{field: value}))


@pytest.mark.parametrize(
    "change, match",
    [
        ({"weights": {}}, "'weights' no puede estar vacio"),
        ({"weights": {"BTCUSDT": "0"}}, "greater than 0"),
        ({"weights": {"BTCUSDC": "0.5"}}, "<base><quote>"),
        ({"weights": {"USDT": "0.5"}}, "<base><quote>"),
        ({"rebalance": {"every": "year"}}, "'month', 'quarter' or 'never'"),
        ({"rebalance": {"every": "week"}}, "'month', 'quarter' or 'never'"),
        ({"rebalance": {"every": "quarter", "max_buy_retries": -1}}, "max_buy_retries"),
        ({"rebalance": {"every": "quarter", "also_on_filter_change": True}}, "sin ningun peso con 'when'"),
        ({"on_deposit": "dca"}, "'hold_cash' or 'invest_by_weights'"),
        ({"reserve": {"fraction": "0.2", "tranches": []}}, "una reserva que nada gasta"),
    ],
)
def test_portfolio_spec_is_validated(change, match):
    raw = _portfolio(weights={"BTCUSDT": "0.4", "PAXGUSDT": "0.4"})
    raw.update(change)
    with pytest.raises(ValidationError, match=match):
        _config(raw)


@pytest.mark.parametrize(
    "tranche_change, match",
    [
        ({"fraction_of_reserve": "1.5"}, "pasa de 1"),
        ({"fraction_of_reserve": "0"}, "greater than 0"),
        ({"symbol": "BTCUSDC"}, "<base><quote>"),
        ({"fires": "always"}, "fires"),
        ({"fires": {"every_days": 0}}, "every_days"),
        ({"trigger": None}, "trigger"),
    ],
)
def test_reserve_tranches_are_validated(tranche_change, match):
    tranche = {
        "name": "t",
        "symbol": "BTCUSDT",
        "fraction_of_reserve": "0.5",
        "trigger": DD_30,
        "fires": "once_per_rebalance",
    }
    tranche = {k: v for k, v in {**tranche, **tranche_change}.items() if v is not None}
    raw = _portfolio(
        weights={"BTCUSDT": "0.4", "PAXGUSDT": "0.4"}, reserve={"fraction": "0.2", "tranches": [tranche]}
    )
    with pytest.raises(ValidationError, match=match):
        _config(raw)


def test_reserve_tranche_names_are_unique():
    tranche = {
        "symbol": "BTCUSDT",
        "fraction_of_reserve": "0.5",
        "trigger": DD_30,
        "fires": "once_per_rebalance",
    }
    raw = _portfolio(
        weights={"BTCUSDT": "0.4"},
        reserve={"fraction": "0.2", "tranches": [{**tranche, "name": "a"}, {**tranche, "name": "a"}]},
    )
    with pytest.raises(ValidationError, match=r"nombre repetido \['a'\]"):
        _config(raw)
    raw["reserve"]["tranches"][1]["name"] = "b"
    assert [t.name for t in _config(raw).reserve.tranches] == ["a", "b"]


def test_bare_weight_and_weight_object_are_the_same():
    bare = _config(_portfolio(weights={"BTCUSDT": "0.5"}))
    full = _config(_portfolio(weights={"BTCUSDT": {"weight": "0.5"}}))
    assert bare == full


# ---------------------------------------------------------------------------
# 5. La corrida (D9, D10, D13, D7, D4.2, D24, D36)
# ---------------------------------------------------------------------------


def test_minimal_run_spec_loads():
    run = RunSpec.model_validate(_run())
    assert isinstance(run.strategies[0], PortfolioSpec)
    assert run.default_sizing is None  # D36: se escribe o no hay
    assert run.liquidate_at_end is None and run.on_gap == "raise"
    assert run.venue.funding_pricing == "candle_open" and run.venue.no_funding == []
    assert run.risk.entry_buffer_bps == Decimal("50")
    assert run.window.trade_start_ms == 1_546_300_800_000
    assert run.window.end_ms == 1_696_118_400_000


def test_section_4_5_run_example_loads():
    raw = yaml.safe_load(
        """
run_id: ejemplo_compra_periodica
account:
  quote: USDT
  initial: "1000"
  contributions: {amount: "100", every: month, day: 1, at_utc: "00:00", from: 2019-01-01, to: 2023-09-30}
sleeves:
  default: {weight: "1", wallets: {spot: "1"}}
venue:
  spec_book: real
  cost_scenario: binance_2026_10_bnb
  fill_model: {kind: pessimistic, penetration_bps: "5", stop_slippage_bps: "10"}
  resolution: {default: one_minute, base_bar: []}
  participation: {fraction: "0.10", window_minutes: 60, no_volume: []}
  funding_pricing: candle_open
  no_funding: []
risk:
  entry_buffer_bps: "50"
  max_complements: 3
  exposure_caps:
    - {group: crypto, max_fraction: "1"}
window: {trade_start: 2019-01-01T00:00:00Z, end: 2023-10-01T00:00:00Z}
liquidate_at_end: false
"""
    )
    run = RunSpec.model_validate({**raw, "strategies": [_portfolio()]})
    c = run.account.contributions
    assert (c.amount, c.every, c.day, c.at_utc) == (Decimal("100"), "month", 1, time(0, 0))
    assert (c.from_.isoformat(), c.to.isoformat()) == ("2019-01-01", "2023-09-30")
    assert run.venue.fill_model.penetration_bps == Decimal("5")
    assert run.venue.participation.fraction == Decimal("0.10")
    assert run.liquidate_at_end is False


def test_pessimistic_fill_and_participation_defaults():
    venue = _run()["venue"]
    venue.update(fill_model={"kind": "pessimistic"}, participation={})
    run = RunSpec.model_validate(_run(venue=venue))
    assert (run.venue.fill_model.penetration_bps, run.venue.fill_model.stop_slippage_bps) == (
        Decimal("5"),
        Decimal("10"),
    )
    assert (run.venue.participation.fraction, run.venue.participation.window_minutes) == (Decimal("0.10"), 60)


def _btc_signal(**overrides) -> dict:
    return _signal(strategy_id="btc_senal", **overrides)


def test_one_owner_per_coin_and_wallet():
    """D9: en una billetera, cada moneda tiene un solo dueño; spot y futuros son billeteras distintas."""
    both_wallets = {"default": {"weight": "1", "wallets": {"spot": "0.5", "usdm_perp": "0.5"}}}
    # Prohibido: la cartera con BTC en spot y otra regla sobre BTC en spot.
    with pytest.raises(ValidationError, match=r"BTCUSDT en spot lo operan 'cartera' y 'btc_senal'"):
        RunSpec.model_validate(_run([_portfolio(), _btc_signal()]))
    # Prohibido: el mismo activo base por otro simbolo en la misma billetera.
    with pytest.raises(ValidationError, match=r"la moneda BTC en spot lo operan"):
        RunSpec.model_validate(_run([_portfolio(), _btc_signal(instrument_symbol="XBTUSDT")]))
    # Prohibido: dos estrategias sobre el perpetuo de BTC.
    perp_a = _perp(strategy_id="a")
    perp_b = _perp(strategy_id="b")
    perp_only = {"default": {"weight": "1", "wallets": {"usdm_perp": "1"}}}
    with pytest.raises(ValidationError, match="un solo dueño"):
        RunSpec.model_validate(_run([perp_a, perp_b], sleeves=perp_only))
    # Permitido: la cartera con BTC en spot y una regla sobre el perpetuo de BTC.
    run = RunSpec.model_validate(_run([_portfolio(), _perp(strategy_id="btc_perp")], sleeves=both_wallets))
    assert [s.strategy_id for s in run.strategies] == ["cartera", "btc_perp"]


def _bad_run_cases() -> list:
    two_sleeves = {
        "conservador": {"weight": "0.75", "wallets": {"spot": "1"}},
        "agresivo": {"weight": "0.25", "wallets": {"usdm_perp": "1"}},
    }
    venue = _run()["venue"]
    return [
        (
            "una moneda de cuenta",
            {"strategies": [_portfolio(quote="USDC", weights={"BTCUSDC": "1"})]},
            "una sola por corrida, D13",
        ),
        (
            "pesos de los sleeves",
            {"sleeves": {"default": {"weight": "0.9", "wallets": {"spot": "1"}}}},
            "suman 0.9, no 1",
        ),
        (
            "nombre reservado",
            {
                "sleeves": {
                    "default": {"weight": "0.5", "wallets": {"spot": "1"}},
                    ACCOUNT_SLEEVE: {"weight": "0.5", "wallets": {"spot": "1"}},
                }
            },
            "reservado para la cuenta",
        ),
        (
            "plata donde no opera",
            {"sleeves": {"default": {"weight": "1", "wallets": {"spot": "0.5", "usdm_perp": "0.5"}}}},
            r"recibe caja en \['usdm_perp'\]",
        ),
        (
            "opera donde no tiene plata",
            {"strategies": [_portfolio(), _perp(strategy_id="p")]},
            r"tiene estrategias en \['usdm_perp'\] y no manda plata",
        ),
        (
            "sleeve sin estrategias",
            {
                "sleeves": {
                    "default": {"weight": "0.5", "wallets": {"spot": "1"}},
                    "otro": {"weight": "0.5", "wallets": {"spot": "1"}},
                }
            },
            r"'otro' recibe caja",
        ),
        (
            "sleeve que no existe",
            {"strategies": [_portfolio(sleeve="agresivo")]},
            "sleeve 'agresivo', que no existe",
        ),
        (
            "dos sleeves, uno mal",
            {
                "sleeves": two_sleeves,
                "strategies": [
                    _portfolio(sleeve="conservador"),
                    _perp(strategy_id="p", sleeve="conservador"),
                ],
            },
            "'conservador' tiene estrategias en",
        ),
        (
            "billeteras que no suman 1",
            {"sleeves": {"default": {"weight": "1", "wallets": {"spot": "0.5"}}}},
            "suman 0.5, no 1",
        ),
        (
            "billetera fuera del motor",
            {"sleeves": {"default": {"weight": "1", "wallets": {"tradfi_perp": "1"}}}},
            "wallets",
        ),
        (
            "sin billeteras",
            {"sleeves": {"default": {"weight": "1", "wallets": {}}}},
            "a que billeteras va su plata",
        ),
        ("sin sleeves", {"sleeves": {}}, "'sleeves' no puede estar vacio"),
        ("sin estrategias", {"strategies": []}, "'strategies' no puede estar vacio"),
        (
            "id repetido",
            {"strategies": [_portfolio(weights={"BTCUSDT": "1"}), _portfolio(weights={"ETHUSDT": "1"})]},
            "strategy_id repetido",
        ),
        ("resolucion sin default", {"venue": {**venue, "resolution": {"base_bar": []}}}, "default"),
        (
            "resolucion desconocida",
            {"venue": {**venue, "resolution": {"default": "five_minutes"}}},
            "'one_minute' or 'base_bar'",
        ),
        (
            "base_bar que sobra",
            {"venue": {**venue, "resolution": {"default": "base_bar", "base_bar": ["spot:BTCUSDT"]}}},
            "'base_bar' sobra",
        ),
        (
            "instrumento mal escrito",
            {"venue": {**venue, "resolution": {"default": "one_minute", "base_bar": ["BTCUSDT"]}}},
            "'<mercado>:<simbolo>'",
        ),
        (
            "mercado fuera del motor",
            {"venue": {**venue, "resolution": {"default": "one_minute", "base_bar": ["tradfi_perp:XAUUSD"]}}},
            "mercado 'tradfi_perp' desconocido",
        ),
        (
            "instrumento repetido",
            {
                "venue": {
                    **venue,
                    "resolution": {"default": "one_minute", "base_bar": ["spot:BTCUSDT", "spot:BTCUSDT"]},
                }
            },
            "repetidos",
        ),
        (
            "instrumento que nadie opera",
            {"venue": {**venue, "resolution": {"default": "one_minute", "base_bar": ["spot:XAUUSD"]}}},
            r"ninguna estrategia opera: \['spot:XAUUSD'\]",
        ),
        (
            "participacion sin escribir",
            {"venue": {k: v for k, v in venue.items() if k != "participation"}},
            "participation",
        ),
        (
            "participacion de mas de 1",
            {"venue": {**venue, "participation": {"fraction": "1.5"}}},
            "pasa de 1",
        ),
        ("participacion cero", {"venue": {**venue, "participation": {"fraction": "0"}}}, "greater than 0"),
        (
            "ventana de participacion cero",
            {"venue": {**venue, "participation": {"window_minutes": 0}}},
            "window_minutes",
        ),
        (
            "sin volumen que nadie opera",
            {"venue": {**venue, "participation": {"no_volume": ["spot:ETHUSDT"]}}},
            "participation.no_volume nombra",
        ),
        ("sin funding en spot", {"venue": {**venue, "no_funding": ["spot:BTCUSDT"]}}, "nombra perpetuos"),
        (
            "sin funding que nadie opera",
            {"venue": {**venue, "no_funding": ["usdm_perp:BTCUSDT"]}},
            "venue.no_funding nombra instrumentos",
        ),
        (
            "modelo de fill desconocido",
            {"venue": {**venue, "fill_model": {"kind": "random"}}},
            "'optimistic', 'pessimistic'",
        ),
        ("spec book desconocido", {"venue": {**venue, "spec_book": "approx"}}, "'real' or 'neutral'"),
        (
            "funding desconocido",
            {"venue": {**venue, "funding_pricing": "last"}},
            "'candle_open' or 'mark_price'",
        ),
        (
            "ventana al reves",
            {"window": {"trade_start": "2023-01-01T00:00:00Z", "end": "2023-01-01T00:00:00Z"}},
            "no es anterior",
        ),
        (
            "ventana sin zona",
            {"window": {"trade_start": "2019-01-01T00:00:00", "end": "2023-10-01T00:00:00Z"}},
            "timezone",
        ),
        ("capital cero", {"account": {"quote": "USDT", "initial": "0"}}, "greater than 0"),
        (
            "aporte con hora sin comillas",
            {
                "account": {
                    "quote": "USDT",
                    "initial": "1000",
                    "contributions": {
                        "amount": "100",
                        "every": "month",
                        "day": 1,
                        "at_utc": 750,
                        "from": "2019-01-01",
                        "to": "2020-01-01",
                    },
                }
            },
            "entre comillas",
        ),
        (
            "aporte al reves",
            {
                "account": {
                    "quote": "USDT",
                    "initial": "1000",
                    "contributions": {
                        "amount": "100",
                        "every": "month",
                        "day": 1,
                        "at_utc": "00:00",
                        "from": "2020-01-01",
                        "to": "2019-01-01",
                    },
                }
            },
            "es posterior",
        ),
        (
            "aporte el 31",
            {
                "account": {
                    "quote": "USDT",
                    "initial": "1000",
                    "contributions": {
                        "amount": "100",
                        "every": "month",
                        "day": 31,
                        "at_utc": "00:00",
                        "from": "2019-01-01",
                        "to": "2020-01-01",
                    },
                }
            },
            "day",
        ),
        (
            "aporte negativo (un retiro)",
            {
                "account": {
                    "quote": "USDT",
                    "initial": "1000",
                    "contributions": {
                        "amount": "-100",
                        "every": "month",
                        "day": 1,
                        "at_utc": "00:00",
                        "from": "2019-01-01",
                        "to": "2020-01-01",
                    },
                }
            },
            "greater than 0",
        ),
        (
            "tope repetido",
            {
                "risk": {
                    "max_complements": 3,
                    "exposure_caps": [
                        {"group": "crypto", "max_fraction": "1"},
                        {"group": "crypto", "max_fraction": "0.5"},
                    ],
                }
            },
            "grupos repetidos",
        ),
        ("sin max_complements", {"risk": {"exposure_caps": []}}, "max_complements"),
        (
            "default_sizing de otra forma",
            {"default_sizing": {"kind": "risk", "fraction": "1"}},
            "'fixed_fraction'",
        ),
        ("on_gap desconocido", {"on_gap": "fill"}, "'raise' or 'allow'"),
        ("campo desconocido", {"leverage": 3}, "leverage"),
    ]


@pytest.mark.parametrize("name, change, match", _bad_run_cases(), ids=[c[0] for c in _bad_run_cases()])
def test_run_spec_shape_is_validated(name, change, match):
    raw = _run()
    raw.update(copy.deepcopy(change))
    with pytest.raises(ValidationError, match=match):
        RunSpec.model_validate(raw)


def test_run_spec_reports_every_problem_together():
    raw = _run(
        [_portfolio(quote="USDC", weights={"BTCUSDC": "1"}, sleeve="otro")],
        sleeves={ACCOUNT_SLEEVE: {"weight": "0.5", "wallets": {"spot": "1"}}},
    )
    with pytest.raises(ValidationError) as excinfo:
        RunSpec.model_validate(raw)
    message = str(excinfo.value)
    for expected in ("D13", "reservado para la cuenta", "suman 0.5, no 1", "que no existe"):
        assert expected in message


def test_named_instruments_are_instrument_ids():
    venue = _run()["venue"]
    venue.update(
        resolution={"default": "one_minute", "base_bar": ["spot:PAXGUSDT"]},
        participation={"no_volume": ["spot:PAXGUSDT"]},
        no_funding=["usdm_perp:BTCUSDT"],
    )
    both_wallets = {"default": {"weight": "1", "wallets": {"spot": "0.5", "usdm_perp": "0.5"}}}
    run = RunSpec.model_validate(
        _run([_portfolio(), _perp(strategy_id="p")], sleeves=both_wallets, venue=venue)
    )
    assert run.venue.resolution.base_bar == [InstrumentId("spot", "PAXGUSDT")]
    assert run.venue.participation.no_volume == [InstrumentId("spot", "PAXGUSDT")]
    assert run.venue.no_funding == [InstrumentId("usdm_perp", "BTCUSDT")]


def test_default_sizing_is_written_or_absent():
    run = RunSpec.model_validate(_run(default_sizing={"kind": "fixed_fraction", "fraction": 1}))
    assert run.default_sizing == SizingSpec(kind="fixed_fraction", fraction=Decimal("1"))


def test_load_run_reads_the_strategies_by_file(tmp_path):
    cartera = tmp_path / "cartera.yaml"
    cartera.write_text(yaml.safe_dump(_portfolio()), encoding="utf-8")
    senal = tmp_path / "senal.yaml"
    senal.write_text(yaml.safe_dump(_perp(strategy_id="p")), encoding="utf-8")
    raw = _run(sleeves={"default": {"weight": "1", "wallets": {"spot": "0.5", "usdm_perp": "0.5"}}})
    raw["strategies"] = [str(cartera), str(senal)]
    path = tmp_path / "run.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    run = load_run(path)
    assert [type(s).__name__ for s in run.strategies] == ["PortfolioSpec", "StrategySpec"]
    raw["strategies"] = [_portfolio()]
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="lista de rutas"):
        load_run(path)
