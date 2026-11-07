"""
Descarga de dumps de Binance Data Vision con checksum, y parseo (F1.3).

El acceso a la red se inyecta como un `Fetcher`: ningun test toca la red, y
cuando la Fase 2 elija cliente HTTP, reemplazarlo es un cambio en un archivo.

`Fetcher` y `urlopen_fetcher` son SOLO para GET publicos e idempotentes
(dumps, funding, FRED). La capa de ordenes de la Fase 2 NO los reusa: su
politica de reintento (reintentar ante timeout o 5xx) es justo lo que prohibe
la invariante 5, porque un timeout no dice que la orden no haya entrado. Las
escrituras al exchange llevan su propia politica: `clientOrderId`
deterministico y consulta de estado antes de reintentar.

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
import sqlite3
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

import pandas as pd

from sr_aurum.data.candles import (
    SYMBOL_RE,
    Candle,
    CandleConflict,
    CandleInvalid,
    CandleValueInvalid,
    QuarantinedRow,
    days_with_candles,
    insert_candles,
    insert_quarantine,
    series_bounds,
    to_scaled,
    validate_candle,
)
from sr_aurum.data.timeframes import BASE_STEP_MS, BASE_TF

if TYPE_CHECKING:
    from sr_aurum.data.manifest import UniverseEntry

# Solo GET idempotentes; nunca una escritura al exchange (ver docstring del modulo).
Fetcher = Callable[[str], bytes | None]  # None en 404; excepcion en otro error

BASE_URL: Final = "https://data.binance.vision/data"
VENUE_PATH: Final = {"spot": "spot", "usdm_perp": "futures/um"}  # catalogo, no dispatch

_RETRY_WAITS_S: Final = (2, 4, 8, 16)
_USER_AGENT: Final = "sr-aurum/0.1 (+data-vision-sync)"
_US_THRESHOLD: Final = 10**14  # un ts_ms real es ~1.7e12; en microsegundos, ~1.7e15

# Topes de tamaño (A5 del security-reviewer v0.1). Un zip que se descomprime a
# varios GB (bomba, o un dump legitimo de un par liquido) agota la memoria del
# VPS, que en la Fase 5 comparte maquina con el bot; el checksum no protege,
# viene del mismo host. Los numeros salen de dumps medidos, con margen:
#
# - CSV de klines 1m: un diario de BTCUSDT spot de 2024 mide 220 KB (1440
#   filas); un mensual de 31 dias, ~6,8 MB, y con timestamps en µs (spot desde
#   2025) ~5% mas. El tamaño no depende de la liquidez: son 44.640 filas como
#   maximo. Tope 64 MiB: ~9 veces el mensual mas grande posible.
# - CSV de aggTrades: solo PAXGUSDT (F1.11). Una fila de spot mide ~80 bytes.
#   Estimacion alta, no medida: 300.000 aggTrades por dia en un mes de pico
#   (el rally del oro de 2025) dan ~9,3 M filas y ~750 MB. Tope 2 GiB: ~2,7
#   veces esa estimacion. Si un mes real lo supera, falla con DumpFormatError
#   nombrando el tamaño, y se sube el tope a proposito.
# - Respuesta HTTP: el zip de aggTrades comprime ~3:1, asi que el mas grande
#   bajo el tope de 2 GiB de CSV pesa ~700 MB. Tope 1 GiB. Un zip de klines
#   mensual pesa ~2,3 MB; funding y FRED, kilobytes.
MAX_RESPONSE_BYTES: Final = 1 << 30  # 1 GiB
MAX_CSV_BYTES: Final = {"klines": 64 << 20, "aggTrades": 2 << 30}  # 64 MiB y 2 GiB

# Tope de tiempo total por descarga (A16 del security-reviewer v0.2). El
# `timeout` de `urlopen_fetcher` es por operacion de socket: un servidor que
# gotea un byte cada 59 s mantiene viva la descarga sin limite, y el cron diario
# se superpone con el siguiente. El zip mas grande esperado es el de aggTrades
# de un mes pico (~700 MB, ver arriba), con techo en MAX_RESPONSE_BYTES (1 GiB).
# Una hora alcanza para 1 GiB a ~0,3 MB/s (2,4 Mbit/s), muy por debajo de
# cualquier conexion de la maquina de Santi o del VPS; mas lento que eso la
# descarga no es viable igual. Un zip de klines mensual (~2,3 MB) tarda segundos.
MAX_DOWNLOAD_SECONDS: Final = 3600.0
_READ_CHUNK_BYTES: Final = 1 << 20  # 1 MiB por lectura (A14)


class FetchError(RuntimeError):
    """Error de red o HTTP distinto de 404, despues de los reintentos que correspondan."""


class ChecksumMismatch(RuntimeError):
    """El zip bajado no coincide con su `.CHECKSUM`. No se escribe nada."""


class DumpFormatError(ValueError):
    """El contenido del dump no es lo que se espera. Nombra archivo, fila y columna."""


# ---------------------------------------------------------------------------
# Fetcher real
# ---------------------------------------------------------------------------

# Los unicos hosts con los que habla la Fase 1: Data Vision (dumps), la API de
# futuros de Binance (funding, funding.FAPI_BASE) y FRED (external.FRED_CSV_URL).
# Un host nuevo se agrega aca a proposito, no llega por config ni por redireccion.
ALLOWED_HOSTS: Final = frozenset({"data.binance.vision", "fapi.binance.com", "fred.stlouisfed.org"})

# Ya redactada no se vuelve a tocar: el CLI redacta mensajes que el fetcher ya redacto.
# IGNORECASE: red de seguridad para "HTTPS://", que _check_url ya rechaza (A13).
_QUERY_RE: Final = re.compile(r"(https?://[^\s?#'\"]*)[?#](?!<redactado>)[^\s'\"]*", re.IGNORECASE)
# ASCII imprimible sin espacio: un espacio o un control cortan la redaccion de
# _QUERY_RE y http.client los rechaza con el selector (y la firma) en el mensaje.
_URL_CHARS_RE: Final = re.compile(r"[\x21-\x7e]+")


def redact_urls(text: str) -> str:
    """
    Saca el query string (y el fragmento) de toda URL en `text`. En la Fase 2 un
    endpoint firmado lleva `timestamp` y `signature` en el query: ningun mensaje
    de error ni log los imprime.
    """
    return _QUERY_RE.sub(r"\1?<redactado>", text)


# El userinfo (`user:pass@`) de la autoridad: lo que va antes del primer `/`, `?` o `#`.
_USERINFO_RE: Final = re.compile(r"^((?:[^:/?#@]*:)?//)?[^/?#]*@")


def _without_query(url: str) -> str:
    """
    La URL hasta el primer `?` o `#` y sin userinfo (A22), para mensajes sobre
    URLs que no pasaron `_check_url`: `https://key:secret@host/x` sale `https://host/x`.
    """
    return _USERINFO_RE.sub(r"\1", re.split(r"[?#]", url, maxsplit=1)[0], count=1)


def _check_url(url: str) -> None:
    """
    `https://` literal en minusculas, ASCII imprimible sin espacios, y un host de
    `ALLOWED_HOSTS` sin usuario ni puerto. `urlsplit` pasa el esquema a
    minusculas, y "HTTPS://" escapaba de `redact_urls` (A13). El mensaje de
    rechazo no lleva el query: con un espacio adentro, `redact_urls` no lo corta.
    """
    if not url.startswith("https://") or not _URL_CHARS_RE.fullmatch(url):
        raise ValueError(
            f"URL fuera de la lista (https:// en minusculas, ASCII sin espacios ni controles): "
            f"{_without_query(url)!r}"
        )
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in ALLOWED_HOSTS:
        raise ValueError(f"URL fuera de la lista (https y {sorted(ALLOWED_HOSTS)}): {_without_query(url)!r}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """
    Una redireccion no se sigue: `urllib` reenvia los headers al host nuevo
    (en la Fase 2 seria la API key) y un salto por http ya mando el request en
    claro antes de cualquier chequeo. Sin request nuevo, la 3xx sale como
    `HTTPError` y `urlopen_fetcher` la convierte en `FetchError`.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# A nivel modulo para que los tests los reemplacen sin tocar la red ni esperar.
