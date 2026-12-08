from datetime import date

from snowfare.catalog import Destination, search_months, select_destinations


def test_search_months_respects_season_and_window(cfg):
    south = Destination("SCL", "Santiago", "CL", snow_months=[6, 7, 8, 9])
    north = Destination("YVR", "Vancouver", "CA", snow_months=[12, 1, 2, 3])
    assert search_months(south, cfg, date(2027, 1, 1)) == [(2027, 6), (2027, 7), (2027, 8), (2027, 9)]
    assert search_months(north, cfg, date(2027, 1, 1)) == []  # janela jun-set não cobre o inverno do Norte


def test_search_months_skips_past(cfg):
    south = Destination("SCL", "Santiago", "CL", snow_months=[6, 7, 8, 9])
    assert search_months(south, cfg, date(2027, 8, 10)) == [(2027, 8), (2027, 9)]


def test_select_fixed_and_discover(cfg):
    catalog = {"SCL": Destination("SCL", "Santiago", "CL"), "BRC": Destination("BRC", "Bariloche", "AR"),
               "YVR": Destination("YVR", "Vancouver", "CA")}
    assert [d.iata for d in select_destinations(cfg, catalog)] == ["SCL", "YVR"]
    cfg.mode = "discover"
    assert [d.iata for d in select_destinations(cfg, catalog)] == ["SCL", "YVR"]  # filtrado por CL,CA
    cfg.destination_countries = []
    assert len(select_destinations(cfg, catalog)) == 3
