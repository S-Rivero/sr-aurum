"""
Calculo de los indicadores declarados en pipeline_reqs.

El dispatch kind -> funcion de calculo es dinamico via INDICATOR_CALC_CATALOG:
cada plugin de sr_aurum.rules registra su _calc_* al importarse. Contrato de
retorno: dict[rol, pd.Series] con los roles canonicos del indicador.
"""

from __future__ import annotations

import pandas as pd

import sr_aurum.rules  # noqa: F401  -- importar el paquete dispara el auto-registro
from sr_aurum.rules.rule_classes import INDICATOR_CALC_CATALOG


def populate_indicators(
    dfs: dict[str, pd.DataFrame],
    pipeline_acc: dict[str, dict[str, list[dict]]],
) -> dict[str, pd.DataFrame]:
    """
    Calcula los indicadores de pipeline_acc y los inserta como columnas en dfs.

    pipeline_acc viene de prepare_rule_cache y tiene la forma:
        { tf: { kind: [ {params + cols} ] } }
    donde 'cols' es un dict {rol: col_name}.

    Muta los DataFrames de dfs (agrega columnas) y los devuelve.
    """
    if not pipeline_acc:
        return dfs

    for tf, kinds in pipeline_acc.items():
        if tf not in dfs:
            raise KeyError(f"Timeframe '{tf}' no existe en dfs. Disponibles: {sorted(dfs)}.")
        df = dfs[tf]
        for kind, entries in kinds.items():
            calc_func = INDICATOR_CALC_CATALOG.get(kind)
            if calc_func is None:
                raise KeyError(
                    f"Indicador '{kind}' no registrado en INDICATOR_CALC_CATALOG. "
                    f"Registrados: {sorted(INDICATOR_CALC_CATALOG)}."
                )
            for entry in entries:
                # entry: {params..., "cols": {"rol": "col_name"}}
                # pipeline_acc ya viene deduplicado por el seen-set de
                # prepare_rule_cache, pero si las columnas ya existen se saltan
                # igual (populate_indicators puede llamarse mas de una vez).
                cols = entry["cols"]
                if all(col in df.columns for col in cols.values()):
                    continue
                spec = {**entry, "kind": kind, "timeframe": tf}
                result = calc_func(df, spec)
                for rol, col_name in cols.items():
                    if rol in result:
                        df[col_name] = result[rol]
                    elif len(result) == 1:
                        # Indicador de salida unica: el rol lo elige la regla
                        # (ej. 'ema_fast' sobre kind 'ema'), la salida es una sola.
                        df[col_name] = next(iter(result.values()))
                    else:
                        raise KeyError(
                            f"_calc_{kind} no produjo el rol '{rol}' requerido por "
                            f"cols={cols}; roles disponibles: {sorted(result)}."
                        )

    return dfs