# El opener conserva el manejo de proxy (HTTPS_PROXY) y la verificacion TLS por defecto.
_urlopen = urllib.request.build_opener(_NoRedirect).open
_sleep = time.sleep
_monotonic = time.monotonic


def _read_capped(resp, safe_url: str, deadline: float) -> bytes:
    """
    El cuerpo, o `FetchError` si `Content-Length` o lo leido pasa
    `MAX_RESPONSE_BYTES`, o si `_monotonic()` pasa `deadline`.

    Lee en bloques de `_READ_CHUNK_BYTES` (A14): sin `Content-Length`,
    `resp.read(MAX + 1)` reservaba 1 GiB de entrada. Con `read1`, cada bloque es
    a lo sumo una lectura del socket, asi que el deadline se mira cada, como
    mucho, un `timeout` de socket; `read(n)` esperaria hasta juntar `n` bytes (A16).
    """
    declared = resp.headers.get("Content-Length")
    if declared is not None:
        if not declared.strip().isdigit():
            raise FetchError(f"{safe_url}: Content-Length invalido: {declared!r}")
        if int(declared) > MAX_RESPONSE_BYTES:
            raise FetchError(f"{safe_url}: Content-Length {declared} > tope {MAX_RESPONSE_BYTES} bytes")
    # bytearray, no lista de bloques + join (A19): con bloques de 2 bytes cada
    # `bytes` cuesta ~35 bytes de objeto y la lista multiplicaba la memoria ~60x.
    buf = bytearray()
    while True:
        if _monotonic() > deadline:
            raise FetchError(f"{safe_url}: la descarga pasa el tope de {MAX_DOWNLOAD_SECONDS:.0f} s")
        chunk = resp.read1(min(_READ_CHUNK_BYTES, MAX_RESPONSE_BYTES + 1 - len(buf)))
        if not chunk:
            return bytes(buf)
        buf += chunk
        if len(buf) > MAX_RESPONSE_BYTES:
            raise FetchError(f"{safe_url}: la respuesta pasa el tope de {MAX_RESPONSE_BYTES} bytes")


def urlopen_fetcher(url: str, *, timeout: float = 60.0) -> bytes | None:
    """
    GET con `urllib`. Devuelve None ante 404. SOLO para GET idempotentes: la
    capa de ordenes de la Fase 2 no lo reusa (invariante 5, docstring del modulo).

    Reintenta hasta 4 veces (esperas de 2, 4, 8 y 16 s) solo ante errores de
    red o 5xx; un 4xx distinto de 404 falla de inmediato. Solo https y solo
    hosts de `ALLOWED_HOSTS`; una redireccion es error. Una respuesta de mas
    de `MAX_RESPONSE_BYTES` es `FetchError`, y tambien una descarga que pasa
    `MAX_DOWNLOAD_SECONDS` en total, contando los reintentos (sin reintentar).
    Los mensajes de error no llevan el query string de la URL.

    El deadline se mira antes de cada apertura, antes de cada espera de
    reintento y entre bloques del cuerpo. NO cubre lo que pasa dentro de una
    sola llamada (handshake TLS, status, headers, trailers): eso lo acota el
    tope de proceso del cron/systemd del VPS (A20, `FASE_1_DISENO.md`).
    """
    _check_url(url)
    safe = redact_urls(url)
    deadline = _monotonic() + MAX_DOWNLOAD_SECONDS
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    last: BaseException | None = None

    def past_deadline() -> FetchError:
        # A20: el deadline se mira tambien antes de abrir y antes de esperar un
        # reintento, no solo entre bloques del cuerpo. Sin reintento.
        detail = "" if last is None else ": " + redact_urls(f"{type(last).__name__}: {last}")
        return FetchError(f"{safe}: la descarga pasa el tope de {MAX_DOWNLOAD_SECONDS:.0f} s{detail}")

    for attempt in range(len(_RETRY_WAITS_S) + 1):
        if _monotonic() > deadline:
            raise past_deadline() from last
        try:
            with _urlopen(request, timeout=timeout) as resp:
                final = resp.geturl()
                if final != url:
                    raise FetchError(f"{safe}: la respuesta viene de otra URL: {redact_urls(final)!r}")
                return _read_capped(resp, safe, deadline)
        except http.client.InvalidURL:
            # Determinista: no se reintenta (A13). Su mensaje trae el selector sin
            # esquema, query incluido, que redact_urls no reconoce: no se encadena.
            raise FetchError(f"{safe}: URL invalida para http.client") from None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if 300 <= e.code < 400:
                raise FetchError(f"{safe}: redireccion rechazada (HTTP {e.code})") from e
            if not 500 <= e.code < 600:
                raise FetchError(f"{safe}: HTTP {e.code}") from e
            last = e
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as e:
            last = e
        if attempt < len(_RETRY_WAITS_S):
            if _monotonic() + _RETRY_WAITS_S[attempt] > deadline:
                raise past_deadline() from last
            _sleep(_RETRY_WAITS_S[attempt])
    detail = redact_urls(f"{type(last).__name__}: {last}")
    raise FetchError(f"{safe}: fallo despues de {len(_RETRY_WAITS_S)} reintentos: {detail}") from last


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
        # Defensa en profundidad (A4): el simbolo arma la ruta de dump_path y la URL.
        # Sin esto, "../../x" escapa de raw_dir aunque hoy todo caller valide antes.
        if not SYMBOL_RE.fullmatch(self.symbol):
            raise ValueError(f"simbolo invalido: {self.symbol!r} (mayusculas y digitos ASCII, 5 a 20)")
        if self.venue not in VENUE_PATH:
            raise ValueError(f"venue desconocido: {self.venue!r}. Validos: {sorted(VENUE_PATH)}")
        if self.dataset == "klines":
            # Solo 1m: el store guarda solo 1m (CHECK del esquema) y parse_klines
            # rechaza otro intervalo. Pedir 1h bajaria zips que no se pueden ingerir.
            if self.interval != BASE_TF:
                raise ValueError(f"klines solo se bajan en {BASE_TF}: {self.interval!r}")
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


