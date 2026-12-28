"""Run with: pip install pytest && python -m pytest tests

Uses the real SDK's appliances and converters with a fake connection.
"""
import asyncio
import json
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ge_bridge as bridge  # noqa: E402
from gehomesdk import ErdCode as E, GeAppliance  # noqa: E402
from gehomesdk.erd.converters.abstract import ErdReadOnlyConverter  # noqa: E402
from gehomesdk.erd.converters.laundry import TumbleStatusConverter  # noqa: E402

HEADERS = {"X-Bridge-Token": "none"}


class FakeClient:
    client_priority = 2

    def __init__(self, **kwargs):
        self.available = True
        self.appliances = {}
        self.sent = []

    async def async_set_erd_value(self, appliance, code, value):
        self.sent.append((code.name, value))


@pytest.fixture(scope="module", autouse=True)
def running_loop():
    def run():
        asyncio.set_event_loop(bridge.loop)
        bridge.loop.run_forever()
    threading.Thread(target=run, daemon=True).start()


@pytest.fixture
def fake():
    client = FakeClient()
    for mac, kind in (("F1", "03"), ("A1", "02"), ("D1", "01"), ("B1", "07")):
        appliance = GeAppliance(mac, client)
        appliance.update_erd_value(E.APPLIANCE_TYPE, kind)
        appliance.initialized = True
        appliance.set_available()
        client.appliances[mac] = appliance
    bridge.hub.client = client
    yield client
    bridge.hub.client = None


@pytest.fixture
def web():
    return bridge.app.test_client()


def post(web, path):
    return web.post(path, headers=HEADERS)


@pytest.mark.parametrize("raw,text", [("00", "Off"), ("02", "Run"), ("03", "Paused"), ("04", "Finished"), ("06", "Delay Run"), ("63", "Off")])
def test_laundry_state(fake, web, raw, text):
    fake.appliances["A1"].update_erd_value(E.LAUNDRY_MACHINE_STATE, raw)
    assert web.get("/washer/state").get_json()["state"] == text


def test_laundry_interior_light_integer_state_and_control(fake, web):
    appliance = fake.appliances["A1"]
    appliance.update_erd_value(E.INTERIOR_LIGHT, "00")
    assert web.get("/washer/state").get_json()["interior_light"] is False
    appliance.update_erd_value(E.INTERIOR_LIGHT, "01")
    assert web.get("/washer/state").get_json()["interior_light"] is True
    assert post(web, "/washer/drumlight/on").status_code == 200
    assert fake.sent == [("INTERIOR_LIGHT", "01")]


def test_good_filter_is_not_replace(fake, web):
    raw = "00" + "00" + "5a" + "0096" + "0000" + "0000"
    fake.appliances["F1"].update_erd_value(E.WATER_FILTER_STATUS, raw)
    assert web.get("/fridge/state").get_json()["water_filter"] == "GOOD"


def test_oven_without_probe(fake, web):
    fake.appliances["B1"].update_erd_value(E.UPPER_OVEN_DISPLAY_TEMPERATURE, "015e")
    reply = web.get("/oven/state")
    assert reply.status_code == 200
    assert reply.get_json()["upper_temp"] == 350
    assert reply.get_json()["upper_mode"] == "Off"


def test_unknown_temperatures_are_left_out(fake, web):
    assert "fridge_temp" not in web.get("/fridge/state").get_json()


def test_connection_loss_is_503(fake, web):
    fake.available = False
    assert web.get("/fridge/state").status_code == 503
    assert web.get("/devices").status_code == 503


def test_offline_appliance_is_503(fake, web):
    fake.appliances["F1"].set_unavailable()
    assert web.get("/fridge/state").status_code == 503
    assert web.get("/washer/state").status_code == 200


def test_appliance_without_type_is_ignored(fake, web):
    fake.appliances["X1"] = GeAppliance("X1", fake)
    assert len(web.get("/devices").get_json()) == 4


def test_setpoint(fake, web):
    assert post(web, "/fridge/temp/freezer/-3").status_code == 503  # other zone unknown
    fake.appliances["F1"].update_erd_value(E.TEMPERATURE_SETTING, "2500")
    assert post(web, "/fridge/temp/freezer/-3").status_code == 200
    assert fake.sent == [("TEMPERATURE_SETTING", "25fd")]
    for bad in ("fridge/200", "fridge/abc", "pantry/40"):
        assert post(web, "/fridge/temp/" + bad).status_code == 400
    assert len(fake.sent) == 1


