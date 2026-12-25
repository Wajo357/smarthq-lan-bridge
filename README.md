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



## Sample SmartThings Routine Ideas



### Refrigerator (`GE Fridge`)

- **Automated Shabbos / Yom Tov Sabbath Mode:** Connect to your preferred Zmanim / calendar trigger to automatically turn **ON** `GE Fridge → Sabbath Mode` before candle lighting and turn **OFF** `Sabbath Mode` after Havdalah.

- **Pre-Event / Friday Afternoon Chill & Ice Prep:** On Friday afternoons (or 2 hours before hosting), turn **ON** `Turbo Cool`, `Turbo Freeze`, and `Ice Boost` so the fridge recovers quickly and the ice bin is full.

- **Door Left Open Alert:** *If* `GE Fridge → Contact Sensor → Open` (stays open for **2 minutes**) → *Then* send a push notification or smart speaker announcement *"Refrigerator door was left open."*

- **Water Filter Reminder:** *If* `GE Fridge → Filter Status → Replace` → *Then* send a notification to order a replacement water filter.



### Washer (`GE Washer`)

- **5-Minute Cycle Warning:** *If* `GE Washer → Minutes Remaining` is **Equal to or below `5`** → *Then* send a notification *"Washer has 5 minutes left!"*

- **Cycle Finished Alert:** *If* `GE Washer → Cycle Status → Finished` → *Then* announce on smart speakers *"Washing machine is done."*

- **Prevent Forgotten Wet Clothes (Auto-TumbleCare):** *If* `GE Washer → Cycle Status → Finished` **AND** `Contact Sensor → Closed` (stays closed for **30 minutes**) → *Then* turn **ON** `GE Washer → TumbleCare` and send a reminder to move clothes to the dryer.

- **Low SmartDispense Detergent Alert:** *If* `GE Washer → Detergent Remaining` is **Equal to or below `4 loads`** (or `Filter Status → Replace`) → *Then* send a reminder to refill the detergent reservoir.

- **Cycle-Specific Care (e.g., Delicates):** *If* `GE Washer → Cycle Status → Finished` **AND** `Active Cycle` equals `Delicates` → *Then* send a high-priority reminder *"Delicates cycle finished—hang dry right away!"*



### Dryer (`GE Dryer`)

- **Wrinkle-Free Extended Tumble:** *If* `GE Dryer → Cycle Status → Finished` **AND** `Contact Sensor → Closed` (stays closed for **10 minutes**) → *Then* turn **ON** `GE Dryer → Extended Tumble`.

- **Damp Alert Notification:** Enable `Damp Alert` on the dryer so you can pull out dress shirts or delicate items before full heat completes.

- **Dryer 5-Minute Heads-Up:** *If* `GE Dryer → Minutes Remaining` is **Equal to or below `5`** → *Then* notify *"Dryer has 5 minutes remaining."*



### Oven (`GE Oven`)

- **Automated Shabbos / Yom Tov Sabbath Mode:** Turn **ON** `GE Oven → Sabbath Mode` before Shabbos/Yom Tov and turn **OFF** after Havdalah alongside your refrigerator routine.

- **Meat Probe Target Reached:** *If* `GE Oven → Meat Probe Temperature` is **Equal to or above `165°F`** → *Then* send a notification *"Roast has reached target temperature!"*

- **Preheated Alert:** *If* `GE Oven → Upper Cavity Temperature` reaches **Equal to or above `350°F`** → *Then* notify *"Oven is preheated and ready."*