def plan_dumps(venue: str, symbol: str, since: date, until: date) -> list[DumpRef]:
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
            refs.append(DumpRef(venue, symbol, "klines", BASE_TF, d.strftime("%Y-%m"), "monthly"))
            d = nxt
        else:
            refs.append(DumpRef(venue, symbol, "klines", BASE_TF, d.isoformat(), "daily"))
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


def decode_utf8(data: bytes, *, where: str) -> str:
    """
    Texto de un archivo bajado o en disco. Un archivo que no es UTF-8 es un
    archivo roto: `DumpFormatError` (error de serie), no `UnicodeDecodeError`,
    que no lo es y cortaria el sync entero o el informe con un traceback.
    """
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise DumpFormatError(f"{where}: no es UTF-8 ({e.reason} en el byte {e.start})") from None


def _parse_checksum(text: str, ref: DumpRef) -> str:
    """`"<sha256>  <nombre>"`. El nombre tiene que ser el del zip."""
    parts = text.split()
    if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
        raise DumpFormatError(f"{ref.filename}.CHECKSUM con formato inesperado: {text[:120]!r}")
    if parts[1] != ref.filename:
        raise ChecksumMismatch(f"{ref.filename}.CHECKSUM nombra otro archivo: {parts[1]!r}")
    return parts[0]


def local_checksum_state(zip_path: Path) -> Literal["ok", "sin .CHECKSUM", "no coincide"]:
    """
    Estado del `.CHECKSUM` guardado al lado de un zip en disco, sin red. "no
    coincide" cubre tambien un `.CHECKSUM` con otro formato o que nombra otro archivo.
    """
    chk = zip_path.with_name(zip_path.name + ".CHECKSUM")
    if not chk.exists():
        return "sin .CHECKSUM"
    try:
        parts = chk.read_text(encoding="utf-8").split()
    except UnicodeDecodeError:
        return "no coincide"
    ok = len(parts) == 2 and parts[1] == zip_path.name and parts[0] == _sha256(zip_path.read_bytes())
    return "ok" if ok else "no coincide"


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
        expected = _parse_checksum(decode_utf8(chk_path.read_bytes(), where=chk_path.name), ref)
        if zip_path.exists():
            got = _sha256(zip_path.read_bytes())
            if got == expected:
                return FetchedDump(zip_path, got, True)
            zip_path.unlink()  # corrupto en disco: se vuelve a bajar
        chk_text = None
    else:
        raw_chk = http(ref.checksum_url)  # error de red o 5xx: propaga, nunca degrada
        chk_text = None if raw_chk is None else decode_utf8(raw_chk, where=f"{ref.filename}.CHECKSUM")
        expected = None if chk_text is None else _parse_checksum(chk_text, ref)

    if expected is None:
        # Unico caso sin verificacion: Binance no publica .CHECKSUM para este archivo.
        # Sin checksum, al menos tiene que ser un zip integro (CRC de cada miembro):
        # una pagina HTML con 200 o un zip truncado no se guarda ni queda como cache (A6).
        if zip_path.exists():
            cached = zip_path.read_bytes()
            try:
                _check_zip_integrity(cached, ref)
                return FetchedDump(zip_path, _sha256(cached), False)
            except DumpFormatError:
                zip_path.unlink()  # roto en disco: se vuelve a bajar
        data = http(ref.url)
        if data is None:
            return None
        _check_zip_integrity(data, ref)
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

# Cuarentena (D5 punto 6; 2026-10-02, decision de Santi). Mas de este numero de
# filas con valores imposibles en UN archivo y el archivo falla entero: eso ya
# no son velas sueltas sino un archivo roto (columnas corridas, otro intervalo,
# otra unidad), y la cuarentena lo esconderia.
#
# Por que 10: en la corrida real del paso 17, sobre todo el universo (miles de
# archivos), cada archivo que fallo tenia UNA sola fila imposible. Un mensual
# tiene hasta 44.640 filas: 10 es el 0,02%, holgado para un par de minutos
# rotos en una caida de Binance y muy por debajo de cualquier falla
# sistematica, que rompe todas las filas (un dump de 1h en un diario: 24 filas;
# en un mensual, ~720). Si un archivo real lo supera, falla nombrando la
# primera fila, se mira, y el tope se sube a proposito.
MAX_QUARANTINE_PER_FILE: Final = 10
_AGG_COLS: Final = (7, 8)  # futuros: 7; spot agrega is_best_match


# Un zip roto (pagina HTML con 200, transferencia truncada, CRC distinto) es un
# error de datos de la serie, no un bug: DumpFormatError entra en _SERIES_ERRORS (A6).
_ZIP_ERRORS: Final = (zipfile.BadZipFile, zlib.error, EOFError)


