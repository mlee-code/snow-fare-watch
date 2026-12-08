from datetime import date

import pytest

from snowfare.providers.base import Offer, ProviderError, filter_offers
from snowfare.providers.travelpayouts import parse_response

SAMPLE = {
    "success": True, "currency": "brl",
    "data": [
        {"origin": "GYN", "destination": "SCL", "origin_airport": "GYN", "destination_airport": "SCL",
         "price": 2310, "airline": "LA", "flight_number": "3401", "departure_at": "2027-07-03T10:15:00-03:00",
         "return_at": "2027-07-12T18:00:00-04:00", "transfers": 1, "return_transfers": 2, "duration": 820,
         "link": "/search/GYN0307SCL12071"},
        {"origin": "GYN", "destination": "SCL", "price": 1999, "departure_at": "2027-07-05T10:15:00-03:00"},
        {"origin": "GYN", "destination": "SCL", "departure_at": "2027-07-05", "return_at": "2027-07-15"},
    ],
}


def test_parse_travelpayouts_response():
    offers = parse_response(SAMPLE, "BRL")
    assert len(offers) == 1  # sem volta e sem preço são descartados
    o = offers[0]
    assert (o.depart_date, o.return_date, o.price, o.stops) == ("2027-07-03", "2027-07-12", 2310.0, 2)
    assert o.currency == "BRL"
    assert o.link.startswith("https://www.aviasales.com/search/")


def test_parse_rejects_error_payload():
    with pytest.raises(ProviderError):
        parse_response({"success": False, "error": "Unauthorized"}, "BRL")


def _offer(dep, ret, stops=0, price=2000.0):
    return Offer("GYN", "SCL", dep, ret, price, "BRL", stops=stops)


def test_filter_offers_by_trip_length_stops_and_window(cfg):
    offers = [
        _offer("2027-07-01", "2027-07-10"),            # ok (9 dias)
        _offer("2027-07-01", "2027-07-04"),            # curta demais
        _offer("2027-07-01", "2027-07-31"),            # longa demais
        _offer("2027-07-01", "2027-07-10", stops=2),   # escalas demais (MAX_STOPS=1)
        _offer("2027-05-20", "2027-05-30"),            # antes da janela
    ]
    kept = filter_offers(offers, cfg, date(2027, 1, 1))
    assert [(o.depart_date, o.return_date) for o in kept] == [("2027-07-01", "2027-07-10")]
