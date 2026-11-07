"""
Precisiones por activo y la foto de una cuenta (FASE_2_DISENO.md, D26 cambio d; F3.5).

Lo que comparten el libro y el venue sin conocerse: el libro recibe un
`AssetBook` y compara su estado contra un `AccountSnapshot` en tipos planos.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from sr_aurum.domain.money import Amount, MoneyError
from sr_aurum.domain.types import Instant, InstrumentId, Market

# Sleeve reservado: dueño de la tenencia del activo de comisiones (D10, D11).
ACCOUNT_SLEEVE: Final[str] = "cuenta"


def _require_amount(owner: str, name: str, value: object) -> None:
    if type(value) is not Decimal:
        raise MoneyError(f"{owner}.{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{owner}.{name} no es finito: {value!r}")


@dataclass(frozen=True, slots=True)
class AssetSpec:
    asset: str
    precision: Amount  # paso minimo del saldo de ese activo (1e-8 en Binance [VERIFICAR])

    def __post_init__(self) -> None:
        if not self.asset:
            raise ValueError("AssetSpec sin nombre de activo")
        _require_amount("AssetSpec", "precision", self.precision)
        if self.precision <= 0:
            raise MoneyError(f"AssetSpec {self.asset}: precision no positiva: {self.precision}")


class AssetBook:
    """
    Precisiones por activo. Lo reciben el libro (Ledger) y el venue (dentro
    del SpecBook). Existe, en vez de un dict, para no ofrecer
    `.get(activo, default)`.
    """

    __slots__ = ("_precisions",)

    def __init__(self, specs: Iterable[AssetSpec]) -> None:
        precisions: dict[str, Amount] = {}
        for spec in specs:
            if type(spec) is not AssetSpec:
                raise TypeError(f"AssetBook recibe AssetSpec, llego {type(spec).__name__}")
            if spec.asset in precisions:
                raise ValueError(f"AssetBook: activo repetido {spec.asset!r}")
            precisions[spec.asset] = spec.precision
        self._precisions = precisions

    def precision(self, asset: str) -> Amount:
        """KeyError si el activo no esta: nunca un valor por defecto."""
        try:
            return self._precisions[asset]
        except KeyError:
            raise KeyError(
                f"activo sin precision: {asset!r}. Conocidos: {sorted(self._precisions)}"
            ) from None

    def assets(self) -> frozenset[str]:
        return frozenset(self._precisions)


# La foto de una cuenta, en tipos planos: lo que el libro compara contra el venue (D26, cambio b).


@dataclass(frozen=True, slots=True)
class WalletTotal:
    market: Market
    asset: str
    total: Amount  # libre + bloqueado

    def __post_init__(self) -> None:
        _require_amount("WalletTotal", "total", self.total)


@dataclass(frozen=True, slots=True)
class PositionFoot:
    instrument: InstrumentId
    qty: Amount  # con signo: positiva larga, negativa corta
    margin: Amount  # margen aislado
    entry_notional: Amount  # nocional de entrada de lo que queda abierto

    def __post_init__(self) -> None:
        for name in ("qty", "margin", "entry_notional"):
            _require_amount("PositionFoot", name, getattr(self, name))


@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    at: Instant
    wallets: tuple[WalletTotal, ...]  # todas las claves con saldo distinto de cero
    positions: tuple[PositionFoot, ...]  # solo USD-M: en spot la posicion es el saldo
