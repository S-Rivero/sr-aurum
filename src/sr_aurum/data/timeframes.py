"""
Catalogo unico de timeframes.

Lo usan el resampleo (duracion y frecuencia de pandas) y `pipeline.warmup`
(orden de granularidad). Dos tablas iguales en dos modulos se desincronizan;
por eso vive aca y `pipeline` la importa (la dependencia va de `pipeline`
hacia `data`, nunca al reves).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Final

_MINUTE_MS: Final = 60_000


@dataclass(frozen=True, slots=True)
class Timeframe:
    name: str  # "1m", "1h", "1M"
    ms: int | None  # duracion fija; None para "1M"
    # Frecuencia de pandas VERIFICADA contra Binance (F1.5), o None: el
    # timeframe existe en el catalogo (el arbol de reglas lo acepta) pero no
    # se resamplea. Habilitar uno exige escribir su frecuencia verificada, y
    # para 1w tambien su origin; no alcanza con prender un booleano.
    pandas_freq: str | None


# Insertado en orden de granularidad: menor indice, mas granular.
TIMEFRAMES: Final[dict[str, Timeframe]] = {
    tf.name: tf
    for tf in (
        Timeframe("1m", 1 * _MINUTE_MS, "1min"),
        Timeframe("3m", 3 * _MINUTE_MS, "3min"),
        Timeframe("5m", 5 * _MINUTE_MS, "5min"),
        Timeframe("15m", 15 * _MINUTE_MS, "15min"),
        Timeframe("30m", 30 * _MINUTE_MS, "30min"),
        Timeframe("1h", 60 * _MINUTE_MS, "1h"),
        Timeframe("2h", 2 * 60 * _MINUTE_MS, "2h"),
        Timeframe("4h", 4 * 60 * _MINUTE_MS, "4h"),
        Timeframe("6h", 6 * 60 * _MINUTE_MS, "6h"),
        Timeframe("8h", 8 * 60 * _MINUTE_MS, "8h"),
        Timeframe("12h", 12 * 60 * _MINUTE_MS, "12h"),
        # "24h" y no "1D": para pandas "D" es dia calendario y no respeta origin="epoch".
        Timeframe("1d", 24 * 60 * _MINUTE_MS, "24h"),
        # Los tres siguientes no se resamplean hasta tener un fixture de Binance.
        # 3d: seria "72h" (por la misma razon que 1d: "3D" es calendario).
        Timeframe("3d", 3 * 24 * 60 * _MINUTE_MS, None),
        # 1w: Binance ancla los lunes y 1970-01-01 fue jueves, asi que "168h" con
        # origin="epoch" da semanas de jueves. Seria "168h" con origin en un lunes
        # (1970-01-05 UTC), y el resampleo tendria que aceptar ese origin.
        Timeframe("1w", 7 * 24 * 60 * _MINUTE_MS, None),
        # 1M: sin equivalente de duracion fija.
        Timeframe("1M", None, None),
    )
}

TIMEFRAME_ORDER: Final[list[str]] = list(TIMEFRAMES)
BASE_TF: Final = "1m"


def get_timeframe(name: str) -> Timeframe:
    """El `Timeframe` de `name`. KeyError ante uno desconocido, con la lista de validos."""
    try:
        return TIMEFRAMES[name]
    except KeyError:
        raise KeyError(f"Timeframe desconocido: {name!r}. Validos: {TIMEFRAME_ORDER}.") from None


def timeframe_ms(name: str) -> int:
    """
    Duracion fija en milisegundos.

    KeyError ante un timeframe desconocido (con la lista de validos);
    ValueError para "1M", que no tiene duracion fija.
    """
    tf = get_timeframe(name)
    if tf.ms is None:
        raise ValueError(f"El timeframe {name!r} no tiene duracion fija.")
    return tf.ms


# Constantes y conversiones de tiempo del paquete: una sola copia.
BASE_STEP_MS: Final = timeframe_ms(BASE_TF)  # 60_000
DAY_MS: Final = timeframe_ms("1d")  # 86_400_000
_EPOCH: Final = date(1970, 1, 1)


def day_ms(d: date) -> int:
    """Medianoche UTC del dia calendario `d`, en ms. Sin conversion de zona."""
    return (d - _EPOCH).days * DAY_MS


def ms_date(ms: int) -> date:
    """El dia calendario UTC de `ms`."""
    return date.fromordinal(_EPOCH.toordinal() + ms // DAY_MS)


def fmt_ms(ms: int | None) -> str:
    """`YYYY-MM-DD HH:MM` en UTC, o `-` si no hay valor."""
    return "-" if ms is None else datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M")


def floor_to_bucket(ms: int, timeframes: Iterable[str]) -> int:
    """
    `ms` redondeado hacia abajo al inicio de un bucket del timeframe mas grueso
    de `timeframes` (buckets anclados a la epoca). Siempre `1m` como minimo.

    Es la unica regla de "desde donde cargar": `load_frames` la aplica, y el
    cargador de live de la Fase 4 tiene que importarla, no reescribirla. Si
    cada uno alineara a su manera, el warmup de backtest y el de live
    diferirian en una vela superior (el resampleo descarta el bucket inicial
    parcial).
    """
    step = max((timeframe_ms(tf) for tf in timeframes), default=timeframe_ms(BASE_TF))
    step = max(step, timeframe_ms(BASE_TF))
    return ms - ms % step
