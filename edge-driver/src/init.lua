local capabilities = require "st.capabilities"

local Driver = require "st.driver"

local cosock = require "cosock"

local http = cosock.asyncify("socket.http")

local socket = cosock.socket

local ltn12 = require "ltn12"

local json = require "st.json"

local mins_cap = capabilities["yellowdrum27443.minutesRemaining"]

local det_cap = capabilities["yellowdrum27443.detergentLoads"]
local tank_cap = capabilities["yellowdrum27443.detergentTank"]
local dosage_cap = capabilities["yellowdrum27443.washerDosage"]

local fsp_cap = capabilities["yellowdrum27443.freezerTarget"]
local cname_cap = capabilities["yellowdrum27443.cycleName"]
local rstart_cap = capabilities["yellowdrum27443.remoteStartStatus"]

local status_cap = capabilities["yellowdrum27443.cycleStatus"]
local clothes_cap = capabilities["yellowdrum27443.clothingInside"]
local rem_cap = capabilities["yellowdrum27443.laundryReminder"]
local rem_int_cap = capabilities["yellowdrum27443.laundryReminderInterval"]

local discovered_base = nil

local VALID_REMINDER_INTERVALS = { [0] = true, [5] = true, [10] = true, [15] = true, [30] = true, [60] = true }

local function safe_number(value)
  if type(value) == "number" then return value end
  if type(value) == "string" then return tonumber(value) end
  return nil
end

local function emit_changed(device, key, signature, event, component, force)
  local field = "last_event_" .. key
  if not force and device:get_field(field) == signature then
    return
  end
  device:set_field(field, signature)
  if component then
    device:emit_component_event(component, event)
  else
    device:emit_event(event)
  end
end

local function process_laundry_reminder(device, is_finished, has_clothes)
  local interval_min = safe_number(device:get_field("rem_interval_min"))
  if interval_min == nil or not VALID_REMINDER_INTERVALS[interval_min] then
    interval_min = 15
    device:set_field("rem_interval_min", interval_min, { persist = true })
  end

  local needs_unload = (is_finished and has_clothes)
  if not needs_unload or interval_min == 0 then
    if device:get_field("rem_active") then
      device:set_field("rem_active", false)
      device:set_field("rem_last_alert_ts", nil)
    end
    emit_changed(device, "reminder", "Idle", rem_cap.reminderAlert("Idle"))
    return
  end

  local now = os.time()
  local last_ts = safe_number(device:get_field("rem_last_alert_ts")) or 0
  if last_ts == 0 or (now - last_ts) >= (interval_min * 60) then
    local was_active = (device:get_field("rem_active") == true)
    device:set_field("rem_active", true)
    device:set_field("rem_last_alert_ts", now)
    if was_active then
      device:emit_event(rem_cap.reminderAlert("Idle"))
      device.thread:call_with_delay(1, function()
        if device:get_field("rem_active") == true then
          device:emit_event(rem_cap.reminderAlert("Active"))
        end
      end)
    else
      emit_changed(device, "reminder", "Active", rem_cap.reminderAlert("Active"), nil, true)
    end
  end
end

local function handle_reminder_interval(_driver, device, command)
  local raw = nil
  if type(command) == "table" and type(command.args) == "table" then
    raw = command.args.interval or command.args.value or command.args[1]
    if raw == nil then
      local _
      _, raw = next(command.args)
    end
  end
  local num = tonumber(tostring(raw or "15"):match("%d+")) or 15
  local mins = VALID_REMINDER_INTERVALS[num] and num or 15
  device:set_field("rem_interval_min", mins, { persist = true })
  emit_changed(device, "reminder_interval", tostring(mins), rem_int_cap.reminderInterval(tostring(mins)))
  if mins == 0 then
    device:set_field("rem_active", false)
    device:set_field("rem_last_alert_ts", nil)
    emit_changed(device, "reminder", "Idle", rem_cap.reminderAlert("Idle"))
  end
end

