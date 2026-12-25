
with open("/home/pi/ge-edge-driver/src/init.lua", "r") as f:

    lua = f.read()



old_header = '''local ltn12 = require "ltn12"

local json = require "st.json"



local PI_BASE = "http://" .. "192.168.68" .. ".54:5055"



local function send_get(path)

  local resp_body = {}

  local _, code = http.request{

    url = PI_BASE .. path,

    method = "GET",

    sink = ltn12.sink.table(resp_body)

  }

  return code, table.concat(resp_body)

end'''



new_header = '''local socket = cosock.socket

local ltn12 = require "ltn12"

local json = require "st.json"



local discovered_base = nil



local function discover_pi_base()

  local udp = socket.udp()

  udp:settimeout(2)

  local msearch = table.concat({

    "M-SEARCH * HTTP/1.1",

    "HOST: 239.255.255.250:1900",

    "MAN: \\"ssdp:discover\\"",

    "MX: 2",

    "ST: urn:schemas-upnp-org:device:GESmartHQBridge:1",

    "", ""

  }, "\\r\\n")

  udp:sendto(msearch, "239.255.255.250", 1900)

  for _ = 1, 4 do

    local data = udp:receive()

    if data then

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



local function send_get(path, device)

  local base = get_base_url(device)

  if not base then return 0, "" end

  local resp_body = {}

  local _, code = http.request{

    url = base .. path,

    method = "GET",

    sink = ltn12.sink.table(resp_body)

  }

  if code ~= 200 then

    discovered_base = nil

  end

  return code, table.concat(resp_body)

end'''



if old_header in lua:

    lua = lua.replace(old_header, new_header)

    lua = lua.replace('send_get("/" .. dtype .. "/state")', 'send_get("/" .. dtype .. "/state", device)')

    lua = lua.replace('send_get(path)', 'send_get(path, device)')

    lua = lua.replace('send_get("/fridge/temp/" .. zone .. "/" .. tostring(deg))', 'send_get("/fridge/temp/" .. zone .. "/" .. tostring(deg), device)')

    lua = lua.replace('send_get("/devices")', 'discover_pi_base(); send_get("/devices", nil)')

    with open("/home/pi/ge-edge-driver/src/init.lua", "w") as f:

        f.write(lua)

    print("SSDP auto-discovery added to init.lua!")

else:

    print("Header block differed or already updated.")

