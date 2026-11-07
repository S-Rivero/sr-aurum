"""
Specs por instrumento, cuantizacion y rechazo antes de mandar (FASE_2_DISENO.md, DM1, DM2, D24, D29).

Una spec es la de un instrumento en un tramo de vigencia (`valid_from_ms`,
`valid_to_ms`): el `SpecBook` elige la fila por fecha y una fecha sin fila es
`KeyError`, nunca un valor por defecto ni las specs neutrales (D24). Las specs
reales salen de `config/venue/instruments.yaml` (`load_spec_book`), que valida
que `tick_size x step_size` sea multiplo de la precision del quote: con eso "el
monto en quote de un fill es exacto" queda asertado (DM2). Las neutrales salen
solo de `neutral_spec_book`, explicito.

Tres definiciones que viven aca y en ningun otro lado:

- `is_unsellable`: el "polvo" (4.2). Una cantidad que al paso, a la cantidad
  minima o al nocional minimo no se puede vender.
- `flat_after_fill`: "plana" (D29, DR-B5). USD-M: cantidad cero; spot:
  `is_unsellable` al precio del fill. La usan el venue simulado (con el saldo
  total del activo, libre mas bloqueado: LA v0.5 V42) y `translate.flat_after`.
- `validate_trailing`: cuando el exchange admite un trailing (D18, D29).

Todo importe es `Decimal` y todo redondeo pasa por `domain.money` con su `Rule`.
"""

from __future__ import annotations

import calendar
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Final

import yaml

from sr_aurum.domain import money
from sr_aurum.domain.account import AssetBook, AssetSpec
from sr_aurum.domain.money import Amount, MoneyError, Rule
from sr_aurum.domain.types import Instant, InstrumentId, Market

# ---------------------------------------------------------------------------
# Errores y motivos de rechazo
# ---------------------------------------------------------------------------


class SpecError(Exception):
    """Una spec o un archivo de specs invalido. La carga falla: no se corrige en silencio."""


class ExchangeInfoError(Exception):
    """F2.7: una respuesta de `exchangeInfo` con un campo faltante o de tipo inesperado."""


class RejectReason(Enum):
    BELOW_MIN_NOTIONAL = "below_min_notional"
    BELOW_MIN_QTY = "below_min_qty"
    ABOVE_MAX_QTY = "above_max_qty"
    QTY_NOT_ON_STEP = "qty_not_on_step"
    PRICE_NOT_ON_TICK = "price_not_on_tick"
    UNKNOWN_INSTRUMENT = "unknown_instrument"
    SHORT_NOT_ALLOWED = "short_not_allowed"
    LEVERAGE_NOT_ALLOWED = "leverage_not_allowed"
    LIQUIDATION_DISTANCE = "liquidation_distance"
    INSUFFICIENT_BALANCE = "insufficient_balance"
    INSUFFICIENT_MARGIN = "insufficient_margin"
    DUPLICATE_CLIENT_ORDER_ID = "duplicate_client_order_id"
    REDUCE_ONLY_WOULD_INCREASE = "reduce_only_would_increase"
    WOULD_TRIGGER_IMMEDIATELY = "would_trigger_immediately"
    INVALID_ORDER_LIST = "invalid_order_list"
    TRAILING_OUT_OF_RANGE = "trailing_out_of_range"
    UNSUPPORTED_ORDER_TYPE = "unsupported_order_type"
    # La orden reducia una posicion que ya no existe (se liquido antes, D8), o era un
    # linked_entry de una posicion que quedo plana, de una entrada que no lleno o de una
    # proteccion adjunta rechazada al llenar (D29).
    POSITION_GONE = "position_gone"


class OrderRejected(Exception):  # noqa: N818 (nombre del contrato)
    """Rechazo ANTES de mandar (F2.6). No hereda de `ValueError` a proposito."""

    def __init__(self, reason: RejectReason, detail: str) -> None:
        if type(reason) is not RejectReason:
            raise TypeError(f"OrderRejected exige un RejectReason, llego {reason!r}")
        super().__init__(f"{reason.name}: {detail}")
        self.reason = reason


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------


