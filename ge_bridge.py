"""Unofficial LAN bridge for GE SmartHQ appliances (HTTP on port 5055)."""

import asyncio
import functools
import hmac
import json
import os
import threading
from datetime import datetime, timedelta, timezone

import aiohttp
from flask import Flask, jsonify, request
from gehomesdk import ErdCode, ErdOnOff, GeWebsocketClient
from gehomesdk.erd.values.fridge import FridgeSetPoints, IceMakerControlStatus
from gehomesdk.erd.values.laundry import (
    ErdRemoteStartExtendedTumble,
    ErdTumbleStatus,
    MachineState,
)
from gehomesdk.exception import GeSetErdNotAllowedError

from web_setup import register_web_routes, start_ssdp_responder

PORT = 5055
TOKEN_FILE = "ge_tokens.json"
# Optional shared secret. When set, control requests and the login form need it.
BRIDGE_TOKEN = os.environ.get("BRIDGE_TOKEN", "")

SUPPORTED_TYPES = ("fridge", "washer", "dryer", "oven")
COMMAND_TIMEOUT = 10
RETRY_MIN = 15
RETRY_MAX = 300
# Used only until the fridge has reported its own limits (degrees F).
DEFAULT_LIMITS = {"fridge": (34, 42), "freezer": (-6, 6)}

app = Flask(__name__)
loop = asyncio.new_event_loop()


def load_tokens():
    try:
        with open(TOKEN_FILE) as f:
            tokens = json.load(f)
    except (OSError, ValueError):
        return None
    return tokens if tokens.get("refresh_token") else None


def save_tokens(refresh_token, region):
    """Replace the token file atomically, readable only by its owner."""
    tmp = TOKEN_FILE + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"refresh_token": refresh_token, "region": region}, f, indent=2)
    os.replace(tmp, TOKEN_FILE)


class SmartHQ:
    """Owns the single SmartHQ connection and restarts it whenever it ends."""

    def __init__(self):
        self.client = None
        self._task = None
        self._wake = None

    async def supervise(self):
        self._wake = asyncio.Event()
        delay = RETRY_MIN
        while True:
            self._wake.clear()
            tokens = load_tokens()
            if tokens is None:
                print(f"Waiting for login via web UI on port {PORT}...", flush=True)
                await self._wake.wait()
                continue

            started = loop.time()
            self._task = asyncio.ensure_future(self._run_session(tokens))
            await asyncio.wait({self._task})
            if not self._task.cancelled() and self._task.exception():
                print(f"SmartHQ connection failed: {self._task.exception()!r}", flush=True)

            if self._wake.is_set():  # a new login came in, use it right away
                delay = RETRY_MIN
                continue
            if loop.time() - started > RETRY_MAX:
                delay = RETRY_MIN
            print(f"Reconnecting to SmartHQ in {delay}s", flush=True)
            try:
                await asyncio.wait_for(self._wake.wait(), delay)
                delay = RETRY_MIN
            except asyncio.TimeoutError:
                delay = min(delay * 2, RETRY_MAX)

    async def _run_session(self, tokens):
        region = tokens.get("region", "US")
        async with aiohttp.ClientSession() as session:
            client = GeWebsocketClient(username="", password="", region=region, event_loop=loop)
            client._session = session
            client._refresh_token = tokens["refresh_token"]
            self.client = client
            saver = asyncio.ensure_future(self._persist_tokens(client, tokens["refresh_token"], region))
            try:
                await client.async_do_refresh_login_flow()
                await client.async_run_client()
            finally:
                saver.cancel()
                if self.client is client:
                    if client._refresh_token:
                        save_tokens(client._refresh_token, region)
                    self.client = None

    async def _persist_tokens(self, client, saved, region):
        """The SDK rotates the refresh token on its own, so keep the file current."""
        while True:
            await asyncio.sleep(5)
            current = client._refresh_token
            if self.client is client and current and current != saved:
                try:
                    save_tokens(current, region)
                    saved = current
                except OSError as e:
                    print(f"Could not save token: {e}", flush=True)

    async def login(self, refresh_token, region):
        """Switch to a newly logged-in account."""
        old, self.client = self.client, None
        save_tokens(refresh_token, region)
        self._wake.set()
        if old is not None:
            try:
                await asyncio.wait_for(old.disconnect(), 5)
            except Exception as e:
                print(f"Old connection did not close cleanly: {e!r}", flush=True)
            if self._task:
                self._task.cancel()

    @property
    def connected(self):
        client = self.client
        return client is not None and client.available

    def appliances(self):
        """Supported appliances by type. The first one of each type wins."""
        found = {}
        client = self.client
        if client is None:
            return found
        for appliance in list(client.appliances.values()):
            kind = appliance.appliance_type  # None until the first update arrives
            name = kind.name.lower() if kind else None
            if name in SUPPORTED_TYPES:
                found.setdefault(name, appliance)
        return found


