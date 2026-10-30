"""
Config de estrategias: carga del YAML, validacion y resolucion.

La config vive en YAML versionado y es la fuente de verdad. Los tests de aca
cubren sobre todo el RECHAZO: una config invalida tiene que morir al cargarse,
con un mensaje que diga que esta mal, y no convertirse en una estrategia que
corre haciendo algo distinto de lo que el archivo dice.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from sr_aurum.config import StrategySpec, load_strategy, resolve

REPO_ROOT = Path(__file__).resolve().parents[1]
SMOKE_YAML = REPO_ROOT / "config" / "strategies" / "dev_smoke.yaml"


def _base_spec(**overrides) -> dict:
    spec = {
        "strategy_id": "t",
        "asset": "BTC",
        "buy": {
            "rule": "rsi_oversold",
            "params": {"timeframe": "1h", "rsi_period": 14, "rsi_os": 35},
        },
        "sell": {
            "rule": "rsi_overbought",
            "params": {"timeframe": "1h", "rsi_period": 14, "rsi_ob": 70},
        },
    }
    spec.update(overrides)
    return spec


# Arboles del corto para direction='both'. El de entrada usa un indicador y un
# timeframe (EMA, 4h) que no aparecen en buy/sell, y el de salida un RSI de otro
# periodo sobre el mismo 1h: asi se ve si resolve los recorre y acumula.
SHORT_ENTRY = {
    "rule": "ema_cross_down",
    "params": {"timeframe": "4h", "ema_fast": 9, "ema_slow": 21},
}
SHORT_EXIT = {
    "rule": "rsi_oversold",
    "params": {"timeframe": "1h", "rsi_period": 50, "rsi_os": 40},
}


def _both_spec(**overrides) -> dict:
    spec = _base_spec(
        market="usdm_perp",
        direction="both",
        short_entry=SHORT_ENTRY,
        short_exit=SHORT_EXIT,
    )
    spec.update(overrides)
    return spec


# ---------------------------------------------------------------------------
# 1. El YAML de smoke test carga y resuelve
# ---------------------------------------------------------------------------


def test_smoke_yaml_exists():
    assert SMOKE_YAML.is_file(), f"Falta {SMOKE_YAML}"


def test_smoke_yaml_loads_and_resolves():
    strategy = load_strategy(SMOKE_YAML)

    assert strategy.strategy_id == "dev_smoke"
    assert strategy.base_tf == "1h"
    assert set(strategy.pipeline_reqs) == {"1h", "4h"}
    assert set(strategy.warmup_reqs) == {"1h", "4h"}
    assert strategy.spec.risk.sl_pct == 0.05
    assert strategy.spec.risk.tp_pct == 0.10
    # El PSAR domina el warmup de 4h con su warmup medido con el store real
    # (ceil(1,5 x 275), margen 1,5x desde 2026-10-02; era 2 x 153 = 306 en el
    # paso 15 y ceil(1,2 x 275) = 330 en el 17).
    assert strategy.warmup_reqs["4h"] == 413


def test_smoke_yaml_has_no_lookahead_rule():
    """
    La divergencia RSI de Aurum no se porto: leia velas al futuro.

    Si alguna vez vuelve, tiene que volver escrita de forma causal y pasando
    test_truncation_invariance, no colandose de nuevo en un YAML de ejemplo.
    """
    raw = SMOKE_YAML.read_text(encoding="utf-8")
    assert "divergence" not in raw


# ---------------------------------------------------------------------------
# 2. Combinaciones imposibles de ejes
# ---------------------------------------------------------------------------


def test_spot_plus_short_is_rejected():
    with pytest.raises(ValidationError, match="spot no permite short"):
        StrategySpec(**_base_spec(market="spot", direction="short"))


def test_spot_plus_leverage_is_rejected():
    with pytest.raises(ValidationError, match="spot no tiene leverage"):
        StrategySpec(**_base_spec(market="spot", leverage=3))


def test_perp_plus_short_is_accepted():
    spec = StrategySpec(**_base_spec(market="usdm_perp", direction="short", leverage=3))
    assert spec.direction == "short"


def test_both_on_spot_is_rejected():
    with pytest.raises(ValidationError, match="spot no permite direction='both'"):
        StrategySpec(**_both_spec(market="spot"))


@pytest.mark.parametrize("missing", [("short_entry",), ("short_exit",), ("short_entry", "short_exit")])
def test_both_without_its_short_trees_is_rejected(missing):
    raw = _both_spec()
    for name in missing:
        del raw[name]
    with pytest.raises(ValidationError, match="exige 'short_entry' y 'short_exit'"):
        StrategySpec(**raw)


@pytest.mark.parametrize("market", ["spot", "usdm_perp"])
@pytest.mark.parametrize(
    "short_trees",
    [
        {"short_entry": SHORT_ENTRY},
        {"short_exit": SHORT_EXIT},
        {"short_entry": SHORT_ENTRY, "short_exit": SHORT_EXIT},
    ],
)
def test_long_with_a_short_tree_is_rejected(market, short_trees):
    """Un arbol del corto en una estrategia solo larga no puede quedar sin efecto."""
    with pytest.raises(ValidationError, match="direction='long' no lleva arboles del corto"):
        StrategySpec(**_base_spec(market=market, direction="long", **short_trees))


@pytest.mark.parametrize("market", ["spot", "usdm_perp"])
def test_long_is_valid_on_spot_and_perp_without_short_trees(market):
    """Solo largo corre en spot y en el perpetuo, sin arboles del corto."""
    spec = StrategySpec(**_base_spec(market=market, direction="long"))
    strategy = resolve(spec)

    assert spec.direction == "long"
    assert spec.short_entry is None and spec.short_exit is None
    assert strategy.short_entry is None and strategy.short_exit is None


@pytest.mark.parametrize("market", ["usdm_perp", "tradfi_perp"])
def test_both_with_its_short_trees_is_accepted(market):
    spec = StrategySpec(**_both_spec(market=market))
    assert spec.direction == "both"
    assert spec.short_entry is not None and spec.short_exit is not None


def test_leverage_over_the_cap_is_rejected():
    with pytest.raises(ValidationError):
        StrategySpec(**_base_spec(market="usdm_perp", leverage=25))


# ---------------------------------------------------------------------------
# 3. Errores de tipeo: nada se ignora en silencio
# ---------------------------------------------------------------------------


def test_unknown_top_level_field_is_rejected():
    with pytest.raises(ValidationError):
        StrategySpec(**_base_spec(levrage=2))


def test_unknown_risk_param_is_rejected():
    """Un parametro de riesgo mal escrito no puede quedar sin efecto."""
    with pytest.raises(ValidationError):
        StrategySpec(**_base_spec(risk={"sl_pct": 0.05, "trailing_pct": 0.02}))


def test_negative_stop_loss_is_rejected():
    with pytest.raises(ValidationError):
        StrategySpec(**_base_spec(risk={"sl_pct": -0.05}))


def test_stop_loss_over_one_is_rejected():
    with pytest.raises(ValidationError):
        StrategySpec(**_base_spec(risk={"sl_pct": 1.5}))


def test_node_with_both_children_and_params_is_rejected():
    bad = {
        "rule": "and",
        "children": [{"rule": "rsi_oversold", "params": {"timeframe": "1h"}}],
        "params": {"timeframe": "1h"},
    }
    with pytest.raises(ValidationError, match="exactamente uno"):
        StrategySpec(**_base_spec(buy=bad))


def test_node_with_neither_children_nor_params_is_rejected():
    with pytest.raises(ValidationError, match="exactamente uno"):
        StrategySpec(**_base_spec(buy={"rule": "and"}))


def test_operator_with_empty_children_is_rejected():
    with pytest.raises(ValidationError, match="vacio"):
        StrategySpec(**_base_spec(buy={"rule": "and", "children": []}))


# ---------------------------------------------------------------------------
# 4. Resolucion contra el catalogo de reglas
# ---------------------------------------------------------------------------


def test_unknown_rule_fails_at_resolve():
    spec = StrategySpec(**_base_spec(buy={"rule": "no_existe", "params": {"timeframe": "1h"}}))
    with pytest.raises(KeyError, match="Regla desconocida"):
        resolve(spec)


def test_rule_missing_params_fails_at_resolve():
    spec = StrategySpec(**_base_spec(buy={"rule": "rsi_oversold", "params": {"timeframe": "1h"}}))
    with pytest.raises(ValueError, match="requiere los parametros"):
        resolve(spec)


def test_unknown_timeframe_fails_at_resolve():
    """Un typo de timeframe corrompe la alineacion MTF en silencio: tiene que morir aca."""
    spec = StrategySpec(
        **_base_spec(
            buy={"rule": "rsi_oversold", "params": {"timeframe": "1H", "rsi_period": 14, "rsi_os": 35}}
        )
    )
    with pytest.raises(ValueError, match="Timeframes desconocidos"):
        resolve(spec)


def test_yaml_roundtrip_preserves_the_tree(tmp_path):
    """Cargar y volver a escribir la config no cambia el arbol."""
    raw = yaml.safe_load(SMOKE_YAML.read_text(encoding="utf-8"))
    strategy = load_strategy(SMOKE_YAML)

    out = tmp_path / "roundtrip.yaml"
    out.write_text(
        yaml.safe_dump(strategy.spec.model_dump(exclude_none=True), sort_keys=False),
        encoding="utf-8",
    )
    reloaded = load_strategy(out)

    assert reloaded.spec.buy == strategy.spec.buy
    assert reloaded.spec.sell == strategy.spec.sell
    assert reloaded.base_tf == strategy.base_tf
    assert raw["buy"] == strategy.spec.rule_tree("buy")


# ---------------------------------------------------------------------------
# 5. Arboles del corto (direction='both')
# ---------------------------------------------------------------------------


def test_rule_tree_accepts_the_four_sides():
    spec = StrategySpec(**_both_spec())
    raw = _both_spec()
    for side in ("buy", "sell", "short_entry", "short_exit"):
        assert spec.rule_tree(side) == raw[side]


@pytest.mark.parametrize("side", ["short_entry", "short_exit"])
def test_rule_tree_of_an_absent_short_tree_raises(side):
    spec = StrategySpec(**_base_spec())
    with pytest.raises(ValueError, match=f"no tiene arbol '{side}'"):
        spec.rule_tree(side)


@pytest.mark.parametrize("side", ["risk", "strategy_id", "short"])
def test_rule_tree_of_an_unknown_side_raises(side):
    spec = StrategySpec(**_both_spec())
    with pytest.raises(ValueError, match="Lado desconocido"):
        spec.rule_tree(side)


def _resolve_single_tree(tree: dict):
    """Resuelve una estrategia solo larga con `tree` en buy y en sell."""
    return resolve(StrategySpec(**_base_spec(buy=tree, sell=tree)))


def test_resolve_accumulates_pipeline_and_warmup_of_the_short_trees():
    strategy = resolve(StrategySpec(**_both_spec()))
    long_only = resolve(StrategySpec(**_base_spec(market="usdm_perp")))
    entry_only = _resolve_single_tree(SHORT_ENTRY)
    exit_only = _resolve_single_tree(SHORT_EXIT)

    # Los arboles del corto quedan pre-resueltos con su regla.
    assert strategy.short_entry[0].name == "ema_cross_down"
    assert strategy.short_exit[0].name == "rsi_oversold"

    # La EMA de 4h solo aparece en short_entry: su pipeline y su warmup entran.
    assert strategy.pipeline_reqs["4h"] == entry_only.pipeline_reqs["4h"]
    assert strategy.warmup_reqs["4h"] == entry_only.warmup_reqs["4h"]
    assert "4h" not in long_only.warmup_reqs

    # El RSI(50) de 1h solo aparece en short_exit: se suma al RSI(14) del largo
    # y su warmup, mas largo, manda en 1h.
    rsi_cols = {req["cols"]["rsi"] for req in strategy.pipeline_reqs["1h"]["rsi"]}
    assert rsi_cols == {"rsi_14", "rsi_50"}
    assert exit_only.warmup_reqs["1h"] > long_only.warmup_reqs["1h"]
    assert strategy.warmup_reqs["1h"] == exit_only.warmup_reqs["1h"]

    assert strategy.base_tf == "1h"


def test_yaml_roundtrip_preserves_the_short_trees(tmp_path):
    raw = _both_spec()
    src = tmp_path / "both.yaml"
    src.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    strategy = load_strategy(src)

    out = tmp_path / "roundtrip.yaml"
    out.write_text(
        yaml.safe_dump(strategy.spec.model_dump(exclude_none=True), sort_keys=False),
        encoding="utf-8",
    )
    reloaded = load_strategy(out)

    assert reloaded.spec.short_entry == strategy.spec.short_entry
    assert reloaded.spec.short_exit == strategy.spec.short_exit
    assert reloaded.spec.rule_tree("short_entry") == raw["short_entry"]
    assert reloaded.spec.rule_tree("short_exit") == raw["short_exit"]
    assert reloaded.warmup_reqs == strategy.warmup_reqs
