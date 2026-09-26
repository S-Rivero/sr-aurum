"""
Descarga de dumps de Binance Data Vision con checksum, y parseo (F1.3).

El acceso a la red se inyecta como un `Fetcher`: ningun test toca la red, y
cuando la Fase 2 elija cliente HTTP, reemplazarlo es un cambio en un archivo.

Reglas de verificacion:

- Un zip se escribe en disco solo despues de comparar su SHA-256 con el
  `.CHECKSUM` publicado, via un temporal en la misma carpeta y `os.replace`.
  Un fallo no deja archivo para la corrida siguiente.
- Unica excepcion: si Binance no publica `.CHECKSUM` (404), el zip se guarda y
  se marca `checksum_verified=False`. Solo un 404 habilita eso: un error de red
  o 5xx al pedir el `.CHECKSUM` reintenta y despues falla, nunca degrada.
- Un zip en disco cuenta como verificado solo si su `.CHECKSUM` esta al lado y
  coincide. Sin `.CHECKSUM` local, se vuelve a pedir.
"""

from __future__ import annotations

import csv
import hashlib
import http.client
import io
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Final, Literal

import pandas as pd

from sr_aurum.data.candles import Candle, CandleInvalid, to_scaled, validate_candle
from sr_aurum.data.timeframes import TIMEFRAMES

Fetcher = Callable[[str], bytes | None]  # None en 404; excepcion en otro error

BASE_URL: Final = "https://data.binance.vision/data"
VENUE_PATH: Final = {"spot": "spot", "usdm_perp": "futures/um"}  # catalogo, no dispatch

_RETRY_WAITS_S: Final = (2, 4, 8, 16)
_USER_AGENT: Final = "sr-aurum/0.1 (+data-vision-sync)"
_US_THRESHOLD: Final = 10**14  # un ts_ms real es ~1.7e12; en microsegundos, ~1.7e15
_KLINE_1M_SPAN_MS: Final = 60_000 - 1  # close_time - open_time de una vela de 1m


class FetchError(RuntimeError):
    """Error de red o HTTP distinto de 404, despues de los reintentos que correspondan."""


class ChecksumMismatch(RuntimeError):
    """El zip bajado no coincide con su `.CHECKSUM`. No se escribe nada."""


class DumpFormatError(ValueError):
    """El contenido del dump no es lo que se espera. Nombra archivo, fila y columna."""


# ---------------------------------------------------------------------------
# Fetcher real
# ---------------------------------------------------------------------------

# A nivel modulo para que los tests los reemplacen sin tocar la red ni esperar.
_urlopen = urllib.request.urlopen
_sleep = time.sleep


def urlopen_fetcher(url: str, *, timeout: float = 60.0) -> bytes | None:
    """
    GET con `urllib`. Devuelve None ante 404.

    Reintenta hasta 4 veces (esperas de 2, 4, 8 y 16 s) solo ante errores de
    red o 5xx; un 4xx distinto de 404 falla de inmediato. Solo https, tambien
    en la URL final despues de redirecciones.
    """
    if not url.startswith("https://"):
        raise ValueError(f"solo se aceptan URLs https: {url!r}")
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    last: BaseException | None = None
    for attempt in range(len(_RETRY_WAITS_S) + 1):
        try:
            with _urlopen(request, timeout=timeout) as resp:
                final = resp.geturl()
                if not final.startswith("https://"):
                    raise FetchError(f"{url}: redireccion a una URL no https: {final!r}")
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if not 500 <= e.code < 600:
                raise FetchError(f"{url}: HTTP {e.code}") from e
            last = e
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as e:
            last = e
        if attempt < len(_RETRY_WAITS_S):
            _sleep(_RETRY_WAITS_S[attempt])
    raise FetchError(f"{url}: fallo despues de {len(_RETRY_WAITS_S)} reintentos: {last!r}") from last


# ---------------------------------------------------------------------------
# Referencias a dumps
# ---------------------------------------------------------------------------

_PERIOD_RE: Final = {"monthly": re.compile(r"^\d{4}-\d{2}$"), "daily": re.compile(r"^\d{4}-\d{2}-\d{2}$")}


@dataclass(frozen=True, slots=True)
class DumpRef:
    venue: str
    symbol: str
    dataset: Literal["klines", "aggTrades"]
    interval: str | None  # solo klines
    period: str  # "2024-03" o "2024-03-15"
    kind: Literal["monthly", "daily"]

    def __post_init__(self) -> None:
        if self.venue not in VENUE_PATH:
            raise ValueError(f"venue desconocido: {self.venue!r}. Validos: {sorted(VENUE_PATH)}")
        if self.dataset == "klines":
            if self.interval not in TIMEFRAMES:
                raise ValueError(f"klines necesita un intervalo del catalogo: {self.interval!r}")
        elif self.dataset == "aggTrades":
            if self.interval is not None:
                raise ValueError("aggTrades no lleva intervalo")
        else:
            raise ValueError(f"dataset desconocido: {self.dataset!r}")
        if self.kind not in _PERIOD_RE or not _PERIOD_RE[self.kind].match(self.period):
            raise ValueError(f"periodo {self.period!r} no corresponde a un dump {self.kind!r}")

    @property
    def filename(self) -> str:
        middle = self.interval if self.dataset == "klines" else "aggTrades"
        return f"{self.symbol}-{middle}-{self.period}.zip"

    @property
    def url(self) -> str:
        sub = f"{self.interval}/" if self.dataset == "klines" else ""
        prefix = f"{BASE_URL}/{VENUE_PATH[self.venue]}/{self.kind}/{self.dataset}/{self.symbol}"
        return f"{prefix}/{sub}{self.filename}"

    @property
    def checksum_url(self) -> str:
        return self.url + ".CHECKSUM"