hub = SmartHQ()


class ApiError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.message = message
        self.status = status


@app.errorhandler(ApiError)
def handle_api_error(err):
    return jsonify({"error": err.message}), err.status


def token_ok(value):
    return not BRIDGE_TOKEN or hmac.compare_digest((value or "").encode(), BRIDGE_TOKEN.encode())


def control(view):
    """Guard a state-changing route.

    Browsers can't send a custom header to another site without a CORS preflight,
    which this app never approves, so requiring one blocks cross-site requests.
    """
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        header = request.headers.get("X-Bridge-Token")
        if not header:
            raise ApiError("X-Bridge-Token header required", 403)
        if not token_ok(header):
            raise ApiError("wrong bridge token", 403)
        return view(*args, **kwargs)
    return wrapper


def get_device(name, *allowed):
    name = name.lower()
    if name not in (allowed or SUPPORTED_TYPES):
        raise ApiError("not found", 404)
    if not hub.connected:
        raise ApiError("SmartHQ is not connected", 503)
    dev = hub.appliances().get(name)
    if dev is None:
        raise ApiError("not found", 404)
    if not dev.available:
        raise ApiError("appliance is offline", 503)
    return dev


def is_on(state):
    if state.lower() not in ("on", "off"):
        raise ApiError("state must be on or off", 400)
    return state.lower() == "on"


def send(dev, code, value):
    """Send one value and wait, so failures reach the caller."""
    future = asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(code, value), loop)
    try:
        future.result(timeout=COMMAND_TIMEOUT)
    except GeSetErdNotAllowedError:
        raise ApiError(f"{code.name} is read-only in the SDK", 501)
    except Exception as e:
        future.cancel()
        print(f"Command {code.name} failed: {e!r}", flush=True)
        raise ApiError("command failed", 502)
    return "OK", 200


def enum_name(value, default):
    return value.name if hasattr(value, "name") else str(value or default)


def pretty(value, default):
    return enum_name(value, default).replace("_", " ").title()


def laundry_state(cache):
    # Depending on its version, the SDK returns the enum or its text.
    value = cache.get(ErdCode.LAUNDRY_MACHINE_STATE) or "Off"
    return value.value if isinstance(value, MachineState) else str(value)


@app.route("/devices", methods=["GET"])
def list_devices():
    if not hub.connected:
        raise ApiError("SmartHQ is not connected", 503)
    return jsonify([
        {"id": f"ge-{k}", "type": k, "label": f"GE {k.title()}", "profile": f"ge-{k}", "mac": v.mac_addr}
        for k, v in hub.appliances().items()
    ])


@app.route("/<device>/sabbath/<state>", methods=["POST"])
@control
def set_sabbath(device, state):
    return send(get_device(device, "fridge", "oven"), ErdCode.SABBATH_MODE, is_on(state))


@app.route("/fridge/temp/<zone>/<degrees>", methods=["POST"])
@control
def set_fridge_temp(zone, degrees):
    zone = zone.lower()
    if zone not in DEFAULT_LIMITS:
        raise ApiError("zone must be fridge or freezer", 400)
    try:
        degrees = int(degrees)
    except ValueError:
        raise ApiError("degrees must be a whole number", 400)

    dev = get_device("fridge")
    low, high = DEFAULT_LIMITS[zone]
    limits = dev._property_cache.get(ErdCode.SETPOINT_LIMITS)
    if limits:
        reported = (limits.fridge_min, limits.fridge_max) if zone == "fridge" else (limits.freezer_min, limits.freezer_max)
        if reported[0] < reported[1]:
            low, high = reported
    if not low <= degrees <= high:
        raise ApiError(f"{zone} must be between {low} and {high} F", 400)

    # Both zones are written together, so the other one has to be known.
    current = dev._property_cache.get(ErdCode.TEMPERATURE_SETTING)
    if current is None:
        raise ApiError("current setpoints are not known yet", 503)
    setpoints = {"fridge": current.fridge, "freezer": current.freezer, zone: degrees}
    return send(dev, ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(**setpoints))


