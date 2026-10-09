"""
Punto de entrada: `python -m sr_aurum.data <subcomando>` (D9).

Nada de logica aca: parsea argumentos, abre conexiones, llama a la funcion
del modulo e imprime lo que devuelve. Las rutas por defecto son relativas a
la raiz del repo.

Codigos de salida: 0 si todo se sincronizo; 1 si alguna serie fallo (un cron
no puede "terminar bien" con datos incompletos) o si `paxg-report` encuentra
aggTrades superpuestos o un dump ilegible; 2 por argumentos invalidos.
Un error inesperado se propaga con su traceback.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TextIO

from sr_aurum.data.candles import count_quarantined
from sr_aurum.data.download import (
    ChecksumMismatch,
    DumpFormatError,
    Fetcher,
    FetchError,
    SeriesFailure,
    count_unverified,
    fetch_agg_trades,
    redact_urls,
    sync_universe,
    urlopen_fetcher,
    utc_today,
)
from sr_aurum.data.external import sync_external
from sr_aurum.data.funding import FUNDING_VENUE, interval_changes, select_perps, sync_funding_universe
from sr_aurum.data.gaps import render_gap_report, summarize_gaps
from sr_aurum.data.manifest import load_external, load_known_gaps, load_universe
from sr_aurum.data.paxg import PAXG_USDT, VENUE, AggTradesOverlap, paxg_report
from sr_aurum.data.schema import open_external_db, open_market_db
from sr_aurum.data.timeframes import fmt_ms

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


def _print_failures(failures: Sequence[SeriesFailure], out: TextIO) -> None:
    if not failures:
        return
    print(f"\nFALLAS ({len(failures)}):", file=out)
    for f in failures:
        # Sin query string: en la Fase 2 un endpoint firmado lleva la firma ahi (A3).
        print(f"  {f.where} {f.symbol}: {f.error_type}: {redact_urls(f.message)}", file=out)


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
        print(
            f"sync de {len(universe)} series hasta {today} (UTC, exclusivo), archivo por archivo:", file=out
        )

        def progress(line: str) -> None:
            # flush: con la salida redirigida a un archivo, sin esto no se ve hasta el final.
            print(line, file=out, flush=True)

        result = sync_universe(
            conn,
            universe,
            raw_dir=Path(args.raw),
            http=http,
            today=today,
            progress=progress,
            complete_months=args.completar_mensuales,
        )
        print(f"sync hasta {today} (UTC, exclusivo)", file=out)
        for r in result.reports:
            print(
                f"  {r.venue} {r.symbol}: {r.fetched} archivos nuevos, {r.skipped_cached} ya ingeridos, "
                f"{r.inserted} velas insertadas, {r.skipped_identical} identicas, "
                f"{len(r.missing_404)} faltantes, {len(r.unverified)} sin .CHECKSUM publicado, "
                f"{len(r.quarantined)} velas en cuarentena"
                # Solo con la reparacion y solo si completo algo: sin ella la linea no cambia.
                f"{f', {len(r.completed_days)} dias completados con diarios' if r.completed_days else ''}; "
                f"serie {fmt_ms(r.first_ts_ms)} a {fmt_ms(r.last_ts_ms)}",
                file=out,
            )
            for name in r.completed_days:
                print(f"    completado con diario: {name}", file=out)
            for name in r.missing_404:
                print(f"    faltante: {name}", file=out)
            for name in r.unverified:
                print(f"    sin verificar: {name}", file=out)
            for name in r.reverified:
                print(f"    re-verificado: {name}", file=out)
            for q in r.quarantined:
                print(
                    f"    en cuarentena: {q.filename} fila {q.row} ({fmt_ms(q.ts_ms)}): {q.reason}", file=out
                )
        # El total de la base, no solo el de esta corrida: no desaparece en la siguiente.
        n_unverified = count_unverified(conn)
        print(f"ingest_log: {n_unverified} archivos sin verificar (checksum_verified = 0)", file=out)
        print(f"candle_quarantine: {count_quarantined(conn)} velas en cuarentena", file=out)
        _print_failures(result.failures, out)
        # Ningun sync termina sin decir que falta.
        _write_or_print(render_gap_report(summarize_gaps(conn, universe, known, today=today)), args.out, out)
    finally:
        conn.close()
    db = Path(args.db)
    print(f"{db}: {db.stat().st_size / 1e9:.2f} GB", file=out)
    return 1 if result.failures else 0


def _cmd_funding(args, parser, *, http: Fetcher, clock: Clock, out: TextIO) -> int:
    universe = load_universe(args.universe)
    symbols = None if args.symbols is None else [s.strip() for s in args.symbols.split(",") if s.strip()]
    try:
        perps = select_perps(universe, symbols)
    except ValueError as e:
        parser.error(f"--symbols: {e}")
    now_ms = int(clock().timestamp() * 1000)
    conn = open_market_db(args.db)
    try:
        result = sync_funding_universe(conn, perps, http=http, now_ms=now_ms)
        for r in result.reports:
            print(f"  {r.symbol}: {r.inserted} eventos nuevos, {r.skipped_identical} identicos", file=out)
            for row in interval_changes(conn, FUNDING_VENUE, r.symbol).itertuples():
                print(f"    {fmt_ms(row.from_ms)} a {fmt_ms(row.to_ms)}: cada {row.hours} h", file=out)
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
        summary = summarize_gaps(conn, universe, known, today=utc_today(clock))
        _write_or_print(render_gap_report(summary), args.out, out)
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


def _cmd_paxg_aggtrades(args, parser, *, http: Fetcher, clock: Clock, out: TextIO) -> int:
    today = utc_today(clock)
    end = today if args.until is None else min(args.until, today)
    if args.since > end:
        parser.error(f"--since {args.since} posterior a {end} (--until o hoy UTC)")
    try:
        r = fetch_agg_trades(
            venue=VENUE,
            symbol=PAXG_USDT,
            since=args.since,
            until=args.until,
            raw_dir=Path(args.raw),
            http=http,
            today=today,
        )
    except (ChecksumMismatch, DumpFormatError, FetchError) as e:
        # Los meses ya escritos quedan en disco; la corrida siguiente no los vuelve a pedir.
        _print_failures([SeriesFailure(VENUE, PAXG_USDT, type(e).__name__, str(e))], out)
        return 1
    print(f"aggTrades {VENUE} {PAXG_USDT}, meses completos hasta {today} (UTC, exclusivo)", file=out)
    print(
        f"  {len(r.downloaded)} bajados, {r.cached} ya en disco, {r.not_listed} meses previos al "
        f"listado, {len(r.missing_404)} faltantes, {len(r.unverified)} sin .CHECKSUM publicado",
        file=out,
    )
    for name in r.missing_404:
        print(f"    faltante: {name}", file=out)
    for name in r.unverified:
        print(f"    sin verificar: {name}", file=out)
    return 0


def _cmd_paxg_report(args, parser, *, http: Fetcher, clock: Clock, out: TextIO) -> int:
    # Solo lectura y sin red: las bases las llenan sync y external.
    market = open_market_db(args.market_db, read_only=True)
    try:
        external = open_external_db(args.external_db, read_only=True)
        try:
            text = paxg_report(market, external, raw_dir=Path(args.raw))
        finally:
            external.close()
    except (AggTradesOverlap, DumpFormatError) as e:
        # Insumo inconsistente (horas contadas dos veces) o un zip de --raw que
        # no se puede leer: no se escribe un informe incompleto.
        print(f"FALLA: {redact_urls(str(e))}", file=out)
        return 1
    finally:
        market.close()
    _write_or_print(text, args.out, out)
    return 0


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
    s.add_argument(
        "--completar-mensuales",
        action="store_true",
        help="ademas, pedir los diarios de los dias enteros que le faltan a un mensual ya ingerido",
    )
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

    a = sub.add_parser(
        "paxg-aggtrades",
        help="aggTrades mensuales de PAXGUSDT spot a --raw, para paxg-report (no entran a la base)",
    )
    a.add_argument("--since", type=date.fromisoformat, required=True, help="AAAA-MM-DD; solo meses completos")
    a.add_argument("--until", type=date.fromisoformat, default=None, help="AAAA-MM-DD, exclusivo")
    a.add_argument("--raw", default=DEFAULT_RAW)
    a.set_defaults(handler=_cmd_paxg_aggtrades)

    x = sub.add_parser("paxg-report", help="mediciones de PAXG (F1.11, F1.12), sin red")
    x.add_argument("--market-db", default=DEFAULT_MARKET_DB)
    x.add_argument("--external-db", default=DEFAULT_EXTERNAL_DB)
    x.add_argument("--raw", default=DEFAULT_RAW, help="zips aggTrades de PAXGUSDT (layout de dump_path)")
    x.add_argument("--out", default=None, help="escribir el informe en este archivo")
    x.set_defaults(handler=_cmd_paxg_report)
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
