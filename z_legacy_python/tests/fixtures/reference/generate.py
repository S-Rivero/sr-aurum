"""
Genera los fixtures de referencia externa (F1.10) con TA-Lib.

No es un test. Se corre a mano, en una maquina con TA-Lib instalado (NO esta
en `requirements.lock` ni en CI, D1):

    .venv/Scripts/python.exe tests/fixtures/reference/generate.py

Para sumar un indicador sin rearmar el tramo real (no lee `data/raw/` ni sale a
la red; usa el tramo ya versionado):

    .venv/Scripts/python.exe tests/fixtures/reference/generate.py --skip-real-slice

Los tests (`tests/test_indicator_reference.py`) leen solo lo que este script
escribe; ninguno importa `talib`.

DOS PASOS
---------
1. Tramo real de BTC. Baja de Data Vision los dumps MENSUALES de klines 1h de
   BTCUSDT spot de 2024-01, 2024-02 y 2024-03 con su `.CHECKSUM`, verifica el
   sha256, y copia como texto (sin parsear) las primeras `N_REAL` velas a
   `tests/fixtures/binance/BTCUSDT-1h-reference.csv`. Los zips quedan en
   `data/raw/binance/spot/BTCUSDT/klines/` (ignorado por git, D10) y su sha256
   se agrega a `tests/fixtures/binance/sources.json`. Si los zips ya estan en
   disco y coinciden con su `.CHECKSUM`, no toca la red.

   El nombre del archivo no es el `BTCUSDT-1h-slice.csv` que dice el diseño:
   ese nombre ya lo usa el test exacto de resampleo (paso 5, 49 velas).

2. Referencia. Sobre el OHLCV sintetico (`tests/fixtures/indicators/ohlcv.csv`)
   y sobre el tramo real, corre TA-Lib con la llamada de `CALLS` para cada
   `(kind, rol)` y escribe `reference/<dataset>/<kind>.csv` mas `meta.json`
   (version de TA-Lib, llamada exacta por rol, `first_valid` por rol, y el
   sha256 de cada entrada).

EL MAPEO SPEC -> TA-LIB ES EXPLICITO
-----------------------------------
El camino de error de la seccion 5.4 del diseño es llamar a TA-Lib con
parametros que no corresponden al spec y "verificar" contra basura. Por eso
cada llamada esta escrita a mano en `CALLS`, con los parametros sacados del
spec canonico, y el texto exacto va a `meta.json`. Los casos no obvios:

- `srsi`: el spec es K = SMA(k) del estocastico del RSI, D = SMA(d) de K (la
  definicion de TradingView). `talib.STOCHRSI` NO es eso: su `fastk` es el
  estocastico crudo, sin suavizar. La llamada correcta es `talib.STOCH` con
  el RSI como high, low y close: `fastk_period=stoch_period`,
  `slowk_period=k`, `slowd_period=d`, medias simples.
- `macd`: EMA separadas, `talib.EMA(close, fast) - talib.EMA(close, slow)`,
  senal `talib.EMA(linea, signal)`, hist = linea - senal (decisiones del paso
  11, D1). NO `talib.MACD`: siembra la EMA rapida con la SMA de
  `close[slow-fast .. slow-1]` para alinearla con la lenta, una particularidad
  de TA-Lib que TradingView no tiene; difiere de las EMA separadas durante
  ~100 velas despues de `first_valid` (hasta 60 USD en el tramo real).
- `psar`: `talib.SAREXT` con aceleracion inicial = `af_start`, paso =
  `af_step`, maximo = `af_max`, igual en largo y en corto. Devuelve el SAR con
  signo (negativo en tendencia bajista): `psar = abs`, `trend = signo`. Se
  verifica que el modulo coincida con `talib.SAR` cuando `af_start == af_step`.
- Roles derivados sin funcion en TA-Lib (`bb.width`, `bb.pctb`,
  `volume.ratio`): se calculan con la formula del spec sobre las salidas de
  TA-Lib. La llamada en `meta.json` lo dice.
- `volume.vwap`: VWAP rolling, no es un indicador estandar. SIN referencia
  externa; lo verifica un loop naive en el test (D1).
- `volume.obv`: TA-Lib arranca en `volume[0]`, sr-aurum en 0. Se compara salvo
  offset (D1); el CSV guarda el OBV crudo de TA-Lib.

`first_valid` es el primer indice finito de la salida de TA-Lib, medido, no
elegido: no se edita a mano (seccion 10, punto 3).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import talib

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
INDICATORS = REPO / "tests" / "fixtures" / "indicators"
BINANCE = REPO / "tests" / "fixtures" / "binance"
RAW = REPO / "data" / "raw" / "binance" / "spot" / "BTCUSDT" / "klines"

SYNTHETIC_CSV = INDICATORS / "ohlcv.csv"
REAL_CSV = BINANCE / "BTCUSDT-1h-reference.csv"
MONTHS = ["2024-01", "2024-02", "2024-03"]
N_REAL = 2000
DUMP_URL = "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1h/{name}"

KLINE_HEADER = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "trades",
    "taker_buy_volume",
    "taker_buy_quote_volume",
    "ignore",
]

# Specs canonicas. Copia de INDICATOR_SPECS de tests/conftest.py: el script no
# importa del paquete de tests. test_reference_meta_pins_talib_version_and_call
# verifica que coincidan.
SPECS: dict[str, dict] = {
    "rsi": {"period": 14},
    "ema": {"period": 21},
    "macd": {"fast": 12, "slow": 26, "signal": 9},
    "bb": {"period": 20, "std": 2.0},
    "atr": {"period": 14},
    "adx": {"period": 14},
    "psar": {"af_start": 0.02, "af_step": 0.02, "af_max": 0.2},
    "srsi": {"rsi_period": 14, "stoch_period": 14, "k": 3, "d": 3},
    "volume": {"period": 20},
    "williams_r": {"period": 14},
    "sma": {"period": 20},
}


# ---------------------------------------------------------------------------
# Carga de los datasets. Los tests cargan igual (tests/conftest.py).
# ---------------------------------------------------------------------------


def load_synthetic() -> pd.DataFrame:
    return pd.read_csv(SYNTHETIC_CSV, index_col="timestamp", parse_dates=True)


def load_real() -> pd.DataFrame:
    df = pd.read_csv(REAL_CSV, float_precision="round_trip")
    df.index = pd.to_datetime(df["open_time"], unit="ms")
    df.index.name = "timestamp"
    return df[["open", "high", "low", "close", "volume"]]


# ---------------------------------------------------------------------------
# Paso 1: tramo real
# ---------------------------------------------------------------------------


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _text_sha256(path: Path) -> str:
    """sha256 de un archivo de texto con CRLF normalizado a LF.

    `.gitattributes` fija `eol=lf` para los CSV, pero una copia de trabajo vieja
    (anterior al `.gitattributes`) puede quedar en CRLF. El hash que va a
    `meta.json` es del contenido, no del checkout: tiene que dar lo mismo en
    Windows, en un clone nuevo y en el CI. El test usa la misma normalizacion.
    """
    return _sha256(path.read_bytes().replace(b"\r\n", b"\n"))


def _fetch(url: str) -> bytes:
    # El GET https con reintentos del propio paquete; la verificacion es de aca.
    from sr_aurum.data.download import urlopen_fetcher

    data = urlopen_fetcher(url)
    if data is None:
        raise SystemExit(f"404: {url}")
    return data


def _verified_zip(name: str) -> bytes:
    zip_path = RAW / name
    chk_path = RAW / (name + ".CHECKSUM")
    if not chk_path.exists():
        chk_text = _fetch(DUMP_URL.format(name=name + ".CHECKSUM")).decode("utf-8")
    else:
        chk_text = chk_path.read_text(encoding="utf-8")
    parts = chk_text.split()
    if len(parts) != 2 or parts[1] != name:
        raise SystemExit(f"{name}.CHECKSUM inesperado: {chk_text!r}")
    expected = parts[0]
    data = zip_path.read_bytes() if zip_path.exists() else _fetch(DUMP_URL.format(name=name))
    got = _sha256(data)
    if got != expected:
        raise SystemExit(f"checksum distinto en {name}: {got} != {expected}")
    RAW.mkdir(parents=True, exist_ok=True)
    if not zip_path.exists():
        zip_path.write_bytes(data)
    if not chk_path.exists():
        chk_path.write_bytes(chk_text.encode("utf-8"))
    return data


def _rows(data: bytes) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        (inner,) = zf.namelist()
        text = zf.read(inner).decode("utf-8")
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if rows and not rows[0][0].isdigit():
        rows = rows[1:]  # cabecera
    return rows


def build_real_slice() -> None:
    rows: list[list[str]] = []
    sources: dict[str, str] = {}
    for month in MONTHS:
        name = f"BTCUSDT-1h-{month}.zip"
        data = _verified_zip(name)
        sources[name] = _sha256(data)
        rows += _rows(data)
    rows = rows[:N_REAL]
    opens = [int(r[0]) for r in rows]
    if len(rows) != N_REAL:
        raise SystemExit(f"se esperaban {N_REAL} velas, hay {len(rows)}")
    if any(b - a != 3_600_000 for a, b in zip(opens, opens[1:], strict=False)):
        raise SystemExit("el tramo real tiene huecos o velas fuera de la grilla de 1h")
    with REAL_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(KLINE_HEADER)
        w.writerows(rows)
    # Se mezcla con lo que ya habia (make_resample_fixture.py escribe el mismo archivo).
    src_path = BINANCE / "sources.json"
    merged = json.loads(src_path.read_text(encoding="utf-8")) if src_path.exists() else {}
    merged.update(sources)
    src_path.write_bytes((json.dumps(merged, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    first = pd.Timestamp(opens[0], unit="ms")
    last = pd.Timestamp(opens[-1], unit="ms")
    print(f"tramo real: {len(rows)} velas, apertura {first} a {last} UTC")


# ---------------------------------------------------------------------------
# Paso 2: referencia
# ---------------------------------------------------------------------------


def _arrays(df: pd.DataFrame) -> dict[str, np.ndarray]:
    return {c: df[c].to_numpy(dtype=float) for c in ("open", "high", "low", "close", "volume")}


def _ref_rsi(a, s):
    return {"rsi": talib.RSI(a["close"], timeperiod=s["period"])}


def _ref_ema(a, s):
    return {"ema": talib.EMA(a["close"], timeperiod=s["period"])}


def _ref_macd(a, s):
    line = talib.EMA(a["close"], timeperiod=s["fast"]) - talib.EMA(a["close"], timeperiod=s["slow"])
    signal = talib.EMA(line, timeperiod=s["signal"])  # el wrapper saltea los NaN iniciales de la linea
    return {"line": line, "signal": signal, "hist": line - signal}


def _ref_bb(a, s):
    upper, middle, lower = talib.BBANDS(
        a["close"], timeperiod=s["period"], nbdevup=s["std"], nbdevdn=s["std"], matype=talib.MA_Type.SMA
    )
    return {
        "upper": upper,
        "middle": middle,
        "lower": lower,
        "width": (upper - lower) / middle,
        "pctb": (a["close"] - lower) / (upper - lower),
    }


def _ref_atr(a, s):
    return {"atr": talib.ATR(a["high"], a["low"], a["close"], timeperiod=s["period"])}


def _ref_adx(a, s):
    h, lo, c, p = a["high"], a["low"], a["close"], s["period"]
    return {
        "adx": talib.ADX(h, lo, c, timeperiod=p),
        "di_plus": talib.PLUS_DI(h, lo, c, timeperiod=p),
        "di_minus": talib.MINUS_DI(h, lo, c, timeperiod=p),
    }


def _ref_psar(a, s):
    signed = talib.SAREXT(
        a["high"],
        a["low"],
        startvalue=0.0,
        offsetonreverse=0.0,
        accelerationinitlong=s["af_start"],
        accelerationlong=s["af_step"],
        accelerationmaxlong=s["af_max"],
        accelerationinitshort=s["af_start"],
        accelerationshort=s["af_step"],
        accelerationmaxshort=s["af_max"],
    )
    if s["af_start"] == s["af_step"]:
        plain = talib.SAR(a["high"], a["low"], acceleration=s["af_step"], maximum=s["af_max"])
        np.testing.assert_array_equal(np.abs(signed), plain)
    return {"psar": np.abs(signed), "trend": np.sign(signed)}


def _ref_srsi(a, s):
    rsi = talib.RSI(a["close"], timeperiod=s["rsi_period"])
    k, d = talib.STOCH(
        rsi,
        rsi,
        rsi,
        fastk_period=s["stoch_period"],
        slowk_period=s["k"],
        slowk_matype=talib.MA_Type.SMA,
        slowd_period=s["d"],
        slowd_matype=talib.MA_Type.SMA,
    )
    return {"k": k, "d": d}


def _ref_volume(a, s):
    ma = talib.SMA(a["volume"], timeperiod=s["period"])
    return {"ma": ma, "ratio": a["volume"] / ma, "obv": talib.OBV(a["close"], a["volume"])}


def _ref_williams_r(a, s):
    return {"willr": talib.WILLR(a["high"], a["low"], a["close"], timeperiod=s["period"])}


def _ref_sma(a, s):
    return {"sma": talib.SMA(a["close"], timeperiod=s["period"])}


# (funcion, {rol: texto exacto de la llamada}) por kind. El texto va a meta.json.
CALLS = {
    "rsi": (_ref_rsi, {"rsi": "talib.RSI(close, timeperiod=14)"}),
    "ema": (_ref_ema, {"ema": "talib.EMA(close, timeperiod=21)"}),
    "macd": (
        _ref_macd,
        {
            "line": "talib.EMA(close, timeperiod=12) - talib.EMA(close, timeperiod=26)",
            "signal": "talib.EMA(line, timeperiod=9), line = talib.EMA(close, 12) - talib.EMA(close, 26)",
            "hist": "derivado: line - signal, con line y signal de las talib.EMA de arriba (no talib.MACD)",
        },
    ),
    "bb": (
        _ref_bb,
        {
            "upper": "talib.BBANDS(close, timeperiod=20, nbdevup=2.0, nbdevdn=2.0, matype=SMA)[0]",
            "middle": "talib.BBANDS(close, timeperiod=20, nbdevup=2.0, nbdevdn=2.0, matype=SMA)[1]",
            "lower": "talib.BBANDS(close, timeperiod=20, nbdevup=2.0, nbdevdn=2.0, matype=SMA)[2]",
            "width": "derivado: (upper - lower) / middle, con las bandas de talib.BBANDS",
            "pctb": "derivado: (close - lower) / (upper - lower), con las bandas de talib.BBANDS",
        },
    ),
    "atr": (_ref_atr, {"atr": "talib.ATR(high, low, close, timeperiod=14)"}),
    "adx": (
        _ref_adx,
        {
            "adx": "talib.ADX(high, low, close, timeperiod=14)",
            "di_plus": "talib.PLUS_DI(high, low, close, timeperiod=14)",
            "di_minus": "talib.MINUS_DI(high, low, close, timeperiod=14)",
        },
    ),
    "psar": (
        _ref_psar,
        {
            "psar": (
                "abs(talib.SAREXT(high, low, startvalue=0.0, offsetonreverse=0.0, "
                "accelerationinitlong=0.02, accelerationlong=0.02, accelerationmaxlong=0.2, "
                "accelerationinitshort=0.02, accelerationshort=0.02, accelerationmaxshort=0.2)); "
                "== talib.SAR(high, low, acceleration=0.02, maximum=0.2)"
            ),
            "trend": "sign(talib.SAREXT(... mismos parametros ...)): +1 largo, -1 corto",
        },
    ),
    "srsi": (
        _ref_srsi,
        {
            "k": (
                "talib.STOCH(rsi, rsi, rsi, fastk_period=14, slowk_period=3, slowk_matype=SMA, "
                "slowd_period=3, slowd_matype=SMA)[0] con rsi = talib.RSI(close, timeperiod=14)"
            ),
            "d": (
                "talib.STOCH(rsi, rsi, rsi, fastk_period=14, slowk_period=3, slowk_matype=SMA, "
                "slowd_period=3, slowd_matype=SMA)[1] con rsi = talib.RSI(close, timeperiod=14)"
            ),
        },
    ),
    "volume": (
        _ref_volume,
        {
            "ma": "talib.SMA(volume, timeperiod=20)",
            "ratio": "derivado: volume / talib.SMA(volume, timeperiod=20)",
            "obv": "talib.OBV(close, volume); se compara salvo offset (D1)",
        },
    ),
    "williams_r": (_ref_williams_r, {"willr": "talib.WILLR(high, low, close, timeperiod=14)"}),
    "sma": (_ref_sma, {"sma": "talib.SMA(close, timeperiod=20)"}),
}

# Roles sin referencia externa: se verifican de otra forma, escrita aca.
NO_REFERENCE = {
    "volume": {"vwap": "sin referencia externa: loop naive en test_vwap_matches_naive_loop (D1)"},
}

DATASETS = {"synthetic": (load_synthetic, SYNTHETIC_CSV), "btcusdt_1h": (load_real, REAL_CSV)}


def _first_valid(values: np.ndarray) -> int:
    finite = np.flatnonzero(np.isfinite(values))
    if finite.size == 0:
        raise SystemExit("salida de TA-Lib sin ningun valor finito")
    return int(finite[0])


def build_reference() -> None:
    assert set(CALLS) == set(SPECS)
    meta: dict = {
        "talib_version": talib.__version__,
        "talib_compatibility": int(talib.get_compatibility()),
        "unstable_period": "0 para todas las funciones (default de TA-Lib, no se toca)",
        "numpy_version": np.__version__,
        "generator": "tests/fixtures/reference/generate.py",
        "datasets": {},
        "kinds": {},
    }
    first_valid: dict[str, dict[str, int]] = {kind: {} for kind in SPECS}
    for ds_name, (loader, path) in DATASETS.items():
        df = loader()
        arrays = _arrays(df)
        meta["datasets"][ds_name] = {
            "source": path.relative_to(REPO).as_posix(),
            "sha256": _text_sha256(path),
            "rows": len(df),
            "first": str(df.index[0]),
            "last": str(df.index[-1]),
        }
        (OUT / ds_name).mkdir(exist_ok=True)
        for kind, (func, calls) in CALLS.items():
            out = func(arrays, SPECS[kind])
            assert sorted(out) == sorted(calls), kind
            for rol, values in out.items():
                fv = _first_valid(values)
                prev = first_valid[kind].setdefault(rol, fv)
                if prev != fv:
                    raise SystemExit(f"{kind}.{rol}: first_valid distinto entre datasets ({prev} vs {fv})")
            frame = pd.DataFrame(out, index=df.index)
            # repr de 17 digitos: el CSV reproduce el float64 exacto.
            frame.to_csv(OUT / ds_name / f"{kind}.csv", float_format="%.17g", lineterminator="\n")
    for kind, (_, calls) in CALLS.items():
        meta["kinds"][kind] = {
            "spec": SPECS[kind],
            "calls": calls,
            "first_valid": first_valid[kind],
            "no_reference": NO_REFERENCE.get(kind, {}),
        }
    (OUT / "meta.json").write_bytes((json.dumps(meta, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(f"referencia: TA-Lib {talib.__version__}, {len(CALLS)} kinds, datasets {sorted(DATASETS)}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Genera los fixtures de referencia externa (TA-Lib).")
    parser.add_argument(
        "--skip-real-slice",
        action="store_true",
        help=(
            "No rearma el tramo real de BTC (paso 1): no lee data/raw/ ni sale a la red. "
            "Usa el tramo que ya esta en git (tests/fixtures/binance/BTCUSDT-1h-reference.csv), "
            "que `meta.json` fija con su sha256. Para sumar un indicador sin tocar el tramo."
        ),
    )
    args = parser.parse_args(argv)
    sys.path.insert(0, str(REPO / "src"))
    if args.skip_real_slice:
        if not REAL_CSV.exists():
            raise SystemExit(f"--skip-real-slice: falta el tramo real versionado {REAL_CSV}")
        print(f"tramo real: se usa el versionado ({REAL_CSV.relative_to(REPO).as_posix()}), no se rearma")
    else:
        build_real_slice()
    build_reference()


if __name__ == "__main__":
    main()
