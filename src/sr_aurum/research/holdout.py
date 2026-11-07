"""
Sello del holdout (EXPLORATORIO_DISENO.md, seccion 3; semilla de F6.3).

El corte vive en `config/research/holdout.yaml` y en ningun otro lado: no hay
valor por defecto en el codigo. Archivo ausente, mal formado o con una fecha
sin zona UTC explicita es error.

Estas funciones son la UNICA puerta de los scripts del exploratorio a
`sr_aurum.data` (invariante 8). Cada cargador sellado:

1. Valida el rango ANTES de delegar: `end_ms <= cutoff` (el fin es exclusivo,
   como en `data`). Un rango que cruza el corte, o uno entero posterior,
   levanta `HoldoutViolation` sin tocar la base.
2. Delega en el cargador de `data`, sin cambiar su semantica.
3. Afirma DESPUES sobre lo devuelto, por si el cargador cambia o tiene un bug:
   - Velas: ninguna CIERRA pasado el corte (`apertura + duracion <= cutoff`),
     en la base de 1m y en cada timeframe pedido, y en la base de 1m del OHLCV
     entero del cache (`FrameCache.exact`), de la que sale todo `exact(tf)`.
     La vela 1d del 2023-09-30 cierra el 2023-10-01T00:00Z y vale; la del
     2023-10-01, no.
   - Externas: indexadas por disponibilidad (`available_at = fecha +
     publication_lag_days`), que es el eje sobre el que `read_daily` aplica el
     rango. Ninguna barra esta disponible pasado el corte, y ninguna cierra
     pasado el corte por la fecha de la fuente (`fecha + 1 dia <= cutoff`).
   - Externas exactas (`read_daily_exact_sealed`): las mismas, y ademas cada
     barra, etiquetada por la fecha de la fuente, cierra en el corte o antes.
   - Funding: ningun evento en el corte o despues (`funding_time < cutoff`).
     Un evento es un instante, no un intervalo: el corte es exclusivo, y el del
     2023-10-01T00:00Z ya es holdout.
   Si algo de eso falla, `HoldoutViolation`, nunca un `assert` (que `-O` borra).

Las bases se abren siempre en solo lectura. Lo que no cubre: una persona con
la base abierta a mano. Para eso estan el historial de git y el
`strategy-validator`.

`research` importa `data`, nunca al reves.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Final, Literal

import pandas as pd
import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from sr_aurum.data.external import read_daily
from sr_aurum.data.funding import read_funding
from sr_aurum.data.resample import FrameCache, load_frames
from sr_aurum.data.schema import open_external_db, open_market_db
from sr_aurum.data.timeframes import BASE_TF, DAY_MS, timeframe_ms

# Ubicacion del archivo versionado. Es la ruta, no el corte: si el archivo no
# esta, `load_holdout` falla.
HOLDOUT_PATH: Final = Path(__file__).resolve().parents[3] / "config" / "research" / "holdout.yaml"

_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
_MS: Final = timedelta(milliseconds=1)

DbKind = Literal["market", "external"]


class HoldoutViolation(Exception):
    """
    Un pedido o un resultado toca el holdout. No hereda de `ValueError` a
    proposito: un `except ValueError` de un script no se la puede tragar.
    """


# ---------------------------------------------------------------------------
# holdout.yaml
# ---------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _non_blank(v: str) -> str:
    if not v.strip():
        raise ValueError("cada entrada necesita motivo")
    return v


_Reason = Annotated[str, AfterValidator(_non_blank)]


class KnownExposure(_Strict):
    """Un recorte posterior al corte que ya esta en git, con su procedencia."""

    path: str
    listed_in: Literal["sources.json", "warmup_sources.json"]
    keys: tuple[str, ...] = Field(min_length=1)
    first: date
    last: date
    reason: _Reason

    @model_validator(mode="after")
    def _range(self) -> KnownExposure:
        if self.first > self.last:
            raise ValueError(f"{self.path}: first {self.first} > last {self.last}")
        return self


class KnownExposureDoc(_Strict):
    """Exposicion en documentos o fixtures derivados; no figura en los JSON de procedencia."""

    path: str
    reason: _Reason


class Holdout(_Strict):
    cutoff: datetime
    applies_to: Literal["all"]
    known_exposure: tuple[KnownExposure, ...]
    known_exposure_docs: tuple[KnownExposureDoc, ...]

    @field_validator("cutoff", mode="before")
    @classmethod
    def _utc(cls, v: object) -> datetime:
        # PyYAML entrega `datetime` (con o sin zona) o `date`; entre comillas, `str`.
        # Un entero (epoch) o una fecha sola no son "UTC explicita": se rechazan.
        if isinstance(v, str):
            try:
                v = datetime.fromisoformat(v.strip())
            except ValueError:
                raise ValueError(f"cutoff {v!r} no es una fecha y hora ISO 8601") from None
        if not isinstance(v, datetime):
            raise ValueError(f"cutoff {v!r}: se espera fecha y hora con zona UTC explicita (sufijo Z)")
        if v.tzinfo is None or v.utcoffset() != timedelta(0):
            raise ValueError(f"cutoff {v.isoformat()}: la zona tiene que ser UTC explicita (sufijo Z)")
        return v.astimezone(UTC)

    @model_validator(mode="after")
    def _unique(self) -> Holdout:
        paths = [e.path for e in self.known_exposure] + [e.path for e in self.known_exposure_docs]
        dup_paths = sorted({p for p in paths if paths.count(p) > 1})
        if dup_paths:
            raise ValueError(f"rutas declaradas dos veces: {dup_paths}")
        keys = [(e.listed_in, k) for e in self.known_exposure for k in e.keys]
        dup_keys = sorted({k for k in keys if keys.count(k) > 1})
        if dup_keys:
            raise ValueError(f"claves declaradas dos veces: {dup_keys}")
        return self

    @property
    def cutoff_ms(self) -> int:
        return (self.cutoff - _EPOCH) // _MS


def load_holdout(path: str | Path) -> Holdout:
    """
    Carga y valida `holdout.yaml`. `FileNotFoundError` si no esta;
    `ValueError` si esta mal formado o el corte no tiene zona UTC explicita.
    """
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ValueError(f"{p}: YAML invalido: {e}") from e
    if not isinstance(raw, dict):
        raise ValueError(f"{p}: se espera un mapeo en la raiz, no {type(raw).__name__}")
    return Holdout.model_validate(raw)


# ---------------------------------------------------------------------------
# Bases selladas
# ---------------------------------------------------------------------------


class SealedDB:
    """
    Una base abierta en solo lectura, atada a un holdout. Los cargadores
    sellados solo aceptan esto: no hay forma de pasarles una conexion suelta.
    """

    __slots__ = ("_conn", "holdout", "kind", "path")

    def __init__(self, conn: sqlite3.Connection, holdout: Holdout, kind: DbKind, path: Path) -> None:
        self._conn = conn
        self.holdout = holdout
        self.kind = kind
        self.path = path

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> SealedDB:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def open_sealed(path: str | Path, *, kind: DbKind, holdout: Holdout) -> SealedDB:
    """Abre `market.db` (`kind="market"`) o `external.db` (`"external"`), siempre en solo lectura."""
    if kind == "market":
        conn = open_market_db(path, read_only=True)
    elif kind == "external":
        conn = open_external_db(path, read_only=True)
    else:
        raise ValueError(f"kind invalido: {kind!r}; se espera 'market' o 'external'")
    return SealedDB(conn, holdout, kind, Path(path))


def _require(db: SealedDB, kind: DbKind) -> None:
    if not isinstance(db, SealedDB):
        raise TypeError(f"se espera una SealedDB de open_sealed, no {type(db).__name__}")
    if db.kind != kind:
        raise ValueError(f"se espera la base {kind!r}, llego {db.kind!r} ({db.path})")


def _check_range(holdout: Holdout, what: str, start_ms: int, end_ms: int) -> None:
    cutoff = holdout.cutoff_ms
    if end_ms > cutoff:
        raise HoldoutViolation(
            f"{what}: el rango [{start_ms}, {end_ms}) toca el holdout (corte {holdout.cutoff.isoformat()}, "
            f"{cutoff} ms, exclusivo): se pide end_ms <= corte"
        )


def _max_ms(index: pd.DatetimeIndex) -> int:
    return int(index.as_unit("ms").asi8.max())


def load_frames_sealed(
    db: SealedDB,
    venue: str,
    symbol: str,
    timeframes: Iterable[str],
    start_ms: int,
    end_ms: int,
    *,
    on_gap: Literal["raise", "allow"] = "raise",
) -> FrameCache:
    """`load_frames` con el sello: ninguna vela devuelta cierra pasado el corte."""
    _require(db, "market")
    what = f"velas {venue} {symbol}"
    _check_range(db.holdout, what, start_ms, end_ms)
    timeframes = list(timeframes)
    cache = load_frames(db._conn, venue, symbol, timeframes, start_ms, end_ms, on_gap=on_gap)
    cutoff = db.holdout.cutoff_ms
    # La base de 1m primero: todo timeframe que se le pida despues al cache sale de ella.
    for tf in dict.fromkeys([BASE_TF, *timeframes]):
        _check_candles_close(what, tf, cache.get(tf), cutoff)
    # El OHLCV entero: su base de 1m, de la que sale todo `exact(tf)` que se pida
    # despues. Solo la base: agregar aca cada timeframe adelantaria un `OverflowError`
    # de volumen de un timeframe que nadie pide exacto.
    _check_candles_close(f"{what} (OHLCV entero)", BASE_TF, cache.exact(BASE_TF), cutoff)
    return cache


def _check_candles_close(what: str, tf: str, frame: pd.DataFrame, cutoff: int) -> None:
    if len(frame) == 0:
        return
    close_ms = _max_ms(frame.index) + timeframe_ms(tf)
    if close_ms > cutoff:
        raise HoldoutViolation(f"{what} {tf}: hay una vela que cierra en {close_ms} ms, pasado el corte")


def read_daily_sealed(db: SealedDB, source: str, symbol: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    """
    `read_daily` con el sello. El rango es sobre la disponibilidad (el indice
    `available_at`), igual que en `read_daily`: con `end_ms <= cutoff` solo
    entra lo que se podia conocer antes del corte, y una serie con
    `publication_lag_days = 14` pierde sus ultimos 14 dias de fuente.
    """
    _require(db, "external")
    what = f"externa {source}:{symbol}"
    _check_range(db.holdout, what, start_ms, end_ms)
    df = read_daily(db._conn, source, symbol, start_ms, end_ms)
    if len(df):
        cutoff = db.holdout.cutoff_ms
        available_ms = _max_ms(df.index)
        source_close_ms = _max_ms(pd.DatetimeIndex(df["date"])) + DAY_MS
        if available_ms > cutoff or source_close_ms > cutoff:
            raise HoldoutViolation(
                f"{what}: hay una barra disponible en {available_ms} ms o que cierra en "
                f"{source_close_ms} ms, pasado el corte"
            )
    return df


_EXACT_DAILY_COLS: Final = ("open", "high", "low", "close")


def read_daily_exact_sealed(
    db: SealedDB, source: str, symbol: str, start_ms: int, end_ms: int
) -> pd.DataFrame:
    """
    Velas diarias exactas de una serie externa de precios (el oro de Stooq),
    con el sello: la entrada de `ExactBars.from_scaled_frame(df, DAY_MS)`.

    El rango y los chequeos son los de `read_daily_sealed` (sobre la
    disponibilidad). La salida cambia de eje: cada barra es la vela del dia que
    dice la fuente, etiquetada por esa fecha (apertura, `DatetimeIndex` UTC
    `ts`) y que cierra un dia despues; OHLC `int64` en 1e-8, sin volumen.

    Levanta `ValueError`, sin inventar nada, si la serie no es de precios
    (`kind`), si le falta algun valor de OHLC (las de FRED solo traen cierre),
    o si su `publication_lag_days` no es 1: con otro lag la vela cerraria antes
    de que el dato estuviera disponible, y el motor la usaria antes de tiempo.
    """
    df = read_daily_sealed(db, source, symbol, start_ms, end_ms)
    what = f"externa exacta {source}:{symbol}"
    kind = df.attrs["kind"]
    if kind != "price":
        raise ValueError(f"{what}: kind {kind!r}; una vela de precio necesita kind 'price'")
    lag = df.attrs["publication_lag_days"]
    if lag != 1:
        raise ValueError(
            f"{what}: publication_lag_days {lag}; la vela del dia cierra un dia despues de su fecha "
            "y solo coincide con la disponibilidad con lag 1"
        )
    missing = [c for c in _EXACT_DAILY_COLS if bool(df[c].isna().any())]
    if missing:
        raise ValueError(f"{what}: faltan valores en {missing}; no se inventan")
    labels = pd.DatetimeIndex(df["date"], name="ts")
    if not (labels.is_unique and labels.is_monotonic_increasing):
        raise ValueError(f"{what}: fechas de la fuente repetidas o desordenadas")
    out = pd.DataFrame({c: df[c].to_numpy(dtype="int64") for c in _EXACT_DAILY_COLS}, index=labels)
    if len(out):
        close_ms = _max_ms(out.index) + DAY_MS
        if close_ms > db.holdout.cutoff_ms:
            raise HoldoutViolation(f"{what}: hay una vela que cierra en {close_ms} ms, pasado el corte")
    return out


def read_funding_sealed(db: SealedDB, venue: str, symbol: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    """`read_funding` con el sello: ningun evento en el corte o despues."""
    _require(db, "market")
    what = f"funding {venue} {symbol}"
    _check_range(db.holdout, what, start_ms, end_ms)
    df = read_funding(db._conn, venue, symbol, start_ms, end_ms)
    if len(df):
        last_ms = _max_ms(df.index)
        if last_ms >= db.holdout.cutoff_ms:
            raise HoldoutViolation(f"{what}: hay un evento en {last_ms} ms, en el corte o despues")
    return df
