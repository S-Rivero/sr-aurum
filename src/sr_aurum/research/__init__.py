"""
Research exploratorio (docs/research/EXPLORATORIO_DISENO.md). Semilla de la Fase 6.

`holdout.py` es la unica puerta a `sr_aurum.data`: el resto de este paquete,
`backtest/` y los scripts del exploratorio reciben series, trades o metricas
como argumento y no abren bases ni leen fixtures. Lo vigila el test estatico
de `tests/test_holdout_seal.py`. `research` importa `data`, nunca al reves.
"""
