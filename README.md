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

- **Prevent Forgotten Wet Clothes (Auto-TumbleCare):** *If* `GE Washer → Cycle Status → Finished` **AND** `Contact Sensor → Closed` (stays closed for **30 minutes**) → *Then* turn **ON** `GE Washer → TumbleCare` and send a reminder to move clothes to the dryer.

- **Low SmartDispense Detergent Alert:** *If* `GE Washer → Detergent Remaining` is **Equal to or below `4 loads`** (or `Filter Status → Replace`) → *Then* send a reminder to refill the detergent reservoir.

- **Cycle-Specific Care (e.g., Delicates):** *If* `GE Washer → Cycle Status → Finished` **AND** `Active Cycle` equals `Delicates` → *Then* send a high-priority reminder *"Delicates cycle finished—hang dry right away!"*



### Dryer (`GE Dryer`)

- **Wrinkle-Free Extended Tumble:** *If* `GE Dryer → Cycle Status → Finished` **AND** `Contact Sensor → Closed` (stays closed for **10 minutes**) → *Then* turn **ON** `GE Dryer → Extended Tumble`.

- **Damp Alert Notification:** Enable `Damp Alert` on the dryer so you can pull out dress shirts or delicate items before full heat completes.

- **Dryer 5-Minute Heads-Up:** *If* `GE Dryer → Minutes Remaining` is **Equal to or below `5`** → *Then* notify *"Dryer has 5 minutes remaining."*



- **Smart Lighting / Status Bulb Indicator:** *If* `GE Washer -> Cycle Status -> Running` -> *Then* turn a hallway/laundry room smart bulb **Blue** (turn it **Green** when `Cycle Status -> Finished`, then turn it **Off** when `Contact Sensor -> Open` when unloaded).

- **Do-Not-Disturb Bedtime Silence:** *If* `GE Washer -> Cycle Status -> Finished` **AND** time is between **10:30 PM – 7:00 AM** -> *Then* send a silent phone notification instead of announcing on smart speakers.

- **Off-Peak Electricity Delay Start:** Arm **Remote Start** on your washer/dryer in the evening, then set a Routine: *If* time is **11:00 PM** (off-peak utility rates) -> *Then* turn **ON** `GE Washer` (or `GE Dryer`) to start the load automatically.

- **Laundry Room Humidity Exhaust Fan:** *If* `GE Dryer -> Cycle Status -> Running` -> *Then* turn **ON** a smart exhaust fan (and turn it **OFF** 10 minutes after `Cycle Status -> Finished`).

### Oven (`GE Oven`)


- **Meat Probe Target Reached:** *If* `GE Oven → Meat Probe Temperature` is **Equal to or above `165°F`** → *Then* send a notification *"Roast has reached target temperature!"*

- **Preheated Alert:** *If* `GE Oven → Upper Cavity Temperature` reaches **Equal to or above `350°F`** → *Then* notify *"Oven is preheated and ready."*
- **Automated Shabbos / Yom Tov Sabbath Mode:** Turn **ON** `GE Oven → Sabbath Mode` before Shabbos/Yom Tov and turn **OFF** after Havdalah alongside your refrigerator routine.