local function discover_pi_base()

  local udp = socket.udp()

  udp:settimeout(2)

  local msearch = table.concat({

    "M-SEARCH * HTTP/1.1",

    "HOST: 239.255.255.250:1900",

    "MAN: \"ssdp:discover\"",

    "MX: 2",

    "ST: urn:schemas-upnp-org:device:GESmartHQBridge:1",

    "", ""

  }, "\r\n")

  udp:sendto(msearch, "239.255.255.250", 1900)

  for _ = 1, 10 do

    local data = udp:receive()

    if data and data:find("GESmartHQBridge") then

      local loc = data:match("[Ll][Oo][Cc][Aa][Tt][Ii][Oo][Nn]:%s*(http://[^%s]+)")

      if loc then

        discovered_base = loc:gsub("/devices$", "")

        break

      end

    else

      break

    end

  end

  udp:close()

  return discovered_base

end

local function get_base_url(device)

  if device and device.preferences and device.preferences.piIpOverride and device.preferences.piIpOverride ~= "" then

    return "http://" .. device.preferences.piIpOverride .. ":5055"

  end

  if not discovered_base then

    discover_pi_base()

  end

  return discovered_base

end

local function send_request(method, path, device)

  local base = get_base_url(device)

  if not base then return 0, "" end

  local resp_body = {}

  local headers = {}

  if method == "POST" then

    local token = device and device.preferences and device.preferences.bridgeToken

    headers["Content-Length"] = "0"

    headers["X-Bridge-Token"] = (token and token ~= "") and token or "none"

  end

  local _, code = http.request{

    url = base .. path,

    method = method,

    headers = headers,

    sink = ltn12.sink.table(resp_body)

  }

  -- An HTTP error still means the bridge is there. Search again only when it can't be reached.

  if type(code) ~= "number" then

    discovered_base = nil

  end

  return code, table.concat(resp_body)

end

local EMPTY_DRUM_CYCLES = {
  ["basket clean"] = true,
  ["tub clean"] = true,
  ["self clean"] = true,
  ["drum clean"] = true,
  ["ultra fresh vent"] = true,
  ["smart vent"] = true,
  ["not defined"] = true,
  ["unknown"] = true,
  ["none"] = true
}

local function is_empty_drum_cycle(data, cycle_label)
  if data and data.empty_drum_cycle == true then
    return true
  end
  local base_cycle = tostring((data and data.cycle) or cycle_label or ""):match("^%s*(.-)%s*$"):lower()
  base_cycle = base_cycle:gsub("%s*%b()%s*$", "")
  return EMPTY_DRUM_CYCLES[base_cycle] == true
end

