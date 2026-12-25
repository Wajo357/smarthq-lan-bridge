
import asyncio

import json

import os

import threading

from datetime import datetime, timedelta, timezone

import aiohttp

from flask import Flask, jsonify

from gehomesdk import GeWebsocketClient, ErdCode, ErdOnOff

from gehomesdk.erd.values.fridge import IceMakerControlStatus, FridgeSetPoints

from gehomesdk.erd.values.laundry import ErdTumbleStatus, ErdRemoteStartExtendedTumble

from web_setup import register_web_routes, start_ssdp_responder



REGION = "US"

TOKEN_FILE = "ge_tokens.json"



app = Flask(__name__)

loop = asyncio.new_event_loop()

appliances_by_type = {}

client = None



async def keep_token_fresh():

    while True:

        await asyncio.sleep(3600 * 6)

        try:

            await client._async_refresh_oauth2_token()

            with open(TOKEN_FILE, "w") as f:

                json.dump({"refresh_token": client._refresh_token}, f, indent=2)

        except Exception as e:

            print(f"Token refresh warning: {e}", flush=True)



async def connection_watchdog():

    while True:

        await asyncio.sleep(60)

        try:

            if os.path.exists(TOKEN_FILE) and (client is None or not getattr(client, "_connected", True) or not appliances_by_type):

                print("Watchdog: reconnecting to GE SmartHQ...", flush=True)

                await init_ge()

        except Exception as e:

            print(f"Watchdog reconnect error: {e}", flush=True)



async def init_ge():

    global client

    if not os.path.exists(TOKEN_FILE):

        print("Waiting for initial login via web UI on port 5055...", flush=True)

        return

    with open(TOKEN_FILE, "r") as f:

        tokens = json.load(f)



    session = aiohttp.ClientSession()

    client = GeWebsocketClient(username="", password="", region=REGION, event_loop=loop)

    client._session = session

    client._refresh_token = tokens["refresh_token"]

    await client._async_refresh_oauth2_token()



    with open(TOKEN_FILE, "w") as f:

        json.dump({"refresh_token": client._refresh_token}, f, indent=2)



    await client.async_do_refresh_login_flow()

    asyncio.ensure_future(client.async_run_client())

    asyncio.ensure_future(keep_token_fresh())

    asyncio.ensure_future(connection_watchdog())



    for _ in range(15):

        await asyncio.sleep(1)

        for app_obj in client.appliances.values():

            app_type = app_obj.appliance_type.name.lower()

            if app_type not in appliances_by_type:

                appliances_by_type[app_type] = app_obj

                print(f"Ready: {app_type.upper()} ({app_obj.mac_addr})", flush=True)



def start_loop():

    asyncio.set_event_loop(loop)

    loop.run_until_complete(init_ge())

    loop.run_forever()


@app.route("/devices", methods=["GET"])

def list_devices():

    out = []

    for k, v in appliances_by_type.items():

        if k in ("fridge", "washer", "dryer", "oven"):

            out.append({"id": f"ge-{k}", "type": k, "label": f"GE {k.title()}", "profile": f"ge-{k}", "mac": v.mac_addr})

    return jsonify(out), 200



@app.route("/<device>/sabbath/<state>", methods=["GET", "POST"])

def set_sabbath(device, state):

    dev = appliances_by_type.get(device.lower())

    if not dev:

        return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.SABBATH_MODE, state.lower() == "on"), loop)

    return "OK", 200



@app.route("/fridge/temp/<zone>/<int:degrees>", methods=["GET", "POST"])

@app.route("/fridge/temp/<zone>/-<int:neg_degrees>", methods=["GET", "POST"])

def set_fridge_temp(zone, degrees=None, neg_degrees=None):

    dev = appliances_by_type.get("fridge")

    if not dev:

        return "Not found", 404

    val = -neg_degrees if neg_degrees is not None else degrees

    cur_set = dev._property_cache.get(ErdCode.TEMPERATURE_SETTING)

    f_temp = val if zone.lower() == "fridge" else (cur_set.fridge if cur_set else 37)

    z_temp = val if zone.lower() == "freezer" else (cur_set.freezer if cur_set else 0)

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(fridge=f_temp, freezer=z_temp)), loop)

    return "OK", 200



