
with open("/home/pi/ge-edge-driver/src/init.lua", "r") as f:

    lua = f.read()



start_idx = lua.find("local function discovery_handler")

end_idx = lua.find("local function device_init")



new_disc = '''local function discovery_handler(driver, opts, should_continue)

  local code, body = send_get("/devices")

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



'''



if start_idx != -1 and end_idx != -1:

    lua = lua[:start_idx] + new_disc + lua[end_idx:]

    with open("/home/pi/ge-edge-driver/src/init.lua", "w") as f:

        f.write(lua)

    print("Updated discovery_handler to dynamically query Pi!")

else:

    print("Could not locate discovery_handler block.")

