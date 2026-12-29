# Unofficial LAN Bridge for GE SmartHQ (SmartThings Edge - Community Beta)

> **Disclaimer:** Unofficial community-developed project. Not affiliated with, endorsed by, or supported by GE Appliances or Samsung SmartThings. Provided "as is" under the MIT License.

## Features
- **Consolidated Multi-Component Devices:** One SmartThings device per appliance.
- **Zero-Config Discovery:** Automatic SSDP discovery + optional static IP override.
- **Fridge:** Live fridge & freezer temps, setpoints, door sensor, water filter status, Turbo Cool/Freeze, Ice Boost, Ice Maker, and Sabbath Mode.
- **Washer & Dryer:** Cycle status, countdown timer, numeric Minutes Remaining trigger, door sensor, built-in **Unloaded Reminder** (`Idle` / `Needs Unloading!`) with automatic `Idle → Active` state pulsing on each repeat interval (`Off (Paused)`, `Every 5/10/15/30/60 min` — adjustable by SmartThings Location Mode), persistent **Clothing Inside** *(empty-drum maintenance cycles such as `Ultra Fresh Vent`, `Smart Vent`, `Basket Clean`, `Tub Clean`, `Self Clean`, and `Drum Clean` do not falsely set `Clothing Inside` to `Yes`)* state sensor (`Yes` after a cycle runs; remains `Yes` even after the display powers off until the door is opened), live **Remote Start Status** (`Ready (Armed)` or `Not Armed (Press on Machine)`) directly below the On/Off switch, **SmartDispense** remaining loads, **Detergent Tank** (`Full` / `Low` / `Empty`), **SmartDispense Dosage** (`Auto`, `Regular`, `Less`, `Less Minus`, `More`, `More Plus`, `Off`, `Unknown` — selectable in Routines), TumbleCare, Extended Tumble, Damp Alert, and Remote Start/Stop. *(Note: TumbleCare, Extended Tumble, Damp Alert, Detergent Tank, and SmartDispense Dosage are read-only status indicators in GE's SmartHQ SDK.)*
- **Oven:** Upper & lower cavity temps, cook modes, meat probe temp, and Sabbath Mode.

## Setup
1. Run this one-line installer on your Raspberry Pi:
   ~~~bash
   curl -fsSL https://raw.githubusercontent.com/Wajo357/smarthq-lan-bridge/main/install.sh | bash
   ~~~
2. Open `http://<your-pi-ip>:5055` in a browser and sign in with your SmartHQ account.
3. Enroll via the **[SmartThings Channel Invite Link](https://bestow-regional.api.smartthings.com/invite/WnlLK5ZN3B2K)**, install **Unofficial LAN Bridge for GE SmartHQ**, and tap **+ > Add device > Scan for nearby devices**.

## Security

- Only expose port 5055 to a network you trust, and never to the internet. The login page uses plain HTTP.
- To stop other devices on your LAN from controlling appliances or changing the login, set a token:
  ~~~bash
  echo 'BRIDGE_TOKEN=choose-a-long-random-value' > ~/smarthq-lan-bridge-service/bridge.env
  chmod 600 ~/smarthq-lan-bridge-service/bridge.env
  sudo systemctl restart ge-bridge.service
  ~~~
  Then enter the same value under **Bridge Token** in each SmartThings device's settings. State can still be read without it.

## Sample SmartThings Routine Ideas

### Refrigerator (`GE Fridge`)

- **Pre-Event / Friday Afternoon Chill & Ice Prep:** On Friday afternoons (or 2 hours before hosting), turn **ON** `Turbo Cool`, `Turbo Freeze`, and `Ice Boost` so the fridge recovers quickly and the ice bin is full.

- **Door Left Open Alert:** *If* `GE Fridge → Contact Sensor → Open` (stays open for **2 minutes**) → *Then* send a push notification or smart speaker announcement *"Refrigerator door was left open."*

- **Water Filter Reminder:** *If* `GE Fridge → Filter Status → Replace` → *Then* send a notification to order a replacement water filter.

- **Grocery Restock Quick-Chill:** *If* `Contact Sensor → Open` (stays open for **45 seconds**, like when unloading groceries) → *Then* turn **ON** `Turbo Cool` and `Turbo Freeze` for 1 hour.

- **High-Temp / Power-Blip Safety Alert:** *If* `Refrigerator Temperature` rises **Above 45°F** (or `Freezer Temperature` rises **Above 10°F**) for 15 minutes → *Then* send an urgent notification *"Check fridge/freezer temperature!"*

- **Overnight Ice Maker Quiet Mode:** *If* time is **11:00 PM** → *Then* turn **OFF** `Freezer Ice Maker` (and turn it back **ON** at **7:00 AM**) to prevent ice drops from waking anyone at night.

- **Vacation / Away Mode:** *If* SmartThings Location Mode changes to **Away** → *Then* turn **OFF** `Freezer Ice Maker`, `Ice Boost`, `Turbo Cool`, and `Turbo Freeze` to save energy.

- **Automated Shabbos / Yom Tov Sabbath Mode:** Connect to your preferred Zmanim / calendar trigger to automatically turn **ON** `GE Fridge → Sabbath Mode` before candle lighting and turn **OFF** `Sabbath Mode` after Havdalah.

### Washer (`GE Washer`)

- **5-Minute Cycle Warning:** *If* `GE Washer → Minutes Remaining` is **Equal to or below `5`** → *Then* send a notification *"Washer has 5 minutes left!"*

- **Cycle Finished Alert:** *If* `GE Washer → Cycle Status → Finished` → *Then* announce on smart speakers *"Washing machine is done."*

- **Mode-Aware Unloaded Laundry Reminders (No Virtual Timer Switches Needed):**
  - *Alert Routine:* *If* `GE Washer` (or `GE Dryer`) → *Unloaded Reminder* → **Needs Unloading!** → *Then* send a push notification, smart speaker announcement, or flash a Govee light (`Alert Flash (Green)`).
  - *Mode-Aware Speed:* *If* SmartThings Location Mode changes to **Home** → *Then* set `GE Washer` & `GE Dryer` *Repeat Interval* to **Every 15 min** (and set *Repeat Interval* to **Off (Paused)** when Location Mode changes to **Night** or **Away**).

- **Prevent Forgotten Wet Clothes:** *If* `GE Washer → Cycle Status → Finished` **AND** `Clothing Inside` is `Yes` for **30 minutes** → *Then* send a reminder to move clothes to the dryer *(note: `TumbleCare` is read-only in GE's SmartHQ SDK, so it cannot be toggled remotely)*.

- **Low SmartDispense Detergent Alert:** *If* `GE Washer → Detergent Tank → Low` (or `Empty`, or `Detergent Remaining` is **Equal to or below `4 loads`**) → *Then* send a reminder to refill the detergent reservoir.

- **SmartDispense Dosage Check:** *If* `GE Washer → SmartDispense Dosage` is **Off** (or **More** / **Auto**) when `Cycle Status → Running` → *Then* send a confirmation or alert if SmartDispense was left turned off by mistake.

- **Cycle-Specific Care (e.g., Delicates):** *If* `GE Washer → Cycle Status → Finished` **AND** `Active Cycle` equals `Delicates` → *Then* send a high-priority reminder *"Delicates cycle finished—hang dry right away!"*

- **Off-Peak Electricity Delay Start:** Arm **Remote Start** on your washer (`Remote Start Status` shows `Ready (Armed)`), then set a Routine: *If* time is **11:00 PM** (off-peak utility rates) → *Then* turn **ON** `GE Washer` to start the load automatically.

- **Smart Lighting / Status Bulb Indicator:** *If* `GE Washer → Cycle Status → Running` → *Then* turn a hallway/laundry room smart bulb **Blue** (turn it **Green** when `Cycle Status → Finished`, then turn it **Off** when `Contact Sensor → Open` when unloaded).

- **Do-Not-Disturb Bedtime Silence:** *If* `GE Washer → Cycle Status → Finished` **AND** time is between **10:30 PM – 7:00 AM** → *Then* send a silent phone notification instead of announcing on smart speakers.

### Dryer (`GE Dryer`)

- **Prevent Wrinkled Dry Clothes:** *If* `GE Dryer → Cycle Status → Finished` **AND** `Clothing Inside` is `Yes` for **15 minutes** (and `Extended Tumble` is `Off`) → *Then* send a reminder to unload the dryer *(note: `Extended Tumble` is read-only in GE's SmartHQ SDK, so it reflects whether Extended Tumble was enabled on the dryer's control panel)*.

- **Damp Alert Notification:** Enable `Damp Alert` on the dryer's own panel so you can pull out dress shirts or delicate items before full heat completes.

- **Dryer 5-Minute Heads-Up:** *If* `GE Dryer → Minutes Remaining` is **Equal to or below `5`** → *Then* notify *"Dryer has 5 minutes remaining."*

- **Dryer Unloaded Reminder:** *If* `GE Dryer → Unloaded Reminder → Needs Unloading!` → *Then* announce on smart speakers *"Dryer is done—unload clothes before they wrinkle!"*

- **Laundry Room Humidity Exhaust Fan:** *If* `GE Dryer → Cycle Status → Running` → *Then* turn **ON** a smart exhaust fan (and turn it **OFF** 10 minutes after `Cycle Status → Finished`).

- **Off-Peak Dryer Delay Start:** Arm **Remote Start** on your dryer (`Remote Start Status` shows `Ready (Armed)`), then set a Routine: *If* time is **11:00 PM** → *Then* turn **ON** `GE Dryer` to start drying automatically.

### Oven (`GE Oven`)

- **Meat Probe Target Reached:** *If* `GE Oven → Meat Probe Temperature` is **Equal to or above `165°F`** → *Then* send a notification *"Roast has reached target temperature!"*

- **Preheated Alert:** *If* `GE Oven → Upper Cavity Temperature` reaches **Equal to or above `350°F`** → *Then* notify *"Oven is preheated and ready."*

- **Oven Left On Safety Alert:** *If* `GE Oven → Upper Cavity Temperature` stays **Above `200°F`** for **4 hours** (when `Sabbath Mode` is **Off**) → *Then* send an urgent notification *"Check oven—it has been hot for 4 hours!"*

- **Automated Shabbos / Yom Tov Sabbath Mode:** Turn **ON** `GE Oven → Sabbath Mode` before Shabbos/Yom Tov and turn **OFF** after Havdalah alongside your refrigerator routine.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details. Provided "as is", without warranty of any kind.