@app.route("/fridge/turbocool/<state>", methods=["GET", "POST"])

def fridge_turbocool(state):

    dev = appliances_by_type.get("fridge")

    if not dev: return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.TURBO_COOL_STATUS, state.lower() == "on"), loop)

    return "OK", 200



@app.route("/fridge/turbofreeze/<state>", methods=["GET", "POST"])

def fridge_turbofreeze(state):

    dev = appliances_by_type.get("fridge")

    if not dev: return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.TURBO_FREEZE_STATUS, state.lower() == "on"), loop)

    return "OK", 200



@app.route("/fridge/iceboost/<state>", methods=["GET", "POST"])

def fridge_iceboost(state):

    dev = appliances_by_type.get("fridge")

    if not dev: return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.FRIDGE_ICE_BOOST, state.lower() == "on"), loop)

    return "OK", 200



@app.route("/fridge/icemaker/<state>", methods=["GET", "POST"])

def fridge_icemaker(state):

    dev = appliances_by_type.get("fridge")

    if not dev: return "Not found", 404

    current = dev._property_cache.get(ErdCode.ICE_MAKER_CONTROL)

    new_freezer = ErdOnOff.ON if state.lower() == "on" else ErdOnOff.OFF

    fridge_status = current.status_fridge if current else ErdOnOff.NA

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.ICE_MAKER_CONTROL, IceMakerControlStatus(status_fridge=fridge_status, status_freezer=new_freezer)), loop)

    return "OK", 200



@app.route("/<device>/start", methods=["GET", "POST"])

def start_laundry(device):

    dev = appliances_by_type.get(device.lower())

    if not dev: return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL, timedelta(seconds=0)), loop)

    return "OK", 200



@app.route("/<device>/stop", methods=["GET", "POST"])

def stop_laundry(device):

    dev = appliances_by_type.get(device.lower())

    if not dev: return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.LAUNDRY_REMOTE_POWER_CONTROL, ErdOnOff.OFF), loop)

    return "OK", 200



@app.route("/washer/tumblecare/<state>", methods=["GET", "POST"])

def washer_tumblecare(state):

    dev = appliances_by_type.get("washer")

    if not dev: return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.LAUNDRY_WASHER_TUMBLECARE, state.lower() == "on"), loop)

    return "OK", 200



@app.route("/dryer/tumble/<state>", methods=["GET", "POST"])

def dryer_tumble(state):

    dev = appliances_by_type.get("dryer")

    if not dev: return "Not found", 404

    if state.lower() == "on":

        asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.LAUNDRY_DRYER_EXTENDED_TUMBLE_OPTION_SELECTION, ErdTumbleStatus.ENABLE), loop)

        asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.LAUNDRY_DRYER_REMOTE_START_EXTENDED_TUMBLE, ErdRemoteStartExtendedTumble.REQUESTED), loop)

    else:

        asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.LAUNDRY_DRYER_EXTENDED_TUMBLE_OPTION_SELECTION, ErdTumbleStatus.DISABLE), loop)

    return "OK", 200



@app.route("/dryer/dampalert/<state>", methods=["GET", "POST"])

def dryer_dampalert(state):

    dev = appliances_by_type.get("dryer")

    if not dev: return "Not found", 404

    asyncio.run_coroutine_threadsafe(dev.async_set_erd_value(ErdCode.LAUNDRY_DRYER_DAMP_ALERT_OPTION_SELECTION, state.lower() == "on"), loop)

    return "OK", 200



@app.route("/<device>/state", methods=["GET"])

