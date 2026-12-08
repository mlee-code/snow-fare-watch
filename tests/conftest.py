import pytest

from snowfare.config import build_config

BASE = {
    "ORIGIN": "GYN", "MODE": "fixed", "DESTINATION_AIRPORTS": "SCL,YVR",
    "DESTINATION_COUNTRIES": "CL,CA", "TRAVEL_FROM": "2027-06-01", "TRAVEL_TO": "2027-09-30",
    "TRIP_LENGTH_DAYS": "7-14", "ADULTS": "1", "MAX_STOPS": "1", "CURRENCY": "BRL",
    "TARGET_PRICE": "2500",
}


@pytest.fixture
def raw():
    return dict(BASE)


@pytest.fixture
def cfg(raw, tmp_path):
    return build_config(raw, tmp_path)