@app.route("/fridge/turbocool/<state>", methods=["POST"])
@control
def fridge_turbocool(state):
    return send(get_device("fridge"), ErdCode.TURBO_COOL_STATUS, is_on(state))


@app.route("/fridge/turbofreeze/<state>", methods=["POST"])
@control
def fridge_turbofreeze(state):
    return send(get_device("fridge"), ErdCode.TURBO_FREEZE_STATUS, is_on(state))


@app.route("/fridge/iceboost/<state>", methods=["POST"])
@control
def fridge_iceboost(state):
    return send(get_device("fridge"), ErdCode.FRIDGE_ICE_BOOST, is_on(state))


@app.route("/fridge/icemaker/<state>", methods=["POST"])
@control
def fridge_icemaker(state):
    dev = get_device("fridge")
    current = dev._property_cache.get(ErdCode.ICE_MAKER_CONTROL)
    return send(dev, ErdCode.ICE_MAKER_CONTROL, IceMakerControlStatus(
        status_fridge=current.status_fridge if current else ErdOnOff.NA,
        status_freezer=ErdOnOff.ON if is_on(state) else ErdOnOff.OFF,
    ))


@app.route("/<device>/start", methods=["POST"])
@control
def start_laundry(device):
    return send(get_device(device, "washer", "dryer"), ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL, timedelta(0))


@app.route("/<device>/stop", methods=["POST"])
@control
def stop_laundry(device):
    return send(get_device(device, "washer", "dryer"), ErdCode.LAUNDRY_REMOTE_POWER_CONTROL, ErdOnOff.OFF)


@app.route("/washer/tumblecare/<state>", methods=["POST"])
@control
def washer_tumblecare(state):
    return send(get_device("washer"), ErdCode.LAUNDRY_WASHER_TUMBLECARE, is_on(state))


@app.route("/dryer/tumble/<state>", methods=["POST"])
@control
def dryer_tumble(state):
    dev = get_device("dryer")
    if not is_on(state):
        return send(dev, ErdCode.LAUNDRY_DRYER_EXTENDED_TUMBLE_OPTION_SELECTION, ErdTumbleStatus.DISABLE)
    send(dev, ErdCode.LAUNDRY_DRYER_EXTENDED_TUMBLE_OPTION_SELECTION, ErdTumbleStatus.ENABLE)
    if laundry_state(dev._property_cache) in ("Run", "Delay Run"):
        return "OK", 200  # the option applies when the current cycle ends
    return send(dev, ErdCode.LAUNDRY_DRYER_REMOTE_START_EXTENDED_TUMBLE,
                ErdRemoteStartExtendedTumble.START_EXTENDED_TUMBLE)


@app.route("/dryer/dampalert/<state>", methods=["POST"])
@control
def dryer_dampalert(state):
    return send(get_device("dryer"), ErdCode.LAUNDRY_DRYER_DAMP_ALERT_OPTION_SELECTION, is_on(state))


def oven_state(cache):
    return {
        "sabbath_mode": bool(cache.get(ErdCode.SABBATH_MODE)),
        "upper_temp": cache.get(ErdCode.UPPER_OVEN_DISPLAY_TEMPERATURE),
        "lower_temp": cache.get(ErdCode.LOWER_OVEN_DISPLAY_TEMPERATURE),
        "probe_temp": cache.get(ErdCode.UPPER_OVEN_PROBE_DISPLAY_TEMP),
        "upper_mode": str(cache.get(ErdCode.UPPER_OVEN_COOK_MODE) or "Off"),
        "lower_mode": str(cache.get(ErdCode.LOWER_OVEN_COOK_MODE) or "Off"),
    }


EMPTY_DRUM_CYCLES = frozenset({
    "basket clean",
    "tub clean",
    "self clean",
    "drum clean",
    "ultra fresh vent",
    "smart vent",
    "not defined",
    "unknown",
    "none",
})


def is_empty_drum_cycle(cycle_name):
    lower = str(cycle_name or "").strip().lower()
    return lower in EMPTY_DRUM_CYCLES


