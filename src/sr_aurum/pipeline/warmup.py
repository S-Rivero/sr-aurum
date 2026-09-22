"""
Resolucion del timeframe base y de cuantas velas hay que cargar por timeframe.
"""

from __future__ import annotations

from typing import Any

# Ranking de granularidad (menor indice -> mas granular).
_TF_GRANULARITY_ORDER = [
    "1m",
    "3m",
    "5m",
    "15m",
    "30m",
    "1h",
    "2h",
    "4h",
    "6h",
    "8h",
    "12h",
    "1d",
    "3d",
    "1w",
    "1M",
]
_TF_RANK = {tf: i for i, tf in enumerate(_TF_GRANULARITY_ORDER)}


def get_base_tf(timeframes: list[str]) -> str:
    """
    Retorna el timeframe mas granular de la lista.

    Falla ruidosamente ante un TF desconocido: un typo ('1H' vs '1h') que se
    cuele hasta la alineacion MTF produce senales corruptas en silencio.
    """
    if not timeframes:
        raise ValueError("La lista de timeframes no puede estar vacia.")
    unknown = [tf for tf in timeframes if tf not in _TF_RANK]
    if unknown:
        raise ValueError(f"Timeframes desconocidos: {unknown}. Validos: {_TF_GRANULARITY_ORDER}.")
    return min(timeframes, key=_TF_RANK.__getitem__)


def calculate_candles(warmup_acc: dict[str, int]) -> dict[str, dict[str, Any]]:
    """
    Convierte warmup_acc (salida de prepare_rule_cache) en el plan de carga.

    warmup_acc : { tf: max_warmup } — ya deduplicado por prepare_rule_cache.

    Retorna { tf: {"candles": max_warmup + 1, "is_base": bool} }.
    El +1 es la vela que se evalua; el warmup son las anteriores.
    """
    if not warmup_acc:
        return {}

    base = get_base_tf(list(warmup_acc.keys()))
    return {tf: {"candles": warmup + 1, "is_base": tf == base} for tf, warmup in warmup_acc.items()}
