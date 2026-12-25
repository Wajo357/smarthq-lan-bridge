
with open("/home/pi/ge-edge-driver/src/init.lua", "r") as f:

    lua = f.read()



# 1. Fridge polling: emit sabbath_mode to sabbath component instead of main

lua = lua.replace(

    'if dtype == "fridge" then\n        device:emit_event(data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())',

    'if dtype == "fridge" then\n        if device.profile.components.sabbath then\n          device:emit_component_event(device.profile.components.sabbath, data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())\n        end'

)



# 2. Oven polling: emit sabbath to sabbath component and upper cavity to main

old_oven = '''      elseif dtype == "oven" then

        device:emit_event(data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        if device.profile.components.upper then

          device:emit_component_event(device.profile.components.upper, capabilities.temperatureMeasurement.temperature({ value = tonumber(data.upper_temp) or 0, unit = "F" }))

          local um = tostring(data.upper_mode or "Off")

          device:emit_component_event(device.profile.components.upper, capabilities.mode.supportedModes({um}))

          device:emit_component_event(device.profile.components.upper, capabilities.mode.mode(um))

        end'''



new_oven = '''      elseif dtype == "oven" then

        if device.profile.components.sabbath then

          device:emit_component_event(device.profile.components.sabbath, data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        end

        device:emit_event(capabilities.temperatureMeasurement.temperature({ value = tonumber(data.upper_temp) or 0, unit = "F" }))

        local um = tostring(data.upper_mode or "Off")

        device:emit_event(capabilities.mode.supportedModes({um}))

        device:emit_event(capabilities.mode.mode(um))'''



lua = lua.replace(old_oven, new_oven)



# 3. Switch handler: map comp == "sabbath" to /<device>/sabbath/<state>

lua = lua.replace(

    'if comp == "main" then path = "/fridge/sabbath/" .. state',

    'if comp == "sabbath" then path = "/fridge/sabbath/" .. state'

)

lua = lua.replace(

    'elseif dtype == "oven" then\n    path = "/oven/sabbath/" .. state',

    'elseif dtype == "oven" and comp == "sabbath" then\n    path = "/oven/sabbath/" .. state'

)



with open("/home/pi/ge-edge-driver/src/init.lua", "w") as f:

    f.write(lua)

print("Updated init.lua cleanly!")

