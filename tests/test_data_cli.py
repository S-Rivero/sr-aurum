"""
CLI de punta a punta, sin red ni reloj: `main` recibe el Fetcher, el reloj y
la salida. Cada subcomando abre (y migra) su base en tmp_path.
"""

from __future__ import annotations

import hashlib
import io
import sqlite3
import subprocess
import sys
import urllib.parse
from datetime import UTC, datetime

import pytest

from sr_aurum.data.cli import DEFAULT_EXTERNAL_RAW, DEFAULT_RAW, build_parser, main
from sr_aurum.data.download import DumpRef
from sr_aurum.data.schema import open_external_db, open_market_db

from .conftest import EXTERNAL_FIXTURES
from .test_data_download import FakeHttp, _checksum, _serve, _serve_month
from .test_data_funding import FakeFapi, _payload

_CLOCK = lambda: datetime(2024, 3, 1, 10, 0, tzinfo=UTC)  # noqa: E731  hoy UTC = 2024-03-01


def _monthly(period: str) -> DumpRef:
    return DumpRef("spot", "PAXGUSDT", "klines", "1m", period, "monthly")


@pytest.fixture
def files(tmp_path):
    universe = tmp_path / "universe.yaml"
    universe.write_text("series:\n  - {venue: spot, symbol: PAXGUSDT, since: 2024-01-01}\n", encoding="utf-8")
    known = tmp_path / "known_gaps.yaml"
    known.write_text("gaps: []\n", encoding="utf-8")
    return {"universe": universe, "known": known, "db": tmp_path / "market.db", "raw": tmp_path / "raw"}


def _sync_args(files, *extra: str) -> list[str]:
    return [
        "sync",
        "--universe",
        str(files["universe"]),
        "--known",
        str(files["known"]),
        "--db",
        str(files["db"]),
        "--raw",
        str(files["raw"]),
        *extra,
    ]


def _two_months() -> dict:
    routes: dict = {}
    _serve(routes, _monthly("2024-01"))
    _serve(routes, _monthly("2024-02"))
    return routes


def test_cli_sync_smoke(files):
    """Base nueva, 2 meses con el fetcher falso: migra, ingiere, termina con el reporte de huecos y 0."""
    out = io.StringIO()
    code = main(_sync_args(files), http=FakeHttp(_two_months()), clock=_CLOCK, out=out)
    text = out.getvalue()
    assert code == 0
    assert "sync hasta 2024-03-01" in text
    assert "spot PAXGUSDT: 2 archivos nuevos" in text
    assert "# Reporte de huecos" in text
    conn = open_market_db(files["db"], read_only=True)
    assert conn.execute("SELECT count(*) FROM candles").fetchone()[0] == 6
    conn.close()


def test_cli_sync_prints_one_progress_line_per_file_before_the_summary(files):
    """
    Sin esto `sync` no imprime nada hasta el final y parece colgado: una linea
    por archivo, a la misma salida y antes del resumen, que no cambia.
    """
    out = io.StringIO()
    assert main(_sync_args(files), http=FakeHttp(_two_months()), clock=_CLOCK, out=out) == 0
    lines = out.getvalue().splitlines()
    new = "nuevo, 3 velas insertadas, 0 identicas"
    assert lines[:3] == [
        "sync de 1 series hasta 2024-03-01 (UTC, exclusivo), archivo por archivo:",
        f"  spot PAXGUSDT [1/2] PAXGUSDT-1m-2024-01.zip: {new}",
        f"  spot PAXGUSDT [2/2] PAXGUSDT-1m-2024-02.zip: {new}",
    ]
    assert lines[3] == "sync hasta 2024-03-01 (UTC, exclusivo)"
    assert lines[4].startswith("  spot PAXGUSDT: 2 archivos nuevos, 0 ya ingeridos, 6 velas insertadas")


def test_cli_sync_progress_names_the_failed_series_without_its_message(files):
    """La falla se anuncia al pasar, sin el mensaje (puede llevar una URL); el detalle va en FALLAS."""
    routes = _two_months()
    ref = _monthly("2024-02")
    routes[ref.url] = routes[ref.url][:-10]
    out = io.StringIO()
    assert main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=out) == 1
    lines = out.getvalue().splitlines()
    assert lines[1] == "  spot PAXGUSDT [1/2] PAXGUSDT-1m-2024-01.zip: nuevo, 3 velas insertadas, 0 identicas"
    assert lines[2] == "  spot PAXGUSDT: FALLA ChecksumMismatch, serie cortada, detalle al final"
    assert lines[3] == "sync hasta 2024-03-01 (UTC, exclusivo)"


