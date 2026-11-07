"""
Calendario de aportes (FASE_2_DISENO.md, seccion 3, `engine/cash.py`; FM.5, D10, D15).

Es simulacion de caja, no es del feed: lo usa la composicion
(`engine/backtest.py`) para armar el `CashSchedule` que emite el venue simulado
y con cuyas partes el loop asienta cada `Deposit`.

- `split_cash` es la UNICA copia del reparto de un aporte: primero por sleeve
  con los pesos del aporte (el primero en orden alfabetico recibe el total
  menos los demas), despues por billetera dentro de cada sleeve (la primera
  en el orden `spot`, `usdm_perp` recibe la parte del sleeve menos las demas).
  Asi la suma es exacta y ningun sleeve recibe caja en una billetera donde no
  opera (D10).
- `build_cash_schedule` pone el capital inicial en la apertura de la primera
  vela de la ventana y lleva cada aporte programado al primer cierre de vela
  base igual o posterior a su fecha nominal (D15): un aporte nunca cae entre
  dos cierres ni en un hueco, y el venue y el libro lo ven en el mismo orden.
  Ningun retiro de la cuenta (D15).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from datetime import date, time
from decimal import Decimal
from types import MappingProxyType
from typing import Final

import numpy as np

from sr_aurum.config.run import WALLETS, AccountSpec, ContributionsSpec, SleeveSpec
from sr_aurum.data.timeframes import day_ms
from sr_aurum.domain import money
from sr_aurum.domain.account import AssetBook
from sr_aurum.domain.money import Amount, MoneyError, money_context
from sr_aurum.domain.series import CashPart, CashSchedule, ScheduledCash
from sr_aurum.domain.types import Instant, Market

_HOUR_MS: Final = 3_600_000
_MINUTE_MS: Final = 60_000
_SECOND_MS: Final = 1_000
_ONE: Final = Decimal(1)

# El `n` del ref del capital inicial; los aportes programados van de 1 en adelante.
INITIAL_REF_INDEX: Final = 0


def schedule_ref(n: int, market: Market) -> str:
    """`schedule:<n>:<market>`: el ref de un movimiento del calendario (el venue lo copia en su evento)."""
    return f"schedule:{n}:{market}"


def _require_amount(name: str, value: object) -> Decimal:
    if type(value) is not Decimal:
        raise MoneyError(f"{name} tiene que ser Decimal, llego {type(value).__name__}: {value!r}")
    if not value.is_finite():
        raise MoneyError(f"{name} no es finito: {value!r}")
    return value


def _sleeve(sleeves: Mapping[str, SleeveSpec], name: str) -> SleeveSpec:
    try:
        return sleeves[name]
    except KeyError:
        raise KeyError(
            f"sleeve desconocido en los pesos del aporte: {name!r}. Sleeves: {sorted(sleeves)}"
        ) from None


def _remainder_split(
    total: Amount, shares: list[tuple[str, Amount]], precision: Amount
) -> list[tuple[str, Amount]]:
    """El primero de `shares` recibe `total` menos los demas; cada uno de los demas, `money.split`."""
    rest = [(key, money.split(total, share, _ONE, precision)) for key, share in shares[1:]]
    with money_context():
        first = total - sum((amount for _, amount in rest), Decimal(0))
    if first < 0:
        raise MoneyError(f"reparto de {total}: el primero quedaria negativo ({first})")
    return [(shares[0][0], first), *rest]


def split_cash(
    amount: Amount, weights: Mapping[str, Amount], sleeves: Mapping[str, SleeveSpec], precision: Amount
) -> tuple[tuple[str, Market, Amount], ...]:
    """
    Reparto exacto de un aporte: primero por sleeve con `weights` (el primero
    en orden alfabetico recibe el total menos los demas), despues por
    billetera dentro de cada sleeve (la primera en el orden spot, usdm_perp
    recibe la parte del sleeve menos las demas). La UNICA copia del reparto.
    `weights` son los pesos del aporte (D39, paso 26c): los de los sleeves
    para el capital inicial y para un aporte no dirigido.

    Devuelve `(sleeve, billetera, monto)` en ese orden; las partes suman
    `amount` exacto. `amount` tiene que ser positivo y multiplo de `precision`
    (el paso del activo de la cuenta); los pesos, no negativos y con suma 1.
    """
    _require_amount("split_cash: amount", amount)
    _require_amount("split_cash: precision", precision)
    if amount <= 0:
        raise MoneyError(f"split_cash: un aporte es positivo, llego {amount}")
    if not money.is_multiple(amount, precision):
        raise MoneyError(f"split_cash: {amount} no es multiplo del paso del activo {precision}")
    if not weights:
        raise ValueError("split_cash: sin pesos no hay a quien darle el aporte")
    for name, weight in weights.items():
        _sleeve(sleeves, name)
        _require_amount(f"split_cash: peso de {name!r}", weight)
        if weight < 0:
            raise MoneyError(f"split_cash: peso negativo para {name!r}: {weight}")
    with money_context():
        total_weight = sum(weights.values(), Decimal(0))
    if total_weight != 1:
        raise MoneyError(f"split_cash: los pesos del aporte suman {total_weight}, no 1")

    by_sleeve = _remainder_split(amount, [(name, weights[name]) for name in sorted(weights)], precision)
    out: list[tuple[str, Market, Amount]] = []
    for name, sleeve_amount in by_sleeve:
        wallets = _sleeve(sleeves, name).wallets
        unknown = sorted(set(wallets) - set(WALLETS))
        if unknown:
            raise KeyError(f"sleeve {name!r}: billeteras desconocidas {unknown}. Validas: {list(WALLETS)}")
        shares = [(market, wallets[market]) for market in WALLETS if market in wallets]
        for market, wallet_amount in _remainder_split(sleeve_amount, shares, precision):
            out.append((name, market, wallet_amount))  # type: ignore[arg-type]
    with money_context():
        check = sum((a for _, _, a in out), Decimal(0))
    if check != amount:  # la suma es exacta por construccion; si no, el reparto esta roto
        raise MoneyError(f"split_cash: las partes suman {check} y el aporte es {amount}")
    return tuple(out)


def _movements(
    n: int,
    amount: Amount,
    at: Instant,
    nominal_at: Instant,
    asset: str,
    weights: Mapping[str, Amount],
    sleeves: Mapping[str, SleeveSpec],
    precision: Amount,
) -> list[ScheduledCash]:
    """Un `ScheduledCash` por billetera con plata, con sus partes por sleeve (sin partes en cero)."""
    parts: dict[Market, list[CashPart]] = {}
    for sleeve, market, part in split_cash(amount, weights, sleeves, precision):
        if part > 0:
            parts.setdefault(market, []).append(CashPart(sleeve=sleeve, amount=part))
    out = []
    for market in WALLETS:
        if market not in parts:
            continue
        with money_context():
            total = sum((p.amount for p in parts[market]), Decimal(0))
        out.append(
            ScheduledCash(
                ref=schedule_ref(n, market),  # type: ignore[arg-type]
                at=at,
                nominal_at=nominal_at,
                market=market,  # type: ignore[arg-type]
                asset=asset,
                amount=total,
                parts=tuple(parts[market]),
            )
        )
    return out


def _time_of_day_ms(at_utc: time) -> int:
    if at_utc.tzinfo is not None or at_utc.microsecond:
        raise ValueError(f"at_utc {at_utc}: hora UTC sin zona y sin fraccion de segundo")
    return at_utc.hour * _HOUR_MS + at_utc.minute * _MINUTE_MS + at_utc.second * _SECOND_MS


def _monthly(spec: ContributionsSpec) -> Iterator[Instant]:
    """El dia `day` de cada mes, a `at_utc`, con la fecha en [from, to] (inclusivas)."""
    offset = _time_of_day_ms(spec.at_utc)
    year, month = spec.from_.year, spec.from_.month
    while (year, month) <= (spec.to.year, spec.to.month):
        nominal = date(year, month, spec.day)
        if spec.from_ <= nominal <= spec.to:
            yield day_ms(nominal) + offset
        month += 1
        if month > 12:
            year, month = year + 1, 1


# Como se generan las fechas nominales de cada `every`: un catalogo, no una rama por nombre.
CALENDARS: Final[Mapping[str, Callable[[ContributionsSpec], Iterator[Instant]]]] = MappingProxyType(
    {"month": _monthly}
)


def nominal_dates(spec: ContributionsSpec) -> tuple[Instant, ...]:
    """Las fechas nominales de los aportes programados, en orden."""
    try:
        calendar = CALENDARS[spec.every]
    except KeyError:
        raise KeyError(f"every desconocido: {spec.every!r}. Validos: {sorted(CALENDARS)}") from None
    return tuple(calendar(spec))


def landing_close(closes: np.ndarray, nominal: Instant) -> Instant:
    """
    El primer cierre de vela base igual o posterior a `nominal` (D15): una
    fecha entre dos cierres, o en un hueco, cae en el cierre siguiente.
    ValueError si no hay ninguno: el aporte no tiene donde caer.
    """
    k = np.searchsorted(closes, nominal, side="left").item()
    if k >= closes.size:
        last = closes[-1].item() if closes.size else None
        raise ValueError(
            f"aporte con fecha nominal {nominal}: no hay cierre de vela base igual o posterior "
            f"(ultimo {last})"
        )
    return closes[k].item()


def build_cash_schedule(
    account: AccountSpec,
    sleeves: Mapping[str, SleeveSpec],
    closes: np.ndarray,
    *,
    first_open: Instant,
    end: Instant,
    assets: AssetBook,
) -> CashSchedule:
    """
    El capital inicial (en `first_open`, la apertura de la primera vela de la
    ventana) y los aportes programados con fecha nominal en
    `[first_open, end)`, cada uno en el primer cierre de vela base igual o
    posterior (`closes`, los del reloj), con sus partes por sleeve ya
    calculadas; ningun retiro de la cuenta (D15). Refs: `schedule:0:<market>`
    para el capital inicial, `schedule:<n>:<market>` para el aporte `n`.
    """
    if not isinstance(closes, np.ndarray) or closes.ndim != 1 or closes.dtype != np.int64:
        raise TypeError("build_cash_schedule: closes es el arreglo int64 de HistoricalClock.closes()")
    if closes.size > 1 and not bool(np.all(closes[1:] > closes[:-1])):
        raise ValueError("build_cash_schedule: closes tiene que ser estrictamente creciente")
    for name, value in (("first_open", first_open), ("end", end)):
        if type(value) is not int:
            raise TypeError(f"build_cash_schedule: {name} tiene que ser int (ms UTC), llego {value!r}")
    if not first_open < end:
        raise ValueError(f"build_cash_schedule: first_open {first_open} no es anterior a end {end}")
    if closes.size and closes[0].item() <= first_open:
        raise ValueError(
            f"build_cash_schedule: el primer cierre {closes[0].item()} no es posterior a "
            f"first_open {first_open}"
        )
    asset = account.quote
    precision = assets.precision(asset)
    weights = {name: sleeve.weight for name, sleeve in sleeves.items()}

    movements = _movements(
        INITIAL_REF_INDEX, account.initial, first_open, first_open, asset, weights, sleeves, precision
    )
    if account.contributions is not None:
        nominals = [t for t in nominal_dates(account.contributions) if first_open <= t < end]
        for n, nominal in enumerate(nominals, start=INITIAL_REF_INDEX + 1):
            at = landing_close(closes, nominal)
            movements += _movements(
                n, account.contributions.amount, at, nominal, asset, weights, sleeves, precision
            )
    return CashSchedule(movements=tuple(movements))