def _csv_member(zf: zipfile.ZipFile, name: str, dataset: str) -> str:
    """
    El miembro `.csv` a leer, si su tamaño declarado no pasa `MAX_CSV_BYTES[dataset]`.

    Un solo miembro `.csv`, o varias copias identicas del CSV esperado
    (`<name sin .zip>.csv`, con o sin carpeta delante): mismo `file_size` y
    mismo CRC. Es el caso real de `PAXGUSDT-aggTrades-2021-12.zip`, que paso su
    `.CHECKSUM` publicado con el mismo CSV dos veces, uno bajo
    `fsx-data/collector_data/...`: un error de empaquetado de Binance. Se lee la
    primera. Cualquier otra combinacion (nombres distintos, tamaño o CRC
    distinto, un CSV mas un archivo ajeno, una entrada de directorio) falla.

    Las entradas de directorio ya no se ignoran: ningun zip real las trae (922
    revisados) y `testzip` las abre igual (A23 del security-reviewer v0.4).
    """
    entries = zf.infolist()
    # Metodo, cifrado y tamaño se miran en TODAS las entradas, antes de abrir
    # ninguna: `testzip` las abre todas, no solo la que se lee.
    for info in entries:
        # Solo deflate o stored (B3 del security-reviewer v0.3): en zipfile solo
        # la rama deflate respeta el `n` de `read(n)` como `max_length`; bzip2 y
        # lzma descomprimen todo el bloque y recien despues recortan.
        if info.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED):
            raise DumpFormatError(
                f"{name}: metodo de compresion {info.compress_type} no soportado (solo deflate o stored)"
            )
        # Cifrado: zipfile lo rechaza al abrir con RuntimeError, que no es
        # error de serie y cortaria el sync entero (A24 del security-reviewer v0.4).
        if info.flag_bits & 0x1:
            raise DumpFormatError(f"{name}: entrada cifrada {info.filename!r}")
        # Rechazo temprano, NO el tope: file_size lo declara el zip y puede
        # mentir. zipfile no entrega mas bytes que los declarados, pero
        # `ZipFile.read` descomprime todo antes de recortar (B2 del
        # security-reviewer v0.2). Lo que acota la memoria es la lectura acotada
        # de `_read_rows`, y en `testzip` la lectura por bloques con deflate.
        if info.file_size > MAX_CSV_BYTES[dataset]:
            raise DumpFormatError(
                f"{name}: el CSV descomprimido mide {info.file_size} bytes, "
                f"tope {MAX_CSV_BYTES[dataset]} para {dataset}"
            )
    first = entries[0] if entries else None
    if len(entries) == 1 and first is not None and first.filename.endswith(".csv"):
        return first.filename
    expected = name.removesuffix(".zip") + ".csv"
    if (
        first is not None
        and all(i.filename.rsplit("/", 1)[-1] == expected for i in entries)
        and all((i.file_size, i.CRC) == (first.file_size, first.CRC) for i in entries)
    ):
        return first.filename
    raise DumpFormatError(
        f"{name}: se espera un solo CSV adentro (o copias identicas de {expected}), "
        f"hay {[i.filename for i in entries]}"
    )


