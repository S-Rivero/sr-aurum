"""
Huecos: enumerarlos, explicarlos y reportarlos. Nunca rellenarlos (D5).

- `find_gaps` es pura sobre un array ordenado de timestamps.
- `classify` separa los huecos explicados por `known_gaps.yaml` de los que no.
- Un hueco hecho solo de minutos en cuarentena (D5 punto 6) se explica solo,
  sin YAML, con el archivo y la fila; el reporte lista ademas todas las velas
  en cuarentena con su motivo.
- `summarize_gaps` calcula los huecos de cada serie del universo, sin
  formato; `render_gap_report` arma el markdown del criterio de aceptacion,
  lo no explicado primero. Separados para que el calculo se pueda consultar
  (y testear) sin parsear texto.

Un timestamp fuera de grilla, duplicado, desordenado o fuera del rango no es
un hueco: es corrupcion, y lanza ValueError.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

import numpy as np

from sr_aurum.data.candles import QuarantinedRow, read_quarantine, series_bounds
from sr_aurum.data.timeframes import BASE_STEP_MS, BASE_TF, day_ms, fmt_ms

if TYPE_CHECKING:
    from sr_aurum.data.manifest import UniverseEntry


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
        (venue, symbol, BASE_TF, start_ms, end_ms),
    )
    ts = np.fromiter((r[0] for r in rows), dtype=np.int64)
    return find_gaps(ts, BASE_STEP_MS, start_ms=start_ms, end_ms=end_ms)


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


def quarantine_known_gaps(
    rows: Sequence[QuarantinedRow], *, venue: str, symbol: str, step_ms: int = BASE_STEP_MS
) -> list[KnownGap]:
    """
    Huecos "conocidos" que salen de la cuarentena: un tramo de minutos
    consecutivos en cuarentena, con el archivo y la fila de cada uno como
    motivo. Un hueco explicado por aca esta hecho SOLO de velas en cuarentena;
    si se extiende mas alla (una caida de Binance con un minuto roto al borde),
    `classify` lo deja sin explicar y hace falta `known_gaps.yaml`.
    """
    by_ts: dict[int, list[QuarantinedRow]] = {}
    for q in rows:
        by_ts.setdefault(q.ts_ms, []).append(q)
    out: list[KnownGap] = []
    run: list[int] = []

    def close_run() -> None:
        where = "; ".join(f"{q.filename} fila {q.row}" for t in run for q in by_ts[t])
        out.append(KnownGap(venue, symbol, run[0], run[-1] + step_ms, f"en cuarentena: {where}"))

    for t in sorted(by_ts):
        if run and t != run[-1] + step_ms:
            close_run()
            run = []
        run.append(t)
    if run:
        close_run()
    return out


@dataclass(frozen=True, slots=True)
class SeriesGaps:
    """Huecos de una serie del universo sobre el rango revisado."""

    entry: UniverseEntry
    first_ms: int | None  # primera vela almacenada; None = serie sin datos
    end_ms: int  # fin del rango revisado (exclusivo)
    explained: list[tuple[Gap, KnownGap]]
    unexplained: list[Gap]
    quarantined: list[QuarantinedRow]  # de la serie, de todas las corridas (candle_quarantine)

    @property
    def n_gaps(self) -> int:
        return len(self.explained) + len(self.unexplained)

    @property
    def n_missing(self) -> int:
        return sum(g.missing for g, _ in self.explained) + sum(g.missing for g in self.unexplained)


def summarize_gaps(
    conn: sqlite3.Connection,
    universe: Sequence[UniverseEntry],
    known: Sequence[KnownGap],
    *,
    today: date,
) -> list[SeriesGaps]:
    """
    Huecos del universo, por serie, sin formato.

    Rango revisado por serie: desde la primera vela almacenada (no desde
    `since`: los meses previos al listado no son huecos) hasta `until`, o
    hasta la medianoche UTC de `today`. La cola faltante cuenta como hueco
    normal. Lo explica primero `known` (el YAML) y despues la cuarentena.
    """
    out: list[SeriesGaps] = []
    for e in universe:
        bounds = series_bounds(conn, e.venue, e.symbol)
        end_ms = day_ms(e.until if e.until is not None else today)
        quarantined = read_quarantine(conn, e.venue, e.symbol)
        if bounds is None:
            out.append(SeriesGaps(e, None, end_ms, [], [], quarantined))
            continue
        first_ms = bounds[0]
        gaps = gaps_for_series(conn, e.venue, e.symbol, first_ms, end_ms) if first_ms < end_ms else []
        by_quarantine = quarantine_known_gaps(quarantined, venue=e.venue, symbol=e.symbol)
        explained, unexplained = classify(gaps, [*known, *by_quarantine], venue=e.venue, symbol=e.symbol)
        out.append(SeriesGaps(e, first_ms, end_ms, explained, unexplained, quarantined))
    return out


def render_gap_report(summary: Sequence[SeriesGaps]) -> str:
    """
    Markdown del resumen. Pura: no consulta la base.

    Orden: series sin datos, huecos sin explicar, explicados, velas en
    cuarentena, tabla de series.
    La primera vela se muestra al lado de `since`: si los primeros meses
    reales se perdieron, tiene que verse.
    """
    no_data = [s.entry for s in summary if s.first_ms is None]
    unexplained_rows = [
        f"| {s.entry.venue} | {s.entry.symbol} | {fmt_ms(g.start_ms)} | {fmt_ms(g.end_ms)} | {g.missing} |"
        for s in summary
        for g in s.unexplained
    ]
    explained_rows = [
        f"| {s.entry.venue} | {s.entry.symbol} | {fmt_ms(g.start_ms)} | {fmt_ms(g.end_ms)} | {g.missing} "
        f"| {k.reason} |"
        for s in summary
        for g, k in s.explained
    ]
    quarantine_rows = [
        f"| {s.entry.venue} | {s.entry.symbol} | {fmt_ms(q.ts_ms)} | {q.filename} | {q.row} | {q.reason} |"
        for s in summary
        for q in s.quarantined
    ]
    series_rows = []
    for s in summary:
        e = s.entry
        if s.first_ms is None:
            series_rows.append(
                f"| {e.venue} | {e.symbol} | {e.since} | sin datos | {fmt_ms(s.end_ms)} | 0 | - |"
            )
        else:
            series_rows.append(
                f"| {e.venue} | {e.symbol} | {e.since} | {fmt_ms(s.first_ms)} | {fmt_ms(s.end_ms)} "
                f"| {s.n_gaps} | {s.n_missing} |"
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
    lines += ["", f"## Velas en cuarentena ({len(quarantine_rows)})", ""]
    if quarantine_rows:
        lines += [
            "Valores imposibles en el dump: no entraron a `candles` y no se corrigieron (D5). "
            "La fila cruda esta en `candle_quarantine`.",
            "",
            "| venue | symbol | minuto | archivo | fila | motivo |",
            "|---|---|---|---|---|---|",
            *quarantine_rows,
        ]
    else:
        lines.append("Ninguna.")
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