def test_read_only_options_report_failure(fake, web):
    assert post(web, "/washer/tumblecare/on").status_code == 501
    assert post(web, "/dryer/dampalert/on").status_code == 501


def test_extended_tumble(fake, web):
    if issubclass(TumbleStatusConverter, ErdReadOnlyConverter):
        assert post(web, "/dryer/tumble/on").status_code == 501  # SDK 0.5.41
        return
    option = ("LAUNDRY_DRYER_EXTENDED_TUMBLE_OPTION_SELECTION", "01")
    assert post(web, "/dryer/tumble/on").status_code == 200
    assert fake.sent == [option, ("LAUNDRY_DRYER_REMOTE_START_EXTENDED_TUMBLE", "00")]
    fake.sent.clear()
    fake.appliances["D1"].update_erd_value(E.LAUNDRY_MACHINE_STATE, "02")
    assert post(web, "/dryer/tumble/on").status_code == 200
    assert fake.sent == [option]


def test_control_needs_post_header_and_token(fake, web, monkeypatch):
    path = "/fridge/turbocool/on"
    assert web.get(path).status_code == 405
    assert web.post(path).status_code == 403
    monkeypatch.setattr(bridge, "BRIDGE_TOKEN", "secret")
    assert post(web, path).status_code == 403
    assert web.post("/setup", data={"token": "bad"}).headers["Location"].endswith("err=Wrong+bridge+token.")
    assert not fake.sent
    assert web.post(path, headers={"X-Bridge-Token": "secret"}).status_code == 200


def test_wrong_device_and_state(fake, web):
    assert post(web, "/fridge/start").status_code == 404
    assert post(web, "/fridge/turbocool/maybe").status_code == 400
    assert not fake.sent


def test_cross_site_login_blocked(web):
    assert web.post("/setup", headers={"Origin": "http://evil.example"}).status_code == 403


def test_reconnects_with_one_client_and_switches_account(tmp_path, monkeypatch):
    path = str(tmp_path / "tokens.json")
    monkeypatch.setattr(bridge, "TOKEN_FILE", path)
    monkeypatch.setattr(bridge, "RETRY_MIN", 0.05)
    monkeypatch.setattr(bridge, "RETRY_MAX", 0.1)
    clients, active = [], []

    class Client(FakeClient):
        def __init__(self, **kwargs):
            super().__init__()
            self.region = kwargs["region"]
            self.number = len(clients)
            self._stop = asyncio.Event()
            clients.append(self)

        async def async_do_refresh_login_flow(self):
            if self.number < 2:
                raise OSError("network down")
            self.started_with = self._refresh_token
            self._refresh_token += "+"

        async def async_run_client(self):
            active.append(self)
            try:
                if self.number > 2:  # number 2 drops at once, later ones stay up
                    await self._stop.wait()
            finally:
                active.remove(self)

        async def disconnect(self):
            self._stop.set()

    monkeypatch.setattr(bridge, "GeWebsocketClient", Client)
    hub = bridge.SmartHQ()

    def wait_for(condition):
        end = time.time() + 5
        while not condition():
            assert time.time() < end
            time.sleep(0.01)

    task = asyncio.run_coroutine_threadsafe(hub.supervise(), bridge.loop)
    wait_for(lambda: hub._wake is not None)
    assert not clients  # not logged in yet
    asyncio.run_coroutine_threadsafe(hub.login("old", "US"), bridge.loop).result(5)
    wait_for(lambda: len(clients) == 4 and active)
    assert len(active) == 1
    assert clients[3].started_with == "old+"  # rotated token was kept
    asyncio.run_coroutine_threadsafe(hub.login("new", "EU"), bridge.loop).result(5)
    wait_for(lambda: len(clients) == 5 and active == [clients[4]])
    assert clients[4].started_with == "new" and clients[4].region == "EU"
    assert json.load(open(path))["region"] == "EU"
    assert os.stat(path).st_mode & 0o077 == 0
    task.cancel()
