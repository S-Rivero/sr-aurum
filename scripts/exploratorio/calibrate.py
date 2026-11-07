"""
Calibracion sintetica de los umbrales (EXPLORATORIO_DISENO.md, paso 11c, A13).

QUE HACE
--------
Corre la regla de decision completa de la seccion 5 sobre mercados sinteticos,
con el runner, el motor y la regla reales, en cuatro mundos:

- `sin_edge`: caminata aleatoria, sin edge y sin deriva.
- `alza_baja`: sin edge, con un tramo de alza y otro de baja en descubrimiento.
- `edge_05` y `edge_10`: edge plantado (tendencia por regimenes) con una
  intensidad calibrada para que la celda central de cada familia, en "largo y
  corto", rinda un Sharpe neto medio cercano a 0,5 y a 1,0 en descubrimiento.

Familias de 4h (H2 y H3) en sus dos variantes, dos instrumentos con
correlacion 0,85 (los de busqueda BTC y ETH, con las ventanas reales de 1.3 y
el corte interno comun), al menos 100 caminos por mundo. Reporta cuantas veces
pasa cada variante y cada familia, que criterio la tumba y por cuanto, y la
fraccion de trades que comparten las vecinas de cada eje (el candidato de "eje
casi inerte" desde 90%). Escribe `docs/research/exploratorio/CALIBRACION.md`.

SIN LOGICA DE DECISION PROPIA
-----------------------------
Cada corrida es `run.run_one` sobre marcos ya armados (el contrato del 11a para
esta calibracion). Las corridas se escriben como lineas con la forma del
registro (en memoria, nunca en `corridas.jsonl`) y la decision sale de las
mismas funciones que usa el reporte: `report.choose_centers` (centro, ejes
inertes, elegibilidad), `report.variant_inputs` (medianas de la vecindad,
vecinas exigidas, verificacion) y `decision.evaluate_variant` /
`variant_passes` / `conclusion`. El gate es el 50/50 de
`benchmarks.bench_equity`, con series sinteticas. Los umbrales son los del
pre-registro (`config/research/exploratorio.yaml`): aca no se cambia ninguno.

Unica adaptacion, pedida por el paso 11c ("dos instrumentos"): una vista del
pre-registro con las familias H2 y H3 y BTC y ETH como instrumentos de
busqueda. En H2 el pre-registro busca tambien en PAXG: aca no esta (ver
CALIBRACION.md, declaraciones).

NADA REAL
---------
Ninguna serie sale de una base: el mercado se fabrica en memoria con las
semillas de abajo. No entra a `corridas.jsonl` ni al N (seccion 4). Las fechas
son las de las ventanas del pre-registro, solo para que la particion y los
largos sean los reales.

USO
---
    python scripts/exploratorio/calibrate.py correr --crudo RUTA.json [--salida MD]
        [--caminos 100] [--procesos 4] [--sin-cagr-dd]     (procesos: 4 por defecto; tope, hilos - 2)
    python scripts/exploratorio/calibrate.py reporte --crudo RUTA.json [--salida MD]
    python scripts/exploratorio/calibrate.py alternativas --crudo RUTA.json [--salida MD]

`correr` calibra la intensidad del edge, corre los cuatro mundos, guarda los
resultados crudos en `--crudo` (JSON, fuera del repo) y escribe el reporte.
`reporte` vuelve a escribir el reporte desde un crudo, sin correr nada.
`alternativas` escribe, tambien desde un crudo y sin correr nada, cuantas veces
habria pasado cada variante con otra fraccion de meseta, sin alguno de los
criterios o con un solo instrumento (`CALIBRACION_ALTERNATIVAS.md`).
`--sin-cagr-dd` saltea el CAGR al DD objetivo (seccion 4), que la regla de
decision no lee: vacia `run.TARGET_DD` en el proceso, sin cambiar `run_one`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing as mp
import os
import statistics
import sys
import time
import traceback
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import benchmarks as bench
import numpy as np
import pandas as pd
import registro
import report
import run as runner

from sr_aurum.backtest.metrics import shared_trades_fraction, trades_hash
from sr_aurum.config.loader import resolve
from sr_aurum.research import decision, plateau
from sr_aurum.research.decision import NO_MEDIBLE, NO_PASA, PASA
from sr_aurum.research.preregistro import Preregistro, load_preregistro

ROOT: Final = Path(__file__).resolve().parents[2]
PREREGISTRO: Final = ROOT / "config" / "research" / "exploratorio.yaml"
DEFAULT_SALIDA: Final = ROOT / "docs" / "research" / "exploratorio" / "CALIBRACION.md"
DEFAULT_ALTERNATIVAS: Final = DEFAULT_SALIDA.with_name("CALIBRACION_ALTERNATIVAS.md")

# --- Semillas (escritas aca: el resultado es reproducible) ---------------------------------------
# Caminos de los cuatro mundos: el ruido del camino p sale de SeedSequence([SEED, p]); los
# regimenes del edge, de [SEED, p, 1]; el oro del gate, de [SEED, p, 2]. Los cuatro mundos
# comparten el ruido del camino p (numeros aleatorios comunes): difieren solo en la deriva.
SEED: Final = 20261008
# Caminos de la calibracion de la intensidad del edge: otras semillas, para no calibrar sobre
# los mismos caminos que despues se evaluan.
SEED_CALIBRACION: Final = 20261009

# --- Alcance -------------------------------------------------------------------------------------
MUNDOS: Final = ("sin_edge", "alza_baja", "edge_05", "edge_10")
FAMILIAS: Final = ("H2", "H3")
INSTRUMENTOS: Final = ("BTCUSDT", "ETHUSDT")
CAMINOS: Final = 100

# --- Mercado sintetico ---------------------------------------------------------------------------
VELA: Final = pd.Timedelta(hours=4)
VELAS_POR_ANO: Final = 365.25 * 6
SUBPASOS: Final = 16  # pasos de 15 minutos por vela de 4h: dan el maximo y el minimo
VOL: Final = {"BTCUSDT": 0.65, "ETHUSDT": 0.80}  # volatilidad anual de los retornos log
CORRELACION: Final = 0.85
PRECIO_INICIAL: Final = {"BTCUSDT": 10_000.0, "ETHUSDT": 300.0}
INICIO: Final = pd.Timestamp("2020-01-01T00:00:00Z")  # carga de BTC perp (1.3)
FUNDING_TASA: Final = 0.0001  # por evento, cada 8 h (00, 08 y 16 UTC); positiva = paga el largo
FUNDING_PASO: Final = pd.Timedelta(hours=8)
ORO_VOL: Final = 0.15  # oro sintetico del gate: anual, sin deriva, dias habiles
ORO_INICIO: Final = pd.Timestamp("2019-12-02T00:00:00Z")
# Mundo alza_baja: deriva de +ALZA_BAJA_K desvios anuales desde la carga hasta la mitad del
# tramo de descubrimiento de BTC (desde, corte interno) de cada familia, y de -ALZA_BAJA_K desde
# ahi hasta el corte interno. Verificacion sin deriva.
ALZA_BAJA_K: Final = 2.0
# Mundos con edge: deriva de +-k desvios anuales por regimenes de duracion uniforme en este
# rango (dias), con signo alternado y el primero al azar. Sin deriva neta.
REGIMEN_DIAS: Final = (60, 180)
EDGE_SHARPE: Final = {"edge_05": 0.5, "edge_10": 1.0}
# Calibracion de k: la celda central de cada familia, "largo y corto", en descubrimiento.
CELDA_REFERENCIA: Final = {"H2": (60, 25, 0.08), "H3": ((12, 26, 9), 50)}
VARIANTE_REFERENCIA: Final = "both"
K_CANDIDATOS: Final = (0.0, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0)
CAMINOS_CALIBRACION: Final = 40

# Procesos: 4 por defecto (la PC sigue usable para otra cosa). El tope deja dos hilos libres para
# el sistema; cuantos usar lo decide Santi en cada corrida (ORQUESTADOR_FASES.md, seccion 8, CPU).
PROCESOS_DEFAULT: Final = 4
PROCESOS_MAX: Final = max(1, (os.cpu_count() or 1) - 2)

# Candidato de "eje casi inerte" (seccion 5): se reporta, no se aplica.
CASI_INERTE: Final = 0.9

# Alternativas (`alternativas`): fracciones de meseta que se comparan, y la fraccion con la que se
# corrio un crudo que no la guarda (los anteriores al 2026-10-08: los umbrales de partida).
FRACCIONES: Final = (0.5, 0.4, 0.33, 0.25, 0.125)
FRACCION_DE_PARTIDA: Final = 0.5

VARIANTES_CAL: Final = tuple(f"{f}/{v}" for f in FAMILIAS for v in decision.VARIANTES)
COMPARACIONES: Final = (
    (1, "sharpe"),
    (1, "calmar"),
    (1, "timing"),
    (2, "calmar de la vecina exigida"),
    (3, "timing del centro"),
    (3, "timing de la mediana"),
    (4, "trades en descubrimiento"),
    (4, "trades en verificacion"),
    (6, "costo de ruptura (bps por lado)"),
)


# ---------------------------------------------------------------------------
# Vista del pre-registro: H2 y H3, con BTC y ETH
# ---------------------------------------------------------------------------


class Vista:
    """
    El pre-registro, restringido a lo que mide el paso 11c: familias H2 y H3 e
    instrumentos de busqueda BTC y ETH. Todo lo demas (grillas, celdas,
    umbrales, ventanas) es el del pre-registro. Es lo que reciben las funciones
    de `report.py`.
    """

    def __init__(self, prereg: Preregistro) -> None:
        self._prereg = prereg
        self.families = FAMILIAS
        self.thresholds = prereg.thresholds
        self.cost = prereg.cost
        self._discovery = None
        for familia in FAMILIAS:
            missing = set(INSTRUMENTOS) - set(prereg.search_instruments(familia))
            if missing:
                raise ValueError(f"{familia}: {sorted(missing)} no son instrumentos de busqueda")
        # Fin de toda ventana (el `fin` del pre-registro): el de la verificacion.
        probe = {(FAMILIAS[0], "long"): [prereg.cells(FAMILIAS[0])[0]]}
        self.fin = prereg.runs("verificacion", probe)[0].ventana[1]

    def search_instruments(self, familia: str) -> tuple[str, ...]:
        return INSTRUMENTOS

    def grid(self, familia: str):
        return self._prereg.grid(familia)

    def cells(self, familia: str):
        return self._prereg.cells(familia)

    def inner_cut(self, familia: str) -> pd.Timestamp:
        return self._prereg.inner_cut(familia)

    def runs(self, etapa: str, cells=None):
        if etapa == "descubrimiento" and cells is None and self._discovery is not None:
            return self._discovery
        out = [
            r
            for r in self._prereg.runs(etapa, cells)
            if r.familia in FAMILIAS and r.instrumento in INSTRUMENTOS
        ]
        if etapa == "descubrimiento" and cells is None:
            self._discovery = out
        return out


# ---------------------------------------------------------------------------
# Mercado sintetico
# ---------------------------------------------------------------------------


class Mercado:
    """
    Un camino: velas de 4h de BTC y ETH (con su 1d), funding y oro del gate.

    Precio en log: por subpaso de 15 minutos, `sigma x z + mu`, con `z` normal
    (correlacion 0,85 entre los dos instrumentos) y `mu` la deriva del mundo en
    desvios anuales (`deriva x VOL / (VELAS_POR_ANO x SUBPASOS)`). Apertura =
    cierre anterior (el perpetuo no tiene gaps); maximo y minimo, los extremos de
    los subpasos y la apertura.
    """

    def __init__(self, fin: pd.Timestamp, ruido: dict[str, np.ndarray], deriva: np.ndarray) -> None:
        self.index = pd.date_range(INICIO, fin, freq=VELA, inclusive="left")
        self.base: dict[str, pd.DataFrame] = {}
        self.daily: dict[str, pd.DataFrame] = {}
        for inst in INSTRUMENTOS:
            self.base[inst] = _velas(self.index, ruido[inst], VOL[inst], deriva, PRECIO_INICIAL[inst])
            self.daily[inst] = _diarias(self.base[inst])
        times = pd.date_range(INICIO, fin, freq=FUNDING_PASO, inclusive="left")
        self.funding = pd.Series(FUNDING_TASA, index=times, dtype=np.float64, name="rate")

    def frames(self, inst: str, ventana: tuple[pd.Timestamp, pd.Timestamp], diario: bool) -> dict:
        """Los marcos de una corrida en [inicio, fin), como los arma el `Loader` (sin la cola parcial)."""
        a, b = ventana
        base = self.base[inst]
        out = {"4h": base[(base.index >= a) & (base.index < b)]}
        if diario:
            day = self.daily[inst]
            out["1d"] = day[(day.index >= a) & (day.index + pd.Timedelta(days=1) <= b)]
        return out

    def funding_de(self, ventana: tuple[pd.Timestamp, pd.Timestamp]) -> pd.Series:
        a, b = ventana
        return self.funding[(self.funding.index >= a) & (self.funding.index < b)]


def _velas(index: pd.DatetimeIndex, z: np.ndarray, vol: float, deriva: np.ndarray, p0: float) -> pd.DataFrame:
    n = len(index)
    sigma = vol / math.sqrt(VELAS_POR_ANO * SUBPASOS)
    mu = (deriva * vol / (VELAS_POR_ANO * SUBPASOS))[:, None]
    path = np.cumsum((sigma * z + mu).ravel()).reshape(n, SUBPASOS)
    opens = np.concatenate(([0.0], path[:-1, -1]))
    high = np.maximum(path.max(axis=1), opens)
    low = np.minimum(path.min(axis=1), opens)
    return pd.DataFrame(
        {
            "open": p0 * np.exp(opens),
            "high": p0 * np.exp(high),
            "low": p0 * np.exp(low),
            "close": p0 * np.exp(path[:, -1]),
            "volume": 1.0,
        },
        index=index,
    )


def _diarias(base: pd.DataFrame) -> pd.DataFrame:
    """1d desde las velas de 4h, solo dias completos (como el resampleo del store)."""
    grouped = base.resample("1D")
    day = grouped.agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return day[grouped["close"].count() == 6]


def _ruido(seed: int, camino: int, n: int) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(np.random.SeedSequence([seed, camino]))
    a = rng.standard_normal((n, SUBPASOS))
    b = rng.standard_normal((n, SUBPASOS))
    return {
        "BTCUSDT": a,
        "ETHUSDT": CORRELACION * a + math.sqrt(1.0 - CORRELACION**2) * b,
    }


def _regimenes(seed: int, camino: int, n: int) -> np.ndarray:
    """Signo (+1 o -1) por vela: regimenes de duracion uniforme en REGIMEN_DIAS, signo alternado."""
    rng = np.random.default_rng(np.random.SeedSequence([seed, camino, 1]))
    sign = rng.choice((-1.0, 1.0))
    out = np.empty(n)
    i = 0
    while i < n:
        length = int(rng.integers(REGIMEN_DIAS[0] * 6, REGIMEN_DIAS[1] * 6 + 1))
        out[i : i + length] = sign
        sign = -sign
        i += length
    return out


def _oro(seed: int, camino: int, fin: pd.Timestamp) -> pd.DataFrame:
    """Oro del gate: dias habiles, sin deriva, indexado por disponibilidad (el dia siguiente)."""
    rng = np.random.default_rng(np.random.SeedSequence([seed, camino, 2]))
    days = pd.bdate_range(ORO_INICIO, fin, inclusive="left", tz="UTC")
    close = 1500.0 * np.exp(np.cumsum(rng.normal(0.0, ORO_VOL / math.sqrt(252), len(days))))
    frame = pd.DataFrame({"open": close, "high": close, "low": close, "close": close}, index=days)
    frame.index = frame.index + pd.Timedelta(days=1)
    return frame


def _deriva(mundo: str, familia: str, vista: Vista, index: pd.DatetimeIndex, signos, k: float):
    """Deriva por vela, en desvios anuales."""
    if mundo == "sin_edge":
        return np.zeros(len(index))
    if mundo == "alza_baja":
        btc = next(
            r for r in vista.runs("descubrimiento") if r.familia == familia and r.instrumento == "BTCUSDT"
        )
        cut = vista.inner_cut(familia)
        middle = btc.trade_start + (cut - btc.trade_start) / 2
        out = np.zeros(len(index))
        out[index < middle] = ALZA_BAJA_K
        out[(index >= middle) & (index < cut)] = -ALZA_BAJA_K
        return out
    return k * signos


# ---------------------------------------------------------------------------
# Un camino
# ---------------------------------------------------------------------------

_VISTA: Vista | None = None


def _init(sin_cagr_dd: bool) -> None:
    global _VISTA
    _VISTA = Vista(load_preregistro(PREREGISTRO))
    if sin_cagr_dd:
        runner.TARGET_DD = {}


def _vista() -> Vista:
    if _VISTA is None:
        raise RuntimeError("proceso sin inicializar (_init)")
    return _VISTA


def _line(run_id: str, r, outcome) -> dict:
    return {
        "run_id": run_id,
        "etapa": r.etapa,
        "familia": r.familia,
        "variante": r.variante,
        "params": dict(r.params),
        "instrumento": r.instrumento,
        "metricas": outcome.metricas,
        "trades_hash": trades_hash(outcome.result.trades),
    }


def _gate_line(familia: str, r, data: bench.Data, cost) -> dict:
    window = bench.Window(familia, r.instrumento, "descubrimiento", r.trade_start, r.ventana[1])
    equity, motivo = bench.bench_equity("50_50", window, data, cost)
    if equity is None:
        raise ValueError(f"gate sintetico de {familia}/{r.instrumento}: {motivo}")
    return {
        "run_id": f"gate-{familia}-{r.instrumento}",
        "etapa": "benchmark",
        "familia": familia,
        "instrumento": r.instrumento,
        "params": {"benchmark": "50_50", "tramo": "descubrimiento", "gate": True},
        "metricas": {"total": registro.json_safe(bench.equity_m(equity))},
    }


def _correr(r, mercado: Mercado, cost):
    diario = "1d" in resolve(r.spec).warmup_reqs
    return runner.run_one(
        r, mercado.frames(r.instrumento, r.ventana, diario), mercado.funding_de(r.ventana), cost
    )


def _mercados(seed: int, camino: int, mundo: str, k: dict[str, float], vista: Vista) -> dict[str, Mercado]:
    """Un mercado por familia: mismo ruido y mismos regimenes; la deriva depende del mundo y la familia."""
    fin = vista.fin
    index = pd.date_range(INICIO, fin, freq=VELA, inclusive="left")
    ruido = _ruido(seed, camino, len(index))
    signos = _regimenes(seed, camino, len(index))
    out: dict[str, Mercado] = {}
    cache: dict[bytes, Mercado] = {}
    for familia in FAMILIAS:
        deriva = _deriva(mundo, familia, vista, index, signos, k.get(familia, 0.0))
        key = deriva.tobytes()
        if key not in cache:
            cache[key] = Mercado(fin, ruido, deriva)
        out[familia] = cache[key]
    return out


def _axes(grid, center, disc_trades: dict, inert: set[str]) -> dict:
    """
    Por eje: si es inerte (exacto, `inert_axes`) y el minimo de trades compartidos
    del centro con sus vecinas del eje y de todo par de vecinas del eje en la grilla.
    """
    out = {}
    for axis in grid:
        own = [n for n in plateau.neighbors(grid, center) if report._axis_of(grid, center, n) == axis]
        center_min = min(shared_trades_fraction(disc_trades[center], disc_trades[n]) for n in own)
        pairs = []
        for cell in disc_trades:
            for n in plateau.neighbors(grid, cell):
                if report._axis_of(grid, cell, n) == axis:
                    pairs.append(shared_trades_fraction(disc_trades[cell], disc_trades[n]))
        out[axis] = {"inerte": axis in inert, "centro_min": center_min, "grilla_min": min(pairs)}
    return out


def camino(mundo: str, p: int, k: dict[str, float], seed: int = SEED) -> dict:
    """La regla completa de la seccion 5 en un camino de un mundo. Devuelve un resumen chico."""
    t0 = time.perf_counter()
    vista = _vista()
    cost = vista.cost
    mercados = _mercados(seed, p, mundo, k, vista)
    fin = vista.fin
    data = bench.Data(cripto={"BTCUSDT": None}, oro=_oro(seed, p, fin), sp500=None, letras=None, trivial=None)

    lines: list[dict] = []
    trades: dict[tuple, list[dict]] = {}
    n_runs = 0
    for r in vista.runs("descubrimiento"):
        out = _correr(r, mercados[r.familia], cost)
        n_runs += 1
        lines.append(_line(f"d{n_runs}", r, out))
        trades[(r.familia, r.variante, r.instrumento, r.cell)] = out.result.trades
    for familia in FAMILIAS:
        data.cripto["BTCUSDT"] = mercados[familia].daily["BTCUSDT"]
        for r in vista.runs("descubrimiento"):
            if r.familia == familia and r.cell == vista.cells(familia)[0] and r.variante == "long":
                lines.append(_gate_line(familia, r, data, cost))

    centers = report.choose_centers(lines, vista)
    chosen = {key: c for key, c in centers.items() if c is not None}
    if chosen:
        cells = {key: [c, *plateau.neighbors(vista.grid(key[0]), c)] for key, c in chosen.items()}
        for r in vista.runs("verificacion", cells):
            out = _correr(r, mercados[r.familia], cost)
            n_runs += 1
            lines.append(_line(f"v{n_runs}", r, out))

    variantes = {}
    for (familia, variante), center in centers.items():
        name = f"{familia}/{variante}"
        grid = vista.grid(familia)
        ref = CELDA_REFERENCIA[familia]
        sharpe_ref = {}
        for ln in lines:
            if (
                ln["etapa"] == "descubrimiento"
                and ln["familia"] == familia
                and ln["variante"] == variante
                and report.cell_of(ln, vista) == ref
            ):
                sharpe_ref[ln["instrumento"]] = report.metric(ln, "total", "sharpe")
        entry = {"centro": None, "tablero": None, "pasa": False, "sharpe_ref": sharpe_ref, "ejes": None}
        if center is not None:
            inputs = report.variant_inputs(lines, vista, familia, variante, center)
            board = decision.evaluate_variant(inputs, vista.thresholds)
            idx = report._Index(lines, vista)
            inert = report._inert(vista, familia, report._discovery(idx, familia, variante))
            entry.update(
                centro=registro.json_safe(list(center)),
                tablero=[
                    [r.criterio, r.instrumento, label, r.valor, r.umbral, r.margen, r.estado]
                    for r, label in report.labelled(board)
                ],
                pasa=decision.variant_passes(board),
                ejes={
                    inst: _axes(
                        grid,
                        center,
                        {c: trades[(familia, variante, inst, c)] for c in vista.cells(familia)},
                        inert[inst],
                    )
                    for inst in INSTRUMENTOS
                },
            )
        variantes[name] = entry

    gate = {}
    for ln in lines:
        if ln["etapa"] == "benchmark":
            gate[f"{ln['familia']}/{ln['instrumento']}"] = {
                "sharpe": report.metric(ln, "total", "sharpe"),
                "calmar": report.metric(ln, "total", "calmar"),
            }
    return registro.json_safe(
        {
            "mundo": mundo,
            "camino": p,
            "segundos": time.perf_counter() - t0,
            "corridas": n_runs,
            "variantes": variantes,
            "gate": gate,
        }
    )


def _camino_tarea(args: tuple) -> dict:
    """Un camino; un error no se traga: vuelve con su traza y `correr` frena al final sin reporte."""
    try:
        return camino(*args)
    except Exception:
        return {"mundo": args[0], "camino": args[1], "error": traceback.format_exc()}


# ---------------------------------------------------------------------------
# Calibracion de la intensidad del edge
# ---------------------------------------------------------------------------


def referencia(p: int) -> dict:
    """Sharpe neto de la celda central ("largo y corto"), por familia, k e instrumento, en un camino."""
    vista = _vista()
    cost = vista.cost
    fin = vista.fin
    index = pd.date_range(INICIO, fin, freq=VELA, inclusive="left")
    ruido = _ruido(SEED_CALIBRACION, p, len(index))
    signos = _regimenes(SEED_CALIBRACION, p, len(index))
    runs = [
        r
        for r in vista.runs("descubrimiento")
        if r.variante == VARIANTE_REFERENCIA and r.cell == CELDA_REFERENCIA[r.familia]
    ]
    out: dict[str, dict[str, list[float]]] = {f: {} for f in FAMILIAS}
    for k in K_CANDIDATOS:
        mercado = Mercado(fin, ruido, k * signos)
        for r in runs:
            outcome = _correr(r, mercado, cost)
            out[r.familia].setdefault(repr(k), []).append(outcome.metricas["total"]["sharpe"])
    return out


def calibrar_k(pool, caminos: int) -> dict:
    """
    k por familia y mundo. Sharpe medio (caminos x instrumentos) por k; para cada
    objetivo, el primer k candidato cuyo Sharpe medio lo alcanza y el anterior,
    con interpolacion lineal entre los dos (el ruido de los k chicos no importa).
    """
    results = pool.map(referencia, range(caminos))
    curva = {}
    k_por_mundo: dict[str, dict[str, float]] = {m: {} for m in EDGE_SHARPE}
    for familia in FAMILIAS:
        means = [float(np.mean([v for res in results for v in res[familia][repr(k)]])) for k in K_CANDIDATOS]
        curva[familia] = dict(zip([repr(k) for k in K_CANDIDATOS], means, strict=True))
        for mundo, objetivo in EDGE_SHARPE.items():
            j = next((i for i, m in enumerate(means) if m >= objetivo), None)
            if j is None or j == 0:
                raise RuntimeError(f"{familia}: el objetivo {objetivo} no queda dentro de {curva[familia]}")
            k0, k1, s0, s1 = K_CANDIDATOS[j - 1], K_CANDIDATOS[j], means[j - 1], means[j]
            k_por_mundo[mundo][familia] = float(k0 + (objetivo - s0) * (k1 - k0) / (s1 - s0))
    return {"curva": curva, "k": k_por_mundo, "caminos": caminos}


# ---------------------------------------------------------------------------
# Correr
# ---------------------------------------------------------------------------


def _parcial(crudo: Path) -> Path:
    return crudo.with_name(crudo.name + ".parcial.jsonl")


def correr(args: argparse.Namespace) -> dict:
    """
    Calibra k y corre los mundos. Cada resultado se agrega a `<crudo>.parcial.jsonl`
    apenas llega; con `--reanudar` se leen de ahi la calibracion y los caminos ya
    hechos (mismas semillas: el resultado es el mismo) y se corre el resto.
    """
    parcial = _parcial(args.crudo)
    hechos: dict[tuple[str, int], dict] = {}
    cal = None
    if args.reanudar and parcial.is_file():
        for text in parcial.read_text(encoding="utf-8").splitlines():
            obj = json.loads(text)
            if "calibracion" in obj:
                cal = obj["calibracion"]
            elif "error" not in obj:
                hechos[(obj["mundo"], obj["camino"])] = obj
    elif parcial.exists():
        raise FileExistsError(f"{parcial} ya existe: --reanudar para seguir, o borrarlo")

    def guardar(obj: dict) -> None:
        with parcial.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(obj, ensure_ascii=True, allow_nan=False) + "\n")

    ctx = mp.get_context("spawn")
    t0 = time.perf_counter()
    with ctx.Pool(args.procesos, initializer=_init, initargs=(args.sin_cagr_dd,)) as pool:
        if cal is None or cal["caminos"] != args.caminos_calibracion:
            tc = time.perf_counter()
            cal = calibrar_k(pool, args.caminos_calibracion)
            cal["segundos"] = time.perf_counter() - tc
            guardar({"calibracion": cal})
        print(f"calibracion del edge: {cal['k']} ({cal['segundos']:.0f} s)", flush=True)
        tasks = []
        for mundo in args.mundos:
            k = cal["k"].get(mundo, {})
            tasks += [(mundo, p, k) for p in range(args.caminos) if (mundo, p) not in hechos]
        caminos = list(hechos.values())
        errores = []
        for i, res in enumerate(pool.imap_unordered(_camino_tarea, tasks), start=1):
            guardar(res)
            if "error" in res:
                errores.append(res)
                print(f"[{i}/{len(tasks)}] {res['mundo']} camino {res['camino']}: ERROR", flush=True)
                continue
            caminos.append(res)
            print(
                f"[{i}/{len(tasks)}] {res['mundo']} camino {res['camino']}: {res['segundos']:.0f} s, "
                f"{res['corridas']} corridas, {time.perf_counter() - t0:.0f} s de reloj",
                flush=True,
            )
    if errores:
        first = errores[0]
        raise RuntimeError(
            f"{len(errores)} caminos con error (en {parcial}); el primero, {first['mundo']} "
            f"{first['camino']}:\n{first['error']}"
        )
    caminos.sort(key=lambda c: (MUNDOS.index(c["mundo"]), c["camino"]))
    return {
        "semillas": {"SEED": SEED, "SEED_CALIBRACION": SEED_CALIBRACION},
        "caminos_por_mundo": args.caminos,
        "procesos": args.procesos,
        "sin_cagr_dd": args.sin_cagr_dd,
        "plateau_fraction": load_preregistro(PREREGISTRO).thresholds.plateau_fraction,
        "reanudado": bool(hechos),
        "segundos_reloj": time.perf_counter() - t0,
        "segundos_caminos": sum(c["segundos"] for c in caminos),
        "calibracion": cal,
        "caminos": caminos,
    }


# ---------------------------------------------------------------------------
# Reporte
# ---------------------------------------------------------------------------


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def _ci(k: int, n: int) -> str:
    """Fraccion con su intervalo de Wilson al 95%, en puntos."""
    if n == 0:
        return "-"
    z = 1.96
    p = k / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return f"{_pct(p)} [{100 * max(center - half, 0.0):.0f}-{100 * min(center + half, 1.0):.0f}]"


def _coma(x: float) -> str:
    return f"{x:g}".replace(".", ",")


# Orden de las causas (empates: la primera).
CAUSAS: Final = ("sin centro", "1", "2", "3", "4", "6")


def _mas(counts: Mapping[str, int]) -> str:
    return max(CAUSAS, key=lambda key: (counts.get(key, 0), -CAUSAS.index(key)))


def _q(values: list[float]) -> str:
    vals = [v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not vals:
        return "-"
    vals = sorted(vals)
    finite = [v for v in vals if math.isfinite(v)]
    if not finite:
        return "inf"

    def fmt(v: float) -> str:
        return "inf" if v == math.inf else "-inf" if v == -math.inf else f"{v:.3g}"

    qs = np.quantile(np.array(vals, dtype=float), [0.25, 0.5, 0.75], method="lower")
    return f"{fmt(qs[1])} [{fmt(qs[0])}, {fmt(qs[2])}]"


def _num(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, str):
        return float(v.replace("infinity", "inf"))
    return float(v)


def _fallas(entry: dict) -> set:
    """Criterios que tumban a la variante en ese camino: 'sin centro', 1, 2, 3, 6, '4 (muestra)'."""
    if entry["centro"] is None:
        return {"sin centro"}
    out = set()
    for c, _inst, _label, _v, _u, _m, estado in entry["tablero"]:
        if c == 5:
            continue
        if estado == NO_PASA:
            out.add(str(c))
        elif c == 4 and estado == NO_MEDIBLE:
            out.add("4")
    return out


def _celda(familia: str) -> str:
    grid = load_preregistro(PREREGISTRO).grid(familia)
    return report.cell_text(grid, CELDA_REFERENCIA[familia])


def _tabla(headers: list[str], rows: list[list[str]]) -> list[str]:
    return report.table(headers, rows)


def _mundo_titulo(mundo: str, cal: dict) -> str:
    if mundo == "sin_edge":
        return "Sin edge, sin deriva"
    if mundo == "alza_baja":
        return f"Sin edge, alza y baja en descubrimiento (+-{_coma(ALZA_BAJA_K)} desvios anuales)"
    k = cal["k"][mundo]
    ks = ", ".join(f"{f} k={_coma(round(k[f], 2))}" for f in FAMILIAS)
    return f"Edge plantado, Sharpe neto ~{_coma(EDGE_SHARPE[mundo])} ({ks})"


def render(crudo: dict) -> str:
    cal = crudo["calibracion"]
    caminos = crudo["caminos"]
    mundos = [m for m in MUNDOS if any(c["mundo"] == m for c in caminos)]
    by = {m: [c for c in caminos if c["mundo"] == m] for m in mundos}
    n_por_mundo = {m: len(by[m]) for m in mundos}
    out: list[str] = []
    w = out.append

    w("# Calibracion sintetica de los umbrales (paso 11c)")
    w("")
    w(
        "Salida de `scripts/exploratorio/calibrate.py` (no se edita a mano). Regla de decision completa de "
        "la seccion 5 de `EXPLORATORIO_DISENO.md` sobre mercados sinteticos, con el runner (`run_one`), el "
        "motor y la decision reales, y los umbrales de partida de `config/research/exploratorio.yaml`. "
        "**Ningun dato real**: no entra a `corridas.jsonl` ni al N. Una serie sintetica no dice nada de la "
        "real: esto fija ordenes de magnitud de falso pase y de potencia, no porcentajes."
    )
    w("")
    w(
        f"Caminos por mundo: {', '.join(f'{m} {n_por_mundo[m]}' for m in mundos)}. Entre corchetes, el "
        "intervalo de Wilson al 95% de cada fraccion, en puntos: con 100 caminos, una fraccion de 5% va "
        "de 2 a 11 y una de 50%, de 40 a 60."
    )
    w("")

    # --- Resumen -----------------------------------------------------------------------------------
    w("## 1. Cuantas veces pasa")
    w("")
    w(
        "Fraccion de caminos en que pasa cada variante en las grandes (centro elegible y criterios 1 a 6 "
        "en BTC y ETH), cada familia (pasa alguna de sus dos variantes) y el GO (pasa alguna variante de H2 "
        "o H3: en el exploratorio real hay ademas H1, H4 y H5)."
    )
    w("")
    head = ["Mundo", *VARIANTES_CAL, "H2 (familia)", "H3 (familia)", "GO (H2 o H3)"]
    rows = []
    for m in mundos:
        cs = by[m]
        n = len(cs)
        row = [_mundo_titulo(m, cal)]
        for v in VARIANTES_CAL:
            row.append(_ci(sum(c["variantes"][v]["pasa"] for c in cs), n))
        for f in FAMILIAS:
            row.append(
                _ci(sum(any(c["variantes"][f"{f}/{v}"]["pasa"] for v in decision.VARIANTES) for c in cs), n)
            )
        go = 0
        for c in cs:
            passed = {
                f: [v for v in decision.VARIANTES if c["variantes"][f"{f}/{v}"]["pasa"]] for f in FAMILIAS
            }
            go += decision.conclusion(passed) != decision.NO_GO
        row.append(_ci(go, n))
        rows.append(row)
    out += _tabla(head, rows)

    # --- Que la tumba ------------------------------------------------------------------------------
    w("## 2. Que criterio la tumba")
    w("")
    w(
        "Por variante y mundo, fraccion de caminos en que cada criterio no se cumple en al menos uno de los "
        'dos instrumentos (`no pasa`; en el 4, `no medible`: menos trades que el minimo). "Sin centro": '
        "ninguna celda elegible (no medible en las grandes). Entre corchetes, la fraccion de caminos en que "
        "ese criterio es el **unico** que falla (sin el, la variante habria pasado). Como con dos "
        "instrumentos el criterio 5 exige los dos, no figura aparte: falla cuando falla alguno de 1 a 3."
    )
    w("")
    keys = list(CAUSAS)
    for m in mundos:
        cs = by[m]
        n = len(cs)
        w(f"### {_mundo_titulo(m, cal)}")
        w("")
        rows = []
        mas = {}
        for v in VARIANTES_CAL:
            fallas = [_fallas(c["variantes"][v]) for c in cs]
            counts = Counter(k for f in fallas for k in f)
            solo = Counter(next(iter(f)) for f in fallas if len(f) == 1)
            row = [v, _pct(sum(c["variantes"][v]["pasa"] for c in cs) / n)]
            for key in keys:
                row.append(f"{_pct(counts[key] / n)} [{_pct(solo[key] / n)}]")
            rows.append(row)
            mas[v] = _mas(counts)
        out += _tabla(
            ["Variante", "Pasa", "Sin centro", "Crit 1", "Crit 2", "Crit 3", "Crit 4", "Crit 6"], rows
        )
        w("Lo que mas tumba: " + "; ".join(f"{v}: {mas[v]}" for v in VARIANTES_CAL) + ".")
        w("")

    # --- Margenes ----------------------------------------------------------------------------------
    w("## 3. Margenes tipicos")
    w("")
    w(
        "Por comparacion del tablero (`report.labelled`), sobre los caminos con centro y los dos "
        "instrumentos juntos: fraccion que pasa y margen (valor - umbral; positivo es por cuanto paso) como "
        "mediana [p25, p75]. Criterio 6 en bps por lado. El criterio 1 compara las medianas de la vecindad "
        "contra el gate 50/50 sintetico (Sharpe y Calmar) y contra cero (timing)."
    )
    w("")
    for m in mundos:
        cs = by[m]
        w(f"### {_mundo_titulo(m, cal)}")
        w("")
        rows = []
        for crit, label in COMPARACIONES:
            row = [f"{crit}. {label}"]
            for v in VARIANTES_CAL:
                passed, total, margins = 0, 0, []
                for c in cs:
                    entry = c["variantes"][v]
                    if entry["centro"] is None:
                        continue
                    for cc, _inst, lab, _val, _u, marg, _estado in entry["tablero"]:
                        if cc == crit and lab == label:
                            total += 1
                            # Por el margen (el estado diria "no medible" si el instrumento no llego a
                            # la muestra): estricto en 1 y 3 ("supera", "positivo"), "al menos" en 2, 4 y 6.
                            mg = _num(marg)
                            passed += mg is not None and (mg > 0 if crit in (1, 3) else mg >= 0)
                            margins.append(None if mg is None else mg * (1e4 if crit == 6 else 1.0))
                row.append("-" if total == 0 else f"{_pct(passed / total)}: {_q(margins)}")
            rows.append(row)
        out += _tabla(["Comparacion", *VARIANTES_CAL], rows)

    # --- Gate y Sharpe de la celda de referencia ---------------------------------------------------
    w("## 4. El edge plantado: Sharpe neto que da")
    w("")
    w(
        "Sharpe neto (15 bps por lado y funding sintetico) de la celda central de cada familia "
        f"(H2: {_celda('H2')}; H3: {_celda('H3')}) en descubrimiento, sobre los caminos "
        "de cada mundo y los dos instrumentos: media, y mediana [p25, p75]. La intensidad k se calibro "
        'sobre otros caminos (seccion 6) para que "largo y corto" de media 0,5 y 1,0; esta tabla lo '
        "comprueba sobre los caminos evaluados. Al lado, el gate 50/50 sintetico de la ventana de "
        "descubrimiento (Sharpe; mediana [p25, p75])."
    )
    w("")
    rows = []
    for m in mundos:
        cs = by[m]
        row = [_mundo_titulo(m, cal)]
        for v in VARIANTES_CAL:
            vals = [_num(x) for c in cs for x in c["variantes"][v]["sharpe_ref"].values()]
            vals = [x for x in vals if x is not None and math.isfinite(x)]
            row.append(f"{statistics.fmean(vals):.2f}; {_q(vals)}" if vals else "-")
        for f in FAMILIAS:
            vals = [_num(c["gate"][f"{f}/{i}"]["sharpe"]) for c in cs for i in INSTRUMENTOS]
            row.append(_q(vals))
        rows.append(row)
    out += _tabla(["Mundo", *VARIANTES_CAL, "Gate H2 (Sharpe)", "Gate H3 (Sharpe)"], rows)

    # --- Ejes casi inertes -------------------------------------------------------------------------
    w('## 5. Trades compartidos por eje (candidato de "eje casi inerte" desde 90%)')
    w("")
    w(
        "Por variante, eje e instrumento, sobre los caminos con centro: fraccion de caminos en que el eje "
        "es inerte (la regla vigente: toda vecina de la grilla da la misma lista de trades, `inert_axes`); "
        "fraccion en que el **centro** comparte al menos 90% de sus trades con cada vecina del eje "
        "(`shared_trades_fraction`, como la columna del reporte); lo mismo para **todo par de vecinas** "
        "de la grilla a lo largo del eje (la version del candidato analoga a `inert_axes`); y la mediana "
        "del minimo compartido con el centro. El candidato no se aplica en ningun numero de este reporte."
    )
    w("")
    for m in mundos:
        cs = by[m]
        w(f"### {_mundo_titulo(m, cal)}")
        w("")
        rows = []
        for v in VARIANTES_CAL:
            fam = v.split("/")[0]
            con = [c["variantes"][v] for c in cs if c["variantes"][v]["centro"] is not None]
            if not con:
                rows.append([v, "-", "-", "-", "-", "-", "-"])
                continue
            for axis in con[0]["ejes"][INSTRUMENTOS[0]]:
                for inst in INSTRUMENTOS:
                    ax = [e["ejes"][inst][axis] for e in con]
                    rows.append(
                        [
                            v,
                            f"{axis} ({fam})",
                            inst.removesuffix("USDT"),
                            _pct(sum(a["inerte"] for a in ax) / len(ax)),
                            _pct(sum(_num(a["centro_min"]) >= CASI_INERTE for a in ax) / len(ax)),
                            _pct(sum(_num(a["grilla_min"]) >= CASI_INERTE for a in ax) / len(ax)),
                            _q([_num(a["centro_min"]) for a in ax]),
                        ]
                    )
        out += _tabla(
            [
                "Variante",
                "Eje",
                "Instr.",
                "Inerte (exacto)",
                "Centro >= 90%",
                "Grilla >= 90%",
                "Minimo compartido con el centro",
            ],
            rows,
        )

    # --- Declaraciones -----------------------------------------------------------------------------
    w("## 6. Como se armo (declaraciones)")
    w("")
    curva = cal["curva"]
    kk = cal["k"]
    total_runs = sum(c["corridas"] for c in caminos)
    seg = [c["segundos"] for c in caminos]
    decl = [
        "**Todo es sintetico.** Ninguna serie sale de una base; las fechas son las de las ventanas del "
        "pre-registro (1.3), solo para que el largo de cada tramo y la particion (corte interno comun de "
        "H2 y H3) sean los reales. No entra a `corridas.jsonl` ni al N (seccion 4).",
        "**Mismo codigo que las corridas reales.** Cada corrida es `run.run_one` sobre marcos armados en "
        "memoria; las lineas tienen la forma del registro y la decision sale de `report.choose_centers`, "
        "`report.variant_inputs`, `decision.evaluate_variant`, `variant_passes` y `conclusion`. El gate es "
        '`benchmarks.bench_equity("50_50", ...)`. Descubrimiento: toda la grilla, dos variantes, dos '
        "instrumentos; verificacion: el centro y sus vecinas de toda variante con centro (A14).",
        "**Dos instrumentos, no tres en H2.** El paso 11c pide dos instrumentos (BTC y ETH, correlacion "
        "0,85). En H2 el pre-registro busca tambien en PAXG, que da una tercera chance: con tres, el "
        "centro se elige por el segundo mejor y el criterio 5 pide 2 de 3. Aca el centro es el peor de "
        "los dos y el criterio 5 pide los dos: el pase de H2 real puede ser mayor que el de esta tabla.",
        f"**Precio.** Caminata aleatoria geometrica en subpasos de 15 minutos ({SUBPASOS} por vela de 4h): "
        f"volatilidad anual {_coma(VOL['BTCUSDT'])} (BTC) y {_coma(VOL['ETHUSDT'])} (ETH), correlacion "
        f"{_coma(CORRELACION)} de los retornos, sin colas gordas ni volatilidad variable. Apertura = cierre "
        "anterior (sin gaps, como el perpetuo); maximo y minimo, los extremos de los subpasos (algo "
        "menores que los de un camino continuo: los stops se tocan un poco menos). 1d resampleado de "
        "las mismas velas de 4h, solo dias completos.",
        f"**Funding sintetico.** Un evento cada 8 h (00, 08 y 16 UTC) con tasa fija de {_coma(FUNDING_TASA)} "
        "(0,01%: el largo paga y el corto cobra, unos 11% anuales en posicion), para que pase el control "
        "de cobertura del runner. Es la tasa base de Binance; el funding real varia y fue mas alto en las "
        "alzas.",
        f"**Gate 50/50 sintetico.** El de `bench_equity` (trimestral, 15 bps sobre lo que rota), con la "
        f"pata BTC = el BTC sintetico del camino (el perpetuo, no el spot) y un oro sintetico: caminata "
        f"sin deriva de volatilidad anual {_coma(ORO_VOL)}, dias habiles, disponible al dia siguiente.",
        "**Mundo sin edge.** Deriva cero del logaritmo del precio: el precio mediano no se mueve, y el "
        "retorno aritmetico medio es sigma^2/2 por año (comprar y mantener tiene CAGR mediano cero y un "
        "Sharpe medio de cerca de sigma/2, unos 0,3 en BTC). El exceso de timing, que es logaritmico, no "
        "lo ve.",
        f"**Mundo de alza y baja.** Deriva de +{ALZA_BAJA_K:g} desvios anuales (en BTC, "
        f"{ALZA_BAJA_K * VOL['BTCUSDT']:.2f} de retorno log por año) desde la carga hasta la mitad del "
        "tramo de descubrimiento de BTC de cada familia, y de -"
        f"{ALZA_BAJA_K:g} desde ahi hasta el corte interno; verificacion sin deriva. Es una forma de "
        "2020 a 2022, sin edge: un timing que la aprovecha en descubrimiento no tiene con que seguir.",
        f"**Edge plantado.** Tendencia por regimenes: la deriva vale +k o -k desvios anuales, con signo "
        f"alternado (el primero al azar) y regimenes de duracion uniforme entre {REGIMEN_DIAS[0]} y "
        f"{REGIMEN_DIAS[1]} dias, los mismos en los dos instrumentos. Sin deriva neta. Es lo que capturan "
        "H2 (tendencia con EMA y ADX) y H3 (MACD a favor del filtro diario), en los dos sentidos.",
        "**Como se calibro k.** Sobre "
        f"{cal['caminos']} caminos propios (semilla {crudo['semillas']['SEED_CALIBRACION']}, distintos de "
        "los evaluados), con los mismos ruidos para todo k, se corrio la celda central de cada familia en "
        f'"largo y corto" (`run_one`, descubrimiento, BTC y ETH) para k en {list(K_CANDIDATOS)} y se '
        "tomo el Sharpe neto medio (caminos e instrumentos; `metrics.sharpe` del equity de la corrida, con "
        "costos y funding). Para cada objetivo (0,5 y 1,0), k interpola linealmente entre el primer "
        "candidato cuyo Sharpe medio lo alcanza y el anterior. La seccion 4 comprueba el Sharpe que da "
        "sobre los caminos evaluados, en las dos variantes.",
        "Curva de calibracion (Sharpe neto medio por k): "
        + "; ".join(
            f"{f}: " + ", ".join(f"k={float(k):g}: {s:.2f}" for k, s in curva[f].items()) for f in FAMILIAS
        )
        + ". k elegido: "
        + "; ".join(f"{m}: " + ", ".join(f"{f} {kk[m][f]:.2f}" for f in FAMILIAS) for m in kk)
        + ".",
        f"**Semillas.** SEED = {crudo['semillas']['SEED']} (camino p: ruido `SeedSequence([SEED, p])`, "
        "regimenes `[SEED, p, 1]`, oro `[SEED, p, 2]`). Los cuatro mundos comparten el ruido del camino "
        "p: difieren solo en la deriva (numeros aleatorios comunes; los mundos no son muestras "
        "independientes entre si, cada uno si lo es entre sus caminos).",
        "**Simplificaciones.** Sin huecos, sin chicas (solo las grandes: la prioridad no se mide), sin "
        '"pasaria sin funding", costo de 15 bps por lado como en el pre-registro'
        + (
            "; **sin el CAGR al DD objetivo** (`--sin-cagr-dd`: la regla de decision no lo lee)"
            if crudo["sin_cagr_dd"]
            else ""
        )
        + ".",
        f"**Tiempos.** {total_runs} corridas (`run_one`) en {len(caminos)} caminos, con "
        f"{crudo['procesos']} procesos: {crudo['segundos_reloj'] / 3600:.2f} h de reloj"
        + (" (reanudada: sin contar la parte anterior)" if crudo.get("reanudado") else "")
        + f"; calibracion de k, {cal['segundos'] / 60:.1f} min. Por camino: mediana "
        f"{statistics.median(seg):.0f} s (suma de los caminos, {sum(seg) / 3600:.1f} h de proceso).",
    ]
    out += [f"- {d}" for d in decl]
    w("")

    # --- Lo que Santi tiene que decidir ------------------------------------------------------------
    w("## 7. Lo que Santi tiene que decidir")
    w("")

    def fam_rate(m: str, f: str) -> float:
        cs = by[m]
        return sum(any(c["variantes"][f"{f}/{v}"]["pasa"] for v in decision.VARIANTES) for c in cs) / len(cs)

    def worst(m: str) -> str:
        counts = Counter()
        for c in by[m]:
            for v in VARIANTES_CAL:
                counts.update(_fallas(c["variantes"][v]))
        if not counts:
            return "ninguno"
        key = _mas(counts)
        name = "sin centro" if key == "sin centro" else f"el criterio {key}"
        return f"{name} ({_pct(counts[key] / (len(by[m]) * len(VARIANTES_CAL)))} de las variantes-camino)"

    lines = []
    sin = [m for m in ("sin_edge", "alza_baja") if m in by]
    con = [m for m in ("edge_05", "edge_10") if m in by]
    if sin:
        lines.append(
            "**Falso pase (mundos sin edge).** "
            + "; ".join(
                f"{_mundo_titulo(m, cal)}: H2 {_pct(fam_rate(m, 'H2'))}, H3 {_pct(fam_rate(m, 'H3'))}"
                for m in sin
            )
            + "."
        )
    if con:
        lines.append(
            "**Potencia (mundos con edge).** "
            + "; ".join(
                f"{_mundo_titulo(m, cal)}: H2 {_pct(fam_rate(m, 'H2'))}, H3 {_pct(fam_rate(m, 'H3'))}"
                for m in con
            )
            + "."
        )
    lines.append(
        "**El que mas tumba, por mundo** (sumando las cuatro variantes): "
        + "; ".join(f"{m}: {worst(m)}" for m in mundos)
        + "."
    )
    lines.append(
        "**La decision (una vez, antes del paso 12):** confirmar los umbrales de partida de la seccion 5 "
        "o cambiarlos, con lo que muestran los dos mundos sin edge (cuanto pasa algo que no tiene edge) y "
        "los dos con edge (cuanto pasa algo que si). Si se cambian, es un solo commit a "
        "`config/research/exploratorio.yaml` y a la seccion 5 del diseño. Este reporte no propone "
        "ningun cambio."
    )
    lines.append(
        '**El candidato de "eje casi inerte" desde 90%** (seccion 5): confirmarlo o descartarlo con la '
        "seccion 5 de este reporte. Mientras no se confirme, solo cuenta el eje exactamente inerte."
    )
    out += [f"- {x}" for x in lines]
    w("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Alternativas: el mismo crudo con otro umbral
# ---------------------------------------------------------------------------


def _pasa_con(
    entry: dict,
    base: float,
    *,
    fraccion: float | None = None,
    sin: int | None = None,
    minimo: int | None = None,
) -> bool:
    """
    `variant_passes` sobre el tablero guardado de un camino, con un cambio: otra
    fraccion de meseta (el umbral guardado del criterio 2 es `base` x Calmar del
    centro, y el centro no depende de la fraccion), sin el criterio `sin`, o con
    `minimo` instrumentos en lugar de los del criterio 5. Un instrumento no
    medible (criterio 4) sigue sin contar.
    """
    if entry["centro"] is None:
        return False
    ok: dict[str, bool] = {}
    needed = None
    for c, inst, _label, v, u, _m, estado in entry["tablero"]:
        if c == 5:
            needed = _num(u)
            continue
        if estado == NO_MEDIBLE:
            good = False
        elif c == sin:
            good = True
        elif c == 2 and fraccion is not None:
            good = _num(v) >= _num(u) * (fraccion / base)
        else:
            good = estado == PASA
        ok[inst] = ok.get(inst, True) and good
    return sum(ok.values()) >= (needed if minimo is None else minimo)


def render_alternativas(crudo: dict, sha256: str) -> str:
    cal = crudo["calibracion"]
    base = crudo.get("plateau_fraction", FRACCION_DE_PARTIDA)
    mundos = [m for m in MUNDOS if any(c["mundo"] == m for c in crudo["caminos"])]
    by = {m: [c for c in crudo["caminos"] if c["mundo"] == m] for m in mundos}
    for c in crudo["caminos"]:
        for name in VARIANTES_CAL:
            if _pasa_con(c["variantes"][name], base) != c["variantes"][name]["pasa"]:
                raise RuntimeError(f"{c['mundo']} {c['camino']} {name}: el tablero no reproduce su pase")

    def cuenta(m: str, **cambio) -> Counter:
        out = Counter()
        for c in by[m]:
            p = {name: _pasa_con(c["variantes"][name], base, **cambio) for name in VARIANTES_CAL}
            out.update(name for name in VARIANTES_CAL if p[name])
            for f in FAMILIAS:
                out[f] += any(p[f"{f}/{v}"] for v in decision.VARIANTES)
            out["GO"] += any(p.values())
        return out

    def fila(label: str, m: str, **cambio) -> list[str]:
        n = cuenta(m, **cambio)
        total = len(by[m])
        return [label, *(_pct(n[k] / total) for k in (*VARIANTES_CAL, *FAMILIAS)), _ci(n["GO"], total)]

    out: list[str] = []
    w = out.append
    w("# Calibracion sintetica: alternativas de umbral (paso 11c)")
    w("")
    w(
        "Salida de `scripts/exploratorio/calibrate.py alternativas` (no se edita a mano). **No corre "
        "nada**: toma el crudo de la calibracion (los mismos caminos de `CALIBRACION.md`, sha256 "
        f"`{sha256}`) y vuelve a aplicar el pase de cada variante sobre el tablero guardado de cada "
        f"camino, con un cambio por vez. El crudo se corrio con fraccion de meseta {_coma(base)}. El centro "
        "de cada variante es el mismo en todos los casos: su eleccion no usa la fraccion. Todo sintetico, "
        "con las mismas salvedades de `CALIBRACION.md`: ordenes de magnitud, no porcentajes."
    )
    w("")
    w(
        f"Caminos por mundo: {', '.join(f'{m} {len(by[m])}' for m in mundos)}. Los casos comparten "
        "caminos: la diferencia entre dos filas es el numero de caminos que cambian de lado, no dos "
        "muestras independientes. Entre corchetes, el intervalo de Wilson al 95% del GO."
    )
    w("")

    w("## 1. Otra fraccion de meseta (criterio 2)")
    w("")
    w(
        "Criterio 2: el Calmar de la vecina exigida es al menos la fraccion por el Calmar del centro. Por "
        "mundo y fraccion: caminos en que pasa cada variante, cada familia y el GO (H2 o H3)."
    )
    w("")
    head = ["Fraccion", *VARIANTES_CAL, *(f"{f} (familia)" for f in FAMILIAS), "GO (H2 o H3)"]
    for m in mundos:
        w(f"### {_mundo_titulo(m, cal)}")
        w("")
        rows = [fila(_coma(f), m, fraccion=f) for f in FRACCIONES]
        rows.append(fila("sin criterio 2", m, sin=2))
        out += _tabla(head, rows)

    w("## 2. Sin un criterio, o con un solo instrumento")
    w("")
    w(
        f"GO por mundo con la fraccion del crudo ({_coma(base)}) y un cambio por vez: sin el criterio "
        "(sus filas se dan por cumplidas en los instrumentos medibles) o alcanzando con un instrumento "
        "que cumpla 1, 2, 3, 4 y 6 en lugar de los dos. El criterio 4 no figura: no se saca."
    )
    w("")
    casos: list[tuple[str, dict]] = [("Como se corrio", {})]
    casos += [(f"Sin el criterio {c}", {"sin": c}) for c in (1, 2, 3, 6)]
    casos.append(("Con un solo instrumento", {"minimo": 1}))
    rows = [[label, *(_ci(cuenta(m, **cambio)["GO"], len(by[m])) for m in mundos)] for label, cambio in casos]
    out += _tabla(["Caso", *(_mundo_titulo(m, cal) for m in mundos)], rows)
    return "\n".join(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="calibrate.py", description="Calibracion sintetica (paso 11c).")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("correr")
    c.add_argument("--crudo", type=Path, required=True, help="JSON de resultados crudos, fuera del repo")
    c.add_argument("--salida", type=Path, default=DEFAULT_SALIDA)
    c.add_argument("--caminos", type=int, default=CAMINOS)
    c.add_argument("--caminos-calibracion", type=int, default=CAMINOS_CALIBRACION)
    c.add_argument(
        "--procesos",
        type=int,
        default=min(PROCESOS_DEFAULT, PROCESOS_MAX),
        help=f"procesos en paralelo, de 1 a {PROCESOS_MAX} (los hilos de esta maquina menos dos)",
    )
    c.add_argument("--mundos", nargs="+", choices=MUNDOS, default=list(MUNDOS))
    c.add_argument("--sin-cagr-dd", action="store_true", help="saltea el CAGR al DD objetivo")
    c.add_argument("--reanudar", action="store_true", help="sigue desde <crudo>.parcial.jsonl")
    r = sub.add_parser("reporte")
    r.add_argument("--crudo", type=Path, required=True)
    r.add_argument("--salida", type=Path, default=DEFAULT_SALIDA)
    a = sub.add_parser("alternativas")
    a.add_argument("--crudo", type=Path, required=True)
    a.add_argument("--salida", type=Path, default=DEFAULT_ALTERNATIVAS)
    args = p.parse_args(argv)

    if _inside(args.crudo, ROOT):
        print(f"calibrate.py: el crudo va fuera del repo, no en {args.crudo}", file=sys.stderr)
        return 2
    if args.cmd == "alternativas":
        raw = args.crudo.read_bytes()
        text = render_alternativas(json.loads(raw), hashlib.sha256(raw).hexdigest())
        args.salida.write_text(text, encoding="utf-8", newline="\n")
        print(f"reporte escrito en {args.salida}")
        return 0
    if args.cmd == "correr":
        if not 1 <= args.procesos <= PROCESOS_MAX:
            print(f"calibrate.py: --procesos entre 1 y {PROCESOS_MAX}", file=sys.stderr)
            return 2
        crudo = correr(args)
        args.crudo.write_text(json.dumps(crudo, ensure_ascii=True, allow_nan=False), encoding="utf-8")
    else:
        crudo = json.loads(args.crudo.read_text(encoding="utf-8"))
    args.salida.write_text(render(crudo), encoding="utf-8", newline="\n")
    print(f"reporte escrito en {args.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
