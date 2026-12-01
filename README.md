# Josh-Spoofer

Reupload ("spoof") and export Roblox **animations, sounds and meshes** straight from your Studio selection.

A desktop app (Python + PySide6) does the downloading and uploading. A Studio plugin finds the asset IDs
in what you select and swaps in the new IDs when they come back. The two talk over `127.0.0.1` only.

Only use it on assets you own or have the rights to.

## What you need

- Windows with Roblox Studio
- [Python 3.10+](https://www.python.org/downloads/) (tick "Add Python to PATH" when installing)
- [Git](https://git-scm.com/download/win), so the app can update itself
- A Roblox **cookie** (`.ROBLOSECURITY`) for downloading, and an
  [Open Cloud API key](https://create.roblox.com/dashboard/credentials) with **Assets: read + write** for uploading

## Setup (once)

1. Clone this repo, or use **Code > Open with GitHub Desktop**.
2. In the repo folder, install the one dependency:
   ```
   python -m pip install -r requirements.txt
   ```
3. Double-click **Start JoshSpoofer.bat**.
4. **Accounts** page: **Add cookie** (it checks the cookie and shows the username), then **Add API key**
   and choose whether uploads go to your account or a group.
5. **Settings** page: **Install / update Studio plugin**, then restart Studio.
6. In Studio, allow the plugin's HTTP access to `127.0.0.1` and **Script Injection** when asked.
   The JoshSpoofer panel should show a green "Connected to helper".

## Using it

1. In Studio, select what you want: one Sound, a Folder of animations, a whole Model.
   Everything inside the selection is included.
2. On the app's **Dashboard**, under **What to look for**, turn on the asset types you want
   (Animation / Sound / Mesh) and where else to look for IDs (Scripts / StringValues / Num/IntValues).
3. Press one of these, on the Dashboard or in the Studio panel:
   - **Spoof selection**: downloads each asset, reuploads it with your API key, and swaps the new IDs
     into Studio as each one finishes. One Ctrl+Z per batch undoes the swap.
   - **Export selection**: saves the files to your export folder without changing Studio.
   - **Spoof + export**: both.
4. Watch the **Activity** table. Every asset shows its old ID, new ID and status. Errors show Roblox's own message.
5. Click an animation in the Activity table to preview it in 3D (R6 or R15) under the table: play/pause,
   frame stepping, scrubbing, speed and Front/Side/Top/3/4 views. Drag to orbit, scroll to zoom.
   Only keyframe animations downloaded since the app opened can be previewed.

Hotkeys: in Studio, **File > Advanced > Customize Shortcuts**, search "JoshSpoofer".

### Exports

Files keep the Studio layout. A selected Folder like this

```
RootFolder
├─ Anim1
└─ Folder2
   └─ Anim3
```

is saved as `RootFolder\Anim1.rbxm` and `RootFolder\Folder2\Anim3.rbxm`. You can flatten it into one folder
instead on the **Export** page. Animations save as `.rbxm`, meshes as `.mesh`, and sounds in the format Roblox
stores them in (`.ogg`, `.mp3`, `.wav`, `.flac`).

On the **Export** page, **Animation format** can save animations as JSON instead of (or as well as)
`.rbxm`. The JSON uses the **`claude-vfx/1`** format (the same one `rbxl_read.py` and `vfx_save.luau`
write), so the VFX Library tools can load it:

- A header: `format`, `source` (the Studio path), `place` (the Studio place name), `savedAt`, `stats`
  (instance counts) and `extra` (`{"assetId": …}`).
- `tree`: a straight copy of the KeyframeSequence, nested as Studio nests it. Each node is
  `{"c": class, "n": name, "p": properties, "k": children}`: KeyframeSequence (Loop, Priority,
  AuthoredHipHeight) → each Keyframe (Time) → Pose HumanoidRootPart → Torso (R6) or LowerTorso (R15) →
  the limbs. A Pose stores `"CFrame": ["CF", [x, y, z, r00 … r22]]` and its easing as `["EV", n]`.
- Floats are rounded to 6 significant digits, and Pose defaults (Weight 1, Linear, In) are left out.

Curve animations can't be converted yet; those are saved as `.rbxm` and the log says so.

Each job can also write an **ID map**: a JSON of old → new IDs with each asset's Studio path and saved file.

### Accounts

- **Several cookies:** pick which one downloads. With "try my other cookies" on, anything one account is
  refused is retried with your others.
- **Several API keys:** pick which one uploads. Each key uploads to your account or a group. For a group
  game, use a key that uploads to that group so the game can use the new assets.
- **"Find my games automatically"** retries refused private assets inside your own (and the asset
  creator's) games, since Roblox only serves private assets to places that can use them.

### Appearance

Change any of the app's colours on the **Appearance** page and save them as presets.

## Updates

The app checks this GitHub repo for new commits when it opens and every 30 minutes. When there's
something new it asks before updating, then pulls the update and restarts. **Settings > Updates** has a
**Check now** button. If the Studio plugin changed, the app copies the new one in on its next start;
reopen the place in Studio to load it.

Updates need this folder to be a Git clone and Git to be installed. They refuse to run rather than
overwrite code you've edited yourself.

## Common fixes

### The app won't open, or opens and closes straight away

The shortcut and `Start JoshSpoofer.bat` run without a console, so errors don't show on screen. Open
`error.log` in the app folder to see why it closed.

**`No module named 'PySide6'`** means the Python that starts the app isn't the one PySide6 was installed
into. Install it into the same Python, from your own terminal:

```
py -m pip install --user -r requirements.txt
```

This usually happens when:

- **Several Pythons are installed**, or Python wasn't added to PATH. Check which one runs with
  `where pythonw`; the first line is the one the `.bat` uses.
- **PySide6 was installed through an AI coding app** (for example Claude's desktop app). Some of these
  run in a Windows sandbox, so packages they install go into the app's private copy of `AppData` and
  are invisible to programs you start yourself. It works when the AI starts JoshSpoofer, but not from
  your shortcut. Running the command above in your own terminal fixes it. If you just cloned the repo
  and followed **Setup**, this doesn't apply to you.

### "Could not open port 38073"

Another JoshSpoofer (or Colossium) is already running and holding the port. Close it, end any leftover
`pythonw` in Task Manager, then reopen. To run both, change the port on
**Settings** and set the same port in the Studio panel.

### "Studio not connected"

- **Settings > Install / update Studio plugin**, then restart Studio (or reopen the place).
- When Studio asks, allow the plugin's HTTP access to `127.0.0.1`.
- The port in the Studio panel must match the one on the app's **Settings** page.

### A job fails straight away with "Setup: …"

- *"Add a cookie on the Accounts page first"*: there's no download account yet.
- *"Pick an API key with a user or group to upload to"*: add an API key, or remove and re-add it and
  type your user ID if Roblox didn't say who owns it.

### Cookie problems

- *"That cookie didn't log in"*: the cookie has expired or was copied wrong. Log in to Roblox again,
  copy a fresh `.ROBLOSECURITY` and add it again (the same account replaces the old one).

### Assets that won't download or upload

- **`403 User is not authorized to access Asset`**: the asset is private. Add a cookie for an account
  that owns it or can use it, and keep **try my other cookies** and **Find my games automatically** on.
- **Upload errors from `apis.roblox.com`**: the API key needs **Assets: read + write**. For a group
  game, use a key that uploads to that group, or the game can't use the new assets.
- **"compressed mesh … can't be converted yet"**: that mesh format can't be reuploaded yet. Export
  still saves the file.

### Updates

- *"This copy isn't a GitHub clone"*: the folder was downloaded as a ZIP. Clone it instead (see **Setup**)
  and copy your `accounts.json` and `config.json` into the new folder.
- *"Git isn't installed"*: install [Git](https://git-scm.com/download/win) and reopen the app.
- An update that refuses to install means files in the folder were edited by hand. Undo those edits
  (or clone a fresh copy) and try again.

### Animation preview

- *"This animation was not downloaded"*: it failed or was skipped, or the app was restarted since. Run
  the job again.
- *"this is a curve animation"*: animations saved in curve mode can't be previewed yet.
- Weapons and other extra parts aren't drawn. The preview header lists which ones it left out.

## Your data

Cookies, API keys and settings are saved next to the app in `accounts.json` and `config.json`.
They never leave your PC, and `.gitignore` keeps them out of commits.
Anyone who has your cookie can log in as you, so never share those files.

## Files

| File | What it is |
|---|---|
| `josh_spoofer.py` | The app window |
| `core.py` | Roblox download/upload, exporting, and the local bridge the plugin talks to |
| `updater.py` | Checks GitHub and installs updates |
| `anim.py` | Reads downloaded animations for the 3D preview |
| `viewer/` | The 3D preview page, with three.js bundled so it works offline |
| `error.log` | Startup errors and crashes, written when the app runs without a console |
| `plugin/JoshSpoofer.server.lua` | The Studio plugin |
| `test_core.py` | Offline self-test: `python test_core.py` |
