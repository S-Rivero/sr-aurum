"""
CLI de punta a punta, sin red ni reloj: `main` recibe el Fetcher, el reloj y
la salida. Cada subcomando abre (y migra) su base en tmp_path.
"""

from __future__ import annotations

import io
import subprocess
import sys
import urllib.parse
from datetime import UTC, datetime

import pytest

from sr_aurum.data.cli import DEFAULT_EXTERNAL_RAW, DEFAULT_RAW, build_parser, main
from sr_aurum.data.download import DumpRef
from sr_aurum.data.schema import open_external_db, open_market_db

from .conftest import EXTERNAL_FIXTURES
from .test_data_download import FakeHttp, _serve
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


def test_module_entry_point_runs():
    """`python -m sr_aurum.data --help` en un proceso limpio: __main__ esta cableado."""
    res = subprocess.run([sys.executable, "-m", "sr_aurum.data", "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "sync" in res.stdout and "external" in res.stdout