def _next_month(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def plan_dumps(venue: str, symbol: str, since: date, until: date, *, interval: str = "1m") -> list[DumpRef]:
    """
    Dumps de klines para `[since, until)`.

    Mensual para cada mes completo dentro del rango; diarios para los dias de
    un mes parcial (el del principio si `since` no es dia 1, y el del final).
    Con `until = today`, el diario de hoy no se pide: solo velas cerradas.
    """
    if since > until:
        raise ValueError(f"since {since} posterior a until {until}")
    refs: list[DumpRef] = []
    d = since
    while d < until:
        nxt = _next_month(d)
        if d.day == 1 and nxt <= until:
            refs.append(DumpRef(venue, symbol, "klines", interval, d.strftime("%Y-%m"), "monthly"))
            d = nxt
        else:
            refs.append(DumpRef(venue, symbol, "klines", interval, d.isoformat(), "daily"))
            d += timedelta(days=1)
    return refs


# ---------------------------------------------------------------------------
# Descarga verificada
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FetchedDump:
    path: Path
    sha256: str
    checksum_verified: bool


def dump_path(ref: DumpRef, raw_dir: Path) -> Path:
    """`<raw_dir>/binance/<venue>/<symbol>/<dataset>/<archivo>.zip` (D10)."""
    return Path(raw_dir) / "binance" / ref.venue / ref.symbol / ref.dataset / ref.filename


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_checksum(text: str, ref: DumpRef) -> str:
    """`"<sha256>  <nombre>"`. El nombre tiene que ser el del zip."""
    parts = text.split()
    if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
        raise DumpFormatError(f"{ref.filename}.CHECKSUM con formato inesperado: {text[:120]!r}")
    if parts[1] != ref.filename:
        raise ChecksumMismatch(f"{ref.filename}.CHECKSUM nombra otro archivo: {parts[1]!r}")
    return parts[0]


def _atomic_write(dest: Path, data: bytes) -> None:
    """Temporal en la misma carpeta y `os.replace` (atomico, y en Windows pisa el destino)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=dest.name + ".", suffix=".part", dir=dest.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def fetch_dump(ref: DumpRef, raw_dir: Path, *, http: Fetcher) -> FetchedDump | None:
    """
    Trae un dump verificado a `raw_dir`. None si el zip no existe (404).

    Si el zip y su `.CHECKSUM` ya estan en disco y coinciden, no va a la red.
    """
    zip_path = dump_path(ref, raw_dir)
    chk_path = zip_path.with_name(zip_path.name + ".CHECKSUM")

    expected: str | None
    if chk_path.exists():
        expected = _parse_checksum(chk_path.read_text(encoding="utf-8"), ref)
        if zip_path.exists():
            got = _sha256(zip_path.read_bytes())
            if got == expected:
                return FetchedDump(zip_path, got, True)
            zip_path.unlink()  # corrupto en disco: se vuelve a bajar
        chk_text = None
    else:
        raw_chk = http(ref.checksum_url)  # error de red o 5xx: propaga, nunca degrada
        chk_text = None if raw_chk is None else raw_chk.decode("utf-8")
        expected = None if chk_text is None else _parse_checksum(chk_text, ref)

    if expected is None:
        # Unico caso sin verificacion: Binance no publica .CHECKSUM para este archivo.
        if zip_path.exists():
            return FetchedDump(zip_path, _sha256(zip_path.read_bytes()), False)
        data = http(ref.url)
        if data is None:
            return None
        _atomic_write(zip_path, data)
        return FetchedDump(zip_path, _sha256(data), False)

    if zip_path.exists():
        got = _sha256(zip_path.read_bytes())
        if got != expected:
            zip_path.unlink()
    if not zip_path.exists():
        data = http(ref.url)
        if data is None:
            return None
        got = _sha256(data)
        if got != expected:
            raise ChecksumMismatch(f"{ref.filename}: sha256 {got} != publicado {expected}")
        _atomic_write(zip_path, data)
    if chk_text is not None:
        _atomic_write(chk_path, chk_text.encode("utf-8"))
    return FetchedDump(zip_path, expected, True)


# ---------------------------------------------------------------------------
# Parseo
# ---------------------------------------------------------------------------

_KLINE_COLS: Final = 12
_AGG_COLS: Final = (7, 8)  # futuros: 7; spot agrega is_best_match


def _read_rows(zip_path: Path) -> list[list[str]]:
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        if len(names) != 1 or not names[0].endswith(".csv"):
            raise DumpFormatError(f"{zip_path.name}: se espera un solo CSV adentro, hay {names}")
        text = zf.read(names[0]).decode("utf-8")
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if rows and not rows[0][0].strip().lstrip("-").isdigit():
        rows = rows[1:]  # cabecera: el primer campo no es numerico
    return rows


def _to_ms(text: str, *, where: str) -> tuple[int, bool]:
    """(ts en ms, venia en microsegundos). Solo convierte si es multiplo exacto de 1000."""
    try:
        ts = int(text)
    except ValueError:
        raise DumpFormatError(f"{where}: timestamp no entero {text!r}") from None
    if ts > _US_THRESHOLD:
        if ts % 1000:
            raise DumpFormatError(f"{where}: timestamp en microsegundos no multiplo de 1000: {ts}")
        return ts // 1000, True
    return ts, False


def parse_klines(zip_path: Path) -> list[Candle]:
    """
    Velas de 1m de un dump de klines, validadas.

    Detecta cabecera y unidad de timestamp (ms o µs) por fila. Verifica que
    `close_time - open_time` sea el de una vela de 1m: un dump de otro
    intervalo tiene timestamps en la grilla de 1m y la grilla no lo ve.
    Descarta `close_time` e `ignore` despues de esa verificacion.
    """
    out: list[Candle] = []
    for i, r in enumerate(_read_rows(zip_path), start=1):
        where = f"{zip_path.name} fila {i}"
        if len(r) != _KLINE_COLS:
            raise DumpFormatError(f"{where}: {len(r)} columnas, se esperan {_KLINE_COLS}")
        open_ms, open_us = _to_ms(r[0], where=f"{where} open_time")
        # close_time no se convierte: en µs termina en ...999999 y no es multiplo de 1000.
        try:
            close_raw = int(r[6])
        except ValueError:
            raise DumpFormatError(f"{where}: close_time no entero {r[6]!r}") from None
        close_us = close_raw > _US_THRESHOLD
        span = close_raw - int(r[0])
        expected_span = (_KLINE_1M_SPAN_MS + 1) * 1000 - 1 if open_us else _KLINE_1M_SPAN_MS
        if open_us != close_us or span != expected_span:
            raise DumpFormatError(f"{where}: open/close {r[0]}/{r[6]} no es una vela de 1m")
        try:
            candle = Candle(
                ts_ms=open_ms,
                open=to_scaled(r[1], field="open"),
                high=to_scaled(r[2], field="high"),
                low=to_scaled(r[3], field="low"),
                close=to_scaled(r[4], field="close"),
                volume=to_scaled(r[5], field="volume"),
                quote_volume=to_scaled(r[7], field="quote_volume"),
                trades=int(r[8]),
                taker_buy_volume=to_scaled(r[9], field="taker_buy_volume"),
                taker_buy_quote_volume=to_scaled(r[10], field="taker_buy_quote_volume"),
            )
            validate_candle(candle)
        except (CandleInvalid, ValueError) as e:
            raise DumpFormatError(f"{where}: {e}") from e
        out.append(candle)
    return out


_BOOL: Final = {"true": True, "false": False}


def parse_agg_trades(zip_path: Path) -> pd.DataFrame:
    """
    aggTrades como DataFrame para las mediciones de PAXG. No entra al store.

    Precio y cantidad en enteros escalados (unidades 1e-8), igual que el
    store: quien necesite float divide en su borde.
    """
    rows = _read_rows(zip_path)
    cols: dict[str, list] = {k: [] for k in ("agg_trade_id", "price", "qty", "first_trade_id",
                                              "last_trade_id", "ts_ms", "is_buyer_maker")}  # fmt: skip
    for i, r in enumerate(rows, start=1):
        where = f"{zip_path.name} fila {i}"
        if len(r) not in _AGG_COLS:
            raise DumpFormatError(f"{where}: {len(r)} columnas, se esperan {_AGG_COLS}")
        try:
            cols["agg_trade_id"].append(int(r[0]))
            cols["price"].append(to_scaled(r[1], field="price"))
            cols["qty"].append(to_scaled(r[2], field="qty"))
            cols["first_trade_id"].append(int(r[3]))
            cols["last_trade_id"].append(int(r[4]))
        except (CandleInvalid, ValueError) as e:
            raise DumpFormatError(f"{where}: {e}") from e
        cols["ts_ms"].append(_to_ms(r[5], where=f"{where} transact_time")[0])
        flag = _BOOL.get(r[6].strip().lower())
        if flag is None:
            raise DumpFormatError(f"{where}: is_buyer_maker no booleano: {r[6]!r}")
        cols["is_buyer_maker"].append(flag)
    df = pd.DataFrame(cols)
    return df.astype({c: "int64" for c in cols if c != "is_buyer_maker"} | {"is_buyer_maker": "bool"})
