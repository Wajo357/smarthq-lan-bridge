# Unofficial LAN Bridge for GE SmartHQ - System & Recovery Reference

## 1. Key Project & Account Identifiers
- GitHub Repository: https://github.com
- SmartThings Channel ID: 9ad14999-5920-49e0-a3ee-38141d82f5d6
- SmartThings Public Channel Invite: https://smartthings.com
- SmartThings Edge Driver ID: 0c0bb391-dfe3-4d97-92bf-8e0e3245517e
- SmartThings Hub (ET-WV520) ID: <YOUR_HUB_ID>
- Custom Capability (Minutes Remaining): yellowdrum27443.minutesRemaining (unit: min)
- Custom Capability (Detergent Loads): yellowdrum27443.detergentLoads (unit: loads)
- Custom Capability (Freezer Setpoint): yellowdrum27443.freezerSetpoint (range: -6 to 6 F)
- Pi Static LAN IP & Port: <YOUR_PI_IP>:5055 (SSDP multicast 239.255.255.250:1900)

## 2. Architecture Overview
- Python Bridge (ge_bridge.py + web_setup.py): Runs on Raspberry Pi via systemd (ge-bridge.service). Maintains a single WebSocket to GE SmartHQ via gehomesdk, refreshes OAuth tokens every 6 hours, auto-reconnects via a 60s watchdog, and serves a browser login/status UI on port 5055.
- SmartThings Edge Driver (src/init.lua + profiles/*.yml): Consolidates all functions into 1 device per appliance (Fridge, Washer, Dryer, Oven) to preserve the 300-device hub limit. Polls /<device>/state every 5s and marks devices offline after 3 consecutive failed polls.

## 3. Disaster Recovery (If Raspberry Pi Fails)
- 1. Flash Raspberry Pi OS onto a new SD card and connect to home Wi-Fi.
- 2. Run one-line installer: curl -fsSL https://githubusercontent.com | bash
- 3. Open http://<new-pi-ip>:5055 in a browser and sign into your GE SmartHQ account.
- 4. Existing SmartThings devices will auto-discover the new Pi IP via SSDP within 15 seconds—no need to delete or recreate SmartThings devices or Routines.

## 4. Port 5055 Local HTTP Endpoints
- GET /devices -> Lists active appliances (fridge, washer, dryer, oven) with MAC addresses.
- GET /<device>/state -> Clean JSON state for Edge polling (returns 503 if SmartHQ cloud disconnects).
- GET /<device>/sabbath/<on|off> -> Sets Sabbath Mode on Fridge or Oven.
- GET /fridge/temp/<fridge|freezer>/<degrees> -> Sets target compartment temperature.
- GET /fridge/<turbocool|turbofreeze|iceboost|icemaker>/<on|off> -> Toggles fridge features.
- GET /<washer|dryer>/<start|stop> -> Starts (requires Remote Start armed on panel) or stops cycle.
- GET /washer/tumblecare/<on|off> -> Toggles Washer TumbleCare.
- GET /dryer/<tumble|dampalert>/<on|off> -> Toggles Dryer Extended Tumble or Damp Alert.

## 5. Community User Troubleshooting Guide
- Devices stuck Offline or not discovered: Router may block UDP multicast (239.255.255.250:1900). Open device Settings in SmartThings and enter the Pi IP in 'Bridge IP Override'.
- Washer/Dryer Start switch turns on then immediately turns off: User must press the physical 'Remote Start' button on the appliance panel before triggering Start remotely.
- Older Raspberry Pi OS (Python 3.7 Buster): install.sh automatically pins gehomesdk==0.5.41 for Python 3.7 compatibility and uses latest gehomesdk on Python 3.9+.
- MFA login prompt on web UI: Sign into SmartHQ mobile app once or disable mandatory 2FA if GE blocks automated OAuth redirect; refresh token is stored locally in ge_tokens.json.



## 6. Project Requirements & Design Specification

- **Hub Device Limit Consolidation:** Pack each physical appliance into 1 multi-component SmartThings device (Fridge, Washer, Dryer, Oven) instead of separate virtual devices.

- **Local LAN Architecture & Zero-Config Discovery:** Python Flask/asyncio bridge on port 5055 (`gehomesdk`) with SSDP multicast discovery (`239.255.255.250:1900`), optional static IP override, and browser-based SmartHQ login (`http://<pi-ip>:5055`).

- **Unofficial Community Framing:** Labeled as an unofficial community project ("as-is" under MIT License) with Sabbath Mode placed cleanly at the bottom of Fridge/Oven screens.

- **Refrigerator (`ge-fridge`):** Actual internal air temperatures (`CURRENT_TEMPERATURE`) for Fridge & Freezer, Fridge setpoint (`thermostatCoolingSetpoint`), custom Freezer setpoint (`-6F` to `6F`), door sensor, water filter status, Turbo Cool/Freeze, Ice Boost, Freezer Ice Maker, and Sabbath Mode.

- **Washer (`ge-washer`) & Dryer (`ge-dryer`):** Icon dims gray when stopped and lights up when running; label clarifies physical Remote Start button is needed to start (`Start (Remote Button Needed) / Stop`); Routine-triggerable `cycleStatus` enum (`Idle`, `Running`, `Paused`, `Finished`) + `Active Cycle & Status` readout; custom numeric `minutesRemaining` (`min`, defaulting to `999` when idle) and `detergentLoads` (`loads`) triggers; door sensor, low-detergent alert, TumbleCare, Extended Tumble, and Damp Alert.

- **Oven (`ge-oven`):** Future-proof profile with upper/lower cavity temps and modes, meat probe temp, and Sabbath Mode.

- **Dynamic Discovery & Offline Health Tracking:** `/devices` only returns appliances registered on the user's SmartHQ account (deleted devices stay deleted; new ones appear on scan). Poll every 5s; return HTTP 503 if SmartHQ cloud disconnects and mark devices Offline in SmartThings after 3 failed polls (~15s).