def test_cli_exit_code_on_checksum_failure(files):
    """Un cron no puede terminar bien con datos incompletos: codigo 1 y la falla impresa."""
    routes = _two_months()
    ref = _monthly("2024-02")
    routes[ref.url] = routes[ref.url][:-10]
    out = io.StringIO()
    code = main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=out)
    text = out.getvalue()
    assert code == 1
    assert "FALLAS (1)" in text and "ChecksumMismatch" in text
    assert "# Reporte de huecos" in text  # el reporte sale igual


def test_cli_sync_lists_files_without_published_checksum(files):
    """B1: un .CHECKSUM en 404 se ve en la salida, y el total de ingest_log en cada corrida."""
    routes = _two_months()
    ref = _monthly("2024-02")
    routes[ref.checksum_url] = None
    out = io.StringIO()
    assert main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=out) == 0
    text = out.getvalue()
    assert "1 sin .CHECKSUM publicado" in text
    assert f"sin verificar: {ref.filename}" in text
    assert "ingest_log: 1 archivos sin verificar (checksum_verified = 0)" in text
    out = io.StringIO()
    main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=out)
    assert f"sin verificar: {ref.filename}" in out.getvalue()
    assert "ingest_log: 1 archivos sin verificar" in out.getvalue()
    # CL10: aparece el .CHECKSUM; la corrida lo dice por archivo y el total baja a 0.
    routes[ref.checksum_url] = _checksum(routes[ref.url], ref.filename)
    out = io.StringIO()
    assert main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=out) == 0
    text = out.getvalue()
    assert f"    re-verificado: {ref.filename}\n" in text
    assert "sin verificar: " not in text
    assert "ingest_log: 0 archivos sin verificar (checksum_verified = 0)" in text
    out = io.StringIO()
    main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=out)
    assert "re-verificado" not in out.getvalue()  # ya verificado: no se vuelve a anunciar


def test_cli_sync_counts_unverified_files_of_the_whole_database(files):
    """
    CL8: la linea `ingest_log:` cuenta la base, no esta corrida. Un archivo sin
    verificar de una serie que salio del universo no aparece en ningun reporte
    de la corrida, y se sigue contando: no desaparece en silencio.
    """
    routes = _two_months()
    ref = _monthly("2024-02")
    routes[ref.checksum_url] = None
    assert main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=io.StringIO()) == 0
    files["universe"].write_text(
        "series:\n  - {venue: spot, symbol: BTCUSDT, since: 2024-01-01}\n", encoding="utf-8"
    )
    out = io.StringIO()
    assert main(_sync_args(files), http=FakeHttp(routes), clock=_CLOCK, out=out) == 0
    text = out.getvalue()
    assert "spot BTCUSDT: 0 archivos nuevos" in text and "PAXGUSDT" not in text.split("# Reporte")[0]
    assert "0 sin .CHECKSUM publicado" in text  # en esta corrida, ninguno
    assert "ingest_log: 1 archivos sin verificar (checksum_verified = 0)" in text


def test_cli_failures_never_print_a_query_string():
    """A3: un mensaje de falla con una URL firmada no imprime la firma."""
    from sr_aurum.data.cli import _print_failures
    from sr_aurum.data.download import SeriesFailure

    raw = "https://fapi.binance.com/fapi/v1/order?timestamp=1&signature=deadbeef HTTP 400"
    already = "https://fapi.binance.com/fapi/v1/order?<redactado>: HTTP 400"  # como lo deja el fetcher
    out = io.StringIO()
    _print_failures([SeriesFailure("usdm_perp", "BTCUSDT", "FetchError", m) for m in (raw, already)], out)
    assert "deadbeef" not in out.getvalue() and "timestamp" not in out.getvalue()
    assert "FetchError: https://fapi.binance.com/fapi/v1/order?<redactado> HTTP 400" in out.getvalue()
    assert f"FetchError: {already}" in out.getvalue()