def get_clean_state(device):

    dev = appliances_by_type.get(device.lower())

    if not dev: return jsonify({"error": "not found"}), 404

    cache = dev._property_cache

    if device.lower() == "oven":

        u_temp = cache.get(ErdCode.UPPER_OVEN_DISPLAY_TEMPERATURE) or cache.get(ErdCode.OVEN_DISPLAY_TEMPERATURE)

        l_temp = cache.get(ErdCode.LOWER_OVEN_DISPLAY_TEMPERATURE)

        p_temp = cache.get(ErdCode.UPPER_OVEN_PROBE_DISPLAY_TEMP) or cache.get(ErdCode.OVEN_PROBE_DISPLAY_TEMP)

        u_state = str(cache.get(ErdCode.UPPER_OVEN_COOK_MODE) or cache.get(ErdCode.OVEN_COOK_MODE) or "Off").split(".")[-1].replace("_", " ").title()

        l_state = str(cache.get(ErdCode.LOWER_OVEN_COOK_MODE) or "Off").split(".")[-1].replace("_", " ").title()

        return jsonify({"sabbath_mode": bool(cache.get(ErdCode.SABBATH_MODE, False)), "upper_temp": int(u_temp) if isinstance(u_temp, (int, float)) else 0, "lower_temp": int(l_temp) if isinstance(l_temp, (int, float)) else 0, "probe_temp": int(p_temp) if isinstance(p_temp, (int, float)) else 0, "upper_mode": u_state, "lower_mode": l_state}), 200

    if device.lower() in ("washer", "dryer"):

        raw_state = str(cache.get(ErdCode.LAUNDRY_MACHINE_STATE, "Off")).split(".")[-1].replace("_", " ").title()

        raw_cycle = str(cache.get(ErdCode.LAUNDRY_CYCLE, "None")).split(".")[-1].replace("_", " ").title()

        raw_sub = str(cache.get(ErdCode.LAUNDRY_SUB_CYCLE, "None")).split(".")[-1].replace("_", " ").title()

        rem = cache.get(ErdCode.LAUNDRY_TIME_REMAINING)

        rem_sec = int(rem.total_seconds()) if isinstance(rem, timedelta) else 0

        comp_iso = (datetime.now(timezone.utc) + timedelta(seconds=rem_sec)).strftime("%Y-%m-%dT%H:%M:%SZ")

        disp = cache.get(ErdCode.LAUNDRY_WASHER_SMART_DISPENSE)

        loads_left = disp.loads_left if disp and hasattr(disp, "loads_left") else -1

        tank = str(cache.get(ErdCode.LAUNDRY_WASHER_SMART_DISPENSE_TANK_STATUS, "FULL")).split(".")[-1]

        return jsonify({"state": raw_state, "cycle": raw_cycle, "sub_cycle": raw_sub, "time_remaining": str(rem) if rem else "0:00:00", "seconds_remaining": rem_sec, "completion_time": comp_iso, "end_of_cycle": bool(cache.get(ErdCode.LAUNDRY_END_OF_CYCLE, False)), "door": str(cache.get(ErdCode.LAUNDRY_DOOR, "CLOSED")).split(".")[-1], "tumblecare": bool(cache.get(ErdCode.LAUNDRY_WASHER_TUMBLECARE, False)), "loads_left": loads_left, "tank_status": tank}), 200

    ice_ctrl = cache.get(ErdCode.ICE_MAKER_CONTROL)

    ice_on = (ice_ctrl.status_freezer == ErdOnOff.ON) if ice_ctrl else False

    cur_t = cache.get(ErdCode.CURRENT_TEMPERATURE)

    set_t = cache.get(ErdCode.TEMPERATURE_SETTING)

    wf = str(cache.get(ErdCode.WATER_FILTER_STATUS, "GOOD")).split(".")[-1]

    return jsonify({"sabbath_mode": bool(cache.get(ErdCode.SABBATH_MODE, False)), "turbo_cool": bool(cache.get(ErdCode.TURBO_COOL_STATUS, False)), "turbo_freeze": bool(cache.get(ErdCode.TURBO_FREEZE_STATUS, False)), "ice_boost": bool(cache.get(ErdCode.FRIDGE_ICE_BOOST, False)), "ice_maker": ice_on, "door": str(cache.get(ErdCode.DOOR_STATUS, "Closed")), "water_filter": wf, "fridge_temp": cur_t.fridge if cur_t else 37, "freezer_temp": cur_t.freezer if cur_t else 0, "fridge_set": set_t.fridge if set_t else 37, "freezer_set": set_t.freezer if set_t else 0}), 200



register_web_routes(app, loop, appliances_by_type, init_ge, TOKEN_FILE)



if __name__ == "__main__":

    start_ssdp_responder(5055)

    threading.Thread(target=start_loop, daemon=True).start()

    app.run(host="0.0.0.0", port=5055)

