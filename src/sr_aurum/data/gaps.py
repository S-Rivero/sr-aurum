"""
Huecos: enumerarlos, explicarlos y reportarlos. Nunca rellenarlos (D5).

- `find_gaps` es pura sobre un array ordenado de timestamps.
- `classify` separa los huecos explicados por `known_gaps.yaml` de los que no.
- `gap_report` arma el markdown del criterio de aceptacion: lo no explicado
  primero.

Un timestamp fuera de grilla, duplicado, desordenado o fuera del rango no es
un hueco: es corrupcion, y lanza ValueError.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

import numpy as np

from sr_aurum.data.candles import BASE_TIMEFRAME, series_bounds

if TYPE_CHECKING:
    from sr_aurum.data.manifest import UniverseEntry

_STEP_MS = 60_000
_DAY_MS = 86_400_000


@dataclass(frozen=True, slots=True)
class Gap:
    start_ms: int  # primera vela faltante
    end_ms: int  # exclusivo: primera vela presente despues del hueco (o fin del rango)
    missing: int  # velas faltantes = (end_ms - start_ms) // step_ms


class GapError(ValueError):
    """El rango pedido tiene huecos. `gaps` los lista para que quien llama decida."""

    def __init__(self, gaps: Sequence[Gap], message: str | None = None) -> None:
        self.gaps = list(gaps)
        total = sum(g.missing for g in self.gaps)
        super().__init__(message or f"{len(self.gaps)} huecos, {total} velas faltantes")


@dataclass(frozen=True, slots=True)
class KnownGap:
    venue: str | None  # None = comodin
    symbol: str | None
    start_ms: int
    end_ms: int  # exclusivo
    reason: str


def _ceil_to_grid(t: int, step_ms: int) -> int:
    return -(-t // step_ms) * step_ms


def find_gaps(
    ts_ms: np.ndarray | Sequence[int],
    step_ms: int,
    *,
    start_ms: int | None = None,
    end_ms: int | None = None,
) -> list[Gap]:
    """
    Intervalos de la grilla `k * step_ms` sin timestamp presente.

    Sin rango, revisa entre el primer y el ultimo timestamp. Con rango, revisa
    los puntos de la grilla dentro de `[start_ms, end_ms)`: un rango mas ancho
    que los datos produce huecos al principio o al final.
    """
    if step_ms <= 0:
        raise ValueError(f"step_ms debe ser positivo: {step_ms}")
    ts = np.asarray(ts_ms, dtype=np.int64)
    if ts.ndim != 1:
        raise ValueError("ts_ms tiene que ser un array de una dimension")
    if ts.size:
        off = ts[ts % step_ms != 0]
        if off.size:
            raise ValueError(f"timestamp fuera de la grilla de {step_ms} ms: {int(off[0])}")
        bad = np.flatnonzero(np.diff(ts) <= 0)
        if bad.size:
            i = int(bad[0])
            raise ValueError(
                f"timestamps duplicados o desordenados: {int(ts[i])} seguido de {int(ts[i + 1])}"
            )
        if start_ms is not None and ts[0] < start_ms:
            raise ValueError(f"timestamp {int(ts[0])} anterior al rango (start_ms={start_ms})")
        if end_ms is not None and ts[-1] >= end_ms:
            raise ValueError(f"timestamp {int(ts[-1])} posterior al rango (end_ms={end_ms})")

    if start_ms is not None:
        lo = _ceil_to_grid(start_ms, step_ms)
    elif ts.size:
        lo = int(ts[0])
    else:
        return []
    if end_ms is not None:
        hi = _ceil_to_grid(end_ms, step_ms)
    elif ts.size:
        hi = int(ts[-1]) + step_ms
    else:
        return []

    def gap(a: int, b: int) -> Gap:
        return Gap(start_ms=a, end_ms=b, missing=(b - a) // step_ms)

    if not ts.size:
        return [gap(lo, hi)] if lo < hi else []
    out: list[Gap] = []
    if ts[0] > lo:
        out.append(gap(lo, int(ts[0])))
    for i in np.flatnonzero(np.diff(ts) > step_ms):
        out.append(gap(int(ts[i]) + step_ms, int(ts[i + 1])))
    if int(ts[-1]) + step_ms < hi:
        out.append(gap(int(ts[-1]) + step_ms, hi))
    return out


def gaps_for_series(
    conn: sqlite3.Connection, venue: str, symbol: str, start_ms: int, end_ms: int
) -> list[Gap]:
    """Huecos de 1m de una serie almacenada en `[start_ms, end_ms)`."""
    rows = conn.execute(
        "SELECT ts_ms FROM candles WHERE venue = ? AND symbol = ? AND timeframe = ?"
        " AND ts_ms >= ? AND ts_ms < ? ORDER BY ts_ms",
        (venue, symbol, BASE_TIMEFRAME, start_ms, end_ms),
    )
    ts = np.fromiter((r[0] for r in rows), dtype=np.int64)
    return find_gaps(ts, _STEP_MS, start_ms=start_ms, end_ms=end_ms)


def classify(
    gaps: Sequence[Gap], known: Sequence[KnownGap], *, venue: str, symbol: str
) -> tuple[list[tuple[Gap, KnownGap]], list[Gap]]:
    """
    (explicados, no explicados) para los huecos de una serie.

    Un hueco esta explicado si esta CONTENIDO en un hueco conocido que aplique
    a la serie. Solapamiento parcial no explica: un mantenimiento de dos
    horas no explica un hueco de tres dias.
    """
    applicable = [k for k in known if k.venue in (None, venue) and k.symbol in (None, symbol)]
    explained: list[tuple[Gap, KnownGap]] = []
    unexplained: list[Gap] = []
    for g in gaps:
        match = next((k for k in applicable if k.start_ms <= g.start_ms and g.end_ms <= k.end_ms), None)
        if match is None:
            unexplained.append(g)
        else:
            explained.append((g, match))
    return explained, unexplained


def _fmt(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M")


def _day_ms(d: date) -> int:
    return (d - date(1970, 1, 1)).days * _DAY_MS


def gap_report(
    conn: sqlite3.Connection,
    universe: Sequence[UniverseEntry],
    known: Sequence[KnownGap],
    *,
    today: date,
) -> str:
    """
    Reporte markdown de huecos del universo.

    Rango revisado por serie: desde la primera vela almacenada (no desde
    `since`: los meses previos al listado no son huecos) hasta `until`, o
    hasta la medianoche UTC de `today`. La cola faltante cuenta como hueco
    normal. La primera vela se muestra al lado de `since` en la tabla de
    series: si los primeros meses reales se perdieron, tiene que verse.

    Orden: series sin datos, huecos sin explicar, explicados, tabla de series.
    """
    no_data: list[UniverseEntry] = []
    unexplained_rows: list[str] = []
    explained_rows: list[str] = []
    series_rows: list[str] = []

    for e in universe:
        bounds = series_bounds(conn, e.venue, e.symbol)
        end_ms = _day_ms(e.until if e.until is not None else today)
        if bounds is None:
            no_data.append(e)
            series_rows.append(f"| {e.venue} | {e.symbol} | {e.since} | sin datos | {_fmt(end_ms)} | 0 | - |")
            continue
        first_ms = bounds[0]
        gaps = gaps_for_series(conn, e.venue, e.symbol, first_ms, end_ms) if first_ms < end_ms else []
        explained, unexplained = classify(gaps, known, venue=e.venue, symbol=e.symbol)
        for g in unexplained:
            unexplained_rows.append(
                f"| {e.venue} | {e.symbol} | {_fmt(g.start_ms)} | {_fmt(g.end_ms)} | {g.missing} |"
            )
        for g, k in explained:
            explained_rows.append(
                f"| {e.venue} | {e.symbol} | {_fmt(g.start_ms)} | {_fmt(g.end_ms)} | {g.missing} "
                f"| {k.reason} |"
            )
        n_missing = sum(g.missing for g in gaps)
        series_rows.append(
            f"| {e.venue} | {e.symbol} | {e.since} | {_fmt(first_ms)} | {_fmt(end_ms)} "
            f"| {len(gaps)} | {n_missing} |"
        )

    lines = ["# Reporte de huecos", ""]
    lines += [f"## Series sin datos ({len(no_data)})", ""]
    lines += [f"- {e.venue} {e.symbol} (since {e.since})" for e in no_data] or ["Ninguna."]
    lines += ["", f"## Huecos sin explicar ({len(unexplained_rows)})", ""]
    if unexplained_rows:
        lines += [
            "| venue | symbol | desde | hasta (excl.) | velas |",
            "|---|---|---|---|---|",
            *unexplained_rows,
        ]
    else:
        lines.append("Ninguno.")
    lines += ["", f"## Huecos explicados ({len(explained_rows)})", ""]
    if explained_rows:
        lines += [
            "| venue | symbol | desde | hasta (excl.) | velas | motivo |",
            "|---|---|---|---|---|---|",
            *explained_rows,
        ]
    else:
        lines.append("Ninguno.")
    lines += [
        "",
        "## Series",
        "",
        "Rango revisado: desde la primera vela almacenada hasta el fin (exclusivo). "
        "La primera vela se informa al lado de `since`; la diferencia no es hueco.",
        "",
        "| venue | symbol | since declarado | primera vela | fin revisado | huecos | velas faltantes |",
        "|---|---|---|---|---|---|---|",
        *series_rows,
        "",
    ]
    return "\n".join(lines)
