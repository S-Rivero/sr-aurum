"""
Config de una estrategia de cartera (`kind: portfolio`; DM3, FM.4, FM.5, D34).

Una cartera es tener activos mucho tiempo, con rebalanceo: opera **solo en
spot** (decidido por Santi), y lo cierra el tipo (`market: Literal["spot"]`).
No tiene `sizing` (DM4): sus cantidades salen del rebalanceo autofinanciado
del riesgo. Las condiciones (el filtro `when` de un activo, el disparador de
un tramo de la reserva) son arboles de reglas (`RuleNode`), los mismos de las
estrategias de señales.

Los nombres de `rebalance.every`, `fires` y `on_deposit` casan con los
catalogos de `engine/portfolio.py` (`CALENDARS`, `FIRING_POLICIES`).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sr_aurum.config.schema import PositiveDecimal, RuleNode


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PortfolioWeightSpec(_Strict):
    """El peso de un activo y, si quiere, la condicion que lo prende (C6); si es falsa, su peso va a caja."""

    weight: PositiveDecimal
    when: RuleNode | None = None


class RebalanceSpec(_Strict):
    """
    Cuando rebalancea (D34). `every` es un calendario por la etiqueta de la
    vela base que cierra; `max_buy_retries`, cuantas veces se reintenta una
    compra que no entro, una por vela.
    """

    every: Literal["month", "quarter", "never"]
    also_on_filter_change: bool = False
    max_buy_retries: int = Field(default=3, ge=0)


class EveryDaysSpec(_Strict):
    """Politica de disparo de un tramo: puede volver a dispararse cada `every_days` dias."""

    every_days: int = Field(ge=1)


class ReserveTrancheSpec(_Strict):
    """Un tramo de la reserva: compra `fraction_of_reserve` de ella en `symbol` cuando `trigger` se prende."""

    name: str
    symbol: str
    fraction_of_reserve: PositiveDecimal
    trigger: RuleNode
    fires: Literal["once_per_rebalance"] | EveryDaysSpec

    @field_validator("fraction_of_reserve")
    @classmethod
    def _at_most_whole(cls, v: Decimal) -> Decimal:
        if v > 1:
            raise ValueError(f"fraction_of_reserve {v} pasa de 1: un tramo no compra mas que la reserva.")
        return v


class ReserveSpec(_Strict):
    """La reserva en caja (`fraction` del equity de la cartera) y sus tramos."""

    fraction: PositiveDecimal
    tranches: list[ReserveTrancheSpec]

    @model_validator(mode="after")
    def _check(self) -> ReserveSpec:
        if not self.fraction < 1:
            raise ValueError(f"reserve.fraction {self.fraction} tiene que ser menor que 1.")
        if not self.tranches:
            raise ValueError("reserve sin 'tranches': una reserva que nada gasta es un peso a caja.")
        names = [t.name for t in self.tranches]
        repeated = sorted({n for n in names if names.count(n) > 1})
        if repeated:
            raise ValueError(f"reserve: tramos con nombre repetido {repeated}.")
        return self


class PortfolioSpec(_Strict):
    """
    Una cartera (DM3). `weights` va por simbolo spot (`<base><quote>`, con el
    `quote` de la cartera): un peso suelto (`"0.4"`) o `{weight, when}`; el
    resto hasta 1 es caja, y la reserva sale de ese resto. Sin `sizing`, sin
    arboles de señales ni salidas: un campo de señales en una cartera no carga.
    """

    kind: Literal["portfolio"]
    strategy_id: str
    market: Literal["spot"] = "spot"
    quote: str = "USDT"
    sleeve: str = "default"
    weights: dict[str, PortfolioWeightSpec]
    rebalance: RebalanceSpec
    reserve: ReserveSpec | None = None
    on_deposit: Literal["hold_cash", "invest_by_weights"] = "hold_cash"

    @field_validator("weights", mode="before")
    @classmethod
    def _bare_weight_is_a_weight(cls, raw: object) -> object:
        """`BTCUSDT: "0.4"` es `BTCUSDT: {weight: "0.4"}`: una sola forma adentro."""
        if not isinstance(raw, dict):
            return raw
        return {
            symbol: entry if isinstance(entry, dict | PortfolioWeightSpec) else {"weight": entry}
            for symbol, entry in raw.items()
        }

    @model_validator(mode="after")
    def _check(self) -> PortfolioSpec:
        sid = self.strategy_id
        if not self.weights:
            raise ValueError(f"Cartera '{sid}': 'weights' no puede estar vacio.")
        symbols = list(self.weights)
        if self.reserve is not None:
            symbols += [t.symbol for t in self.reserve.tranches]
        foreign = sorted({s for s in symbols if not (s.endswith(self.quote) and len(s) > len(self.quote))})
        if foreign:
            raise ValueError(
                f"Cartera '{sid}': los simbolos se escriben <base><quote> con quote {self.quote!r}; "
                f"no lo son {foreign}."
            )
        total = sum((w.weight for w in self.weights.values()), Decimal(0))
        reserve = self.reserve.fraction if self.reserve is not None else Decimal(0)
        if total + reserve > 1:
            raise ValueError(f"Cartera '{sid}': los pesos ({total}) mas la reserva ({reserve}) pasan de 1.")
        if self.rebalance.also_on_filter_change and all(w.when is None for w in self.weights.values()):
            raise ValueError(
                f"Cartera '{sid}': 'also_on_filter_change' sin ningun peso con 'when': "
                f"no hay filtro que cambie."
            )
        return self

    def base_asset(self, symbol: str) -> str:
        """El activo base de un simbolo de la cartera (`BTCUSDT` con quote `USDT` -> `BTC`)."""
        if not (symbol.endswith(self.quote) and len(symbol) > len(self.quote)):
            raise ValueError(f"Cartera '{self.strategy_id}': {symbol!r} no es <base>{self.quote}.")
        return symbol[: -len(self.quote)]
