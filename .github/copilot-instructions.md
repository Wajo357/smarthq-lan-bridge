
## SmartThings & Raspberry Pi Deployment Rules
- Always edit files directly on the Raspberry Pi over SSH (`/home/pi/...`), never on Windows network drive `Z:\`.
- SmartThings Hub ID: `1435dbde-0263-4972-ae15-a193c69ac9bd`
- SmartThings Channel ID: `9ad14999-5920-49e0-a3ee-38141d82f5d6`
- Namespace: `yellowdrum27443`
- Before packaging any Edge driver, run `~/luacheck-env/bin/luacheck` on `src/init.lua` and verify zero errors.
- Keep LAN polling intervals at 15 seconds or slower and avoid emitting duplicate unchanged events so the SmartThings Hub Lua VM never overloads.
- Package, assign, and install onto the hub only once at the end after all edits are verified, then commit and push to GitHub.