def _require_amount(owner: str, name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise MoneyError(f"{owner}.{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{owner}.{name} no es finito: {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class MarginBracket:
    notional_cap: Amount  # tope de nocional del tramo (inclusive)
    mmr: Amount  # margen de mantenimiento, fraccion
    maint_amount: Amount  # `cum` de Binance
    max_leverage: int

    def __post_init__(self) -> None:
        for name in ("notional_cap", "mmr", "maint_amount"):
            _require_amount("MarginBracket", name, getattr(self, name))
        if self.notional_cap <= 0:
            raise SpecError(f"MarginBracket: notional_cap no positivo: {self.notional_cap}")
        if not Decimal(0) <= self.mmr < Decimal(1):
            raise SpecError(f"MarginBracket: mmr fuera de [0, 1): {self.mmr}")
        if self.maint_amount < 0:
            raise SpecError(f"MarginBracket: maint_amount negativo: {self.maint_amount}")
        if type(self.max_leverage) is not int or self.max_leverage < 1:
            raise SpecError(
                f"MarginBracket: max_leverage tiene que ser int >= 1, llego {self.max_leverage!r}"
            )


@dataclass(frozen=True, slots=True)
class TrailingLimits:  # D18, DM2. Fracciones del precio
    step: Amount  # 0.001 en USD-M (callbackRate de 0,1%); 0.0001 en spot (1 bps) [VERIFICAR]
    minimum: Amount
    maximum: Amount

    def __post_init__(self) -> None:
        for name in ("step", "minimum", "maximum"):
            _require_amount("TrailingLimits", name, getattr(self, name))
        if self.step <= 0 or self.minimum <= 0:
            raise SpecError(f"TrailingLimits: step y minimum positivos, llego {self.step} y {self.minimum}")
        if self.minimum > self.maximum:
            raise SpecError(f"TrailingLimits: minimum {self.minimum} > maximum {self.maximum}")
        for name in ("minimum", "maximum"):
            if not money.is_multiple(getattr(self, name), self.step):
                raise SpecError(f"TrailingLimits: {name} {getattr(self, name)} no es multiplo de {self.step}")


@dataclass(frozen=True, slots=True)
class InstrumentSpec:
    id: InstrumentId
    base: str
    quote: str
    tick_size: Amount
    step_size: Amount
    min_qty: Amount
    max_qty: Amount | None
    min_notional: Amount
    group: str  # "crypto" | "gold" | "synthetic" (F4.6); el catalogo lo valida la corrida
    brackets: tuple[MarginBracket, ...]  # vacio en spot
    trailing: TrailingLimits | None  # None: el instrumento no admite trailing
    valid_from_ms: Instant
    valid_to_ms: Instant | None  # exclusivo
    source: str  # "snapshot:<archivo>" | "manual:<fuente> <fecha>" | "neutral"

    def __post_init__(self) -> None:
        owner = f"InstrumentSpec {self.id}"
        if type(self.id) is not InstrumentId:
            raise TypeError(f"InstrumentSpec.id tiene que ser InstrumentId, llego {self.id!r}")
        rules = _market_rules(self.id.market)  # mercado desconocido: KeyError con los validos
        for name in ("base", "quote", "group", "source"):
            value = getattr(self, name)
            if type(value) is not str or not value:
                raise SpecError(f"{owner}: {name} tiene que ser texto no vacio, llego {value!r}")
        for name in ("tick_size", "step_size", "min_qty", "min_notional"):
            _require_amount(owner, name, getattr(self, name))
        if self.tick_size <= 0 or self.step_size <= 0:
            raise SpecError(
                f"{owner}: tick_size y step_size positivos, llego {self.tick_size}, {self.step_size}"
            )
        if self.min_qty < 0 or self.min_notional < 0:
            raise SpecError(f"{owner}: min_qty y min_notional no negativos")
        if self.max_qty is not None:
            _require_amount(owner, "max_qty", self.max_qty)
            if self.max_qty < self.min_qty or self.max_qty <= 0:
                raise SpecError(f"{owner}: max_qty {self.max_qty} invalido (min_qty {self.min_qty})")
        if type(self.brackets) is not tuple or any(type(b) is not MarginBracket for b in self.brackets):
            raise SpecError(f"{owner}: brackets tiene que ser una tupla de MarginBracket")
        caps = [b.notional_cap for b in self.brackets]
        if any(a >= b for a, b in zip(caps, caps[1:], strict=False)):
            raise SpecError(f"{owner}: los tramos de margen tienen que ser crecientes, llego {caps}")
        if self.brackets and not rules.has_brackets:
            raise SpecError(f"{owner}: {self.id.market} no tiene tramos de margen")
        if self.trailing is not None and type(self.trailing) is not TrailingLimits:
            raise SpecError(f"{owner}: trailing tiene que ser TrailingLimits o None")
        if type(self.valid_from_ms) is not int:
            raise SpecError(f"{owner}: valid_from_ms tiene que ser int, llego {self.valid_from_ms!r}")
        if self.valid_to_ms is not None:
            if type(self.valid_to_ms) is not int or self.valid_to_ms <= self.valid_from_ms:
                raise SpecError(f"{owner}: valid_to_ms {self.valid_to_ms!r} no es posterior a valid_from_ms")

    def covers(self, at: Instant) -> bool:
        return self.valid_from_ms <= at and (self.valid_to_ms is None or at < self.valid_to_ms)


# ---------------------------------------------------------------------------
# Lo que depende del mercado: un catalogo, no una rama por nombre
# ---------------------------------------------------------------------------


def _flat_usdm(spec: InstrumentSpec, remaining_qty: Amount, fill_price: Amount) -> bool:
    return remaining_qty == 0


def _flat_spot(spec: InstrumentSpec, remaining_qty: Amount, fill_price: Amount) -> bool:
    return is_unsellable(spec, remaining_qty, fill_price)


def _trailing_from_spot_filter(filters: Mapping[str, Mapping[str, object]], where: str) -> TrailingLimits:
    """Filtro `TRAILING_DELTA` de spot, en puntos basicos. Un solo `trail_distance` sirve arriba y abajo:
    el rango es la interseccion de los dos."""
    f = _filter(filters, "TRAILING_DELTA", where)
    above = (_info_int(f, "minTrailingAboveDelta", where), _info_int(f, "maxTrailingAboveDelta", where))
    below = (_info_int(f, "minTrailingBelowDelta", where), _info_int(f, "maxTrailingBelowDelta", where))
    lo, hi = max(above[0], below[0]), min(above[1], below[1])
    try:
        return TrailingLimits(
            step=money.from_scaled(1, -4),
            minimum=money.from_scaled(lo, -4),
            maximum=money.from_scaled(hi, -4),
        )
    except (SpecError, MoneyError) as exc:
        raise ExchangeInfoError(f"{where}: TRAILING_DELTA invalido: {exc}") from exc


def _no_trailing_in_exchange_info(filters: Mapping[str, Mapping[str, object]], where: str) -> None:
    """`exchangeInfo` de USD-M no trae los limites de `callbackRate`: la spec parseada queda sin trailing
    y la fila del YAML lleva los suyos (DM2)."""
    return None


@dataclass(frozen=True, slots=True)
class _MarketRules:
    has_brackets: bool  # USD-M tiene tramos de margen; spot no
    flat: Callable[[InstrumentSpec, Amount, Amount], bool]  # flat_after_fill
    notional_filter: tuple[str, str]  # (filterType, campo) del nocional minimo en exchangeInfo
    contract_type: str | None  # contractType exigido en exchangeInfo; None: el campo no existe
    trailing_from_exchange_info: Callable[[Mapping[str, Mapping[str, object]], str], TrailingLimits | None]


MARKET_RULES: Final[Mapping[str, _MarketRules]] = MappingProxyType(
    {
        "spot": _MarketRules(
            has_brackets=False,
            flat=_flat_spot,
            notional_filter=("NOTIONAL", "minNotional"),
            contract_type=None,
            trailing_from_exchange_info=_trailing_from_spot_filter,
        ),
        "usdm_perp": _MarketRules(
            has_brackets=True,
            flat=_flat_usdm,
            notional_filter=("MIN_NOTIONAL", "notional"),
            contract_type="PERPETUAL",
            trailing_from_exchange_info=_no_trailing_in_exchange_info,
        ),
    }
)


def _market_rules(market: str) -> _MarketRules:
    try:
        return MARKET_RULES[market]
    except KeyError:
        raise KeyError(f"mercado desconocido: {market!r}. Validos: {sorted(MARKET_RULES)}") from None


# ---------------------------------------------------------------------------
# SpecBook
# ---------------------------------------------------------------------------


class SpecBook:
    """Specs por instrumento y fecha, con las precisiones por activo. Sin valores por defecto."""

    __slots__ = ("_rows", "_assets", "_name", "_declarations")

    def __init__(
        self,
        specs: Iterable[InstrumentSpec],
        assets: AssetBook,
        *,
        name: str,
        declarations: Iterable[str],
    ) -> None:
        if type(assets) is not AssetBook:
            raise TypeError(f"SpecBook recibe un AssetBook, llego {type(assets).__name__}")
        if type(name) is not str or not name:
            raise SpecError("SpecBook sin nombre")
        rows: dict[InstrumentId, list[InstrumentSpec]] = {}
        for spec in specs:
            if type(spec) is not InstrumentSpec:
                raise TypeError(f"SpecBook recibe InstrumentSpec, llego {type(spec).__name__}")
            rows.setdefault(spec.id, []).append(spec)
        if not rows:
            raise SpecError(f"SpecBook {name!r} sin instrumentos")
        known = assets.assets()
        for instrument, group in rows.items():
            group.sort(key=lambda s: s.valid_from_ms)
            first = group[0]
            for spec in group:
                for asset in (spec.base, spec.quote):
                    if asset not in known:
                        raise SpecError(
                            f"{instrument}: activo {asset!r} sin precision. Conocidos: {sorted(known)}"
                        )
                if (spec.base, spec.quote, spec.group) != (first.base, first.quote, first.group):
                    raise SpecError(
                        f"{instrument}: base, quote y group tienen que ser los mismos en todas sus filas"
                    )
            for prev, nxt in zip(group, group[1:], strict=False):
                if prev.valid_to_ms is None or prev.valid_to_ms > nxt.valid_from_ms:
                    raise SpecError(
                        f"{instrument}: filas solapadas ({prev.valid_from_ms}..{prev.valid_to_ms} "
                        f"y desde {nxt.valid_from_ms})"
                    )
                if prev.valid_to_ms < nxt.valid_from_ms:
                    raise SpecError(
                        f"{instrument}: hueco entre filas ({prev.valid_to_ms} a {nxt.valid_from_ms}): "
                        "una fecha sin spec no cae en un valor por defecto"
                    )
        self._rows = {k: tuple(v) for k, v in rows.items()}
        self._assets = assets
        self._name = name
        self._declarations = tuple(declarations)
        if any(type(d) is not str or not d for d in self._declarations):
            raise SpecError("SpecBook: cada declaracion es un texto no vacio")

    def spec(self, instrument: InstrumentId, at: Instant) -> InstrumentSpec:
        """La fila vigente en `at`. KeyError si el instrumento no esta o si no hay fila en esa fecha."""
        try:
            rows = self._rows[instrument]
        except KeyError:
            known = sorted(f"{i.market}:{i.symbol}" for i in self._rows)
            raise KeyError(
                f"instrumento sin spec en {self._name!r}: {instrument}. Conocidos: {known}"
            ) from None
        for row in rows:
            if row.covers(at):
                return row
        spans = [(r.valid_from_ms, r.valid_to_ms) for r in rows]
        raise KeyError(f"{instrument} sin spec vigente en {at} (filas: {spans})")

    @property
    def assets(self) -> AssetBook:
        return self._assets

    def instruments(self) -> frozenset[InstrumentId]:
        return frozenset(self._rows)

    @property
    def name(self) -> str:
        return self._name

    @property
    def declarations(self) -> tuple[str, ...]:
        return self._declarations


# ---------------------------------------------------------------------------
# Carga del YAML (specs reales)
# ---------------------------------------------------------------------------

_SOURCE_PREFIXES: Final = ("snapshot:", "manual:")
_ROW_REQUIRED: Final = frozenset(
    {
        "id",
        "base",
        "quote",
        "group",
        "tick_size",
        "step_size",
        "min_qty",
        "min_notional",
        "valid_from",
        "source",
    }
)
_ROW_OPTIONAL: Final = frozenset({"max_qty", "trailing", "valid_to", "brackets", "brackets_source"})
_BRACKET_KEYS: Final = frozenset({"notional_cap", "mmr", "maint_amount", "max_leverage"})
_TRAILING_KEYS: Final = frozenset({"step", "minimum", "maximum"})
UNASSIGNED_GROUP: Final[str] = "sin_asignar"  # el grupo de una spec parseada de exchangeInfo, que no lo trae


def _keys(raw: object, required: frozenset[str], optional: frozenset[str], where: str) -> dict:
    if not isinstance(raw, dict):
        raise SpecError(f"{where}: se esperaba un mapa, llego {type(raw).__name__}")
    missing = required - raw.keys()
    extra = raw.keys() - required - optional
    if missing or extra:
        raise SpecError(
            f"{where}: claves faltantes {sorted(missing)}, desconocidas {sorted(map(str, extra))}. "
            f"Validas: {sorted(required | optional)}"
        )
    return raw


def _yaml_amount(raw: object, where: str) -> Amount:
    if type(raw) is not str:
        raise SpecError(f"{where}: un numero de dinero va entre comillas (texto decimal), llego {raw!r}")
    try:
        return money.from_text(raw)
    except MoneyError as exc:
        raise SpecError(f"{where}: {exc}") from exc


def _yaml_text(raw: object, where: str) -> str:
    if type(raw) is not str or not raw:
        raise SpecError(f"{where}: se esperaba texto no vacio, llego {raw!r}")
    return raw


def _yaml_instant(raw: object, where: str) -> Instant:
    """Una fecha YAML con zona UTC explicita (`2019-09-08T00:00:00Z`) -> milisegundos, sin pasar por float."""
    if type(raw) is not datetime or raw.tzinfo is None or raw.utcoffset() != timedelta(0):
        raise SpecError(
            f"{where}: se espera una fecha y hora con zona UTC explicita (sufijo Z), llego {raw!r}"
        )
    if raw.microsecond:
        raise SpecError(f"{where}: la fecha tiene fracciones de segundo: {raw!r}")
    return calendar.timegm(raw.utctimetuple()) * 1000


def _yaml_id(raw: object, where: str) -> InstrumentId:
    raw = _keys(raw, frozenset({"market", "symbol"}), frozenset(), f"{where}.id")
    market = _yaml_text(raw["market"], f"{where}.id.market")
    _market_rules(market)
    return InstrumentId(market=market, symbol=_yaml_text(raw["symbol"], f"{where}.id.symbol"))


def _yaml_row(raw: object, where: str) -> InstrumentSpec:
    raw = _keys(raw, _ROW_REQUIRED, _ROW_OPTIONAL, where)
    instrument = _yaml_id(raw["id"], where)
    where = f"{where} ({instrument.market}:{instrument.symbol})"
    source = _yaml_text(raw["source"], f"{where}.source")
    if not source.startswith(_SOURCE_PREFIXES):
        raise SpecError(f"{where}.source: tiene que empezar con {_SOURCE_PREFIXES}, llego {source!r}")
    group = _yaml_text(raw["group"], f"{where}.group")
    if group == UNASSIGNED_GROUP:
        raise SpecError(f"{where}.group: {UNASSIGNED_GROUP!r} es el grupo de una spec parseada; asignar uno")
    brackets: tuple[MarginBracket, ...] = ()
    if "brackets" in raw:
        if "brackets_source" not in raw:
            raise SpecError(f"{where}: brackets sin brackets_source")
        source_b = _yaml_text(raw["brackets_source"], f"{where}.brackets_source")
        if not source_b.startswith(_SOURCE_PREFIXES):
            raise SpecError(f"{where}.brackets_source: tiene que empezar con {_SOURCE_PREFIXES}")
        if not isinstance(raw["brackets"], list) or not raw["brackets"]:
            raise SpecError(f"{where}.brackets: lista no vacia")
        items = []
        for k, b in enumerate(raw["brackets"]):
            w = f"{where}.brackets[{k}]"
            b = _keys(b, _BRACKET_KEYS, frozenset(), w)
            lev = b["max_leverage"]
            if type(lev) is not int:
                raise SpecError(f"{w}.max_leverage: entero, llego {lev!r}")
            items.append(
                MarginBracket(
                    notional_cap=_yaml_amount(b["notional_cap"], f"{w}.notional_cap"),
                    mmr=_yaml_amount(b["mmr"], f"{w}.mmr"),
                    maint_amount=_yaml_amount(b["maint_amount"], f"{w}.maint_amount"),
                    max_leverage=lev,
                )
            )
        brackets = tuple(items)
        if any(b.mmr <= 0 for b in brackets):
            raise SpecError(
                f"{where}.brackets: mmr positivo en specs reales (mmr 0 es solo de las neutrales)"
            )
    elif "brackets_source" in raw:
        raise SpecError(f"{where}: brackets_source sin brackets")
    trailing = None
    if "trailing" in raw:
        t = _keys(raw["trailing"], _TRAILING_KEYS, frozenset(), f"{where}.trailing")
        trailing = TrailingLimits(
            step=_yaml_amount(t["step"], f"{where}.trailing.step"),
            minimum=_yaml_amount(t["minimum"], f"{where}.trailing.minimum"),
            maximum=_yaml_amount(t["maximum"], f"{where}.trailing.maximum"),
        )
    spec = InstrumentSpec(
        id=instrument,
        base=_yaml_text(raw["base"], f"{where}.base"),
        quote=_yaml_text(raw["quote"], f"{where}.quote"),
        tick_size=_yaml_amount(raw["tick_size"], f"{where}.tick_size"),
        step_size=_yaml_amount(raw["step_size"], f"{where}.step_size"),
        min_qty=_yaml_amount(raw["min_qty"], f"{where}.min_qty"),
        max_qty=_yaml_amount(raw["max_qty"], f"{where}.max_qty") if "max_qty" in raw else None,
        min_notional=_yaml_amount(raw["min_notional"], f"{where}.min_notional"),
        group=group,
        brackets=brackets,
        trailing=trailing,
        valid_from_ms=_yaml_instant(raw["valid_from"], f"{where}.valid_from"),
        valid_to_ms=_yaml_instant(raw["valid_to"], f"{where}.valid_to") if "valid_to" in raw else None,
        source=source,
    )
    if spec.min_notional <= 0:
        raise SpecError(f"{where}: min_notional positivo en specs reales, llego {spec.min_notional}")
    if _market_rules(instrument.market).has_brackets and not spec.brackets:
        raise SpecError(f"{where}: {instrument.market} exige tramos de margen (brackets)")
    return spec


def _read_yaml(path: Path) -> object:
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SpecError(f"{path}: YAML invalido: {exc}") from exc


def load_asset_book(assets_yaml: Path) -> AssetBook:
    raw = _keys(_read_yaml(assets_yaml), frozenset({"assets"}), frozenset(), str(assets_yaml))
    if not isinstance(raw["assets"], dict) or not raw["assets"]:
        raise SpecError(f"{assets_yaml}: assets tiene que ser un mapa no vacio")
    specs = []
    for asset, body in raw["assets"].items():
        where = f"{assets_yaml}: assets.{asset}"
        body = _keys(body, frozenset({"precision"}), frozenset(), where)
        try:
            specs.append(
                AssetSpec(asset=_yaml_text(asset, where), precision=_yaml_amount(body["precision"], where))
            )
        except MoneyError as exc:
            raise SpecError(f"{where}: {exc}") from exc
    return AssetBook(specs)


def load_spec_book(instruments_yaml: Path, assets_yaml: Path) -> SpecBook:
    """
    Valida tramos sin solape ni hueco, positivos, brackets crecientes, y que
    tick_size x step_size sea multiplo de la precision del quote. SpecError si no.
    """
    assets = load_asset_book(assets_yaml)
    where = str(instruments_yaml)
    raw = _keys(
        _read_yaml(instruments_yaml), frozenset({"name", "declares", "instruments"}), frozenset(), where
    )
    if not isinstance(raw["instruments"], list) or not raw["instruments"]:
        raise SpecError(f"{where}: instruments tiene que ser una lista no vacia")
    if not isinstance(raw["declares"], list) or not raw["declares"]:
        raise SpecError(f"{where}: declares tiene que ser una lista no vacia (lo que estas specs aproximan)")
    specs = [_yaml_row(row, f"{where}: instruments[{k}]") for k, row in enumerate(raw["instruments"])]
    for spec in specs:
        try:
            quote_precision = assets.precision(spec.quote)
        except KeyError as exc:
            raise SpecError(f"{spec.id}: {exc}") from exc
        if not money.is_multiple(spec.tick_size * spec.step_size, quote_precision):
            raise SpecError(
                f"{spec.id}: tick_size x step_size = {spec.tick_size * spec.step_size} no es multiplo "
                f"de la precision de {spec.quote} ({quote_precision}): el monto en quote de un fill "
                "no seria exacto (DM2)"
            )
    return SpecBook(
        specs,
        assets,
        name=_yaml_text(raw["name"], f"{where}: name"),
        declarations=[_yaml_text(d, f"{where}: declares") for d in raw["declares"]],
    )


# ---------------------------------------------------------------------------
# Specs neutrales (D24)
# ---------------------------------------------------------------------------

NEUTRAL_STEP: Final[Amount] = Decimal("0.00000001")
NEUTRAL_NOTIONAL_CAP: Final[Amount] = Decimal("1000000000000000000")  # un tramo que no muerde
NEUTRAL_MAX_LEVERAGE: Final[int] = 1000  # un tope que no muerde
# Toda la historia, tambien la anterior a 1970 (series externas de oro largo).
NEUTRAL_VALID_FROM_MS: Final[Instant] = -(2**63)
NEUTRAL_SOURCE: Final[str] = "neutral"
NEUTRAL_DECLARATION: Final[str] = (
    "specs neutrales (D24): tick y paso 1e-8, sin nocional minimo, un tramo con mmr 0, "
    "precision 1e-8 para todo activo, sin trailing"
)


def neutral_spec_book(instruments: Iterable[tuple[InstrumentId, str, str, str]]) -> SpecBook:
    """(id, base, quote, group) -> SpecBook neutral (D24). Nunca es un respaldo de una spec real faltante."""
    specs = []
    assets: set[str] = set()
    for instrument, base, quote, group in instruments:
        brackets = (
            (
                MarginBracket(
                    notional_cap=NEUTRAL_NOTIONAL_CAP,
                    mmr=Decimal(0),
                    maint_amount=Decimal(0),
                    max_leverage=NEUTRAL_MAX_LEVERAGE,
                ),
            )
            if _market_rules(instrument.market).has_brackets
            else ()
        )
        specs.append(
            InstrumentSpec(
                id=instrument,
                base=base,
                quote=quote,
                tick_size=NEUTRAL_STEP,
                step_size=NEUTRAL_STEP,
                min_qty=NEUTRAL_STEP,
                max_qty=None,
                min_notional=Decimal(0),
                group=group,
                brackets=brackets,
                trailing=None,
                valid_from_ms=NEUTRAL_VALID_FROM_MS,
                valid_to_ms=None,
                source=NEUTRAL_SOURCE,
            )
        )
        assets.update((base, quote))
    book_assets = AssetBook(AssetSpec(asset=a, precision=NEUTRAL_STEP) for a in sorted(assets))
    return SpecBook(specs, book_assets, name=NEUTRAL_SOURCE, declarations=[NEUTRAL_DECLARATION])


# ---------------------------------------------------------------------------
# exchangeInfo (F2.7)
# ---------------------------------------------------------------------------


def _info_field(obj: Mapping[str, object], key: str, kind: type, where: str) -> object:
    if key not in obj:
        raise ExchangeInfoError(f"{where}: falta el campo {key!r}")
    value = obj[key]
    if type(value) is not kind:
        raise ExchangeInfoError(
            f"{where}.{key}: se esperaba {kind.__name__}, llego {type(value).__name__}: {value!r}"
        )
    return value


def _info_int(obj: Mapping[str, object], key: str, where: str) -> int:
    return _info_field(obj, key, int, where)  # type: ignore[return-value]


def _info_text(obj: Mapping[str, object], key: str, where: str) -> str:
    value = _info_field(obj, key, str, where)
    if not value:
        raise ExchangeInfoError(f"{where}.{key}: texto vacio")
    return value  # type: ignore[return-value]


def _info_amount(obj: Mapping[str, object], key: str, where: str) -> Amount:
    text = _info_field(obj, key, str, where)
    try:
        return money.from_text(text)  # type: ignore[arg-type]
    except MoneyError as exc:
        raise ExchangeInfoError(f"{where}.{key}: {exc}") from exc


def _filter(filters: Mapping[str, Mapping[str, object]], kind: str, where: str) -> Mapping[str, object]:
    if kind not in filters:
        raise ExchangeInfoError(f"{where}: falta el filtro {kind}. Presentes: {sorted(filters)}")
    return filters[kind]


def parse_exchange_info(payload: bytes, market: Market, *, source: str) -> list[InstrumentSpec]:
    """
    F2.7: campo faltante o de tipo inesperado -> ExchangeInfoError. Nunca un default cero.

    Lo que `exchangeInfo` no trae queda declarado en la spec parseada: sin
    tramos de margen (vienen de `leverageBracket`, DM2), grupo
    `UNASSIGNED_GROUP`, sin trailing en USD-M (`callbackRate` no esta en la
    respuesta), y vigencia desde `serverTime` de la foto, sin fin.
    """
    rules = _market_rules(market)
    if type(source) is not str or not source:
        raise ExchangeInfoError("parse_exchange_info sin source")
    if type(payload) is not bytes or not payload.strip():
        raise ExchangeInfoError("respuesta de exchangeInfo vacia")
    try:
        body = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ExchangeInfoError(f"exchangeInfo no es JSON: {exc}") from exc
    if not isinstance(body, dict):
        raise ExchangeInfoError(f"exchangeInfo: se esperaba un objeto, llego {type(body).__name__}")
    server_time = _info_int(body, "serverTime", "exchangeInfo")
    symbols = _info_field(body, "symbols", list, "exchangeInfo")
    if not symbols:
        raise ExchangeInfoError("exchangeInfo sin simbolos")
    specs = []
    for k, sym in enumerate(symbols):  # type: ignore[arg-type]
        where = f"exchangeInfo.symbols[{k}]"
        if not isinstance(sym, dict):
            raise ExchangeInfoError(f"{where}: se esperaba un objeto")
        symbol = _info_text(sym, "symbol", where)
        where = f"{where} ({symbol})"
        if rules.contract_type is not None:
            contract = _info_text(sym, "contractType", where)
            if contract != rules.contract_type:
                raise ExchangeInfoError(
                    f"{where}: contractType {contract!r}, {market} exige {rules.contract_type!r}"
                )
        raw_filters = _info_field(sym, "filters", list, where)
        filters: dict[str, Mapping[str, object]] = {}
        for f in raw_filters:  # type: ignore[attr-defined]
            if not isinstance(f, dict):
                raise ExchangeInfoError(f"{where}: un filtro no es un objeto")
            kind = _info_text(f, "filterType", where)
            if kind in filters:
                raise ExchangeInfoError(f"{where}: filtro {kind} repetido")
            filters[kind] = f
        price_f = _filter(filters, "PRICE_FILTER", where)
        lot_f = _filter(filters, "LOT_SIZE", where)
        notional_kind, notional_key = rules.notional_filter
        notional_f = _filter(filters, notional_kind, where)
        try:
            spec = InstrumentSpec(
                id=InstrumentId(market=market, symbol=symbol),
                base=_info_text(sym, "baseAsset", where),
                quote=_info_text(sym, "quoteAsset", where),
                tick_size=_info_amount(price_f, "tickSize", f"{where}.PRICE_FILTER"),
                step_size=_info_amount(lot_f, "stepSize", f"{where}.LOT_SIZE"),
                min_qty=_info_amount(lot_f, "minQty", f"{where}.LOT_SIZE"),
                max_qty=_info_amount(lot_f, "maxQty", f"{where}.LOT_SIZE"),
                min_notional=_info_amount(notional_f, notional_key, f"{where}.{notional_kind}"),
                group=UNASSIGNED_GROUP,
                brackets=(),
                trailing=rules.trailing_from_exchange_info(filters, where),
                valid_from_ms=server_time,
                valid_to_ms=None,
                source=source,
            )
        except (SpecError, MoneyError) as exc:
            raise ExchangeInfoError(f"{where}: {exc}") from exc
        specs.append(spec)
    return specs


# ---------------------------------------------------------------------------
# Cuantizacion y validacion de una orden (F2.5, F2.6)
# ---------------------------------------------------------------------------


def quantize_qty(spec: InstrumentSpec, qty: Amount) -> Amount:
    """Cantidad de una orden: hacia abajo, al paso (DM1, fila 1; Rule.QTY). Nunca mas de lo pedido."""
    return money.quantize(qty, spec.step_size, Rule.QTY)


def quantize_price(spec: InstrumentSpec, price: Amount, rule: Rule, sign: int) -> Amount:
    """Un precio al tick con la regla con signo que nombra quien llama (DM1, filas 9 a 12 y 15)."""
    return money.quantize(price, spec.tick_size, rule, sign=sign)


def validate_order(spec: InstrumentSpec, qty: Amount, reference_price: Amount) -> None:
    """Rechaza ANTES de mandar lo que el exchange rechazaria (F2.6). Levanta OrderRejected."""
    where = f"{spec.id.market}:{spec.id.symbol}"
    _require_amount("validate_order", "qty", qty)
    _require_amount("validate_order", "reference_price", reference_price)
    if reference_price <= 0:
        raise MoneyError(f"{where}: precio de referencia no positivo: {reference_price}")
    if qty <= 0 or qty < spec.min_qty:
        raise OrderRejected(
            RejectReason.BELOW_MIN_QTY, f"{where}: cantidad {qty} bajo el minimo {spec.min_qty}"
        )
    if not money.is_multiple(qty, spec.step_size):
        raise OrderRejected(
            RejectReason.QTY_NOT_ON_STEP, f"{where}: cantidad {qty} fuera del paso {spec.step_size}"
        )
    if not money.is_multiple(reference_price, spec.tick_size):
        raise OrderRejected(
            RejectReason.PRICE_NOT_ON_TICK,
            f"{where}: precio {reference_price} fuera del tick {spec.tick_size}",
        )
    if spec.max_qty is not None and qty > spec.max_qty:
        raise OrderRejected(
            RejectReason.ABOVE_MAX_QTY, f"{where}: cantidad {qty} sobre el maximo {spec.max_qty}"
        )
    if qty * reference_price < spec.min_notional:
        raise OrderRejected(
            RejectReason.BELOW_MIN_NOTIONAL,
            f"{where}: nocional {qty * reference_price} bajo el minimo {spec.min_notional}",
        )


def validate_trailing(spec: InstrumentSpec, distance: Amount) -> None:
    """
    La unica copia de "cuando se puede poner un trailing" segun el exchange: el
    instrumento lo admite y la distancia esta en su grilla y en su rango.
    TRAILING_OUT_OF_RANGE o UNSUPPORTED_ORDER_TYPE. La llaman validate_run y el
    venue. Que la serie de resolucion sea de 1 minuto es una limitacion del
    simulador: la verifican validate_data y SimulatedVenue (D7).
    """
    where = f"{spec.id.market}:{spec.id.symbol}"
    _require_amount("validate_trailing", "distance", distance)
    limits = spec.trailing
    if limits is None:
        raise OrderRejected(
            RejectReason.UNSUPPORTED_ORDER_TYPE, f"{where}: el instrumento no admite trailing"
        )
    if not money.is_multiple(distance, limits.step):
        raise OrderRejected(
            RejectReason.TRAILING_OUT_OF_RANGE,
            f"{where}: distancia {distance} fuera de la grilla {limits.step}",
        )
    if not limits.minimum <= distance <= limits.maximum:
        raise OrderRejected(
            RejectReason.TRAILING_OUT_OF_RANGE,
            f"{where}: distancia {distance} fuera de [{limits.minimum}, {limits.maximum}]",
        )


# ---------------------------------------------------------------------------
# Polvo y "plana": una sola definicion de cada una
# ---------------------------------------------------------------------------


def is_unsellable(spec: InstrumentSpec, qty: Amount, reference_price: Amount) -> bool:
    """
    ¿Esa cantidad no se puede vender al precio dado? Bajo el paso, bajo la
    cantidad minima o bajo el nocional minimo. Pura. Es la unica definicion de
    "polvo"; la usa flat_after_fill.
    """
    _require_amount("is_unsellable", "reference_price", reference_price)
    sellable = quantize_qty(spec, qty)  # MoneyError con una cantidad negativa: un saldo no lo es
    return sellable == 0 or sellable < spec.min_qty or sellable * reference_price < spec.min_notional


def flat_after_fill(spec: InstrumentSpec, remaining_qty: Amount, fill_price: Amount) -> bool:
    """
    ¿La posicion queda plana despues de un fill que la deja con `remaining_qty`?
    USD-M: si y solo si es cero. Spot: is_unsellable(spec, remaining_qty,
    fill_price). Pura. Es la unica definicion de "plana": la usan el venue
    simulado (linked_entries, D29) con su saldo total del activo (libre mas
    bloqueado, en spot), y translate.flat_after con la posicion del libro; las
    dos cantidades son la misma porque libro y venue se comparan en cada vela (D26).
    """
    _require_amount("flat_after_fill", "remaining_qty", remaining_qty)
    _require_amount("flat_after_fill", "fill_price", fill_price)
    return _market_rules(spec.id.market).flat(spec, remaining_qty, fill_price)
