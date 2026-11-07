"""
Funding: parseo estricto, paginacion, intervalos derivados, store.

Sin red: la API se simula con un servidor falso que respeta startTime,
endTime y limit como la de Binance (startTime inclusivo). Las respuestas
tienen la forma documentada de /fapi/v1/fundingRate y /fapi/v1/fundingInfo;
los valores son sinteticos.
"""

from __future__ import annotations

import json
import sqlite3
import urllib.parse
from datetime import date

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from sr_aurum.data import funding as funding_module
from sr_aurum.data.candles import SCALE
from sr_aurum.data.download import FetchError
from sr_aurum.data.funding import (
    FUNDING_VENUE,
    PAGE_LIMIT,
    FundingConflict,
    FundingEvent,
    FundingInfo,
    FundingResponseError,
    fetch_funding_history,
    fetch_funding_info,
    insert_funding,
    insert_funding_info,
    interval_changes,
    intervals,
    parse_funding_page,
    read_funding,
    select_perps,
    sync_funding,
    sync_funding_universe,
)
from sr_aurum.data.manifest import UniverseEntry
from sr_aurum.data.schema import open_market_db

_H = 3_600_000
_T0 = 1_568_102_400_000  # 2019-09-10 08:00 UTC


def _item(
    t: int, rate: str = "0.00010000", mark: str | None = "10000.00000000", symbol: str = "BTCUSDT"
) -> dict:
    obj = {"symbol": symbol, "fundingTime": t, "fundingRate": rate}
    if mark is not None:
        obj["markPrice"] = mark
    return obj


def _payload(items: list[dict]) -> bytes:
    return json.dumps(items).encode()


class FakeFapi:
    """Sirve /fapi/v1/fundingRate desde una lista de eventos, con startTime inclusivo."""

    def __init__(self, times: list[int], symbol: str = "BTCUSDT") -> None:
        self.times = sorted(times)
        self.symbol = symbol
        self.calls: list[dict] = []

    def __call__(self, url: str) -> bytes:
        q = {
            k: int(v[0]) if k != "symbol" else v[0]
            for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()
        }
        self.calls.append(q)
        page = [t for t in self.times if q["startTime"] <= t <= q["endTime"]][: q["limit"]]
        return _payload([_item(t, symbol=self.symbol) for t in page])


@pytest.fixture
def conn(tmp_path):
    c = open_market_db(tmp_path / "market.db")
    yield c
    c.close()


# ---------------------------------------------------------------------------
# parse_funding_page
# ---------------------------------------------------------------------------


def test_parse_page_scales_exactly():
    events = parse_funding_page(_payload([_item(_T0, "-0.00037500", "34702.20000000")]), symbol="BTCUSDT")
    assert events == [FundingEvent(_T0, -37_500, 3_470_220_000_000)]


@pytest.mark.parametrize(
    "mutate,match",
    [
        (lambda o: o.pop("fundingRate"), "falta fundingRate"),
        (lambda o: o.update(fundingRate=""), "fundingRate vacio"),
        (lambda o: o.update(fundingRate="abc"), "no es un numero"),
        (lambda o: o.update(fundingRate=None), "fundingRate vacio"),
        (lambda o: o.pop("fundingTime"), "fundingTime ausente"),
        (lambda o: o.update(fundingTime="1568102400000"), "fundingTime ausente o no entero"),
    ],
    ids=["rate-ausente", "rate-vacio", "rate-no-numerico", "rate-null", "time-ausente", "time-texto"],
)
def test_parse_page_missing_field_fails_loud(mutate, match):
    """F2.7 adelantada: nunca un cero contable por .get(..., 0)."""
    obj = _item(_T0)
    mutate(obj)
    with pytest.raises(FundingResponseError, match=match):
        parse_funding_page(_payload([obj]), symbol="BTCUSDT")


def test_json_number_rate_is_rejected_not_floated():
    """Un fundingRate numerico (no texto) no pasa por float: se rechaza por tipo."""
    raw = b'[{"symbol": "BTCUSDT", "fundingTime": 1568102400000, "fundingRate": 0.0001}]'
    with pytest.raises(FundingResponseError, match="fundingRate vacio o de tipo"):
        parse_funding_page(raw, symbol="BTCUSDT")