def washer_dryer_state(cache):
    remaining = cache.get(ErdCode.LAUNDRY_TIME_REMAINING) or timedelta(0)
    seconds = int(remaining.total_seconds())
    finish = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    dispense = cache.get(ErdCode.LAUNDRY_WASHER_SMART_DISPENSE)
    loads_left = getattr(dispense, "loads_left", None)
    cycle_str = pretty(cache.get(ErdCode.LAUNDRY_CYCLE), "None")
    interior_light = cache.get(ErdCode.INTERIOR_LIGHT)
    interior_light_on = (
        bool(interior_light) if isinstance(interior_light, int)
        else interior_light is True or interior_light == ErdOnOff.ON or enum_name(interior_light, "OFF").upper() == "ON"
    )
    return {
        "state": laundry_state(cache),
        "cycle": cycle_str,
        "empty_drum_cycle": is_empty_drum_cycle(cycle_str),
        "sub_cycle": pretty(cache.get(ErdCode.LAUNDRY_SUB_CYCLE), "None"),
        "time_remaining": str(remaining),
        "seconds_remaining": seconds,
        "completion_time": finish.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_of_cycle": bool(cache.get(ErdCode.LAUNDRY_END_OF_CYCLE)),
        "remote_start": bool(cache.get(ErdCode.LAUNDRY_REMOTE_STATUS)),
            "door": enum_name(cache.get(ErdCode.LAUNDRY_DOOR), "CLOSED"),
        "tumblecare": bool(cache.get(ErdCode.LAUNDRY_WASHER_TUMBLECARE)),
        "loads_left": -1 if loads_left is None else loads_left,
        "tank_status": enum_name(cache.get(ErdCode.LAUNDRY_WASHER_SMART_DISPENSE_TANK_STATUS), "FULL"),
        "dosage": pretty(getattr(cache.get(ErdCode.LAUNDRY_WASHER_SMART_DISPENSE_ADJUSTABILITY_OPTION), "dosage", None), "Unknown"),
        "tank_selected": enum_name(cache.get(ErdCode.LAUNDRY_WASHER_TANK_SELECTED), "DETERGENT"),
        "tumble": cache.get(ErdCode.LAUNDRY_DRYER_EXTENDED_TUMBLE_OPTION_SELECTION) == ErdTumbleStatus.ENABLE,
        "damp_alert": bool(cache.get(ErdCode.LAUNDRY_DRYER_DAMP_ALERT_OPTION_SELECTION)),
        "interior_light": interior_light_on,
    }


def fridge_state(cache):
    ice = cache.get(ErdCode.ICE_MAKER_CONTROL)
    temps = cache.get(ErdCode.CURRENT_TEMPERATURE)
    setpoints = cache.get(ErdCode.TEMPERATURE_SETTING)
    water_filter = cache.get(ErdCode.WATER_FILTER_STATUS)
    return {
        "sabbath_mode": bool(cache.get(ErdCode.SABBATH_MODE)),
        "turbo_cool": bool(cache.get(ErdCode.TURBO_COOL_STATUS)),
        "turbo_freeze": bool(cache.get(ErdCode.TURBO_FREEZE_STATUS)),
        "ice_boost": bool(cache.get(ErdCode.FRIDGE_ICE_BOOST)),
        "ice_maker": bool(ice) and ice.status_freezer == ErdOnOff.ON,
        "door": str(cache.get(ErdCode.DOOR_STATUS) or "Closed"),
        # Newer SDKs wrap the status in a tuple with usage counters.
        "water_filter": enum_name(getattr(water_filter, "status", water_filter), "GOOD"),
        "fridge_temp": temps.fridge if temps else None,
        "freezer_temp": temps.freezer if temps else None,
        "fridge_set": setpoints.fridge if setpoints else None,
        "freezer_set": setpoints.freezer if setpoints else None,
    }


@app.route("/<device>/state", methods=["GET"])
def get_clean_state(device):
    dev = get_device(device)
    build = {"fridge": fridge_state, "oven": oven_state}.get(device.lower(), washer_dryer_state)
    state = build(dev._property_cache)
    # Leave out what the appliance hasn't reported instead of inventing a value.
    return jsonify({k: v for k, v in state.items() if v is not None})


register_web_routes(app, loop, hub, token_ok, bool(BRIDGE_TOKEN))


def start_loop():
    asyncio.set_event_loop(loop)
    loop.create_task(hub.supervise())
    loop.run_forever()


@app.route("/washer/drumlight/<state>", methods=["POST"])
@control
def washer_drumlight(state):
    return send(get_device("washer"), ErdCode.INTERIOR_LIGHT, is_on(state))


@app.route("/dryer/drumlight/<state>", methods=["POST"])
@control
def dryer_drumlight(state):
    return send(get_device("dryer"), ErdCode.INTERIOR_LIGHT, is_on(state))


if __name__ == "__main__":
    start_ssdp_responder(PORT)
    threading.Thread(target=start_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT)