def test_cli_sync_and_gaps_write_the_report_with_out(files, tmp_path):
    report = tmp_path / "docs" / "HUECOS.md"
    main(
        _sync_args(files, "--out", str(report)), http=FakeHttp(_two_months()), clock=_CLOCK, out=io.StringIO()
    )
    assert report.read_text(encoding="utf-8").startswith("# Reporte de huecos")
    report.unlink()
    args = ["gaps", "--universe", str(files["universe"]), "--known", str(files["known"])]
    code = main([*args, "--db", str(files["db"]), "--out", str(report)], clock=_CLOCK, out=io.StringIO())
    assert code == 0
    assert report.read_text(encoding="utf-8").startswith("# Reporte de huecos")


def test_cli_gaps_does_not_touch_the_network(files):
    main(_sync_args(files), http=FakeHttp(_two_months()), clock=_CLOCK, out=io.StringIO())
    http = FakeHttp({})
    args = [
        "gaps",
        "--universe",
        str(files["universe"]),
        "--known",
        str(files["known"]),
        "--db",
        str(files["db"]),
    ]
    assert main(args, http=http, clock=_CLOCK, out=io.StringIO()) == 0
    assert http.calls == []


# ---------------------------------------------------------------------------
# external
# ---------------------------------------------------------------------------

_FRED_IDS = [f"S{i:02d}" for i in range(15)]


def _fred_http(url: str) -> bytes:
    series_id = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["id"][0]
    return f"observation_date,{series_id}\n2024-03-14,1.5\n2024-03-15,1.6\n".encode()