def _check_zip_integrity(data: bytes, ref: DumpRef) -> None:
    """Zip legible, el CSV de `_csv_member` bajo el tope, CRC correcto. Para zips sin `.CHECKSUM`."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            _csv_member(zf, ref.filename, ref.dataset)
            bad = zf.testzip()
    except _ZIP_ERRORS as e:
        raise DumpFormatError(f"{ref.filename}: zip ilegible: {e}") from e
    if bad is not None:
        raise DumpFormatError(f"{ref.filename}: CRC distinto en {bad!r}")


def _read_rows(zip_path: Path, dataset: str) -> list[list[str]]:
    # Lectura acotada (B2): con deflate, `ZipExtFile.read(n)` pasa `n` como
    # `max_length` a zlib, asi que se descomprimen a lo sumo ~cap + 1 bytes aunque
    # `file_size` mienta; con stored no hay descompresion. Otro metodo (bzip2,
    # lzma) no respeta `n` y `_csv_member` ya lo rechazo (B3).
    # Si miente hacia abajo, zipfile corta en el largo declarado y el CRC falla.
    cap = MAX_CSV_BYTES[dataset]
    try:
        with zipfile.ZipFile(zip_path) as zf, zf.open(_csv_member(zf, zip_path.name, dataset)) as f:
            raw = f.read(cap + 1)
    except _ZIP_ERRORS as e:
        raise DumpFormatError(f"{zip_path.name}: zip ilegible: {e}") from e
    if len(raw) > cap:
        raise DumpFormatError(f"{zip_path.name}: el CSV descomprimido pasa el tope de {cap} bytes, {dataset}")
    text = decode_utf8(raw, where=zip_path.name)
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


@dataclass(frozen=True, slots=True)
class ParsedKlines:
    candles: list[Candle]  # validas: entran al store
    quarantined: list[QuarantinedRow]  # valores imposibles: a candle_quarantine, nunca a candles


def parse_klines(zip_path: Path) -> ParsedKlines:
    """
    Velas de 1m de un dump de klines, validadas, y las filas en cuarentena.

    Detecta cabecera y unidad de timestamp (ms o µs) por fila. Verifica que
    `close_time - open_time` sea el de una vela de 1m: un dump de otro
    intervalo tiene timestamps en la grilla de 1m y la grilla no lo ve.
    Descarta `close_time` e `ignore` despues de esa verificacion.

    Dos clases de error (D5 punto 6):

    - **Estructura** (cantidad de columnas, un numero que no parsea, mas de 8
      decimales, open_time fuera de la grilla o del rango, open y close en
      unidades distintas, `close_time - open_time` de exactamente k minutos
      menos un tick con k > 1, que es una vela de otro intervalo):
      `DumpFormatError`, el archivo entero falla.
    - **Valores** con la estructura valida (`close_time` que no es
      `open_time + 59.999 ms` ni el de otro intervalo, OHLC incoherente,
      volumen o conteo negativo, `taker_buy_volume > volume`): la fila va a
      `quarantined` tal como vino y el resto del archivo sigue. Mas de
      `MAX_QUARANTINE_PER_FILE` filas asi, o ninguna vela valida con al menos
      una en cuarentena, es `DumpFormatError`: un archivo roto, no velas
      sueltas.

    Una fila en cuarentena con el mismo minuto que una valida del mismo
    archivo no la tapa: la valida entra y la otra queda registrada.
    """
    candles: list[Candle] = []
    quarantined: list[QuarantinedRow] = []
    for i, r in enumerate(_read_rows(zip_path, "klines"), start=1):
        where = f"{zip_path.name} fila {i}"
        if len(r) != _KLINE_COLS:
            raise DumpFormatError(f"{where}: {len(r)} columnas, se esperan {_KLINE_COLS}")
        open_ms, open_us = _to_ms(r[0], where=f"{where} open_time")
        # close_time no se convierte: en µs termina en ...999999 y no es multiplo de 1000.
        try:
            close_raw = int(r[6])
        except ValueError:
            raise DumpFormatError(f"{where}: close_time no entero {r[6]!r}") from None
        if open_us != (close_raw > _US_THRESHOLD):
            raise DumpFormatError(f"{where}: open/close {r[0]}/{r[6]} en unidades distintas")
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
        except (CandleInvalid, ValueError) as e:
            raise DumpFormatError(f"{where}: {e}") from e
        reasons: list[str] = []
        step = BASE_STEP_MS * 1000 if open_us else BASE_STEP_MS  # 1 minuto en la unidad del archivo
        span = close_raw - int(r[0])
        # Un span de exactamente k minutos menos un tick (k > 1) es una vela
        # bien formada de otro intervalo (1h, 4h, 1d, 1w...): el dump entero
        # es de otro intervalo. Estructura, no valor: nunca cuarentena (A1).
        minutes, rest = divmod(span + 1, step)
        if rest == 0 and minutes > 1:
            raise DumpFormatError(
                f"{where}: open/close {r[0]}/{r[6]} es una vela de {minutes} minutos: "
                "dump de otro intervalo, no de 1m"
            )
        if span != step - 1:
            reasons.append(f"open/close {r[0]}/{r[6]} no es una vela de 1m")
        try:
            validate_candle(candle)
        except CandleValueInvalid as e:
            reasons.append(str(e))
        except CandleInvalid as e:  # grilla o rango: estructura, no valor
            raise DumpFormatError(f"{where}: {e}") from e
        if not reasons:
            candles.append(candle)
            continue
        quarantined.append(QuarantinedRow(zip_path.name, i, open_ms, "; ".join(reasons), ",".join(r)))
    if len(quarantined) > MAX_QUARANTINE_PER_FILE:
        first = quarantined[0]
        raise DumpFormatError(
            f"{zip_path.name}: {len(quarantined)} filas con valores imposibles, tope "
            f"{MAX_QUARANTINE_PER_FILE} por archivo: archivo roto, no velas sueltas "
            f"(primera: fila {first.row}: {first.reason})"
        )
    if quarantined and not candles:
        # Ninguna vela valida: no son velas sueltas rotas sino un archivo que no
        # es lo que dice ser. Ingerirlo dejaria 0 velas marcadas como hechas
        # para siempre (A1).
        first = quarantined[0]
        raise DumpFormatError(
            f"{zip_path.name}: 0 velas validas y {len(quarantined)} en cuarentena: "
            f"archivo roto, no velas sueltas (primera: fila {first.row}: {first.reason})"
        )
    return ParsedKlines(candles=candles, quarantined=quarantined)


_BOOL: Final = {"true": True, "false": False}


# Rango plausible de `transact_time` en µs: el mismo que `validate_candle` usa
# para las velas (2017-07-14 a 2100-01-01, exclusivo), en la unidad de aggTrades.
_AGG_MIN_TS_US: Final = 1_500_000_000_000_000
_AGG_MAX_TS_US: Final = 4_102_444_800_000_000


def parse_agg_trades(zip_path: Path) -> pd.DataFrame:
    """
    aggTrades como DataFrame para las mediciones de PAXG. No entra al store.

    Precio y cantidad en enteros escalados (unidades 1e-8), igual que el
    store: quien necesite float divide en su borde.

    El tiempo sale en `ts_us`, microsegundos enteros exactos. Desde 2025-01
    Binance publica spot en µs y el `transact_time` de aggTrades trae
    precision sub-milisegundo (no es multiplo de 1000): pasarlo a ms perderia
    informacion. Un dump en ms se multiplica por 1000, que es exacto y no
    inventa precision (los tres ultimos digitos quedan en cero). La unidad se
    detecta por magnitud en la primera fila y el archivo entero tiene que
    estar en esa unidad: mezclar es `DumpFormatError`, igual que un tiempo
    fuera de rango o un `agg_trade_id` que no crece estrictamente.
    """
    rows = _read_rows(zip_path, "aggTrades")
    cols: dict[str, list] = {k: [] for k in ("agg_trade_id", "price", "qty", "first_trade_id",
                                              "last_trade_id", "ts_us", "is_buyer_maker")}  # fmt: skip
    file_in_us: bool | None = None
    prev_id: int | None = None
    for i, r in enumerate(rows, start=1):
        where = f"{zip_path.name} fila {i}"
        if len(r) not in _AGG_COLS:
            raise DumpFormatError(f"{where}: {len(r)} columnas, se esperan {_AGG_COLS}")
        try:
            agg_id = int(r[0])
            cols["price"].append(to_scaled(r[1], field="price"))
            cols["qty"].append(to_scaled(r[2], field="qty"))
            cols["first_trade_id"].append(int(r[3]))
            cols["last_trade_id"].append(int(r[4]))
        except (CandleInvalid, ValueError) as e:
            raise DumpFormatError(f"{where}: {e}") from e
        if prev_id is not None and agg_id <= prev_id:
            raise DumpFormatError(f"{where}: agg_trade_id {agg_id} no crece (anterior {prev_id})")
        prev_id = agg_id
        cols["agg_trade_id"].append(agg_id)
        try:
            ts = int(r[5])
        except ValueError:
            raise DumpFormatError(f"{where} transact_time: timestamp no entero {r[5]!r}") from None
        in_us = ts > _US_THRESHOLD
        if file_in_us is None:
            file_in_us = in_us
        elif in_us != file_in_us:
            raise DumpFormatError(
                f"{where} transact_time: {ts} en {'µs' if in_us else 'ms'}, el archivo venia en "
                f"{'µs' if file_in_us else 'ms'}: unidades mezcladas"
            )
        ts_us = ts if in_us else ts * 1000
        if not _AGG_MIN_TS_US <= ts_us < _AGG_MAX_TS_US:
            raise DumpFormatError(f"{where} transact_time: {ts} fuera de rango")
        cols["ts_us"].append(ts_us)
        flag = _BOOL.get(r[6].strip().lower())
        if flag is None:
            raise DumpFormatError(f"{where}: is_buyer_maker no booleano: {r[6]!r}")
        cols["is_buyer_maker"].append(flag)
    df = pd.DataFrame(cols)
    return df.astype({c: "int64" for c in cols if c != "is_buyer_maker"} | {"is_buyer_maker": "bool"})


# ---------------------------------------------------------------------------
# Sincronizacion de una serie
# ---------------------------------------------------------------------------


def utc_today(clock: Callable[[], datetime]) -> date:
    """
    El dia UTC segun `clock`. `today` es siempre UTC: a las 23:30 de Buenos
    Aires ya es el dia siguiente en UTC, y el diario de "hoy" local ya cerro.
    """
    now = clock()
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("el reloj tiene que devolver un datetime con zona")
    return now.astimezone(UTC).date()


@dataclass(frozen=True, slots=True)
class SyncReport:
    venue: str
    symbol: str
    fetched: int  # archivos procesados en esta corrida
    skipped_cached: int  # archivos ya presentes en ingest_log: ni disco ni red
    missing_404: list[str]  # archivos que deberian existir y no existen: se ven como hueco
    inserted: int
    skipped_identical: int
    first_ts_ms: int | None  # limites de la serie almacenada al terminar
    last_ts_ms: int | None
    # Ingeridos sin .CHECKSUM publicado (404) que siguen sin verificar al terminar,
    # de esta corrida o de una anterior: se listan en cada corrida hasta que aparezca.
    unverified: list[str]
    # Ingeridos sin verificar en una corrida anterior y verificados en esta.
    reverified: list[str]
    # Filas puestas en cuarentena en ESTA corrida (archivos ingeridos ahora). Las
    # de corridas anteriores estan en candle_quarantine y en el reporte de huecos.
    quarantined: list[QuarantinedRow]
    # Diarios ingeridos en ESTA corrida para completar un mensual incompleto (dias
    # UTC enteros sin ninguna vela). Los que dieron 404 van a `missing_404`.
    completed_days: list[str] = field(default_factory=list)


# Una linea por archivo procesado; la imprime el CLI a medida que avanza.
Progress = Callable[[str], None]


def _progress_line(venue: str, symbol: str, position: int, total: int, ref: DumpRef, status: str) -> str:
    """`  spot BTCUSDT [3/40] BTCUSDT-1m-2020-03.zip: nuevo, ...`. Los diarios de un mes llevan su numero."""
    return f"  {venue} {symbol} [{position}/{total}] {ref.filename}: {status}"


def _dataset_key(ref: DumpRef) -> str:
    return f"{ref.dataset}-{ref.interval}" if ref.dataset == "klines" else ref.dataset


def _ingested(conn: sqlite3.Connection, ref: DumpRef) -> tuple[str, bool] | None:
    """(sha256, checksum_verified) si el archivo esta en `ingest_log`; None si no."""
    row = conn.execute(
        "SELECT sha256, checksum_verified FROM ingest_log"
        " WHERE venue = ? AND symbol = ? AND dataset = ? AND filename = ?",
        (ref.venue, ref.symbol, _dataset_key(ref), ref.filename),
    ).fetchone()
    return None if row is None else (row[0], bool(row[1]))


def count_unverified(conn: sqlite3.Connection) -> int:
    """Archivos de `ingest_log` con `checksum_verified = 0`, de todas las corridas."""
    return conn.execute("SELECT count(*) FROM ingest_log WHERE checksum_verified = 0").fetchone()[0]


def _reverify(
    conn: sqlite3.Connection, ref: DumpRef, logged_sha: str, raw_dir: Path, *, http: Fetcher
) -> bool:
    """
    Un archivo ingerido sin `.CHECKSUM` (404) se vuelve a mirar en cada corrida.
    False si sigue en 404. Si aparecio, se compara con el sha256 registrado en
    `ingest_log` (el del zip que se ingirio) y con el zip conservado en disco
    (D10) si esta; si coinciden, se guarda el `.CHECKSUM` al lado del zip y se
    marca verificado. Si no coinciden, `ChecksumMismatch`: las velas ya
    ingeridas no son las publicadas y hay que mirarlo a mano. Nunca re-ingiere.
    """
    raw_chk = http(ref.checksum_url)  # error de red o 5xx: propaga
    if raw_chk is None:
        return False
    chk_text = decode_utf8(raw_chk, where=f"{ref.filename}.CHECKSUM")
    expected = _parse_checksum(chk_text, ref)
    if expected != logged_sha:
        raise ChecksumMismatch(
            f"{ref.filename}: ingerido sin verificar con sha256 {logged_sha}; el .CHECKSUM publicado "
            f"despues dice {expected}. Las velas ingeridas no son las publicadas"
        )
    zip_path = dump_path(ref, raw_dir)
    if zip_path.exists():
        on_disk = _sha256(zip_path.read_bytes())
        if on_disk != expected:
            raise ChecksumMismatch(f"{zip_path}: sha256 en disco {on_disk} != publicado {expected}")
        _atomic_write(zip_path.with_name(zip_path.name + ".CHECKSUM"), chk_text.encode("utf-8"))
    with conn:
        conn.execute(
            "UPDATE ingest_log SET checksum_verified = 1"
            " WHERE venue = ? AND symbol = ? AND dataset = ? AND filename = ? AND sha256 = ?",
            (ref.venue, ref.symbol, _dataset_key(ref), ref.filename, expected),
        )
    return True


def _log_ingest(conn: sqlite3.Connection, ref: DumpRef, fetched: FetchedDump, parsed: ParsedKlines) -> None:
    """
    Una fila en ingest_log significa "archivo completo". Va en su propia
    transaccion, despues de todos los lotes: si el proceso cae antes, la
    corrida siguiente re-ingiere el archivo (todo skipped_identical) y la
    escribe. La cuarentena del archivo va en la MISMA transaccion: esta
    registrada si y solo si el archivo figura como ingerido, asi re-correr
    nunca la duplica. `rows` cuenta las velas validas, no las de cuarentena.
    """
    candles = parsed.candles
    now_ms = int(time.time() * 1000)
    with conn:  # el INSERT de ingest_log abre la transaccion; la cuarentena va adentro
        conn.execute(
            "INSERT INTO ingest_log (venue, symbol, dataset, filename, sha256, checksum_verified, rows,"
            " first_ts_ms, last_ts_ms, ingested_at_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ref.venue,
                ref.symbol,
                _dataset_key(ref),
                ref.filename,
                fetched.sha256,
                int(fetched.checksum_verified),
                len(candles),
                candles[0].ts_ms if candles else None,
                candles[-1].ts_ms if candles else None,
                now_ms,
            ),
        )
        insert_quarantine(conn, ref.venue, ref.symbol, _dataset_key(ref), parsed.quarantined, now_ms=now_ms)


def _month_days(ref: DumpRef) -> list[DumpRef]:
    first = date.fromisoformat(ref.period + "-01")
    days = (_next_month(first) - first).days
    return [
        DumpRef(ref.venue, ref.symbol, ref.dataset, ref.interval, (first + timedelta(d)).isoformat(), "daily")
        for d in range(days)
    ]


def sync_symbol(
    conn: sqlite3.Connection,
    *,
    venue: str,
    symbol: str,
    since: date,
    until: date | None,
    raw_dir: Path,
    http: Fetcher,
    today: date,
    progress: Progress | None = None,
    complete_months: bool = False,
) -> SyncReport:
    """
    Trae e ingiere los dumps de 1m de una serie para `[since, min(until, today))`.

    - Archivo presente en `ingest_log`: se saltea sin mirar disco ni red (los
      dumps son inmutables; borrar `data/raw` no obliga a re-descargar).
    - 404 antes del primer archivo existente: normal (serie no listada aun).
    - 404 mensual despues: se reintenta con los diarios de ese mes; los que
      tambien den 404 quedan en `missing_404` (el mes entero, si ninguno existe).
    - 404 diario despues del primer archivo existente: `missing_404`.
    - Con `complete_months=True` (reparacion que se pide; con False, el default,
      no hay consulta de dias ni un pedido extra): mensual ingerido (ahora o
      antes) que dejo dias UTC enteros sin ninguna
      vela, dentro de `[since, min(until, today))`: se piden los diarios de esos
      dias por el mismo camino (checksum, parseo, cuarentena, `ingest_log`) y los
      ingeridos quedan en `completed_days`. Es el caso de los mensuales
      incompletos de Data Vision (SOLUSDT y XRPUSDT de usdm_perp, 2022-02 y
      2022-04). Solo dias enteros: un dia con una sola vela no pide nada (los
      huecos parciales son paradas del exchange, y el diario traeria el mismo
      hueco). Un diario en 404 queda en `missing_404` y se vuelve a intentar en
      la corrida siguiente; uno ya ingerido no se vuelve a pedir. Un conflicto
      de vela, un checksum que no coincide o un formato roto siguen siendo error.
      Limite conocido, no resuelto: un diario de completado ingerido sin
      `.CHECKSUM` publicado no se re-verifica en corridas siguientes (su dia ya
      tiene velas, asi que `complete_month` no vuelve a visitarlo); sigue
      contando en `count_unverified`.
    - Sin `.CHECKSUM` publicado (404): se ingiere, queda en `unverified` y en
      cada corrida siguiente se vuelve a pedir el `.CHECKSUM` (`_reverify`).
    - Filas con valores imposibles (`parse_klines`): no entran a `candles`;
      quedan en `candle_quarantine` y en `quarantined`, y el archivo se
      registra como ingerido. El minuto queda como hueco (D5).

    `progress`, si se pasa, recibe una linea por archivo procesado (ver
    `_progress_line`): una corrida larga no parece colgada. No cambia el reporte.
    """
    end = today if until is None else min(until, today)
    fetched = skipped_cached = inserted = skipped = 0
    missing: list[str] = []
    unverified: list[str] = []
    reverified: list[str] = []
    quarantined: list[QuarantinedRow] = []
    completed: list[str] = []
    listed = False
    plan = plan_dumps(venue, symbol, since, end)

    def ingest(ref: DumpRef, position: int) -> bool:
        """
        True si el archivo existe (ingerido ahora o antes). `position` es la del
        archivo en `plan`, 1-based; los diarios de un mes llevan la del mes.
        """

        def report(status: str) -> None:
            if progress is not None:
                progress(_progress_line(venue, symbol, position, len(plan), ref, status))

        nonlocal fetched, skipped_cached, inserted, skipped, listed
        logged = _ingested(conn, ref)
        if logged is not None:
            skipped_cached += 1
            listed = True
            sha, verified = logged
            status = "ya ingerido"
            if not verified:
                now_ok = _reverify(conn, ref, sha, raw_dir, http=http)
                (reverified if now_ok else unverified).append(ref.filename)
                status += ", .CHECKSUM publicado y coincide" if now_ok else ", sigue sin .CHECKSUM publicado"
            report(status)
            return True
        got = fetch_dump(ref, raw_dir, http=http)
        if got is None:
            if not listed:
                report("no listado todavia (404)")
            elif ref.kind == "monthly":
                report("faltante (404), se prueban los diarios del mes")
            else:
                report("faltante (404)")
            return False
        listed = True
        if not got.checksum_verified:
            unverified.append(ref.filename)
        try:
            parsed = parse_klines(got.path)
        except DumpFormatError:
            # Sin .CHECKSUM nada dice que ese zip sea el publicado: no queda como
            # cache para la corrida siguiente, que lo vuelve a bajar (A6).
            if not got.checksum_verified:
                got.path.unlink()
            raise
        try:
            rep = insert_candles(conn, venue, symbol, parsed.candles)
        except CandleConflict as exc:
            raise CandleConflict(f"{ref.filename}: {exc}") from exc
        _log_ingest(conn, ref, got, parsed)
        quarantined.extend(parsed.quarantined)
        fetched += 1
        inserted += rep.inserted
        skipped += rep.skipped_identical
        status = f"nuevo, {rep.inserted} velas insertadas, {rep.skipped_identical} identicas"
        if parsed.quarantined:
            status += f", {len(parsed.quarantined)} en cuarentena"
        if not got.checksum_verified:
            status += ", sin .CHECKSUM publicado"
        report(status)
        return True

    def complete_month(ref: DumpRef, position: int) -> None:
        """
        Los diarios de los dias UTC enteros del mes de `ref` (mensual ya ingerido)
        en que la serie no tiene ninguna vela. Mismo `ingest` que todo lo demas.
        """
        first = date.fromisoformat(ref.period + "-01")
        lo, hi = max(first, since), min(_next_month(first), end)
        have = days_with_candles(conn, venue, symbol, lo, hi)
        for day_ref in _month_days(ref):
            day = date.fromisoformat(day_ref.period)
            if not lo <= day < hi or day in have:
                continue
            before = fetched
            if not ingest(day_ref, position):
                missing.append(day_ref.filename)
            elif fetched > before:  # ya ingerido antes: ni se pide ni se nombra
                completed.append(day_ref.filename)

    for position, ref in enumerate(plan, start=1):
        if ingest(ref, position):
            if complete_months and ref.kind == "monthly":
                complete_month(ref, position)
            continue
        if not listed:
            continue
        if ref.kind == "daily":
            missing.append(ref.filename)
            continue
        daily_missing = [d.filename for d in _month_days(ref) if not ingest(d, position)]
        if len(daily_missing) == len(_month_days(ref)):
            missing.append(ref.filename)
        else:
            missing.extend(daily_missing)

    bounds = series_bounds(conn, venue, symbol)
    return SyncReport(
        venue=venue,
        symbol=symbol,
        fetched=fetched,
        skipped_cached=skipped_cached,
        missing_404=missing,
        inserted=inserted,
        skipped_identical=skipped,
        first_ts_ms=bounds[0] if bounds else None,
        last_ts_ms=bounds[1] if bounds else None,
        unverified=unverified,
        reverified=reverified,
        quarantined=quarantined,
        completed_days=completed,
    )


# ---------------------------------------------------------------------------
# aggTrades: solo a disco, para las mediciones de PAXG (no entran al store)
# ---------------------------------------------------------------------------


def plan_agg_trades(venue: str, symbol: str, since: date, until: date) -> list[DumpRef]:
    """
    Dumps mensuales de aggTrades para cada mes COMPLETO dentro de `[since, until)`.

    Solo mensuales, nunca diarios: un diario bajado hoy y el mensual de ese
    mes bajado cuando cierre contienen los mismos trades, y `paxg-report`
    falla ante esa superposicion. Un mes parcial (el del principio si `since`
    no es dia 1, el del final si `until` no es dia 1) no se pide.
    """
    if since > until:
        raise ValueError(f"since {since} posterior a until {until}")
    d = since if since.day == 1 else _next_month(since)
    refs: list[DumpRef] = []
    while _next_month(d) <= until:
        refs.append(DumpRef(venue, symbol, "aggTrades", None, d.strftime("%Y-%m"), "monthly"))
        d = _next_month(d)
    return refs


@dataclass(frozen=True, slots=True)
class AggTradesReport:
    venue: str
    symbol: str
    downloaded: list[str]  # zips bajados y escritos en esta corrida
    cached: int  # ya en disco y verificados contra su .CHECKSUM: el zip no se pidio
    unverified: list[str]  # Binance no publica .CHECKSUM (404): guardados sin verificar
    not_listed: int  # 404 antes del primer mes existente: el par no estaba listado
    missing_404: list[str]  # 404 despues del primer mes existente


def fetch_agg_trades(
    *,
    venue: str,
    symbol: str,
    since: date,
    until: date | None,
    raw_dir: Path,
    http: Fetcher,
    today: date,
) -> AggTradesReport:
    """
    Baja con `fetch_dump` los aggTrades mensuales de `[since, min(until, today))`
    al layout de `dump_path` (D10). No escribe en ninguna base: no hay
    ingesta, asi que no hay `ingest_log`; la idempotencia es la cache de
    `fetch_dump` (zip y `.CHECKSUM` en disco que coinciden: no va a la red).

    - 404 antes del primer mes existente: normal (`not_listed`).
    - 404 despues: `missing_404`. No se reintenta con diarios (ver
      `plan_agg_trades`); un mensual recien cerrado puede tardar unos dias en
      publicarse y aparece aca hasta entonces.
    - `ChecksumMismatch`, `FetchError` y `DumpFormatError` se propagan: los
      meses ya escritos quedan verificados en disco y la corrida siguiente
      no los vuelve a pedir.
    """
    end = today if until is None else min(until, today)
    downloaded: list[str] = []
    unverified: list[str] = []
    missing: list[str] = []
    cached = not_listed = 0
    listed = False
    for ref in plan_agg_trades(venue, symbol, since, end):
        asked: list[str] = []

        def counting(url: str, _asked: list[str] = asked) -> bytes | None:
            _asked.append(url)
            return http(url)

        got = fetch_dump(ref, raw_dir, http=counting)
        if got is None:
            if listed:
                missing.append(ref.filename)
            else:
                not_listed += 1
            continue
        listed = True
        if ref.url in asked:
            downloaded.append(ref.filename)
        else:
            cached += 1
        if not got.checksum_verified:
            unverified.append(ref.filename)
    return AggTradesReport(
        venue=venue,
        symbol=symbol,
        downloaded=downloaded,
        cached=cached,
        unverified=unverified,
        not_listed=not_listed,
        missing_404=missing,
    )


# ---------------------------------------------------------------------------
# Sincronizacion del universo
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SeriesFailure:
    """
    Una serie que fallo por un error de datos o de red suyo. La usan los tres
    `sync_*` (velas, funding y series externas).
    """

    where: str  # venue (spot, usdm_perp) o fuente externa (stooq, fred, csv)
    symbol: str
    error_type: str
    message: str


@dataclass(frozen=True, slots=True)
class UniverseSyncResult:
    reports: list[SyncReport]
    failures: list[SeriesFailure]


# Errores de datos o de red de UNA serie: hay que mirarlos a mano, pero no
# invalidan las demas. Cualquier otra excepcion (un bug, disco lleno, base
# bloqueada) se propaga y corta la corrida: seguir la esconderia.
_SERIES_ERRORS: Final = (ChecksumMismatch, DumpFormatError, CandleConflict, FetchError)


def sync_universe(
    conn: sqlite3.Connection,
    universe: Sequence[UniverseEntry],
    *,
    raw_dir: Path,
    http: Fetcher,
    today: date,
    progress: Progress | None = None,
    complete_months: bool = False,
) -> UniverseSyncResult:
    """
    `sync_symbol` por cada serie. Una serie que falla no emite reporte y queda en
    `failures`; `progress` recibe ademas una linea con el tipo de la falla (el
    mensaje va solo en `failures`, que el CLI imprime sin query string).
    `complete_months` se pasa tal cual a `sync_symbol`.
    """
    reports: list[SyncReport] = []
    failures: list[SeriesFailure] = []
    for e in universe:
        try:
            reports.append(
                sync_symbol(
                    conn,
                    venue=e.venue,
                    symbol=e.symbol,
                    since=e.since,
                    until=e.until,
                    raw_dir=raw_dir,
                    http=http,
                    today=today,
                    progress=progress,
                    complete_months=complete_months,
                )
            )
        except _SERIES_ERRORS as exc:
            failures.append(SeriesFailure(e.venue, e.symbol, type(exc).__name__, str(exc)))
            if progress is not None:
                progress(
                    f"  {e.venue} {e.symbol}: FALLA {type(exc).__name__}, serie cortada, detalle al final"
                )
    return UniverseSyncResult(reports=reports, failures=failures)
