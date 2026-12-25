# Unofficial LAN Bridge for GE SmartHQ (SmartThings Edge - Community Beta)

> **Disclaimer:** Unofficial community-developed project. Not affiliated with, endorsed by, or supported by GE Appliances or Samsung SmartThings. Provided "as is" under the MIT License.

## Features
- **Consolidated Multi-Component Devices:** One SmartThings device per appliance.
- **Zero-Config Discovery:** Automatic SSDP discovery + optional static IP override.
- **Fridge:** Live fridge & freezer temps, setpoints, door sensor, water filter status, Turbo Cool/Freeze, Ice Boost, Ice Maker, and Sabbath Mode.
- **Washer & Dryer:** Cycle status, countdown timer, numeric Minutes Remaining trigger, door sensor, SmartDispense level, TumbleCare/Extended Tumble, Damp Alert, and Remote Start/Stop.
- **Oven:** Upper & lower cavity temps, cook modes, meat probe temp, and Sabbath Mode.

## Setup
1. Run this one-line installer on your Raspberry Pi:
   ```bash
   curl -fsSL https://githubusercontent.com | bash
   ```
2. Open `http://<your-pi-ip>:5055` in a browser and sign in with your SmartHQ account.
3. Enroll via the **[SmartThings Channel Invite Link](https://bestow-regional.api.smartthings.com/invite/o3jVLzv53R2V)**, install **Unofficial LAN Bridge for GE SmartHQ**, and tap **+ > Add device > Scan for nearby devices**.