@pytest.mark.parametrize("mark", [None, ""], ids=["ausente", "vacio"])
def test_mark_price_absent_or_empty_is_null(mark):
    """Solo en markPrice: datos viejos lo traen vacio o no lo traen."""
    (e,) = parse_funding_page(_payload([_item(_T0, mark=mark)]), symbol="BTCUSDT")
    assert e.mark_price is None
    assert e.rate == 10_000


def test_bad_mark_price_is_still_an_error():
    with pytest.raises(FundingResponseError, match="markPrice"):
        parse_funding_page(_payload([_item(_T0, mark="x")]), symbol="BTCUSDT")


def test_foreign_symbol_is_rejected():
    with pytest.raises(FundingResponseError, match="se pidio 'BTCUSDT'"):
        parse_funding_page(_payload([_item(_T0, symbol="ETHUSDT")]), symbol="BTCUSDT")


def test_non_monotonic_timestamps_rejected():
    with pytest.raises(FundingResponseError, match="no creciente"):
        parse_funding_page(_payload([_item(_T0 + 8 * _H), _item(_T0)]), symbol="BTCUSDT")
    with pytest.raises(FundingResponseError, match="no creciente"):
        parse_funding_page(_payload([_item(_T0), _item(_T0)]), symbol="BTCUSDT")


def test_404_and_garbage_are_errors():
    with pytest.raises(FundingResponseError, match="404"):
        parse_funding_page(None, symbol="BTCUSDT")
    with pytest.raises(FundingResponseError, match="JSON"):
        parse_funding_page(b"<html>", symbol="BTCUSDT")
    with pytest.raises(FundingResponseError, match="lista"):
        parse_funding_page(b'{"code": -1121, "msg": "Invalid symbol."}', symbol="BTCUSDT")


@given(units=st.integers(-(10**7), 10**7))
def test_rate_sign_and_scale_roundtrip(units):
    """Tasas con signo y 8 decimales: texto -> entero exacto, ida y vuelta."""
    sign = "-" if units < 0 else ""
    text = f"{sign}{abs(units) // SCALE}.{abs(units) % SCALE:08d}"
    (e,) = parse_funding_page(_payload([_item(_T0, rate=text)]), symbol="BTCUSDT")
    assert e.rate == units


# ---------------------------------------------------------------------------
# Paginacion
# ---------------------------------------------------------------------------


def test_pagination_advances_and_stops():
    """
    Tres paginas: 1000, 1000 y 17. startTime avanza al ultimo fundingTime + 1:
    con el mismo valor, la API (startTime inclusivo) devolveria de nuevo el
    ultimo evento al principio de la pagina siguiente.
    """
    times = [_T0 + i * 8 * _H for i in range(2 * PAGE_LIMIT + 17)]
    api = FakeFapi(times)
    events = fetch_funding_history("BTCUSDT", _T0, times[-1] + _H, http=api)
    assert [e.funding_time_ms for e in events] == times
    assert [c["startTime"] for c in api.calls] == [_T0, times[999] + 1, times[1999] + 1]


def test_reusing_the_last_timestamp_would_repeat_an_event():
    """La contracara: con startTime = ultimo fundingTime, la pagina siguiente lo repite y se rechaza."""
    times = [_T0 + i * 8 * _H for i in range(PAGE_LIMIT + 5)]
    api = FakeFapi(times)
    q = urllib.parse.urlencode(
        {"symbol": "BTCUSDT", "startTime": times[999], "endTime": times[-1], "limit": 1000}
    )
    repeated = parse_funding_page(api(f"https://fapi.binance.com/fapi/v1/fundingRate?{q}"), symbol="BTCUSDT")
    assert repeated[0].funding_time_ms == times[999]


def test_page_overlapping_previous_one_is_rejected():
    first = [_item(_T0 + i * 8 * _H) for i in range(PAGE_LIMIT)]
    second = [_item(_T0 + 999 * 8 * _H)]  # repite el ultimo

    pages = iter([_payload(first), _payload(second)])
    with pytest.raises(FundingResponseError, match="no posterior"):
        fetch_funding_history("BTCUSDT", _T0, _T0 + 10_000 * _H, http=lambda url: next(pages))


def test_single_instant_range_returns_its_event():
    """end_ms es inclusivo en la API: [t, t] con un evento en t lo devuelve, en una llamada."""
    api = FakeFapi([_T0, _T0 + 8 * _H])
    events = fetch_funding_history("BTCUSDT", _T0, _T0, http=api)
    assert [e.funding_time_ms for e in events] == [_T0]
    assert len(api.calls) == 1


