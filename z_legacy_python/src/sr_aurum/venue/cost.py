"""
Costos por escenario, con excepcion por par (FASE_2_DISENO.md, D11, D13; F2.3, F3.6, F4.9).

El motor no fija comisiones: lee escenarios versionados en
`config/venue/costs.yaml`. Cada escenario da, por mercado, maker, taker,
activo de la comision (`fee_asset`) y slippage de las ordenes de mercado, con
fecha, fuente y lo que aproxima; y admite una excepcion por (mercado, simbolo)
que pisa maker, taker o slippage, nunca `fee_asset`, que es del mercado.

En que activo se cobra una comision es un catalogo (`FEE_ASSETS`), no una rama
por nombre: `quote` cobra siempre en quote; `received` cobra en el activo que se
recibe (base si compra, quote si vende). USD-M solo admite `quote` (D11).
Nocional minimo, cantidad minima y pasos viven en `InstrumentSpec` (F2.3).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal

import yaml

from sr_aurum.domain import money
from sr_aurum.domain.account import AssetBook
from sr_aurum.domain.money import Amount, MoneyError, Rule
from sr_aurum.domain.types import InstrumentId, Market
from sr_aurum.venue.instruments import MARKET_RULES, InstrumentSpec, SpecBook

Liquidity = Literal["maker", "taker"]
FeeAsset = Literal["quote", "received"]
_Leg = Literal["base", "quote"]


class CostError(Exception):
    """Un escenario de costos invalido, o una excepcion que no rige sobre nada."""


# ---------------------------------------------------------------------------
# Catalogos
# ---------------------------------------------------------------------------


def _leg_quote(side_sign: int) -> _Leg:
    return "quote"


def _leg_received(side_sign: int) -> _Leg:
    """Binance spot sin BNB: la comision sale de lo que se recibe (D11)."""
    return "base" if side_sign == 1 else "quote"


# fee_asset -> en que pata del fill se cobra, segun el lado de la orden.
FEE_ASSETS: Final[Mapping[str, Callable[[int], _Leg]]] = MappingProxyType(
    {"quote": _leg_quote, "received": _leg_received}
)
# fee_asset admitidos por mercado (D11: USD-M cobra siempre en el activo de margen).
ALLOWED_FEE_ASSETS: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {"spot": frozenset({"quote", "received"}), "usdm_perp": frozenset({"quote"})}
)


def _lookup(catalog: Mapping[str, object], key: object, what: str) -> object:
    try:
        return catalog[key]  # type: ignore[index]
    except (KeyError, TypeError):
        raise KeyError(f"{what} desconocido: {key!r}. Validos: {sorted(catalog)}") from None


def _side(side_sign: object) -> int:
    if type(side_sign) is not int or side_sign not in (1, -1):
        raise MoneyError(f"side_sign tiene que ser +1 (compra) o -1 (venta), llego {side_sign!r}")
    return side_sign


def _require_fee_asset_in(market: str, fee_asset: str) -> None:
    allowed = _lookup(ALLOWED_FEE_ASSETS, market, "mercado")
    if fee_asset not in allowed:  # type: ignore[operator]
        raise CostError(f"{market} no admite fee_asset {fee_asset!r}. Admitidos: {sorted(allowed)}")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------


def _amount(owner: str, name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise MoneyError(f"{owner}.{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{owner}.{name} no es finito: {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class CostModel:  # ya resuelto para UN instrumento (mercado + excepcion por par)
    maker: Amount  # fraccion del nocional
    taker: Amount
    fee_asset: FeeAsset  # D11; usdm_perp solo "quote"
    slippage_bps: Amount  # ordenes de mercado (D4.1)

    def __post_init__(self) -> None:
        for name in ("maker", "taker", "slippage_bps"):
            _amount("CostModel", name, getattr(self, name))
        if not (0 <= self.maker < 1 and 0 <= self.taker < 1):
            raise CostError(f"CostModel: tasas fuera de [0, 1): maker {self.maker}, taker {self.taker}")
        if self.slippage_bps < 0:
            raise CostError(f"CostModel: slippage negativo: {self.slippage_bps}")
        _lookup(FEE_ASSETS, self.fee_asset, "fee_asset")

    def rate(self, liquidity: Liquidity) -> Amount:
        rates = {"maker": self.maker, "taker": self.taker}
        return _lookup(rates, liquidity, "liquidity")  # type: ignore[return-value]


class CostBook:  # un escenario
    """Un escenario de costos: el valor por mercado y las excepciones por par."""

    __slots__ = ("_name", "_as_of", "_source", "_declarations", "_markets", "_overrides")

    def __init__(
        self,
        *,
        name: str,
        as_of: str,
        source: str,
        declarations: Iterable[str],
        markets: Mapping[str, CostModel],
        overrides: Mapping[InstrumentId, CostModel],
    ) -> None:
        for label, value in (("name", name), ("as_of", as_of), ("source", source)):
            if type(value) is not str or not value:
                raise CostError(f"escenario {name!r}: {label} tiene que ser texto no vacio, llego {value!r}")
        if set(markets) != set(MARKET_RULES):
            raise CostError(
                f"escenario {name!r}: tiene que dar un valor para cada mercado {sorted(MARKET_RULES)}, "
                f"llego {sorted(markets)}"
            )
        for market, model in {**markets, **{i.market: m for i, m in overrides.items()}}.items():
            if type(model) is not CostModel:
                raise TypeError(f"escenario {name!r}: se esperaba CostModel, llego {type(model).__name__}")
            _require_fee_asset_in(market, model.fee_asset)
        for instrument, model in overrides.items():
            if model.fee_asset != markets[instrument.market].fee_asset:
                raise CostError(f"escenario {name!r}: la excepcion de {instrument} no puede pisar fee_asset")
        self._name = name
        self._as_of = as_of
        self._source = source
        self._declarations = tuple(declarations)
        if any(type(d) is not str or not d for d in self._declarations):
            raise CostError(f"escenario {name!r}: cada declaracion es un texto no vacio")
        self._markets = MappingProxyType(dict(markets))
        self._overrides = MappingProxyType(dict(overrides))

    @property
    def name(self) -> str:
        return self._name

    @property
    def as_of(self) -> str:  # fecha de la tabla
        return self._as_of

    @property
    def source(self) -> str:
        return self._source

    @property
    def declarations(self) -> tuple[str, ...]:  # lo que el escenario aproxima
        return self._declarations

    def model(self, instrument: InstrumentId) -> CostModel:
        """El valor del mercado con la excepcion de ese (mercado, simbolo) encima, si la hay (D13)."""
        if instrument in self._overrides:
            return self._overrides[instrument]
        return _lookup(self._markets, instrument.market, f"mercado del escenario {self._name!r}")  # type: ignore[return-value]

    def overrides(self) -> frozenset[InstrumentId]:
        return frozenset(self._overrides)


def check_overrides(book: CostBook, specs: SpecBook) -> None:
    """
    D13: una excepcion sobre un instrumento que no esta en el SpecBook de la
    corrida es error al armar la corrida, no una fila muerta (un simbolo mal
    escrito que nunca rige). La llama quien arma la corrida.
    """
    missing = sorted(f"{i.market}:{i.symbol}" for i in book.overrides() - specs.instruments())
    if missing:
        raise CostError(
            f"escenario {book.name!r}: excepciones sobre instrumentos que no estan en el SpecBook "
            f"{specs.name!r}: {missing}"
        )


# ---------------------------------------------------------------------------
# Carga del YAML
# ---------------------------------------------------------------------------

_SCENARIO_REQUIRED: Final = frozenset({"as_of", "source", "markets"})
_SCENARIO_OPTIONAL: Final = frozenset({"declares", "overrides"})
_MODEL_KEYS: Final = frozenset({"maker", "taker", "fee_asset", "slippage_bps"})
_OVERRIDE_PATCHABLE: Final = frozenset({"maker", "taker", "slippage_bps"})


def _keys(raw: object, required: frozenset[str], optional: frozenset[str], where: str) -> dict:
    if not isinstance(raw, dict):
        raise CostError(f"{where}: se esperaba un mapa, llego {type(raw).__name__}")
    missing = required - raw.keys()
    extra = raw.keys() - required - optional
    if missing or extra:
        raise CostError(
            f"{where}: claves faltantes {sorted(missing)}, desconocidas {sorted(map(str, extra))}. "
            f"Validas: {sorted(required | optional)}"
        )
    return raw


def _rate(raw: object, where: str) -> Amount:
    if type(raw) is not str:
        raise CostError(f"{where}: un numero de dinero va entre comillas (texto decimal), llego {raw!r}")
    try:
        return money.from_text(raw)
    except MoneyError as exc:
        raise CostError(f"{where}: {exc}") from exc


def _text(raw: object, where: str) -> str:
    if type(raw) is not str or not raw:
        raise CostError(f"{where}: se esperaba texto no vacio, llego {raw!r}")
    return raw


def _model(raw: object, where: str) -> CostModel:
    raw = _keys(raw, _MODEL_KEYS, frozenset(), where)
    fee_asset = _text(raw["fee_asset"], f"{where}.fee_asset")
    _lookup(FEE_ASSETS, fee_asset, f"{where}.fee_asset")
    return CostModel(
        maker=_rate(raw["maker"], f"{where}.maker"),
        taker=_rate(raw["taker"], f"{where}.taker"),
        fee_asset=fee_asset,  # type: ignore[arg-type]
        slippage_bps=_rate(raw["slippage_bps"], f"{where}.slippage_bps"),
    )


def _scenario(name: str, raw: object, where: str) -> CostBook:
    raw = _keys(raw, _SCENARIO_REQUIRED, _SCENARIO_OPTIONAL, where)
    as_of = raw["as_of"]
    if type(as_of) is not date:  # datetime es subclase de date: se rechaza
        raise CostError(f"{where}.as_of: una fecha (AAAA-MM-DD), llego {as_of!r}")
    markets_raw = raw["markets"]
    if not isinstance(markets_raw, dict):
        raise CostError(f"{where}.markets: se esperaba un mapa")
    markets: dict[str, CostModel] = {}
    for market, body in markets_raw.items():
        _lookup(MARKET_RULES, market, f"{where}.markets: mercado")
        markets[market] = _model(body, f"{where}.markets.{market}")
    overrides: dict[InstrumentId, CostModel] = {}
    declares = raw["declares"] if "declares" in raw else []
    if not isinstance(declares, list):
        raise CostError(f"{where}.declares: se esperaba una lista")
    over_raw = raw["overrides"] if "overrides" in raw else []
    if not isinstance(over_raw, list):
        raise CostError(f"{where}.overrides: se esperaba una lista")
    for k, item in enumerate(over_raw):
        w = f"{where}.overrides[{k}]"
        if isinstance(item, dict) and "fee_asset" in item:
            raise CostError(f"{w}: una excepcion no puede pisar fee_asset, que es del mercado (D13)")
        item = _keys(item, frozenset({"market", "symbol"}), _OVERRIDE_PATCHABLE, w)
        market = _text(item["market"], f"{w}.market")
        _lookup(MARKET_RULES, market, f"{w}: mercado")
        if market not in markets:
            raise CostError(f"{w}: mercado {market!r} sin valor en el escenario")
        instrument = InstrumentId(market=market, symbol=_text(item["symbol"], f"{w}.symbol"))  # type: ignore[arg-type]
        if instrument in overrides:
            raise CostError(f"{w}: excepcion repetida para {instrument}")
        patch = {key: _rate(item[key], f"{w}.{key}") for key in _OVERRIDE_PATCHABLE & item.keys()}
        if not patch:
            raise CostError(f"{w}: una excepcion pisa al menos uno de {sorted(_OVERRIDE_PATCHABLE)}")
        overrides[instrument] = replace(markets[market], **patch)
    return CostBook(
        name=name,
        as_of=as_of.isoformat(),
        source=_text(raw["source"], f"{where}.source"),
        declarations=[_text(d, f"{where}.declares") for d in declares],
        markets=markets,
        overrides=overrides,
    )


def load_cost_scenarios(path: Path) -> dict[str, CostBook]:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CostError(f"{path}: YAML invalido: {exc}") from exc
    raw = _keys(raw, frozenset({"scenarios"}), frozenset(), str(path))
    scenarios = raw["scenarios"]
    if not isinstance(scenarios, dict) or not scenarios:
        raise CostError(f"{path}: scenarios tiene que ser un mapa no vacio")
    return {
        _text(name, f"{path}: scenarios"): _scenario(name, body, f"{path}: scenarios.{name}")
        for name, body in scenarios.items()
    }


# ---------------------------------------------------------------------------
# Comision
# ---------------------------------------------------------------------------


def commission(
    cost: CostModel,
    liquidity: Liquidity,
    quote_qty: Amount,
    fill_qty: Amount,
    side_sign: int,
    spec: InstrumentSpec,
    assets: AssetBook,
) -> tuple[str, Amount]:
    """
    (activo, monto). Spot con `received`: en base si compra (tasa x cantidad),
    en quote si vende. Rule.CHARGE a la precision del activo. Monto cero es
    valido (promo maker).
    """
    _require_fee_asset_in(spec.id.market, cost.fee_asset)
    rate = cost.rate(liquidity)
    leg = _lookup(FEE_ASSETS, cost.fee_asset, "fee_asset")(_side(side_sign))  # type: ignore[operator]
    basis = {
        "base": _amount("commission", "fill_qty", fill_qty),
        "quote": _amount("commission", "quote_qty", quote_qty),
    }
    asset = {"base": spec.base, "quote": spec.quote}[leg]
    return asset, money.quantize(rate * basis[leg], assets.precision(asset), Rule.CHARGE)


def entry_fee_rate_in_quote(cost: CostModel, side_sign: int, market: Market, liquidity: Liquidity) -> Amount:
    """El `c` de la formula de tamaño de DM4: la tasa si la comision de esa entrada se cobra en quote,
    0 si no (spot con `received` en una compra: se cobra en base)."""
    _require_fee_asset_in(market, cost.fee_asset)
    leg = _lookup(FEE_ASSETS, cost.fee_asset, "fee_asset")(_side(side_sign))  # type: ignore[operator]
    return cost.rate(liquidity) if leg == "quote" else Decimal(0)


__all__ = [
    "ALLOWED_FEE_ASSETS",
    "FEE_ASSETS",
    "CostBook",
    "CostError",
    "CostModel",
    "Liquidity",
    "check_overrides",
    "commission",
    "entry_fee_rate_in_quote",
    "load_cost_scenarios",
]
