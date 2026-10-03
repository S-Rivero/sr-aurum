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