def test_empty_history_is_one_call():
    api = FakeFapi([])
    assert fetch_funding_history("BTCUSDT", _T0, _T0 + _H, http=api) == []
    assert len(api.calls) == 1


# ---------------------------------------------------------------------------
# Intervalos derivados
# ---------------------------------------------------------------------------


def _store(conn, times: list[int]) -> None:
    insert_funding(conn, FUNDING_VENUE, "BTCUSDT", [FundingEvent(t, 10_000, None) for t in times])


def test_intervals_are_derived_not_assumed(conn):
    """F1.7: tramos de 8h, 4h y 1h salen de la serie, con los milisegundos reales."""
    times = [_T0 + i * 8 * _H for i in range(4)]
    times += [times[-1] + i * 4 * _H + 3 for i in range(1, 4)]  # milisegundos de mas
    times += [times[-1] + i * _H for i in range(1, 3)]
    _store(conn, times)
    iv = intervals(conn, FUNDING_VENUE, "BTCUSDT")
    assert np.isnan(iv["hours"].iloc[0])  # el primero no tiene anterior: no se asume 8
    changes = interval_changes(conn, FUNDING_VENUE, "BTCUSDT")
    assert changes["hours"].tolist() == [8, 4, 1]
    assert changes["from_ms"].tolist() == [times[0], times[3], times[6]]
    assert changes["to_ms"].tolist() == [times[3], times[6], times[8]]


def test_single_event_has_no_interval(conn):
    _store(conn, [_T0])
    assert np.isnan(intervals(conn, FUNDING_VENUE, "BTCUSDT")["hours"].iloc[0])
    assert interval_changes(conn, FUNDING_VENUE, "BTCUSDT").empty


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


def test_spot_funding_is_rejected_by_schema(conn):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        insert_funding(conn, "spot", "BTCUSDT", [FundingEvent(_T0, 1, None)])
    assert not conn.in_transaction


def test_reinsert_is_idempotent_and_conflict_raises(conn):
    events = [FundingEvent(_T0 + i * 8 * _H, 10_000, None) for i in range(3)]
    assert insert_funding(conn, FUNDING_VENUE, "BTCUSDT", events).inserted == 3
    rep = insert_funding(conn, FUNDING_VENUE, "BTCUSDT", events)
    assert (rep.inserted, rep.skipped_identical) == (0, 3)
    with pytest.raises(FundingConflict, match=f"fundingTime={_T0}"):
        insert_funding(conn, FUNDING_VENUE, "BTCUSDT", [FundingEvent(_T0, 10_000, 5)])


