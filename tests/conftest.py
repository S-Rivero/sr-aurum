"""
Fixtures compartidos.

_PARAM_POOL es el catalogo canonico de valores de prueba por nombre de
parametro. Los tests genericos (paridad, invariancia por truncamiento) arman
la config de cada regla filtrando este pool por `rule.required_for_validation()`.

Consecuencia deliberada: una regla nueva con un parametro que no este en el
pool hace fallar test_every_rule_param_is_covered. Es el recordatorio de que
toda regla nueva tiene que entrar a los guards genericos.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "indicators"
# Recortes de dumps reales de Binance (ver make_resample_fixture.py).
BINANCE_FIXTURES = Path(__file__).parent / "fixtures" / "binance"
# Recortes de series externas reales (ver make_stooq_fixture.py).
EXTERNAL_FIXTURES = Path(__file__).parent / "fixtures" / "external"
# Referencia externa TA-Lib (F1.10, ver reference/generate.py).
REFERENCE_FIXTURES = Path(__file__).parent / "fixtures" / "reference"
# Tramo real de BTCUSDT 1h (2.000 velas) sobre el que se genero la referencia.
BTC_1H_REFERENCE_CSV = BINANCE_FIXTURES / "BTCUSDT-1h-reference.csv"

# Specs canonicas por kind de indicador (las que usa el generador de fixtures).
INDICATOR_SPECS: dict[str, dict] = {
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

# Valores de prueba por nombre de parametro de regla.
PARAM_POOL: dict[str, object] = {
    "timeframe": "1h",
    "rsi_period": 14,
    "rsi_os": 35,
    "rsi_ob": 70,
    "ema_period": 21,
    "ema_fast": 9,
    "ema_slow": 21,
    "macd_fast": 12,
    "macd_slow": 26,
    "macd_signal": 9,
    "bb_period": 20,
    "bb_std": 2.0,
    "bb_squeeze_window": 10,
    "adx_period": 14,
    "adx_trend_threshold": 25,
    "atr_period": 14,
    "psar_af_start": 0.02,
    "psar_af_step": 0.02,
    "psar_af_max": 0.2,
    "srsi_rsi_period": 14,
    "srsi_stoch_period": 14,
    "srsi_smooth_k": 3,
    "srsi_smooth_d": 3,
    "srsi_os": 20,
    "volume_period": 20,
    "obv_rising_window": 3,
    "volume_high_ratio": 2.0,
    "vsa_wick_ratio": 0.5,
    "williams_r_period": 14,
    "williams_r_os": -80,
    "williams_r_ob": -20,
    "sma_period": 20,
}


def params_for(rule) -> dict:
    """Config valida para una regla, tomada del pool canonico."""
    return {k: PARAM_POOL[k] for k in rule.required_for_validation()}


def load_ohlcv() -> pd.DataFrame:
    """El OHLCV sintetico congelado contra el que se generaron los fixtures."""
    return pd.read_csv(FIXTURES / "ohlcv.csv", index_col="timestamp", parse_dates=True)


def load_btc_1h_reference() -> pd.DataFrame:
    """
    El tramo real de BTCUSDT 1h como OHLCV `float`.

    Se lee igual que en reference/generate.py (`float_precision="round_trip"`):
    TA-Lib y sr-aurum tienen que ver exactamente los mismos `float64`.
    """
    return load_binance_ohlcv(BTC_1H_REFERENCE_CSV)


def load_binance_ohlcv(path: Path) -> pd.DataFrame:
    """Un CSV de velas de Binance con `open_time` en ms, como OHLCV `float` exacto (round trip)."""
    df = pd.read_csv(path, float_precision="round_trip")
    df.index = pd.to_datetime(df["open_time"], unit="ms")
    df.index.name = "timestamp"
    return df[["open", "high", "low", "close", "volume"]]


@pytest.fixture(scope="session")
def ohlcv() -> pd.DataFrame:
    """El OHLCV sintetico congelado contra el que se generaron los fixtures."""
    return load_ohlcv()