local function poll_device(device)

  local dni = tostring(device.device_network_id or "")
  local dtype = (dni == "ge-washer" and "washer") or
    (dni == "ge-dryer" and "dryer") or
    (dni == "ge-fridge" and "fridge") or
    (dni == "ge-oven" and "oven")

  if not dtype then return end

  local code, body = send_request("GET", "/" .. dtype .. "/state", device)

  if code == 200 and body and body ~= "" then

    local ok, data = pcall(json.decode, body)

    if ok and type(data) == "table" then

      device:set_field("fail_count", 0)

      device:online()

      if dtype == "fridge" then

        if device.profile.components.sabbath then

          device:emit_component_event(device.profile.components.sabbath, data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        end

        local open = (data.door and tostring(data.door):lower():find("open") ~= nil)

        device:emit_event(open and capabilities.contactSensor.contact.open() or capabilities.contactSensor.contact.closed())

        local bad_filter = (data.water_filter and (tostring(data.water_filter):upper():find("REPLACE") ~= nil or tostring(data.water_filter):upper():find("EXPIRED") ~= nil))

        device:emit_event(bad_filter and capabilities.filterStatus.filterStatus.replace() or capabilities.filterStatus.filterStatus.normal())

        if data.fridge_temp ~= nil then

          device:emit_event(capabilities.temperatureMeasurement.temperature({ value = tonumber(data.fridge_temp), unit = "F" }))

        end

        if data.fridge_set ~= nil then

          device:emit_event(capabilities.thermostatCoolingSetpoint.coolingSetpoint({ value = tonumber(data.fridge_set), unit = "F" }))

        end

        if device.profile.components.freezer then

          if data.freezer_temp ~= nil then

            device:emit_component_event(device.profile.components.freezer, capabilities.temperatureMeasurement.temperatureRange({ value = { minimum = -20, maximum = 50 }, unit = "F" }))
            device:emit_component_event(device.profile.components.freezer, capabilities.temperatureMeasurement.temperature({ value = tonumber(data.freezer_temp), unit = "F" }))

          end

          local fset = tonumber(data.freezer_set)

          if fset then

            device:emit_component_event(device.profile.components.freezer, fsp_cap.target({ value = fset, unit = "°F" }))

          end

        end

        device:emit_component_event(device.profile.components.turbocool, data.turbo_cool and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        device:emit_component_event(device.profile.components.turbofreeze, data.turbo_freeze and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        device:emit_component_event(device.profile.components.iceboost, data.ice_boost and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        device:emit_component_event(device.profile.components.icemaker, data.ice_maker and capabilities.switch.switch.on() or capabilities.switch.switch.off())

      elseif dtype == "washer" or dtype == "dryer" then

        local st = tostring(data.state or "Off")
        local running = (st == "Run" or st == "Running" or st == "Delay Run")
        local paused = (st == "Pause" or st == "Paused" or st == "Delay Paused")
        local finished = data.end_of_cycle or st == "Finished"
        emit_changed(device, "main_switch", running and "on" or "off",
          running and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        local open = (data.door and tostring(data.door):upper():find("OPEN") ~= nil)
        emit_changed(device, "door", open and "open" or "closed",
          open and capabilities.contactSensor.contact.open() or capabilities.contactSensor.contact.closed())

        local sec = tonumber(data.seconds_remaining) or 0
        local mins_val = (running and sec > 0) and math.ceil(sec / 60) or 999
        emit_changed(device, "minutes", tostring(mins_val), mins_cap.minutes({ value = mins_val, unit = "min" }))

        local c_stat = finished and "Finished" or (running and "Running" or (paused and "Paused" or "Idle"))
        emit_changed(device, "cycle_status", c_stat, status_cap.status(c_stat))


        local cycle_label = tostring(data.cycle or "None")
        if data.sub_cycle and data.sub_cycle ~= "None" and data.sub_cycle ~= "Cycle None" then
          cycle_label = cycle_label .. " (" .. data.sub_cycle .. ")"
        end

        local rs_txt = data.remote_start and "Ready (Armed)" or "Not Armed (Press on Machine)"
        emit_changed(device, "remote_start", rs_txt, rstart_cap.remoteStart(rs_txt))

        if device.profile.components.cycleinfo then
          emit_changed(device, "cycle_name", cycle_label, cname_cap.cycleName(cycle_label),
            device.profile.components.cycleinfo)
        end

        local has_clothes = device:get_field("clothes_inside") or false
        if running then
          if not is_empty_drum_cycle(data, cycle_label) then
            has_clothes = true
          end
        elseif open then
          has_clothes = false
        end
        device:set_field("clothes_inside", has_clothes, { persist = true })

        local unload_pending = device:get_field("unload_pending") == true
        if finished and has_clothes then
          unload_pending = true
        elseif running or open or not has_clothes then
          unload_pending = false
        end
        device:set_field("unload_pending", unload_pending, { persist = true })

        local clothes_value = has_clothes and "Yes" or "No"
        emit_changed(device, "clothes", clothes_value, clothes_cap.clothingInside(clothes_value))

        local saved_mins = safe_number(device:get_field("rem_interval_min"))
        if saved_mins == nil or not VALID_REMINDER_INTERVALS[saved_mins] then
          saved_mins = 15
          device:set_field("rem_interval_min", saved_mins, { persist = true })
        end
        emit_changed(device, "reminder_interval", tostring(saved_mins),
          rem_int_cap.reminderInterval(tostring(saved_mins)))
        process_laundry_reminder(device, unload_pending, has_clothes)

        if dtype == "washer" then
          local l_val = (data.loads_left and tonumber(data.loads_left) >= 0) and tonumber(data.loads_left) or 0
          emit_changed(device, "detergent_loads", tostring(l_val), det_cap.loads({ value = l_val, unit = "loads" }))

          local raw_tank = tostring(data.tank_status or "UNKNOWN"):upper()
          local tank_label = (raw_tank:find("EMPTY") and "Empty") or (raw_tank:find("LOW") and "Low") or (raw_tank:find("FULL") and "Full") or "Unknown"
          emit_changed(device, "tank_status", tank_label, tank_cap.tankStatus(tank_label))

          local dose_label = tostring(data.dosage or "Unknown")
          emit_changed(device, "dosage", dose_label, dosage_cap.dosage(dose_label))

          if device.profile.components.tumblecare then
            emit_changed(device, "tumblecare", data.tumblecare and "on" or "off",
              data.tumblecare and capabilities.switch.switch.on() or capabilities.switch.switch.off(),
              device.profile.components.tumblecare)
          end
          if device.profile.components.drumlight then
            emit_changed(device, "drumlight", data.interior_light and "on" or "off",
              data.interior_light and capabilities.switch.switch.on() or capabilities.switch.switch.off(),
              device.profile.components.drumlight)
          end
          if device.profile.components.drumstate then
            local mstate = running and "run" or (paused and "pause" or "stop")
            local jstate = running and "wash" or "none"
            emit_changed(device, "drumstate_m", mstate,
              capabilities.washerOperatingState.machineState(mstate),
              device.profile.components.drumstate)
            emit_changed(device, "drumstate_j", jstate,
              capabilities.washerOperatingState.washerJobState(jstate),
              device.profile.components.drumstate)
          end
        else
          if device.profile.components.tumble then
            emit_changed(device, "tumble", data.tumble and "on" or "off",
              data.tumble and capabilities.switch.switch.on() or capabilities.switch.switch.off(),
              device.profile.components.tumble)
          end

          if device.profile.components.dampalert then
            emit_changed(device, "dampalert", data.damp_alert and "on" or "off",
              data.damp_alert and capabilities.switch.switch.on() or capabilities.switch.switch.off(),
              device.profile.components.dampalert)
          end
          if device.profile.components.drumlight then
            emit_changed(device, "drumlight", data.interior_light and "on" or "off",
              data.interior_light and capabilities.switch.switch.on() or capabilities.switch.switch.off(),
              device.profile.components.drumlight)
          end
          if device.profile.components.drumstate then
            local mstate = running and "run" or (paused and "pause" or "stop")
            local jstate = running and "drying" or "none"
            emit_changed(device, "drumstate_m", mstate,
              capabilities.dryerOperatingState.machineState(mstate),
              device.profile.components.drumstate)
            emit_changed(device, "drumstate_j", jstate,
              capabilities.dryerOperatingState.dryerJobState(jstate),
              device.profile.components.drumstate)
          end
        end

      elseif dtype == "oven" then

        if device.profile.components.sabbath then

          device:emit_component_event(device.profile.components.sabbath, data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        end

        device:emit_event(capabilities.temperatureMeasurement.temperature({ value = tonumber(data.upper_temp) or 0, unit = "F" }))

        local um = tostring(data.upper_mode or "Off")

        device:emit_event(capabilities.mode.supportedModes({um}))

        device:emit_event(capabilities.mode.mode(um))

        if device.profile.components.lower then

          device:emit_component_event(device.profile.components.lower, capabilities.temperatureMeasurement.temperature({ value = tonumber(data.lower_temp) or 0, unit = "F" }))

          local lm = tostring(data.lower_mode or "Off")

          device:emit_component_event(device.profile.components.lower, capabilities.mode.supportedModes({lm}))

          device:emit_component_event(device.profile.components.lower, capabilities.mode.mode(lm))

        end

        if device.profile.components.probe then

          device:emit_component_event(device.profile.components.probe, capabilities.temperatureMeasurement.temperature({ value = tonumber(data.probe_temp) or 0, unit = "F" }))

        end

      end

    end

  else

    local fails = (device:get_field("fail_count") or 0) + 1

    device:set_field("fail_count", fails)

    if fails >= 3 then

      device:offline()

    end

  end

end

local function safe_poll(device)
  local ok, err = pcall(poll_device, device)
  if not ok then
    print("Bridge poll failed for " .. tostring(device.device_network_id) .. ": " .. tostring(err))
    device:set_field("last_poll_error", tostring(err))
  end
end

local function handle_switch(_driver, device, command)

  local dtype = device.device_network_id:gsub("ge%-", "")

  local comp = command.component or "main"

  local state = command.command

  local path = nil

  if dtype == "fridge" then

    if comp == "sabbath" then path = "/fridge/sabbath/" .. state

    else path = "/fridge/" .. comp .. "/" .. state end

  elseif dtype == "washer" then

    if comp == "main" then path = (state == "on") and "/washer/start" or "/washer/stop"

    else path = "/washer/" .. comp .. "/" .. state end

  elseif dtype == "dryer" then

    if comp == "main" then path = (state == "on") and "/dryer/start" or "/dryer/stop"

    else path = "/dryer/" .. comp .. "/" .. state end

  elseif dtype == "oven" and comp == "sabbath" then

    path = "/oven/sabbath/" .. state

  end

  if path then

    local code = send_request("POST", path, device)

    if code == 200 then

      local ev = (state == "on") and capabilities.switch.switch.on() or capabilities.switch.switch.off()

      if comp == "main" then device:emit_event(ev)

      else device:emit_component_event(device.profile.components[comp], ev) end

    else

      -- The command was refused, so show the real state again.

        safe_poll(device)

    end

  end

end

local function handle_freezer_setpoint(_driver, device, command)

  local raw_deg = command.args.target or command.args[1] or 0
  local deg = math.floor(tonumber(raw_deg) + 0.5)

  local code = send_request("POST", "/fridge/temp/freezer/" .. tostring(deg), device)

  if code == 200 then

    device:emit_component_event(device.profile.components.freezer, fsp_cap.target({ value = deg, unit = "°F" }))

  end

end

local function handle_setpoint(_driver, device, command)

  local deg = math.floor(tonumber(command.args.setpoint) + 0.5)

  local code = send_request("POST", "/fridge/temp/fridge/" .. tostring(deg), device)

  if code == 200 then

    device:emit_event(capabilities.thermostatCoolingSetpoint.coolingSetpoint({ value = deg, unit = "F" }))

  end

end

local function discovery_handler(driver, _opts, _should_continue)

  discover_pi_base()

  local code, body = send_request("GET", "/devices", nil)

  if code == 200 and body and body ~= "" then

    local ok, devices = pcall(json.decode, body)

    if ok and type(devices) == "table" then

      for _, d in ipairs(devices) do

        driver:try_create_device({

          type = "LAN",

          device_network_id = d.id,

          label = d.label,

          profile = d.profile,

          manufacturer = "GE Appliances",

          model = d.mac or d.profile,

          vendor_provided_label = d.label

        })

      end

    end

  end

end

local function device_init(_driver, device)

  local dni = tostring(device.device_network_id or "")
  local dtype = (dni == "ge-washer" and "washer") or (dni == "ge-dryer" and "dryer") or
    (dni == "ge-fridge" and "fridge") or (dni == "ge-oven" and "oven")

  if not dtype then return end

  device.thread:call_on_schedule(15, function()
    safe_poll(device)
  end, "poll_timer")

  local target_prof = (dtype == "washer" and "ge-washer-v15") or
    (dtype == "dryer" and "ge-dryer-v13") or
    (dtype == "fridge" and "ge-fridge-v3") or ("ge-" .. dtype)

  local ok, err = pcall(function()
    device:try_update_metadata({ profile = target_prof })
    if dtype == "washer" or dtype == "dryer" then
      local saved_mins = safe_number(device:get_field("rem_interval_min")) or 15
      if not VALID_REMINDER_INTERVALS[saved_mins] then saved_mins = 15 end
      device:set_field("rem_interval_min", saved_mins, { persist = true })
      emit_changed(device, "reminder_interval", tostring(saved_mins),
        rem_int_cap.reminderInterval(tostring(saved_mins)))
      emit_changed(device, "reminder", "Idle", rem_cap.reminderAlert("Idle"))
    end
    safe_poll(device)
  end)
  if not ok then
    print("Bridge init failed for " .. dni .. ": " .. tostring(err))
  end

end

local ge_driver = Driver("ge-smarthq-lan", {

  discovery = discovery_handler,

  lifecycle_handlers = { init = device_init },

  capability_handlers = {

    [capabilities.switch.ID] = {

      [capabilities.switch.commands.on.NAME] = handle_switch,

      [capabilities.switch.commands.off.NAME] = handle_switch,

    },

    [fsp_cap.ID] = {

      [fsp_cap.commands.setFreezerTarget.NAME] = handle_freezer_setpoint,

    },

    [capabilities.thermostatCoolingSetpoint.ID] = {

      [capabilities.thermostatCoolingSetpoint.commands.setCoolingSetpoint.NAME] = handle_setpoint,

    },

    [rem_int_cap.ID] = {
      [rem_int_cap.commands.setReminderInterval.NAME] = handle_reminder_interval,
    },

    [capabilities.refresh.ID] = {

      [capabilities.refresh.commands.refresh.NAME] = function(_driver, device)
        device:set_field("rem_initialized", false)
        safe_poll(device)
      end,

    }

  }

})

ge_driver:run()
