"""
Punto de entrada: `python -m sr_aurum.data <subcomando>` (D9).

Nada de logica aca: parsea argumentos, abre conexiones, llama a la funcion
del modulo e imprime lo que devuelve. Las rutas por defecto son relativas a
la raiz del repo.

Codigos de salida: 0 si todo se sincronizo; 1 si alguna serie fallo (un cron
no puede "terminar bien" con datos incompletos); 2 por argumentos invalidos.
Un error inesperado se propaga con su traceback.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import astuple
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from sr_aurum.data.download import Fetcher, sync_universe, urlopen_fetcher, utc_today
from sr_aurum.data.external import sync_external
from sr_aurum.data.funding import FUNDING_VENUE, interval_changes, sync_funding_universe
from sr_aurum.data.gaps import gap_report
from sr_aurum.data.manifest import load_external, load_known_gaps, load_universe
from sr_aurum.data.schema import open_external_db, open_market_db

Clock = Callable[[], datetime]

DEFAULT_UNIVERSE = "config/data/universe.yaml"
DEFAULT_KNOWN = "config/data/known_gaps.yaml"
DEFAULT_EXTERNAL = "config/data/external.yaml"
DEFAULT_MARKET_DB = "data/market.db"
DEFAULT_EXTERNAL_DB = "data/external.db"
DEFAULT_RAW = "data/raw"  # zips de Binance (D10)
DEFAULT_EXTERNAL_RAW = "data/external/raw"  # CSV bajados a mano de Stooq (D2)


def _now_utc() -> datetime:
    return datetime.now(UTC)


def _fmt_ms(ms: int | None) -> str:
    return "-" if ms is None else datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M")


def _print_failures(failures: Sequence, out: TextIO) -> None:
    """SyncFailure y ExternalFailure: (venue o source, symbol, error_type, message)."""
    if not failures:
        return
    print(f"\nFALLAS ({len(failures)}):", file=out)
    for where, symbol, error_type, message in map(astuple, failures):
        print(f"  {where} {symbol}: {error_type}: {message}", file=out)


def _write_or_print(text: str, out_path: str | None, out: TextIO) -> None:
    if out_path is None:
        print(text, file=out)
        return
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"reporte escrito en {path}", file=out)


# ---------------------------------------------------------------------------
# Subcomandos. Misma firma para todos: el parser los elige con set_defaults.
# ---------------------------------------------------------------------------


def _cmd_sync(args, parser, *, http: Fetcher, clock: Clock, out: TextIO) -> int:
    universe = load_universe(args.universe)
    known = [k.to_known_gap() for k in load_known_gaps(args.known)]
    today = utc_today(clock)
    conn = open_market_db(args.db)
    try:
        result = sync_universe(conn, universe, raw_dir=Path(args.raw), http=http, today=today)
        print(f"sync hasta {today} (UTC, exclusivo)", file=out)
        for r in result.reports:
            print(
                f"  {r.venue} {r.symbol}: {r.fetched} archivos nuevos, {r.skipped_cached} ya ingeridos, "
                f"{r.inserted} velas insertadas, {r.skipped_identical} identicas, "
                f"{len(r.missing_404)} faltantes; serie {_fmt_ms(r.first_ts_ms)} a {_fmt_ms(r.last_ts_ms)}",
                file=out,
            )
            for name in r.missing_404:
                print(f"    faltante: {name}", file=out)
        _print_failures(result.failures, out)
        # Ningun sync termina sin decir que falta.
        _write_or_print(gap_report(conn, universe, known, today=today), args.out, out)
    finally:
        conn.close()
    db = Path(args.db)
    print(f"{db}: {db.stat().st_size / 1e9:.2f} GB", file=out)
    return 1 if result.failures else 0


def _cmd_funding(args, parser, *, http: Fetcher, clock: Clock, out: TextIO) -> int:
    universe = load_universe(args.universe)
    symbols = None if args.symbols is None else [s.strip() for s in args.symbols.split(",") if s.strip()]
    perps = {e.symbol for e in universe if e.venue == FUNDING_VENUE}
    if symbols is not None and not set(symbols) <= perps:
        parser.error(f"--symbols fuera de los perpetuos del universo: {sorted(set(symbols) - perps)}")
    now_ms = int(clock().timestamp() * 1000)
    conn = open_market_db(args.db)
    try:
        result = sync_funding_universe(conn, universe, http=http, now_ms=now_ms, symbols=symbols)
        for r in result.reports:
            print(f"  {r.symbol}: {r.inserted} eventos nuevos, {r.skipped_identical} identicos", file=out)
            for row in interval_changes(conn, FUNDING_VENUE, r.symbol).itertuples():
                print(f"    {_fmt_ms(row.from_ms)} a {_fmt_ms(row.to_ms)}: cada {row.hours} h", file=out)
        print(f"fundingInfo: {result.infos_stored} simbolos con ajustes guardados", file=out)
        _print_failures(result.failures, out)
    finally:
        conn.close()
    return 1 if result.failures else 0


def _cmd_gaps(args, parser, *, http: Fetcher, clock: Clock, out: TextIO) -> int:
    universe = load_universe(args.universe)
    known = [k.to_known_gap() for k in load_known_gaps(args.known)]
    conn = open_market_db(args.db, read_only=True)
    try:
        _write_or_print(gap_report(conn, universe, known, today=utc_today(clock)), args.out, out)
    finally:
        conn.close()
    return 0


def _cmd_external(args, parser, *, http: Fetcher, clock: Clock, out: TextIO) -> int:
    manifest = load_external(args.manifest)
    now_ms = int(clock().timestamp() * 1000)
    conn = open_external_db(args.db)
    try:
        result = sync_external(conn, manifest, raw_dir=Path(args.raw), http=http, now_ms=now_ms)
    finally:
        conn.close()
    for r in result.reports:
        discarded = (
            f", {r.rows_discarded} filas previas a la parte diaria descartadas" if r.rows_discarded else ""
        )
        not_yet = (
            f", {r.rows_not_yet_available} todavia no disponibles (fecha + lag > ahora)"
            if r.rows_not_yet_available
            else ""
        )
        print(
            f"  {r.source}:{r.symbol}: {r.inserted} dias nuevos, {r.skipped_identical} identicos, "
            f"{r.first_date} a {r.last_date}{discarded}{not_yet}",
            file=out,
        )
    if result.pending:
        print(f"\nPENDIENTES, descarga manual ({len(result.pending)}):", file=out)
        for line in result.pending:
            print(f"  {line}", file=out)
    _print_failures(result.failures, out)
    return 1 if result.failures else 0


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m sr_aurum.data", description="Datos de mercado (Fase 1).")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("sync", help="velas 1m desde Data Vision, y reporte de huecos al final")
    s.add_argument("--universe", default=DEFAULT_UNIVERSE)
    s.add_argument("--known", default=DEFAULT_KNOWN)
    s.add_argument("--db", default=DEFAULT_MARKET_DB)
    s.add_argument("--raw", default=DEFAULT_RAW)
    s.add_argument("--out", default=None, help="escribir el reporte de huecos en este archivo")
    s.set_defaults(handler=_cmd_sync)

    f = sub.add_parser("funding", help="historico de funding de los perpetuos del universo")
    f.add_argument("--universe", default=DEFAULT_UNIVERSE)
    f.add_argument("--db", default=DEFAULT_MARKET_DB)
    f.add_argument("--symbols", default=None, help="filtro, separado por comas (BTCUSDT,ETHUSDT)")
    f.set_defaults(handler=_cmd_funding)

    g = sub.add_parser("gaps", help="reporte de huecos, sin descargar nada")
    g.add_argument("--universe", default=DEFAULT_UNIVERSE)
    g.add_argument("--known", default=DEFAULT_KNOWN)
    g.add_argument("--db", default=DEFAULT_MARKET_DB)
    g.add_argument("--out", default=None)
    g.set_defaults(handler=_cmd_gaps)

    e = sub.add_parser("external", help="series diarias externas (oro, validacion cruzada)")
    e.add_argument("--manifest", default=DEFAULT_EXTERNAL)
    e.add_argument("--db", default=DEFAULT_EXTERNAL_DB)
    e.add_argument("--raw", default=DEFAULT_EXTERNAL_RAW)
    e.set_defaults(handler=_cmd_external)
    return p


def main(
    argv: Sequence[str] | None = None,
    *,
    http: Fetcher = urlopen_fetcher,
    clock: Clock = _now_utc,
    out: TextIO | None = None,
) -> int:
    """`http`, `clock` y `out` se inyectan: ningun test toca la red ni el reloj."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args, parser, http=http, clock=clock, out=sys.stdout if out is None else out)
