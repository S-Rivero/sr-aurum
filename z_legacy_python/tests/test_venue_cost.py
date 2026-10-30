"""
Costos por escenario con excepcion por par (FASE_2_DISENO.md, D11, D13, DM4; 6.1).
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sr_aurum.domain.account import AssetBook, AssetSpec
from sr_aurum.domain.money import MoneyError, money_context
from sr_aurum.domain.types import InstrumentId
from sr_aurum.venue.cost import (
    CostBook,
    CostError,
    CostModel,
    check_overrides,
    commission,
    entry_fee_rate_in_quote,
    load_cost_scenarios,
)
from sr_aurum.venue.instruments import load_spec_book, neutral_spec_book

D = Decimal
BUY, SELL = +1, -1
REPO = Path(__file__).resolve().parents[1]
COSTS_YAML = REPO / "config" / "venue" / "costs.yaml"
VENUE = REPO / "config" / "venue"
T_2024 = 1704067200000
BTC_SPOT = InstrumentId("spot", "BTCUSDT")
BTC_PERP = InstrumentId("usdm_perp", "BTCUSDT")
PAXG_USDC = InstrumentId("spot", "PAXGUSDC")
PAXG_USDT = InstrumentId("spot", "PAXGUSDT")


@pytest.fixture(autouse=True)
def _money():
    with money_context():
        yield


@pytest.fixture(scope="module")
def scenarios() -> dict[str, CostBook]:
    with money_context():
        return load_cost_scenarios(COSTS_YAML)


@pytest.fixture(scope="module")
def specs():
    with money_context():
        return load_spec_book(VENUE / "instruments.yaml", VENUE / "assets.yaml")


def _model(fee_asset="quote", maker="0.001", taker="0.001", slip="5") -> CostModel:
    return CostModel(maker=D(maker), taker=D(taker), fee_asset=fee_asset, slippage_bps=D(slip))


# ---------------------------------------------------------------------------
# D11: en que activo se cobra
# ---------------------------------------------------------------------------


def test_commission_asset_spot_received_and_perp_quote(specs):
    spot, perp, assets = specs.spec(BTC_SPOT, T_2024), specs.spec(BTC_PERP, T_2024), specs.assets
    received = _model("received", maker="0", taker="0.001")
    # Compra spot con `received`: en BTC, tasa x cantidad, hacia arriba a la precision del BTC
    assert commission(received, "taker", D("600.12"), D("0.01001"), BUY, spot, assets) == (
        "BTC",
        D("0.00001001"),
    )
    assert commission(received, "taker", D("60.012"), D("0.001234"), BUY, spot, assets) == (
        "BTC",
        D("0.00000124"),
    )
    # Venta spot con `received`: en USDT, tasa x quote_qty
    assert commission(received, "taker", D("600.12"), D("0.01001"), SELL, spot, assets) == (
        "USDT",
        D("0.60012"),
    )
    # Spot con `quote`: siempre en USDT, compra y venta
    quote = _model("quote", taker="0.00075")
    for side in (BUY, SELL):
        assert commission(quote, "taker", D("600.123457"), D("0.01"), side, spot, assets) == (
            "USDT",
            D("0.45009260"),
        )
    # USD-M: siempre en USDT
    perp_cost = _model("quote", maker="0.00018", taker="0.00045")
    assert commission(perp_cost, "maker", D("6000.1"), D("0.1"), BUY, perp, assets) == ("USDT", D("1.080018"))
    assert commission(perp_cost, "taker", D("6000.1"), D("0.1"), SELL, perp, assets) == (
        "USDT",
        D("2.700045"),
    )
    # Comision de monto cero: valida (promo maker)
    assert commission(received, "maker", D("600"), D("0.01"), BUY, spot, assets) == ("BTC", D("0"))
    # USD-M no admite `received`
    with pytest.raises(CostError, match="no admite"):
        commission(received, "taker", D("6000"), D("0.1"), BUY, perp, assets)


def test_commission_rejects_bad_arguments(specs):
    spot, assets = specs.spec(BTC_SPOT, T_2024), specs.assets
    with pytest.raises(KeyError, match="Validos"):
        commission(_model(), "market", D("600"), D("0.01"), BUY, spot, assets)  # type: ignore[arg-type]
    with pytest.raises(MoneyError):
        commission(_model(), "taker", 600.0, D("0.01"), BUY, spot, assets)  # type: ignore[arg-type]
    with pytest.raises(MoneyError):
        commission(_model(), "taker", D("600"), D("0.01"), 0, spot, assets)
    with pytest.raises(KeyError):  # el activo de la comision tiene que tener precision
        commission(
            _model(), "taker", D("600"), D("0.01"), BUY, spot, AssetBook([AssetSpec("BTC", D("1E-8"))])
        )


def test_entry_fee_rate_in_quote():
    perp = _model("quote", maker="0.0002", taker="0.0005")
    assert entry_fee_rate_in_quote(perp, BUY, "usdm_perp", "taker") == D("0.0005")
    assert entry_fee_rate_in_quote(perp, SELL, "usdm_perp", "maker") == D("0.0002")
    spot_quote = _model("quote", taker="0.00075")
    assert entry_fee_rate_in_quote(spot_quote, BUY, "spot", "taker") == D("0.00075")
    spot_received = _model("received", taker="0.001")
    assert entry_fee_rate_in_quote(spot_received, BUY, "spot", "taker") == 0  # se cobra en BTC
    with pytest.raises(CostError):
        entry_fee_rate_in_quote(spot_received, BUY, "usdm_perp", "taker")


# ---------------------------------------------------------------------------
# D13: excepcion por par
# ---------------------------------------------------------------------------


def _write(tmp_path: Path, overrides: str) -> Path:
    path = tmp_path / "costs.yaml"
    path.write_text(
        "scenarios:\n"
        "  s:\n"
        "    as_of: 2026-10-09\n"
        '    source: "test"\n'
        "    markets:\n"
        '      spot:      {maker: "0.001", taker: "0.001", fee_asset: received, slippage_bps: "5"}\n'
        '      usdm_perp: {maker: "0.0002", taker: "0.0005", fee_asset: quote, slippage_bps: "5"}\n'
        f"{overrides}",
        encoding="utf-8",
    )
    return path


def test_cost_override_by_pair(tmp_path, specs):
    path = _write(
        tmp_path,
        "    overrides:\n"
        '      - {market: spot, symbol: PAXGUSDT, slippage_bps: "12.5"}\n'
        '      - {market: spot, symbol: PAXGUSDC, taker: "0.00095"}\n',
    )
    book = load_cost_scenarios(path)["s"]
    assert book.overrides() == frozenset({PAXG_USDT, PAXG_USDC})
    # slippage propio de PAXG, comision del mercado
    assert book.model(PAXG_USDT) == _model("received", maker="0.001", taker="0.001", slip="12.5")
    # comision propia (taker), el resto del mercado
    assert book.model(PAXG_USDC) == _model("received", maker="0.001", taker="0.00095", slip="5")
    # sin excepcion: el valor del mercado
    assert book.model(BTC_SPOT) == _model("received", maker="0.001", taker="0.001", slip="5")
    assert book.model(BTC_PERP) == _model("quote", maker="0.0002", taker="0.0005", slip="5")
    check_overrides(book, specs)  # los dos estan en el SpecBook versionado

    # una excepcion sobre un instrumento que no esta en el SpecBook de la corrida: error al armarla
    typo = load_cost_scenarios(
        _write(tmp_path, '    overrides:\n      - {market: spot, symbol: PAXUSDT, taker: "0"}\n')
    )
    with pytest.raises(CostError, match="PAXUSDT"):
        check_overrides(typo["s"], specs)
    with pytest.raises(CostError, match="PAXGUSDC"):
        check_overrides(book, neutral_spec_book([(PAXG_USDT, "PAXG", "USDT", "gold")]))

    # no puede pisar fee_asset
    with pytest.raises(CostError, match="no puede pisar fee_asset"):
        load_cost_scenarios(
            _write(tmp_path, "    overrides:\n      - {market: spot, symbol: PAXGUSDT, fee_asset: quote}\n")
        )


@pytest.mark.parametrize(
    "overrides, match",
    [
        ("    overrides:\n      - {market: spot, symbol: PAXGUSDT}\n", "al menos uno"),
        ('    overrides:\n      - {market: spot, symbol: PAXGUSDT, funding: "0"}\n', "desconocidas"),
        ('    overrides:\n      - {market: tradfi_perp, symbol: XAUUSDT, taker: "0"}\n', "Validos"),
        (
            '    overrides:\n      - {market: spot, symbol: PAXGUSDT, taker: "0"}\n'
            '      - {market: spot, symbol: PAXGUSDT, maker: "0"}\n',
            "repetida",
        ),
        ("    overrides:\n      - {market: spot, symbol: PAXGUSDT, taker: 0.001}\n", "entre comillas"),
        ("    color: rojo\n", "desconocidas"),
    ],
)
def test_cost_yaml_is_validated(tmp_path, overrides, match):
    with pytest.raises((CostError, KeyError), match=match):
        load_cost_scenarios(_write(tmp_path, overrides))


def test_scenario_needs_both_markets_and_perp_only_quote(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text(
        'scenarios:\n  s:\n    as_of: 2026-10-09\n    source: "t"\n    markets:\n'
        '      spot: {maker: "0.001", taker: "0.001", fee_asset: quote, slippage_bps: "5"}\n',
        encoding="utf-8",
    )
    with pytest.raises(CostError, match="cada mercado"):
        load_cost_scenarios(path)
    path.write_text(
        'scenarios:\n  s:\n    as_of: 2026-10-09\n    source: "t"\n    markets:\n'
        '      spot: {maker: "0.001", taker: "0.001", fee_asset: quote, slippage_bps: "5"}\n'
        '      usdm_perp: {maker: "0.001", taker: "0.001", fee_asset: received, slippage_bps: "5"}\n',
        encoding="utf-8",
    )
    with pytest.raises(CostError, match="no admite"):
        load_cost_scenarios(path)
    path.write_text(path.read_text().replace("2026-10-09", '"ayer"'), encoding="utf-8")
    with pytest.raises(CostError, match="as_of"):
        load_cost_scenarios(path)


# ---------------------------------------------------------------------------
# D13: la tabla de la cuenta, en el YAML versionado
# ---------------------------------------------------------------------------


def test_cost_scenarios_carry_the_account_table(scenarios):
    assert set(scenarios) == {
        "exploratorio",
        "sensibilidad",
        "reproduccion",
        "binance_2026_10_bnb",
        "binance_2026_10_sin_bnb",
    }
    bnb, sin = scenarios["binance_2026_10_bnb"], scenarios["binance_2026_10_sin_bnb"]
    for book in (bnb, sin):
        assert book.as_of == "2026-10-09"
        assert "capturas de la cuenta de Santi" in book.source
        assert any("toda la historia" in d for d in book.declarations)
    assert any("BNB" in d for d in bnb.declarations)
    # Con BNB (lo que paga hoy): spot 0,0750 / 0,0750 en la moneda de la cuenta; USD-M 0,0180 / 0,0450
    assert bnb.model(BTC_SPOT) == _model("quote", maker="0.00075", taker="0.00075", slip="5")
    assert bnb.model(BTC_PERP) == _model("quote", maker="0.00018", taker="0.00045", slip="5")
    assert bnb.model(PAXG_USDC) == _model("quote", maker="0.00075", taker="0.0007125", slip="5")
    # Sin BNB: spot 0,1000 / 0,1000 en el activo recibido; USD-M 0,0200 / 0,0500
    assert sin.model(BTC_SPOT) == _model("received", maker="0.0010", taker="0.0010", slip="5")
    assert sin.model(BTC_PERP) == _model("quote", maker="0.0002", taker="0.0005", slip="5")
    assert sin.model(PAXG_USDC) == _model("received", maker="0.0010", taker="0.00095", slip="5")
    # Los del exploratorio: 10 + 5 bps por lado; sensibilidad, el doble; reproduccion, 15 bps de comision
    for market_id in (BTC_SPOT, BTC_PERP):
        assert scenarios["exploratorio"].model(market_id) == _model("quote", "0.0010", "0.0010", "5")
        assert scenarios["sensibilidad"].model(market_id) == _model("quote", "0.0020", "0.0020", "10")
        assert scenarios["reproduccion"].model(market_id) == _model("quote", "0.0015", "0.0015", "0")
    for book in scenarios.values():
        assert book.as_of and book.source


def test_versioned_overrides_are_in_the_versioned_spec_book(scenarios, specs):
    for book in scenarios.values():
        check_overrides(book, specs)


def test_cost_model_refuses_floats_and_impossible_rates():
    with pytest.raises(MoneyError):
        CostModel(maker=0.001, taker=D("0.001"), fee_asset="quote", slippage_bps=D("5"))  # type: ignore[arg-type]
    with pytest.raises(CostError):
        _model(taker="1")
    with pytest.raises(CostError):
        _model(slip="-1")
    with pytest.raises(KeyError, match="Validos"):
        _model("bnb")
