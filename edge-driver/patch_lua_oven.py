
with open("/home/pi/ge-edge-driver/src/init.lua", "r") as f:

    lua = f.read()



old_oven = '''      elseif dtype == "oven" then

        device:emit_event(data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())'''



new_oven = '''      elseif dtype == "oven" then

        device:emit_event(data.sabbath_mode and capabilities.switch.switch.on() or capabilities.switch.switch.off())

        if device.profile.components.upper then

          device:emit_component_event(device.profile.components.upper, capabilities.temperatureMeasurement.temperature({ value = tonumber(data.upper_temp) or 0, unit = "F" }))

          local um = tostring(data.upper_mode or "Off")

          device:emit_component_event(device.profile.components.upper, capabilities.mode.supportedModes({um}))

          device:emit_component_event(device.profile.components.upper, capabilities.mode.mode(um))

        end

        if device.profile.components.lower then

          device:emit_component_event(device.profile.components.lower, capabilities.temperatureMeasurement.temperature({ value = tonumber(data.lower_temp) or 0, unit = "F" }))

          local lm = tostring(data.lower_mode or "Off")

          device:emit_component_event(device.profile.components.lower, capabilities.mode.supportedModes({lm}))

          device:emit_component_event(device.profile.components.lower, capabilities.mode.mode(lm))

        end

        if device.profile.components.probe then

          device:emit_component_event(device.profile.components.probe, capabilities.temperatureMeasurement.temperature({ value = tonumber(data.probe_temp) or 0, unit = "F" }))

        end'''



if old_oven in lua:

    lua = lua.replace(old_oven, new_oven)

    with open("/home/pi/ge-edge-driver/src/init.lua", "w") as f:

        f.write(lua)

    print("Updated init.lua with oven cavities & probe!")

else:

    print("Oven block already updated or pattern differed.")

