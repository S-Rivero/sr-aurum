"""
Benchmarks del exploratorio (EXPLORATORIO_DISENO.md, seccion 4, paso 12 y
"solo el filtro" del paso 14b; lineas de benchmark de la extension de 2.1).

Las cuentas son las de `sr_aurum.research.benchmarks` (cartera rebalanceada,
comprar y mantener, letras) y el motor (`run_backtest`) para la regla trivial;
aca solo se arman las series, las ventanas y las lineas del registro. Las series
llegan por el `Loader` de `run.py` (la puerta sellada): este modulo no abre
nada. Sin logica de decision: el `gate` es la regla de S6, escrita en `GATE`.

VENTANAS
--------
La ventana exacta de cada (familia, instrumento de busqueda, tramo), del
pre-registro: descubrimiento [desde, corte interno) y verificacion [corte
interno, fin). Una serie diaria entra a una ventana [a, b) asi:
- velas de market.db (etiqueta D, cierra en D + 1 dia): las de etiqueta >= a que
  cierran <= b;
- series de external.db, indexadas por disponibilidad (el oro va un dia detras
  de BTC, declarado en el modulo de benchmarks): las disponibles en [a, b).
Un benchmark cuya serie no existia al empezar la ventana (el 50/50, BTC y la
cripto antes de 2018-09 en las ventanas del oro; el S&P antes de su primer
dato) no aplica: queda su linea con `metricas = {"total": null}` y el motivo
en la nota.

LINEAS
------
etapa "benchmark", params = {"benchmark": nombre, "tramo": ..., "gate": bool}
y metricas = {"total": M} con las de equity (cagr, cagr_real, max_dd, calmar,
sharpe, longest_flat_days) y el resto en null: `adverse_dd` y el CAGR al DD
objetivo piden trades, que un benchmark de cartera no tiene. "solo_filtro" es
una corrida entera del motor (pasa por `run.execute`), y su M total va completo.

RETORNO REAL (seccion 4, D1)
----------------------------
`cagr_real` es el CAGR (la misma cuenta que `cagr`) del equity deflactado con
`sr_aurum.research.benchmarks.deflate` y el IPC (`fred:CPIAUCSL`), que el
runner carga una vez con `load_cpi` y pasa a toda corrida y a todo benchmark.
El IPC va indexado por disponibilidad (el mensual figura 45 dias despues de su
fecha) y en cada fila del equity se usa el ultimo valor ya publicado a la hora
de su indice: nunca uno futuro. Llega revisado (FRED da la ultima revision): se
declara.
Si el IPC no tenia ningun valor publicado en la primera fila del equity,
`cagr_real` es null y la linea lo anota (`cpi_gap`); no frena nada, es
informativo. Sin IPC (`cpi=None`), null sin nota. Cualquier otro error del
deflactor se propaga.

REGLA TRIVIAL
-------------
Una sola corrida sobre toda la historia pre-corte de BTC spot 1d (linea propia,
tramo "completa", sin familia), y su equity se recorta a cada ventana,
re-basado a 1 en la apertura de la primera vela de la ventana (el equity al
cierre de la vela anterior).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
import registro

from sr_aurum.backtest.metrics import cagr, calmar, longest_flat_days, max_drawdown, sharpe, trades_hash
from sr_aurum.backtest.position import CostSpec
from sr_aurum.backtest.simple import BacktestResult, run_backtest
from sr_aurum.config.loader import resolve
from sr_aurum.config.schema import RuleNode, StrategySpec
from sr_aurum.research.benchmarks import (
    align_daily,
    buy_and_hold,
    compound_discount_rate,
    deflate,
    rebalanced_portfolio,
)
from sr_aurum.research.preregistro import Preregistro, Run

_DAY: Final = pd.Timedelta(days=1)
NOMBRES: Final = ("50_50", "bh_oro", "bh_btc", "cripto_eq", "sp500", "letras", "trivial", "solo_filtro")
FIJOS: Final = ("50_50", "bh_oro", "bh_btc", "cripto_eq", "sp500", "letras", "trivial")
# Series de la tabla de benchmarks de la seccion 4.
BTC: Final = "BTCUSDT"
CRIPTO: Final = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT")  # spot, "las que existan en el store"
ORO: Final = ("stooq", "XAUUSD")
SP500: Final = ("fred", "SP500")
LETRAS: Final = ("fred", "DTB3")
# Deflactor del retorno real (seccion 4, D1).
IPC: Final = ("fred", "CPIAUCSL")
# El IPC se pide desde antes de su primer dato (CPIAUCSL empieza en 1947). El rango por defecto
# del Loader arranca en 1970, y en la validacion cruzada hay series que operan antes (la plata, el
# Nikkei, el DAX): con el default, su `cagr_real` quedaria en null aunque el IPC ya existia.
IPC_DESDE: Final = pd.Timestamp("1900-01-01", tz="UTC")
SERIES: Final = {
    "50_50": "spot:BTCUSDT+stooq:XAUUSD",
    "bh_oro": "stooq:XAUUSD",
    "bh_btc": "spot:BTCUSDT",
    "cripto_eq": "+".join(f"spot:{s}" for s in CRIPTO),
    "sp500": "fred:SP500",
    "letras": "fred:DTB3",
    "trivial": "spot:BTCUSDT",
}
# S6 (a): el gate es el 50/50 en las familias cripto, y comprar y mantener oro en H1.
GATE_H1: Final = "H1"


def gate(nombre: str, familia: str) -> bool:
    if familia == GATE_H1:
        return nombre == "bh_oro"
    return nombre == "50_50"


# Regla trivial (seccion 4): solo largo, BTC spot, parametros fijos. No suma al N.
TRIVIAL_PARAMS: Final = {"timeframe": "1d", "sma_period": 200}
TRIVIAL_SPEC: Final = {
    "strategy_id": "trivial_sma200_BTCUSDT_spot",
    "asset": "BTC",
    "quote": "USDT",
    "market": "spot",
    "direction": "long",
    "buy": {"rule": "sma_above", "params": TRIVIAL_PARAMS},
    "sell": {"rule": "sma_cross_down", "params": TRIVIAL_PARAMS},
}
# "Solo el filtro" (seccion 4): H3 y H4, el filtro diario del centro.
FILTRO_FAMILIAS: Final = ("H3", "H4")


# ---------------------------------------------------------------------------
# Ventanas
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Window:
    familia: str
    instrumento: str
    tramo: str  # descubrimiento o verificacion
    start: pd.Timestamp  # primera vela evaluable (trade_start)
    end: pd.Timestamp  # exclusivo


def windows(prereg: Preregistro, familias: set[str]) -> list[Window]:
    """Las ventanas de descubrimiento y de verificacion de cada (familia, instrumento de busqueda)."""
    fams = [f for f in prereg.families if f in familias]
    out: dict[tuple[str, str, str], Window] = {}
    for r in prereg.runs("descubrimiento"):
        if r.familia in familias:
            key = (r.familia, r.instrumento, "descubrimiento")
            out.setdefault(
                key, Window(r.familia, r.instrumento, "descubrimiento", r.trade_start, r.ventana[1])
            )
    for r in prereg.runs("verificacion", {(f, "long"): [prereg.cells(f)[0]] for f in fams}):
        key = (r.familia, r.instrumento, "verificacion")
        out.setdefault(key, Window(r.familia, r.instrumento, "verificacion", r.trade_start, r.ventana[1]))
    order = {f: i for i, f in enumerate(prereg.families)}
    return sorted(
        out.values(),
        key=lambda w: (
            order[w.familia],
            prereg.search_instruments(w.familia).index(w.instrumento),
            w.tramo != "descubrimiento",
        ),
    )


# ---------------------------------------------------------------------------
# Series
# ---------------------------------------------------------------------------


@dataclass
class Data:
    cripto: dict[str, pd.DataFrame]  # 1d de spot, por etiqueta de vela
    oro: pd.DataFrame  # por disponibilidad
    sp500: pd.DataFrame
    letras: pd.DataFrame
    trivial: BacktestResult  # la corrida unica sobre toda la historia de BTC spot


def _external(loader, source: str, symbol: str, kind: str, start_ms: int = 0) -> pd.DataFrame:
    df = loader.external_daily(source, symbol, start_ms)
    if df.attrs.get("kind") != kind:
        raise ValueError(f"{source}:{symbol}: kind {df.attrs.get('kind')!r}, se espera {kind!r}")
    if df.empty:
        raise ValueError(f"{source}:{symbol}: sin datos antes del corte")
    return df


def load_data(loader, cost: CostSpec) -> Data:
    """Carga las series de los benchmarks, de a una (cada `market_daily` libera su base de 1m)."""
    cripto = {}
    for symbol in CRIPTO:
        cripto[symbol] = loader.market_daily("spot", symbol)[["open", "high", "low", "close", "n_base"]]
    return Data(
        cripto=cripto,
        oro=_external(loader, *ORO, "price"),
        sp500=_external(loader, *SP500, "price"),
        letras=_external(loader, *LETRAS, "yield"),
        trivial=trivial_run(cripto[BTC], cost),
    )


def load_cpi(loader) -> pd.Series:
    """
    Nivel del IPC (`fred:CPIAUCSL`) de toda la historia anterior al corte,
    indexado por disponibilidad: lo que pide `deflate`. Mismo camino que SP500
    y DTB3 (el `Loader`, por el sello). Serie ausente, vacia, de otro `kind` o
    con un nivel no positivo es error: no se corre sin deflactor a escondidas.
    """
    start_ms = int(IPC_DESDE.value // 1_000_000)
    cpi = _external(loader, *IPC, "level", start_ms)["close"]
    if not (cpi > 0.0).all():  # tambien atrapa un NaN; `deflate` lo exige, pero recien al deflactar
        raise ValueError(f"{':'.join(IPC)}: el IPC tiene que ser positivo y sin huecos")
    return cpi


def trivial_run(btc_1d: pd.DataFrame, cost: CostSpec) -> BacktestResult:
    """La regla trivial, una vez, sobre toda la historia de BTC spot 1d (spot: sin funding)."""
    strategy = resolve(StrategySpec(**TRIVIAL_SPEC))
    frames = {"1d": btc_1d[["open", "high", "low", "close"]].copy()}
    return run_backtest(strategy, frames, cost, exposure=1.0, trade_start=None, funding=None)


# ---------------------------------------------------------------------------
# Cuentas por ventana
# ---------------------------------------------------------------------------


def _labels(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp) -> pd.DataFrame:
    """Velas de etiqueta >= a que cierran <= b."""
    return df[(df.index >= a) & (df.index + _DAY <= b)]


def _available(df: pd.DataFrame, a: pd.Timestamp, b: pd.Timestamp) -> pd.DataFrame:
    return df[(df.index >= a) & (df.index < b)]


def _covers(index: pd.Index, a: pd.Timestamp) -> bool:
    return len(index) > 0 and index[0] <= a


Result = tuple[pd.Series | None, str | None]  # (equity, motivo si no aplica)


def _portfolio(
    parts: Mapping[str, pd.Series], weights: dict | None, cost: CostSpec, anchor: str
) -> pd.Series:
    """Cartera trimestral sobre las filas de la serie `anchor` (BTC: hay vela todos los dias)."""
    aligned = align_daily(dict(parts))
    span = parts[anchor].index
    rows = aligned[(aligned.index >= span[0]) & (aligned.index <= span[-1])]
    return rebalanced_portfolio(rows, weights, cost)


def bench_equity(nombre: str, w: Window, data: Data, cost: CostSpec) -> Result:
    a, b = w.start, w.end
    btc_all = data.cripto[BTC]
    btc = _labels(btc_all, a, b)
    if nombre in ("50_50", "bh_btc", "cripto_eq", "trivial") and (not _covers(btc_all.index, a) or btc.empty):
        return None, f"no aplica: BTC spot no cubre el inicio de la ventana ({btc_all.index[0]} > {a})"
    if nombre == "50_50":
        oro = data.oro[data.oro.index < b]["close"]
        if not _covers(oro.index, btc.index[0]):
            return None, f"no aplica: el oro empieza el {data.oro.index[0]}, despues de {btc.index[0]}"
        parts = {"BTC": btc["close"], "XAU": oro}
        return _portfolio(parts, {"BTC": 0.5, "XAU": 0.5}, cost, "BTC"), None
    if nombre == "bh_btc":
        return buy_and_hold(float(btc["open"].iloc[0]), btc["close"], cost), None
    if nombre == "cripto_eq":
        parts = {s: _labels(df, a, b)["close"] for s, df in data.cripto.items()}
        parts = {s: p for s, p in parts.items() if len(p)}
        return _portfolio(parts, None, cost, BTC), None
    if nombre == "trivial":
        equity = data.trivial.equity
        if not _covers(equity.index, a):
            return None, f"no aplica: la regla trivial arranca en {equity.index[0]}, despues de {a}"
        window = _labels(equity.to_frame(), a, b)["equity"]
        before = equity[equity.index < window.index[0]]
        base = float(before.iloc[-1]) if len(before) else 1.0
        if base <= 0.0:
            return None, "no aplica: la regla trivial quedo con el equity en cero antes de la ventana"
        return window / base, None
    if nombre == "bh_oro":
        oro = _available(data.oro, a, b)
        if not _covers(data.oro.index, a) or oro.empty:
            return None, f"no aplica: el oro empieza el {data.oro.index[0]}, despues de {a}"
        open_first = float(oro["open"].iloc[0])
        if not np.isfinite(open_first):
            return None, "no aplica: la primera barra del oro no tiene apertura"
        return buy_and_hold(open_first, oro["close"], cost), None
    if nombre == "sp500":
        sp = _available(data.sp500, a, b)["close"]
        if not _covers(data.sp500.index, a) or sp.empty:
            return None, f"no aplica: SP500 empieza el {data.sp500.index[0]}, despues de {a}"
        # FRED solo da cierre (O = H = L = C, 1.5): la primera "apertura" es el primer cierre.
        return buy_and_hold(float(sp.iloc[0]), sp, cost), None
    if nombre == "letras":
        rate = _available(data.letras, a, b)["close"]
        if not _covers(data.letras.index, a) or rate.empty:
            return None, f"no aplica: DTB3 empieza el {data.letras.index[0]}, despues de {a}"
        return compound_discount_rate(rate), None
    raise ValueError(f"benchmark desconocido {nombre!r}")


def cpi_gap(equity: pd.Series, cpi: pd.Series) -> str | None:
    """
    None si el IPC ya tenia un valor publicado en la primera fila de `equity`
    (alcanza: el indice es creciente). Si no, el motivo por el que `cagr_real`
    queda en null, para la nota de la linea. Es la condicion por la que
    `deflate` no tiene con que deflactar, mirada antes de llamarlo: asi
    cualquier otro error del deflactor (un IPC desordenado, con huecos o no
    positivo) se propaga en vez de quedar en null.
    """
    first = equity.index[0]
    if len(cpi) and cpi.index.min() <= first:  # el minimo, no el primero: no supone que venga ordenado
        return None
    since = f"el primero esta disponible el {cpi.index.min()}" if len(cpi) else "la serie esta vacia"
    return f"cagr_real null: el IPC ({':'.join(IPC)}) no tiene valor publicado al {first} ({since})"


def real_cagr(equity: pd.Series, cpi: pd.Series | None) -> float | None:
    """
    `cagr_real` (seccion 4, D1): el `cagr` del equity deflactado con el IPC.
    None sin IPC (`cpi=None`) o si el IPC no estaba publicado en la primera
    fila (`cpi_gap`).
    """
    if cpi is None or cpi_gap(equity, cpi) is not None:
        return None
    return cagr(deflate(equity, cpi))


def equity_m(equity: pd.Series, cpi: pd.Series | None = None) -> dict:
    """M de un benchmark: las de equity que salen de la curva sola; el resto, null."""
    m = registro.empty_m()
    m.update(
        cagr=cagr(equity),
        cagr_real=real_cagr(equity, cpi),
        max_dd=max_drawdown(equity),
        calmar=calmar(equity),
        sharpe=sharpe(equity),
        longest_flat_days=longest_flat_days(equity),
    )
    return m


# ---------------------------------------------------------------------------
# Lineas del registro
# ---------------------------------------------------------------------------


def _costo(cost: CostSpec | None) -> dict | None:
    if cost is None:
        return None
    return {"fee_pct": cost.fee_pct, "slippage_pct": cost.slippage_pct, "per_side": cost.per_side}


def _nota(*notes: str | None) -> str | None:
    kept = [n for n in notes if n]
    return "; ".join(kept) if kept else None


def run_fixed(
    wins: list[Window],
    prereg: Preregistro,
    loader,
    reg: registro.Registro,
    *,
    cpi: pd.Series | None,
    user_nota: str | None = None,
    out=None,
) -> int:
    """
    Paso 12: los benchmarks fijos sobre cada ventana, mas la linea de la
    corrida unica de la regla trivial. Devuelve cuantas lineas de fin escribio.
    `cpi`: el IPC de `load_cpi`, para el `cagr_real` de cada "total" (None: va
    null). Una linea cuyo equity empieza antes del primer IPC publicado lo anota.
    """
    say: Callable[[str], None] = print if out is None else (lambda s: print(s, file=out))
    cost = prereg.cost
    data = load_data(loader, cost)
    say(f"series cargadas: {', '.join(SERIES.values())}")

    trivial = data.trivial
    labels = trivial.equity.index
    fields = {
        "etapa": "benchmark",
        "params": {"benchmark": "trivial", "tramo": "completa", "gate": False},
        "instrumento": BTC,
        "serie_precio": SERIES["trivial"],
        "tf": "1d",
        "ventana": [labels[0], labels[-1] + _DAY],
        "trade_start": labels[0],
        "on_gap": "allow",
        "costo": _costo(cost),
        "exposure": 1.0,
        "cuenta_en_N": False,
        "nota": _nota("regla trivial: una corrida sobre toda la historia pre-corte de BTC spot", user_nota),
    }
    run_id = reg.inicio(**fields)
    sin_ipc = None if cpi is None else cpi_gap(trivial.equity, cpi)
    reg.fin(
        run_id,
        trades=trivial.trades,
        **{**fields, "nota": _nota(fields["nota"], sin_ipc)},
        trades_hash=trades_hash(trivial.trades),
        conflicts=trivial.conflicts,
        ruined_at=trivial.ruined_at,
        metricas={"total": equity_m(trivial.equity, cpi)},
    )
    n = 1

    for w in wins:
        for nombre in FIJOS:
            fields = {
                "etapa": "benchmark",
                "familia": w.familia,
                "params": {"benchmark": nombre, "tramo": w.tramo, "gate": gate(nombre, w.familia)},
                "instrumento": w.instrumento,
                "serie_precio": SERIES[nombre],
                "tf": "1d",
                "ventana": [w.start, w.end],
                "trade_start": w.start,
                "on_gap": "allow",
                "costo": _costo(None if nombre == "letras" else cost),
                "exposure": 1.0,
                "cuenta_en_N": False,
                "nota": user_nota,
            }
            run_id = reg.inicio(**fields)
            sin_ipc = None
            try:
                equity, motivo = bench_equity(nombre, w, data, cost)
                m = None if equity is None or equity.empty else equity_m(equity, cpi)
                if m is not None and cpi is not None:
                    sin_ipc = cpi_gap(equity, cpi)
            except BaseException as e:
                reg.fin(run_id, **{**fields, "nota": _nota(user_nota, f"ERROR: {type(e).__name__}: {e}")})
                raise
            if m is None and motivo is None:
                motivo = "no aplica: la ventana no tiene filas"
            nota = _nota(motivo, sin_ipc, user_nota)
            reg.fin(run_id, **{**fields, "metricas": {"total": m}, "nota": nota})
            n += 1
            shown = "-" if m is None else f"cagr={m['cagr']:.4f} sharpe={m['sharpe']}"
            say(f"  {w.familia} {w.instrumento} {w.tramo} {nombre}: {motivo or shown}")
    return n


# ---------------------------------------------------------------------------
# Solo el filtro (14b)
# ---------------------------------------------------------------------------


def _leaves(node: RuleNode | None, rule: str) -> list[dict]:
    if node is None:
        return []
    if node.children is None:
        return [dict(node.params)] if node.rule == rule else []
    return [p for child in node.children for p in _leaves(child, rule)]


def filter_spec(spec: StrategySpec) -> StrategySpec:
    """
    La estrategia "solo el filtro" de un centro: `buy: sma_above(1d, P)`,
    `sell: sma_cross_down(1d, P)` y, en "largo y corto", el espejo
    (`sma_below`, `sma_cross_up`), con el `P` (y el timeframe) que el arbol del
    centro usa en su filtro. Mismo instrumento, mercado y direccion; sin stop.
    """
    above = _leaves(spec.buy, "sma_above")
    if len(above) != 1:
        raise ValueError(f"{spec.strategy_id}: se espera un filtro sma_above en la entrada; hay {above}")
    p = above[0]
    trees = {
        "buy": {"rule": "sma_above", "params": p},
        "sell": {"rule": "sma_cross_down", "params": p},
    }
    if spec.direction == "both":
        below = _leaves(spec.short_entry, "sma_below")
        if below != [p]:
            raise ValueError(f"{spec.strategy_id}: el filtro del corto {below} no es el espejo de {p}")
        trees["short_entry"] = {"rule": "sma_below", "params": p}
        trees["short_exit"] = {"rule": "sma_cross_up", "params": p}
    return StrategySpec(
        strategy_id=f"solo_filtro_{spec.strategy_id}",
        asset=spec.asset,
        quote=spec.quote,
        market=spec.market,
        direction=spec.direction,
        **trees,
    )


def solo_filtro_runs(
    prereg: Preregistro, centros: Mapping[tuple[str, str], tuple]
) -> list[tuple[Run, dict, str]]:
    """
    (Run, params del registro, nota) de "solo el filtro": una corrida por
    centro de H3 y H4, instrumento y tramo (descubrimiento y verificacion), en
    la misma ventana que el centro. Las corre `run.execute`, como cualquier otra.
    """
    disc = prereg.runs("descubrimiento")
    out = []
    for (familia, variante), cell in centros.items():
        if familia not in FILTRO_FAMILIAS:
            continue
        mine = [r for r in disc if (r.familia, r.variante, r.cell) == (familia, variante, cell)]
        mine += prereg.runs("verificacion", {(familia, variante): [cell]})
        for r in mine:
            spec = filter_spec(r.spec)
            run = dataclasses.replace(r, spec=spec, base_tf=resolve(spec).base_tf, etapa="benchmark")
            params = {"benchmark": "solo_filtro", "tramo": r.etapa, "gate": False}
            nota = f"solo el filtro del centro {registro.dumps(list(cell))} de {familia}/{variante}"
            out.append((run, params, nota))
    if not out:
        raise ValueError(f"solo el filtro: --centros no trae centros de {FILTRO_FAMILIAS}")
    return out