@pytest.mark.parametrize("revised_first", [True, False], ids=["revised_first", "new_first"])
def test_conflict_rolls_back_the_whole_batch(conn, revised_first):
    """
    Un lote con un evento que revisa el rate de uno guardado y uno nuevo: la
    revision es un conflicto, no un update ni un skip; no queda nada del lote
    y el guardado conserva su rate.
    """
    _store(conn, [_T0])
    revised = FundingEvent(_T0, 99_999, None)
    new = FundingEvent(_T0 + 8 * _H, 10_000, None)
    batch = [revised, new] if revised_first else [new, revised]
    with pytest.raises(FundingConflict, match=f"fundingTime={_T0}"):
        insert_funding(conn, FUNDING_VENUE, "BTCUSDT", batch)
    assert not conn.in_transaction
    df = read_funding(conn, FUNDING_VENUE, "BTCUSDT", _T0, _T0 + 24 * _H)
    assert [int(t.value // 1_000_000) for t in df.index] == [_T0]
    assert df["rate"].tolist() == [10_000]


def test_read_funding_is_half_open(conn):
    """
    Dos lecturas contiguas no pueden cobrar dos veces el funding del borde:
    cada evento cae en exactamente una de las dos ventanas.
    """
    times = [_T0, _T0 + 8 * _H, _T0 + 16 * _H]
    insert_funding(conn, FUNDING_VENUE, "BTCUSDT", [FundingEvent(t, 10_000, None) for t in times])
    first = read_funding(conn, FUNDING_VENUE, "BTCUSDT", _T0, _T0 + 8 * _H)
    second = read_funding(conn, FUNDING_VENUE, "BTCUSDT", _T0 + 8 * _H, _T0 + 24 * _H)
    assert [int(t.value // 1_000_000) for t in first.index] == [_T0]
    seen = [int(t.value // 1_000_000) for t in first.index.append(second.index)]
    assert sorted(seen) == times
    assert int(first["rate"].sum() + second["rate"].sum()) == 30_000


def test_read_funding_keeps_integers_and_real_timestamps(conn):
    insert_funding(
        conn,
        FUNDING_VENUE,
        "BTCUSDT",
        [FundingEvent(_T0 + 7, -37_500, None), FundingEvent(_T0 + 8 * _H, 1, 2)],
    )
    df = read_funding(conn, FUNDING_VENUE, "BTCUSDT", _T0, _T0 + 9 * _H)
    assert df["rate"].tolist() == [-37_500, 1]
    assert df["mark_price"].isna().tolist() == [True, False]
    assert str(df.index.tz) == "UTC"
    assert int(df.index[0].value // 1_000_000) == _T0 + 7


def test_sync_funding_includes_an_event_exactly_at_now(conn):
    api = FakeFapi([_T0])
    rep = sync_funding(conn, "BTCUSDT", since_ms=_T0, http=api, now_ms=_T0)
    assert rep.inserted == 1


def test_sync_funding_resumes_after_last_event(conn):
    times = [_T0 + i * 8 * _H for i in range(10)]
    api = FakeFapi(times)
    rep = sync_funding(conn, "BTCUSDT", since_ms=_T0, http=api, now_ms=times[5])
    assert rep.inserted == 6
    rep = sync_funding(conn, "BTCUSDT", since_ms=_T0, http=api, now_ms=times[-1])
    assert (rep.inserted, rep.skipped_identical) == (4, 0)
    assert api.calls[-1]["startTime"] == times[5] + 1


def _ranges(api: FakeFapi) -> list[tuple[int, int]]:
    return [(c["startTime"], c["endTime"]) for c in api.calls]


def _stored_times(conn, symbol: str = "BTCUSDT") -> list[int]:
    return [
        r[0]
        for r in conn.execute(
            "SELECT funding_time_ms FROM funding WHERE venue = ? AND symbol = ? ORDER BY funding_time_ms",
            (FUNDING_VENUE, symbol),
        )
    ]


def test_sync_funding_backfills_before_the_first_stored_event(conn):
    """
    Paso 2 del exploratorio: la base ya tiene funding desde una fecha y el
    `since` se adelanta. Se baja lo que falta antes del primer evento y lo
    nuevo despues del ultimo, cada tramo con su rango; nada se duplica y la
    segunda corrida no inserta ni pide nada.
    """
    times = [_T0 + i * 8 * _H for i in range(12)]
    api = FakeFapi(times)
    sync_funding(conn, "BTCUSDT", since_ms=times[4], http=api, now_ms=times[9])
    assert _stored_times(conn) == times[4:10]

    api.calls.clear()
    rep = sync_funding(conn, "BTCUSDT", since_ms=times[0], http=api, now_ms=times[11])
    assert (rep.inserted, rep.skipped_identical) == (6, 0)
    assert _ranges(api) == [(times[0], times[4] - 1), (times[9] + 1, times[11])]
    assert _stored_times(conn) == times

    # Segunda corrida: since igual al primer evento y nada nuevo hasta now.
    api.calls.clear()
    rep = sync_funding(conn, "BTCUSDT", since_ms=times[0], http=api, now_ms=times[11])
    assert (rep.inserted, rep.skipped_identical) == (0, 0)
    assert api.calls == []

    # since posterior al primer evento: no hay tramo hacia atras y lo guardado
    # antes de since no se borra.
    rep = sync_funding(conn, "BTCUSDT", since_ms=times[6], http=api, now_ms=times[11] + 8 * _H)
    assert (rep.inserted, rep.skipped_identical) == (0, 0)
    assert _ranges(api) == [(times[11] + 1, times[11] + 8 * _H)]
    assert _stored_times(conn) == times


def test_sync_funding_backfill_paginates_up_to_the_first_event(conn):
    """El tramo hacia atras pagina como cualquier otro, con endTime = primero - 1 en cada pagina."""
    times = [_T0 + i * 8 * _H for i in range(2 * PAGE_LIMIT + 50)]
    api = FakeFapi(times)
    first = times[2 * PAGE_LIMIT + 10]
    sync_funding(conn, "BTCUSDT", since_ms=first, http=api, now_ms=times[-1])
    api.calls.clear()
    rep = sync_funding(conn, "BTCUSDT", since_ms=_T0, http=api, now_ms=times[-1])
    assert rep.inserted == 2 * PAGE_LIMIT + 10
    assert _ranges(api) == [
        (_T0, first - 1),
        (times[PAGE_LIMIT - 1] + 1, first - 1),
        (times[2 * PAGE_LIMIT - 1] + 1, first - 1),
    ]
    assert _stored_times(conn) == times


def test_sync_funding_empty_backfill_costs_one_call_per_run(conn):
    """
    Decision explicita: si la API no tiene nada antes del primer evento (el
    perpetuo se listo despues del `since`), cada corrida pide de nuevo ese
    tramo y recibe una pagina vacia. Es UNA llamada por corrida, no inserta
    nada, y no se guarda ninguna marca.
    """
    times = [_T0 + i * 8 * _H for i in range(5)]
    since = _T0 - 56 * _H  # dos dias y pico antes del primer evento
    api = FakeFapi(times)
    rep = sync_funding(conn, "BTCUSDT", since_ms=since, http=api, now_ms=times[-1])
    assert rep.inserted == 5
    for _ in range(2):
        api.calls.clear()
        rep = sync_funding(conn, "BTCUSDT", since_ms=since, http=api, now_ms=times[-1])
        assert (rep.inserted, rep.skipped_identical) == (0, 0)
        assert _ranges(api) == [(since, _T0 - 1)]
    assert _stored_times(conn) == times


def test_sync_funding_backfill_failure_inserts_nothing(conn):
    """
    Los dos tramos van en una sola transaccion: si el de atras falla, tampoco
    queda lo nuevo de adelante, y la corrida siguiente lo pide todo de nuevo.
    """
    times = [_T0 + i * 8 * _H for i in range(10)]
    api = FakeFapi(times)
    sync_funding(conn, "BTCUSDT", since_ms=times[4], http=api, now_ms=times[7])

    def http(url):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if int(q["endTime"][0]) < times[4]:
            raise FetchError("503 en el tramo hacia atras")
        return api(url)

    with pytest.raises(FetchError, match="hacia atras"):
        sync_funding(conn, "BTCUSDT", since_ms=times[0], http=http, now_ms=times[-1])
    assert _stored_times(conn) == times[4:8]
    rep = sync_funding(conn, "BTCUSDT", since_ms=times[0], http=api, now_ms=times[-1])
    assert rep.inserted == 6
    assert _stored_times(conn) == times


class _RangeBlindFapi(FakeFapi):
    """Una API defectuosa que ignora un borde del rango pedido: `startTime` o `endTime`."""

    def __init__(self, times: list[int], *, ignore: str) -> None:
        super().__init__(times)
        self.ignore = ignore

    def __call__(self, url: str) -> bytes:
        q = {
            k: int(v[0])
            for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()
            if k != "symbol"
        }
        self.calls.append(q)
        lo = -(10**18) if self.ignore == "start" else q["startTime"]
        hi = 10**18 if self.ignore == "end" else q["endTime"]
        return _payload([_item(t) for t in self.times if lo <= t <= hi][: q["limit"]])


def test_fetch_rejects_an_event_before_start_ms():
    times = [_T0 + i * 8 * _H for i in range(6)]
    api = _RangeBlindFapi(times, ignore="start")
    with pytest.raises(FundingResponseError, match=rf"{times[0]}.*fuera del rango.*{times[2]}"):
        fetch_funding_history("BTCUSDT", times[2], times[3], http=api)


def test_fetch_rejects_an_event_after_end_ms():
    times = [_T0 + i * 8 * _H for i in range(6)]
    api = _RangeBlindFapi(times, ignore="end")
    with pytest.raises(FundingResponseError, match=rf"{times[4]}.*fuera del rango.*{times[3]}"):
        fetch_funding_history("BTCUSDT", times[2], times[3], http=api)


def test_fetch_accepts_events_exactly_on_both_bounds():
    times = [_T0 + i * 8 * _H for i in range(6)]
    got = fetch_funding_history("BTCUSDT", times[2], times[4], http=FakeFapi(times))
    assert [e.funding_time_ms for e in got] == times[2:5]


def test_sync_funding_backward_leg_out_of_range_inserts_nothing(conn):
    """La API ignora `startTime` en el tramo hacia atras: un evento anterior a `since` no entra al store."""
    times = [_T0 + i * 8 * _H for i in range(10)]
    healthy = FakeFapi(times)
    sync_funding(conn, "BTCUSDT", since_ms=times[4], http=healthy, now_ms=times[7])

    blind = _RangeBlindFapi(times, ignore="start")
    with pytest.raises(FundingResponseError, match="fuera del rango"):
        sync_funding(conn, "BTCUSDT", since_ms=times[2], http=blind, now_ms=times[9])
    assert _stored_times(conn) == times[4:8]

    rep = sync_funding(conn, "BTCUSDT", since_ms=times[2], http=healthy, now_ms=times[9])
    assert rep.inserted == 4  # times[2], times[3] y times[8], times[9]
    assert _stored_times(conn) == times[2:]


def test_sync_funding_forward_leg_out_of_range_inserts_nothing_even_the_good_backward_leg(conn):
    """La API ignora `endTime`: el tramo hacia adelante trae eventos posteriores a `now`. Rollback de todo."""
    times = [_T0 + i * 8 * _H for i in range(10)]
    healthy = FakeFapi(times)
    sync_funding(conn, "BTCUSDT", since_ms=times[4], http=healthy, now_ms=times[7])

    def http(url):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if int(q["startTime"][0]) > times[7]:  # tramo hacia adelante
            return _RangeBlindFapi(times, ignore="end")(url)
        return healthy(url)

    with pytest.raises(FundingResponseError, match="fuera del rango"):
        sync_funding(conn, "BTCUSDT", since_ms=times[2], http=http, now_ms=times[8])
    assert _stored_times(conn) == times[4:8]  # tampoco quedo el tramo de atras

    rep = sync_funding(conn, "BTCUSDT", since_ms=times[2], http=healthy, now_ms=times[8])
    assert rep.inserted == 3  # times[2], times[3], times[8]
    assert _stored_times(conn) == times[2:9]


def test_sync_funding_out_of_range_timestamp_is_a_symbol_error_not_an_integrity_error(conn):
    """N1: un fundingTime absurdo (viola el CHECK del schema) ya no sale como sqlite3.IntegrityError."""
    api = lambda url: _payload([_item(10**9)])  # noqa: E731  (1970: antes de 2017)
    res = sync_funding_universe(conn, [_perp("BTCUSDT")], http=api, now_ms=_T0)
    assert [f.error_type for f in res.failures] == ["FundingResponseError"]
    assert _stored_times(conn) == []


def test_sync_funding_asks_only_up_to_now_when_now_precedes_the_first_event(conn):
    """`min(primero - 1, now)`: con `now` antes del primer evento, el tramo hacia atras no pasa de `now`."""
    times = [_T0 + i * 8 * _H for i in range(10)]
    api = FakeFapi(times)
    sync_funding(conn, "BTCUSDT", since_ms=times[5], http=api, now_ms=times[7])
    api.calls.clear()
    rep = sync_funding(conn, "BTCUSDT", since_ms=times[0], http=api, now_ms=times[2])
    assert _ranges(api) == [(times[0], times[2])]
    assert rep.inserted == 3
    assert _stored_times(conn) == times[0:3] + times[5:8]


# ---------------------------------------------------------------------------
# fundingInfo
# ---------------------------------------------------------------------------

_INFO = [
    {
        "symbol": "BLZUSDT",
        "adjustedFundingRateCap": "0.02500000",
        "adjustedFundingRateFloor": "-0.02500000",
        "fundingIntervalHours": 4,
        "disclaimer": False,
    },
    {"symbol": "DOGEUSDT", "fundingIntervalHours": 8, "disclaimer": False},
]


def test_funding_info_only_lists_adjusted_symbols(conn):
    """Un simbolo ausente (BTCUSDT) no es error y no se inventa su fila."""
    infos = fetch_funding_info(http=lambda url: _payload(_INFO))
    assert infos == [
        FundingInfo("BLZUSDT", 4, 2_500_000, -2_500_000),
        FundingInfo("DOGEUSDT", 8, None, None),
    ]
    assert insert_funding_info(conn, FUNDING_VENUE, infos, fetched_at_ms=_T0) == 2
    stored = {r[0] for r in conn.execute("SELECT symbol FROM funding_info")}
    assert stored == {"BLZUSDT", "DOGEUSDT"}


@pytest.mark.parametrize("hours", [3, "8", None])
def test_funding_info_bad_interval_is_rejected(hours):
    bad = [{"symbol": "X1234", "fundingIntervalHours": hours}]
    with pytest.raises(FundingResponseError, match="fundingIntervalHours|intervalo"):
        fetch_funding_info(http=lambda url: _payload(bad))


# ---------------------------------------------------------------------------
# sync_funding_universe
# ---------------------------------------------------------------------------

_SINCE = date(2019, 9, 10)


def _perp(symbol: str) -> UniverseEntry:
    return UniverseEntry(venue="usdm_perp", symbol=symbol, since=_SINCE)


class MultiFapi:
    """fundingRate por simbolo y fundingInfo, como la API."""

    def __init__(self, times: dict[str, list[int]], info: list[dict] | None = None) -> None:
        self.apis = {s: FakeFapi(t, symbol=s) for s, t in times.items()}
        self.info = info if info is not None else []
        self.calls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        if url.endswith("/fapi/v1/fundingInfo"):
            return _payload(self.info)
        symbol = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["symbol"][0]
        return self.apis[symbol](url)


def test_universe_sync_uses_since_and_stores_info_only_for_universe_symbols(conn):
    times = [_T0 + i * 8 * _H for i in range(3)]
    info = [
        {"symbol": "BTCUSDT", "fundingIntervalHours": 8},
        {"symbol": "BLZUSDT", "fundingIntervalHours": 4},  # no es del universo
    ]
    api = MultiFapi({"BTCUSDT": times, "ETHUSDT": times}, info)
    universe = [
        _perp("BTCUSDT"),
        _perp("ETHUSDT"),
        UniverseEntry(venue="spot", symbol="BTCUSDT", since=_SINCE),
    ]
    result = sync_funding_universe(conn, select_perps(universe), http=api, now_ms=times[-1])
    assert [(r.symbol, r.inserted) for r in result.reports] == [("BTCUSDT", 3), ("ETHUSDT", 3)]
    assert result.failures == []
    assert result.infos_stored == 1
    assert {r[0] for r in conn.execute("SELECT symbol FROM funding_info")} == {"BTCUSDT"}
    first_call = urllib.parse.parse_qs(urllib.parse.urlsplit(api.calls[0]).query)
    assert int(first_call["startTime"][0]) == 1_568_073_600_000  # 2019-09-10 00:00 UTC


def test_universe_sync_isolates_symbol_failures(conn):
    times = [_T0]
    api = MultiFapi({"BTCUSDT": times, "ETHUSDT": times})
    api.apis["BTCUSDT"].symbol = "XRPUSDT"  # responde con otro simbolo
    result = sync_funding_universe(conn, [_perp("BTCUSDT"), _perp("ETHUSDT")], http=api, now_ms=_T0)
    assert [r.symbol for r in result.reports] == ["ETHUSDT"]
    (f,) = result.failures
    assert (f.where, f.symbol, f.error_type) == (FUNDING_VENUE, "BTCUSDT", "FundingResponseError")


def test_select_perps_filters_by_venue_and_symbols():
    """La unica copia de "que simbolos pagan funding" (hallazgo 9)."""
    spot = UniverseEntry(venue="spot", symbol="PAXGUSDT", since=_SINCE)
    universe = [_perp("BTCUSDT"), _perp("ETHUSDT"), spot]
    assert [e.symbol for e in select_perps(universe)] == ["BTCUSDT", "ETHUSDT"]
    assert [e.symbol for e in select_perps(universe, ["ETHUSDT"])] == ["ETHUSDT"]
    assert select_perps(universe, []) == []
    with pytest.raises(ValueError, match="DOGEUSDT"):
        select_perps(universe, ["DOGEUSDT"])
    with pytest.raises(ValueError, match="PAXGUSDT"):
        select_perps(universe, ["PAXGUSDT"])  # esta en el universo, pero es spot


def test_universe_sync_rejects_non_perpetual_entries(conn):
    spot = UniverseEntry(venue="spot", symbol="BTCUSDT", since=_SINCE)
    with pytest.raises(ValueError, match="select_perps"):
        sync_funding_universe(conn, [spot], http=MultiFapi({}), now_ms=_T0)


def test_universe_sync_syncs_exactly_the_given_perps(conn):
    api = MultiFapi({"BTCUSDT": [_T0], "ETHUSDT": [_T0]})
    result = sync_funding_universe(conn, [_perp("ETHUSDT")], http=api, now_ms=_T0)
    assert [r.symbol for r in result.reports] == ["ETHUSDT"]


def test_universe_sync_unexpected_error_propagates(conn):
    def broken(url):
        raise TypeError("bug simulado")

    with pytest.raises(TypeError, match="bug simulado"):
        sync_funding_universe(conn, [_perp("BTCUSDT")], http=broken, now_ms=_T0)


def test_universe_sync_error_in_funding_info_propagates(conn):
    """
    fundingRate responde bien y fundingInfo lanza un error inesperado: se
    propaga con su traceback, no queda anotado como falla (CLI-F2).
    """
    api = MultiFapi({"BTCUSDT": [_T0]})

    def http(url):
        if url.endswith("/fapi/v1/fundingInfo"):
            raise TypeError("bug en fundingInfo")
        return api(url)

    with pytest.raises(TypeError, match="bug en fundingInfo"):
        sync_funding_universe(conn, [_perp("BTCUSDT")], http=http, now_ms=_T0)


@pytest.mark.parametrize("error_type", ["FetchError", "FundingConflict", "FundingResponseError"])
def test_universe_sync_isolates_each_symbol_error_class(conn, error_type, monkeypatch):
    """Cada clase de error de simbolo se aisla y el siguiente perpetuo se sincroniza (CLI-F3, CLI-F4)."""
    api = MultiFapi({"BTCUSDT": [_T0], "ETHUSDT": [_T0]})
    http = api
    if error_type == "FetchError":

        def http(url):
            if "symbol=BTCUSDT" in url:
                raise FetchError("503 despues de los reintentos")
            return api(url)

    elif error_type == "FundingConflict":
        # Con el chequeo de rango (V1) una API que devuelve lo ya guardado ya no llega al
        # conflicto: falla antes, por fuera de rango. Se fuerza el conflicto en el alta.
        real_insert = funding_module.insert_funding

        def insert_with_conflict(conn_, venue, symbol, events):
            if symbol == "BTCUSDT":
                raise FundingConflict("BTCUSDT: almacenado distinto de nuevo")
            return real_insert(conn_, venue, symbol, events)

        monkeypatch.setattr(funding_module, "insert_funding", insert_with_conflict)
    else:
        api.apis["BTCUSDT"].symbol = "XRPUSDT"
    result = sync_funding_universe(conn, [_perp("BTCUSDT"), _perp("ETHUSDT")], http=http, now_ms=_T0 + 8 * _H)
    assert [r.symbol for r in result.reports] == ["ETHUSDT"]
    (f,) = result.failures
    assert (f.symbol, f.error_type) == ("BTCUSDT", error_type)


def test_universe_sync_does_not_store_info_of_failed_symbols(conn):
    """fundingInfo se guarda solo de los simbolos sincronizados (CLI-F10)."""
    info = [
        {"symbol": "BTCUSDT", "fundingIntervalHours": 8},
        {"symbol": "ETHUSDT", "fundingIntervalHours": 4},
    ]
    api = MultiFapi({"BTCUSDT": [_T0], "ETHUSDT": [_T0]}, info)
    api.apis["BTCUSDT"].symbol = "XRPUSDT"  # BTCUSDT falla
    result = sync_funding_universe(conn, [_perp("BTCUSDT"), _perp("ETHUSDT")], http=api, now_ms=_T0)
    assert result.infos_stored == 1
    assert {r[0] for r in conn.execute("SELECT symbol FROM funding_info")} == {"ETHUSDT"}


def test_universe_sync_backfills_after_since_moves_earlier(conn):
    """
    El caso real del paso 2: SOL tenia funding desde 2022-09-01 y el universo
    adelanta su `since` a 2021-03-01 (A3). La sincronizacion baja lo anterior.
    """
    t_new_since = 1_614_556_800_000  # 2021-03-01 00:00 UTC
    t_old_since = 1_661_990_400_000  # 2022-09-01 00:00 UTC
    times = list(range(t_new_since, t_old_since + 30 * 8 * _H, 8 * _H))
    api = MultiFapi({"SOLUSDT": times})
    old = UniverseEntry(venue="usdm_perp", symbol="SOLUSDT", since=date(2022, 9, 1))
    new = UniverseEntry(venue="usdm_perp", symbol="SOLUSDT", since=date(2021, 3, 1))
    sync_funding_universe(conn, [old], http=api, now_ms=times[-1])
    assert _stored_times(conn, "SOLUSDT")[0] == t_old_since
    result = sync_funding_universe(conn, [new], http=api, now_ms=times[-1])
    n_before = sum(t < t_old_since for t in times)
    assert n_before > PAGE_LIMIT  # pagina
    assert [(r.symbol, r.inserted) for r in result.reports] == [("SOLUSDT", n_before)]
    assert result.failures == []
    assert _stored_times(conn, "SOLUSDT") == times