def _external_manifest(tmp_path, *extra: str):
    lines = [
        "series:",
        "  - {source: stooq, symbol: XAUUSD, name: oro, kind: price, role: gold_validation,"
        " daily_since: 1969-06-02}",
        *[f"  - {{source: fred, symbol: {s}, name: s, kind: price, role: crossval}}" for s in _FRED_IDS],
        *extra,
    ]
    path = tmp_path / "external.yaml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _external_raw(tmp_path):
    raw = tmp_path / "external" / "raw"
    (raw / "stooq").mkdir(parents=True)
    (raw / "stooq" / "xauusd_d.csv").write_text(
        (EXTERNAL_FIXTURES / "stooq_xauusd_sample.csv").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return raw


def test_cli_external_ingests_and_lists_pending(tmp_path):
    manifest = _external_manifest(
        tmp_path, "  - {source: stooq, symbol: ^SPX, name: spx, kind: price, role: control}"
    )
    db = tmp_path / "external.db"
    out = io.StringIO()
    args = ["external", "--manifest", str(manifest), "--db", str(db), "--raw", str(_external_raw(tmp_path))]
    code = main(args, http=_fred_http, clock=_CLOCK, out=out)
    text = out.getvalue()
    assert code == 0
    assert "stooq:XAUUSD: 23 dias nuevos" in text and "7 filas previas" in text
    assert "PENDIENTES, descarga manual (1)" in text and "^spx_d.csv" in text
    conn = open_external_db(db, read_only=True)
    assert conn.execute("SELECT rows_discarded FROM external_meta WHERE symbol = 'XAUUSD'").fetchone()[0] == 7
    conn.close()


def test_cli_external_exit_code_on_series_failure(tmp_path):
    manifest = _external_manifest(tmp_path)

    def http(url):
        if "id=S00" in url:
            return b"observation_date,OTRA\n2024-03-15,1\n"  # cabecera de otra serie
        return _fred_http(url)

    out = io.StringIO()
    args = [
        "external",
        "--manifest",
        str(manifest),
        "--db",
        str(tmp_path / "e.db"),
        "--raw",
        str(_external_raw(tmp_path)),
    ]
    assert main(args, http=http, clock=_CLOCK, out=out) == 1
    assert "fred S00: DumpFormatError" in out.getvalue()


def test_default_raw_dirs():
    """Las velas bajan a data/raw (D10); los CSV manuales de Stooq estan en data/external/raw (D2)."""
    parser = build_parser()
    assert parser.parse_args(["sync"]).raw == DEFAULT_RAW == "data/raw"
    assert parser.parse_args(["external"]).raw == DEFAULT_EXTERNAL_RAW == "data/external/raw"


# ---------------------------------------------------------------------------
# sync --completar-mensuales (paso 2c)
# ---------------------------------------------------------------------------


def _january_with_a_hole() -> tuple[dict, str]:
    """Enero sin el dia 5 (con su diario publicado) y un febrero entero, ambos realistas."""
    routes: dict = {}
    _serve_month(routes, "2024-01", absent=(5,))
    _serve_month(routes, "2024-02")
    _serve(routes, DumpRef("spot", "PAXGUSDT", "klines", "1m", "2024-01-05", "daily"))
    return routes, "PAXGUSDT-1m-2024-01-05.zip"


def test_cli_sync_has_the_completar_mensuales_option_off_by_default():
    parser = build_parser()
    assert parser.parse_args(["sync"]).completar_mensuales is False
    assert parser.parse_args(["sync", "--completar-mensuales"]).completar_mensuales is True


def test_cli_sync_with_completar_mensuales_fills_the_day_and_names_it(files):
    routes, daily = _january_with_a_hole()
    out = io.StringIO()
    code = main(_sync_args(files, "--completar-mensuales"), http=FakeHttp(routes), clock=_CLOCK, out=out)
    text = out.getvalue()
    assert code == 0
    assert "3 archivos nuevos" in text and ", 1 dias completados con diarios; serie" in text
    assert f"    completado con diario: {daily}" in text
    conn = open_market_db(files["db"], read_only=True)
    try:
        # enero: 30 dias de 2 velas del mensual + 3 del diario; febrero: 29 dias de 2 velas
        assert conn.execute("SELECT count(*) FROM candles").fetchone()[0] == 60 + 3 + 58
    finally:
        conn.close()


def test_cli_sync_without_the_option_changes_nothing(files):
    """Sin la opcion: ni un diario pedido, ni una linea nueva, y la linea principal de siempre."""
    routes, daily = _january_with_a_hole()
    http = FakeHttp(routes)
    out = io.StringIO()
    assert main(_sync_args(files), http=http, clock=_CLOCK, out=out) == 0
    text = out.getvalue()
    assert not any("2024-01-05" in url for url in http.calls)
    assert "completado" not in text and daily not in text
    assert "2 archivos nuevos, 0 ya ingeridos" in text
    assert "0 velas en cuarentena; serie" in text
    conn = open_market_db(files["db"], read_only=True)
    try:
        assert conn.execute("SELECT count(*) FROM candles").fetchone()[0] == 60 + 58
    finally:
        conn.close()


def test_cli_sync_with_the_option_but_nothing_to_complete_prints_the_usual_line(files):
    routes: dict = {}
    _serve_month(routes, "2024-01")
    _serve_month(routes, "2024-02")
    out = io.StringIO()
    assert main(_sync_args(files, "--completar-mensuales"), http=FakeHttp(routes), clock=_CLOCK, out=out) == 0
    assert "completado" not in out.getvalue() and "dias completados" not in out.getvalue()


# ---------------------------------------------------------------------------
# funding
# ---------------------------------------------------------------------------

_T0 = 1_568_102_400_000  # 2019-09-10 08:00 UTC
_H = 3_600_000


def test_cli_funding_prints_intervals(tmp_path):
    universe = tmp_path / "universe.yaml"
    universe.write_text(
        "series:\n  - {venue: usdm_perp, symbol: BTCUSDT, since: 2019-09-10}\n", encoding="utf-8"
    )
    times = [_T0 + i * 8 * _H for i in range(4)]
    api = FakeFapi(times)

    def http(url):
        if url.endswith("/fapi/v1/fundingInfo"):
            return _payload([{"symbol": "BTCUSDT", "fundingIntervalHours": 8}])
        return api(url)

    out = io.StringIO()
    clock = lambda: datetime(2019, 9, 12, tzinfo=UTC)  # noqa: E731
    code = main(
        ["funding", "--universe", str(universe), "--db", str(tmp_path / "m.db")],
        http=http,
        clock=clock,
        out=out,
    )
    text = out.getvalue()
    assert code == 0
    assert "BTCUSDT: 4 eventos nuevos" in text and "cada 8 h" in text
    assert "fundingInfo: 1 simbolos" in text


def test_cli_funding_rejects_symbols_outside_the_universe(tmp_path):
    universe = tmp_path / "universe.yaml"
    universe.write_text(
        "series:\n  - {venue: usdm_perp, symbol: BTCUSDT, since: 2019-09-10}\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit) as exc:
        main(
            ["funding", "--universe", str(universe), "--symbols", "DOGEUSDT"],
            http=FakeHttp({}),
            out=io.StringIO(),
        )
    assert exc.value.code == 2


# ---------------------------------------------------------------------------
# Cableado
# ---------------------------------------------------------------------------


def test_subcommand_is_required():
    with pytest.raises(SystemExit) as exc:
        main([], out=io.StringIO())
    assert exc.value.code == 2


@pytest.mark.slow
def test_module_entry_point_runs():
    """`python -m sr_aurum.data --help` en un proceso limpio: __main__ esta cableado."""
    res = subprocess.run([sys.executable, "-m", "sr_aurum.data", "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "sync" in res.stdout and "external" in res.stdout


# ---------------------------------------------------------------------------
# Sobrevivientes del mutation testing (REPORTE_MUTACION_FASE1_v0.4.md)
# ---------------------------------------------------------------------------


def _perps_universe(tmp_path, *lines: str):
    universe = tmp_path / "universe.yaml"
    body = [
        "series:",
        "  - {venue: usdm_perp, symbol: BTCUSDT, since: 2019-09-10}",
        "  - {venue: usdm_perp, symbol: ETHUSDT, since: 2019-09-10}",
        *lines,
    ]
    universe.write_text("\n".join(body) + "\n", encoding="utf-8")
    return universe


def _funding_http(bad_symbol: str | None = None):
    """fundingRate por simbolo y fundingInfo vacio. `bad_symbol` responde con otro simbolo."""
    apis = {s: FakeFapi([_T0], symbol=s) for s in ("BTCUSDT", "ETHUSDT")}
    calls: list[str] = []

    def http(url):
        calls.append(url)
        if url.endswith("/fapi/v1/fundingInfo"):
            return _payload([])
        symbol = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["symbol"][0]
        api = apis[symbol]
        if symbol == bad_symbol:
            api.symbol = "XRPUSDT"
        return api(url)

    http.calls = calls
    return http


_FUNDING_CLOCK = lambda: datetime(2019, 9, 12, tzinfo=UTC)  # noqa: E731


def test_cli_funding_exit_code_on_symbol_failure(tmp_path):
    """Un cron de funding con un perpetuo roto no puede terminar bien (CLI-M2)."""
    out = io.StringIO()
    args = ["funding", "--universe", str(_perps_universe(tmp_path)), "--db", str(tmp_path / "m.db")]
    code = main(args, http=_funding_http(bad_symbol="BTCUSDT"), clock=_FUNDING_CLOCK, out=out)
    text = out.getvalue()
    assert code == 1
    assert "FALLAS (1)" in text and "usdm_perp BTCUSDT: FundingResponseError" in text
    assert "ETHUSDT: 1 eventos nuevos" in text


def test_cli_funding_symbols_are_trimmed(tmp_path):
    """--symbols ' BTCUSDT , ETHUSDT,' sincroniza exactamente esos dos (CLI-M5)."""
    http = _funding_http()
    args = ["funding", "--universe", str(_perps_universe(tmp_path)), "--db", str(tmp_path / "m.db")]
    code = main(
        [*args, "--symbols", " BTCUSDT , ETHUSDT,"], http=http, clock=_FUNDING_CLOCK, out=io.StringIO()
    )
    assert code == 0
    synced = {
        urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["symbol"][0]
        for u in http.calls
        if "symbol=" in u
    }
    assert synced == {"BTCUSDT", "ETHUSDT"}


def test_cli_funding_filters_on_perpetuals_not_spot(tmp_path):
    """Un perpetuo valido pasa y sincroniza solo ese; un simbolo solo spot es exit 2 (CLI-M7)."""
    universe = _perps_universe(tmp_path, "  - {venue: spot, symbol: PAXGUSDT, since: 2019-09-10}")
    http = _funding_http()
    base = ["funding", "--universe", str(universe), "--db", str(tmp_path / "m.db")]
    assert main([*base, "--symbols", "ETHUSDT"], http=http, clock=_FUNDING_CLOCK, out=io.StringIO()) == 0
    synced = {
        urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["symbol"][0]
        for u in http.calls
        if "symbol=" in u
    }
    assert synced == {"ETHUSDT"}
    with pytest.raises(SystemExit) as exc:
        main([*base, "--symbols", "PAXGUSDT"], http=http, clock=_FUNDING_CLOCK, out=io.StringIO())
    assert exc.value.code == 2


def test_cli_external_records_fetched_at_in_milliseconds(tmp_path):
    """fetched_at_ms es el reloj inyectado en ms, no en segundos (CLI-M8)."""
    manifest = _external_manifest(tmp_path)
    db = tmp_path / "external.db"
    args = ["external", "--manifest", str(manifest), "--db", str(db), "--raw", str(_external_raw(tmp_path))]
    main(args, http=_fred_http, clock=_CLOCK, out=io.StringIO())
    conn = open_external_db(db, read_only=True)
    stored = {r[0] for r in conn.execute("SELECT fetched_at_ms FROM external_meta")}
    conn.close()
    assert stored == {int(_CLOCK().timestamp() * 1000)} == {1_709_287_200_000}


def test_cli_gaps_never_creates_or_modifies_a_database(files, tmp_path):
    """
    gaps abre en solo lectura: un --db mal escrito falla en vez de crear y
    migrar una base vacia, y una base existente no cambia (CLI-M9).
    """
    missing = tmp_path / "typo.db"
    args = ["gaps", "--universe", str(files["universe"]), "--known", str(files["known"])]
    with pytest.raises(sqlite3.OperationalError):
        main([*args, "--db", str(missing)], clock=_CLOCK, out=io.StringIO())
    assert not missing.exists()
    main(_sync_args(files), http=FakeHttp(_two_months()), clock=_CLOCK, out=io.StringIO())
    before = hashlib.sha256(files["db"].read_bytes()).hexdigest()
    main([*args, "--db", str(files["db"])], clock=_CLOCK, out=io.StringIO())
    assert hashlib.sha256(files["db"].read_bytes()).hexdigest() == before


def test_default_databases():
    """Cada subcomando apunta a su base: velas y funding en market.db, externas en external.db (CLI-M10)."""
    parser = build_parser()
    assert parser.parse_args(["sync"]).db == "data/market.db"
    assert parser.parse_args(["funding"]).db == "data/market.db"
    assert parser.parse_args(["gaps"]).db == "data/market.db"
    assert parser.parse_args(["external"]).db == "data/external.db"


def _run_module(args: list[str], cwd) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "sr_aurum.data", *args], cwd=cwd, capture_output=True, text=True
    )


@pytest.mark.slow
def test_module_exit_codes_reach_the_shell(tmp_path):
    """
    `python -m sr_aurum.data`, como lo llama el cron, devuelve el codigo de
    main al shell (CLI-M12). Sin red: external con un CSV local mal formado
    (falla de serie, 1) y las demas series pendientes de descarga manual.
    """
    raw = tmp_path / "raw"
    (raw / "stooq").mkdir(parents=True)
    (raw / "stooq" / "xauusd_d.csv").write_text("Fecha,Cierre\n2024-03-15,1\n", encoding="utf-8")
    lines = ["series:", "  - {source: stooq, symbol: XAUUSD, name: oro, kind: price, role: gold_validation}"]
    lines += [
        f"  - {{source: stooq, symbol: X{i:02d}, name: x, kind: price, role: crossval}}" for i in range(15)
    ]
    manifest = tmp_path / "external.yaml"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    base = ["external", "--manifest", str(manifest), "--db", str(tmp_path / "e.db"), "--raw", str(raw)]

    failed = _run_module(base, tmp_path)
    assert failed.returncode == 1, failed.stderr
    assert "stooq XAUUSD: DumpFormatError" in failed.stdout

    (raw / "stooq" / "xauusd_d.csv").write_text(
        "Date,Open,High,Low,Close\n2024-03-15,1,1,1,1\n", encoding="utf-8"
    )
    ok = _run_module(base, tmp_path)
    assert ok.returncode == 0, ok.stderr
    assert _run_module(["external", "--no-existe"], tmp_path).returncode == 2
