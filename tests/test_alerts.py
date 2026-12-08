from snowfare import storage
from snowfare.alerts import evaluate
from snowfare.providers.base import Offer


def offer(dest, price, dep="2027-07-01", ret="2027-07-10", airline="LA"):
    return {"origin": "GYN", "destination": dest, "depart_date": dep, "return_date": ret,
            "price": price, "airline": airline, "stops": 0, "link": ""}


HIST = {"SCL": [("2027-01-01", 3000), ("2027-01-02", 3100), ("2027-01-03", 2900)]}


def test_below_target():
    alerts = evaluate([offer("SCL", 2400)], {}, "2027-01-04", 2500, 15)
    assert alerts[0].reasons == ["below_target"]


def test_historic_low_and_drop():
    alerts = evaluate([offer("SCL", 2550)], HIST, "2027-01-04", 2500, 15)
    assert alerts[0].reasons == ["historic_low", "drop"]   # 2550 < 2900 e <= 3000*0.85


def test_no_alert_when_price_normal():
    assert evaluate([offer("SCL", 2950)], HIST, "2027-01-04", 2500, 15) == []


def test_needs_history_for_low_and_drop():
    short = {"SCL": [("2027-01-01", 3000)]}
    assert evaluate([offer("SCL", 2600)], short, "2027-01-04", 2500, 15) == []


def test_uses_best_offer_per_destination():
    alerts = evaluate([offer("SCL", 2600), offer("SCL", 2400, airline="G3")], {}, "2027-01-04", 2500, 15)
    assert len(alerts) == 1 and alerts[0].offer["airline"] == "G3"


def test_dedupe_same_flight_and_price(tmp_path):
    con = storage.connect(tmp_path / "t.db")
    a = evaluate([offer("SCL", 2400)], {}, "2027-01-04", 2500, 15)[0]
    assert not storage.alert_already_sent(con, a.key)
    storage.mark_alert_sent(con, a.key, "now", "SCL", 2400, "below_target")
    again = evaluate([offer("SCL", 2400)], {}, "2027-01-05", 2500, 15)[0]
    assert storage.alert_already_sent(con, again.key)
    cheaper = evaluate([offer("SCL", 2300)], {}, "2027-01-05", 2500, 15)[0]
    assert not storage.alert_already_sent(con, cheaper.key)  # preço novo = alerta novo


def test_daily_mins_detects_lowest(tmp_path):
    con = storage.connect(tmp_path / "t.db")
    run = storage.start_run(con, "t", "2027-01-01", "mock")
    storage.insert_offers(con, run, "t", "2027-01-01", "mock", [
        Offer("GYN", "SCL", "2027-07-01", "2027-07-10", 3000, "BRL"),
        Offer("GYN", "SCL", "2027-07-02", "2027-07-11", 2800, "BRL")])
    storage.insert_offers(con, run, "t", "2027-01-02", "mock", [
        Offer("GYN", "SCL", "2027-07-01", "2027-07-10", 2900, "BRL")])
    assert storage.daily_mins(con, "GYN", "BRL") == {"SCL": [("2027-01-01", 2800), ("2027-01-02", 2900)]}
