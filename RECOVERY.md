# Unofficial LAN Bridge for GE SmartHQ - System & Recovery Reference

## 1. Key Project & Account Identifiers
- GitHub Repository: https://github.com/Wajo357/smarthq-lan-bridge
- SmartThings Channel ID: 9ad14999-5920-49e0-a3ee-38141d82f5d6
- SmartThings Public Channel Invite: https://smartthings.com
- SmartThings Edge Driver ID: 0c0bb391-dfe3-4d97-92bf-8e0e3245517e
- SmartThings Hub (ET-WV520) ID: <YOUR_HUB_ID>
- Custom Capability (Minutes Remaining): yellowdrum27443.minutesRemaining (unit: min)
- Custom Capability (Detergent Loads): yellowdrum27443.detergentLoads (unit: loads)
- Standard Laundry State Capabilities: washerOperatingState and dryerOperatingState on secondary `operatingstate` components; `machineState=run` drives SmartThings washer/dryer icon animation.
- Custom Capability (Freezer Setpoint): yellowdrum27443.freezerTarget (range: -6 to 6 F)
- Pi Static LAN IP & Port: <YOUR_PI_IP>:5055 (SSDP multicast 239.255.255.250:1900)

## 2. Architecture Overview
- Python Bridge (ge_bridge.py + web_setup.py): Runs on Raspberry Pi via systemd (ge-bridge.service). Maintains a single WebSocket to GE SmartHQ via gehomesdk, saves rotated OAuth tokens, reconnects with a 15s to 5min backoff, and serves a browser login/status UI on port 5055.
- SmartThings Edge Driver (src/init.lua + profiles/*.yml): Consolidates all functions into 1 device per appliance (Fridge, Washer, Dryer, Oven) to preserve the 300-device hub limit. Polls /<device>/state every 5s and marks devices offline after 3 consecutive failed polls.

## 3. Disaster Recovery (If Raspberry Pi Fails)
- 1. Flash Raspberry Pi OS onto a new SD card and connect to home Wi-Fi.
- 2. Run one-line installer: curl -fsSL https://raw.githubusercontent.com/Wajo357/smarthq-lan-bridge/main/install.sh | bash
- 3. Open http://<new-pi-ip>:5055 in a browser and sign into your GE SmartHQ account.
- 4. Existing SmartThings devices will auto-discover the new Pi IP via SSDP within 15 seconds—no need to delete or recreate SmartThings devices or Routines.

## 4. Port 5055 Local HTTP Endpoints
POST requests need an `X-Bridge-Token` header: any value, or the one in `bridge.env` if BRIDGE_TOKEN is set.
- GET /devices -> Lists active appliances (fridge, washer, dryer, oven) with MAC addresses.
- GET /<device>/state -> Clean JSON state for Edge polling (returns 503 if SmartHQ or the appliance is offline).
- POST /<device>/sabbath/<on|off> -> Sets Sabbath Mode on Fridge or Oven.
- POST /fridge/temp/<fridge|freezer>/<degrees> -> Sets target compartment temperature.
- POST /fridge/<turbocool|turbofreeze|iceboost|icemaker>/<on|off> -> Toggles fridge features.
- POST /<washer|dryer>/<start|stop> -> Starts (requires Remote Start armed on panel) or stops cycle.
- POST /washer/tumblecare/<on|off> -> Returns 501, read-only in the SDK.
- POST /dryer/tumble/<on|off> -> Toggles Extended Tumble. When the dryer is not running, on also starts it.
- POST /dryer/dampalert/<on|off> -> Returns 501, read-only in the SDK.

## 5. Community User Troubleshooting Guide
- Devices stuck Offline or not discovered: Router may block UDP multicast (239.255.255.250:1900). Open device Settings in SmartThings and enter the Pi IP in 'Bridge IP Override'. This only works for devices that already exist; the first scan needs multicast.
- Washer/Dryer Start switch turns on then immediately turns off: User must press the physical 'Remote Start' button on the appliance panel before triggering Start remotely.
- Older Raspberry Pi OS (Python 3.7 Buster): install.sh pins gehomesdk==0.5.41 below Python 3.10 and gehomesdk==2026.12.1 from 3.10 on.
- MFA login prompt on web UI: Sign into SmartHQ mobile app once or disable mandatory 2FA if GE blocks automated OAuth redirect; refresh token is stored locally in ge_tokens.json.



## 6. Project Requirements & Design Specification

- **Hub Device Limit Consolidation:** Pack each physical appliance into 1 multi-component SmartThings device (Fridge, Washer, Dryer, Oven) instead of separate virtual devices.

- **Local LAN Architecture & Zero-Config Discovery:** Python Flask/asyncio bridge on port 5055 (`gehomesdk`) with SSDP multicast discovery (`239.255.255.250:1900`), optional static IP override, and browser-based SmartHQ login (`http://<pi-ip>:5055`).

- **Unofficial Community Framing:** Labeled as an unofficial community project ("as-is" under MIT License) with Sabbath Mode placed cleanly at the bottom of Fridge/Oven screens.

- **Refrigerator (`ge-fridge`):** Actual internal air temperatures (`CURRENT_TEMPERATURE`) for Fridge & Freezer, Fridge setpoint (`thermostatCoolingSetpoint`), custom Freezer setpoint (`-6F` to `6F`), door sensor, water filter status, Turbo Cool/Freeze, Ice Boost, Freezer Ice Maker, and Sabbath Mode.

- **Washer (`ge-washer`) & Dryer (`ge-dryer`):** Secondary standard `washerOperatingState` / `dryerOperatingState` components publish `run`, `pause`, or `stop` so the SmartThings appliance icons animate while active; label clarifies physical Remote Start button is needed to start (`Start (Remote Button Needed) / Stop`); live **Remote Start Status** (`Ready (Armed)` or `Not Armed (Press on Machine)`) appears directly below the On/Off switch; Routine-triggerable `cycleStatus` enum (`Idle`, `Running`, `Paused`, `Finished`) + `Active Cycle & Status` readout; persistent **Clothing Inside** sensor reports `Yes` when a cycle runs and stays `Yes` until the door is opened after the cycle stops; custom numeric `minutesRemaining` (`min`, defaulting to `999` when idle) and `detergentLoads` (`loads`) triggers; door sensor, low-detergent alert, TumbleCare, Extended Tumble, and Damp Alert.

- **Oven (`ge-oven`):** Future-proof profile with upper/lower cavity temps and modes, meat probe temp, and Sabbath Mode.

- **Dynamic Discovery & Offline Health Tracking:** `/devices` only returns appliances registered on the user's SmartHQ account (deleted devices stay deleted; new ones appear on scan). Poll every 5s; return HTTP 503 if SmartHQ cloud disconnects and mark devices Offline in SmartThings after 3 failed polls (~15s).




## Sample SmartThings Routine Ideas



### Refrigerator (`GE Fridge`)


- **Pre-Event / Friday Afternoon Chill & Ice Prep:** On Friday afternoons (or 2 hours before hosting), turn **ON** `Turbo Cool`, `Turbo Freeze`, and `Ice Boost` so the fridge recovers quickly and the ice bin is full.

- **Door Left Open Alert:** *If* `GE Fridge → Contact Sensor → Open` (stays open for **2 minutes**) → *Then* send a push notification or smart speaker announcement *"Refrigerator door was left open."*

- **Water Filter Reminder:** *If* `GE Fridge → Filter Status → Replace` → *Then* send a notification to order a replacement water filter.



- **Grocery Restock Quick-Chill:** *If* `Contact Sensor -> Open` (stays open for **45 seconds**, like when unloading groceries) -> *Then* turn **ON** `Turbo Cool` and `Turbo Freeze` for 1 hour.

- **High-Temp / Power-Blip Safety Alert:** *If* `Refrigerator Temperature` rises **Above 45°F** (or `Freezer Temperature` rises **Above 10°F**) for 15 minutes -> *Then* send an urgent notification *"Check fridge/freezer temperature!"*

- **Overnight Ice Maker Quiet Mode:** *If* time is **11:00 PM** -> *Then* turn **OFF** `Freezer Ice Maker` (and turn it back **ON** at **7:00 AM**) to prevent ice drops from waking anyone at night.

- **Vacation / Away Mode:** *If* SmartThings Location Mode changes to **Away** -> *Then* turn **OFF** `Freezer Ice Maker`, `Ice Boost`, `Turbo Cool`, and `Turbo Freeze` to save energy.

- **Automated Shabbos / Yom Tov Sabbath Mode:** Connect to your preferred Zmanim / calendar trigger to automatically turn **ON** `GE Fridge → Sabbath Mode` before candle lighting and turn **OFF** `Sabbath Mode` after Havdalah.

### Washer (`GE Washer`)

- **5-Minute Cycle Warning:** *If* `GE Washer → Minutes Remaining` is **Equal to or below `5`** → *Then* send a notification *"Washer has 5 minutes left!"*

- **Cycle Finished Alert:** *If* `GE Washer → Cycle Status → Finished` → *Then* announce on smart speakers *"Washing machine is done."*

- **Prevent Forgotten Wet Clothes:** *If* `GE Washer → Cycle Status → Finished` **AND** `Clothing Inside` is `Yes` for **30 minutes** → *Then* turn **ON** `TumbleCare` and send a reminder to move clothes to the dryer. TumbleCare is currently read-only through the GE SDK, so that action is unavailable unless the integration gains write support; the reminder condition is usable now.

- **Low SmartDispense Detergent Alert:** *If* `GE Washer → Detergent Remaining` is **Equal to or below `4 loads`** (or `Filter Status → Replace`) → *Then* send a reminder to refill the detergent reservoir.

- **Cycle-Specific Care (e.g., Delicates):** *If* `GE Washer → Cycle Status → Finished` **AND** `Active Cycle` equals `Delicates` → *Then* send a high-priority reminder *"Delicates cycle finished—hang dry right away!"*



### Dryer (`GE Dryer`)

- **Prevent Wrinkled Dry Clothes:** *If* `GE Dryer → Cycle Status → Finished` **AND** `Clothing Inside` is `Yes` for **15 minutes** → *Then* turn **ON** `GE Dryer → Extended Tumble` and send a reminder to unload the dryer.

- **Damp Alert Notification:** Enable `Damp Alert` on the dryer's own panel so you can pull out dress shirts or delicate items before full heat completes.

- **Dryer 5-Minute Heads-Up:** *If* `GE Dryer → Minutes Remaining` is **Equal to or below `5`** → *Then* notify *"Dryer has 5 minutes remaining."*



- **Smart Lighting / Status Bulb Indicator:** *If* `GE Washer -> Cycle Status -> Running` -> *Then* turn a hallway/laundry room smart bulb **Blue** (turn it **Green** when `Cycle Status -> Finished`, then turn it **Off** when `Contact Sensor -> Open` when unloaded).

- **Do-Not-Disturb Bedtime Silence:** *If* `GE Washer -> Cycle Status -> Finished` **AND** time is between **10:30 PM – 7:00 AM** -> *Then* send a silent phone notification instead of announcing on smart speakers.

- **Off-Peak Electricity Delay Start:** Arm **Remote Start** on your washer/dryer in the evening, then set a Routine: *If* time is **11:00 PM** (off-peak utility rates) -> *Then* turn **ON** `GE Washer` (or `GE Dryer`) to start the load automatically.

- **Laundry Room Humidity Exhaust Fan:** *If* `GE Dryer -> Cycle Status -> Running` -> *Then* turn **ON** a smart exhaust fan (and turn it **OFF** 10 minutes after `Cycle Status -> Finished`).

### Oven (`GE Oven`)


- **Meat Probe Target Reached:** *If* `GE Oven → Meat Probe Temperature` is **Equal to or above `165°F`** → *Then* send a notification *"Roast has reached target temperature!"*

- **Preheated Alert:** *If* `GE Oven → Upper Cavity Temperature` reaches **Equal to or above `350°F`** → *Then* notify *"Oven is preheated and ready."*
- **Automated Shabbos / Yom Tov Sabbath Mode:** Turn **ON** `GE Oven → Sabbath Mode` before Shabbos/Yom Tov and turn **OFF** after Havdalah alongside your refrigerator routine.
