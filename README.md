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
| `plugin/JoshSpoofer.server.lua` | The Studio plugin |
| `test_core.py` | Offline self-test: `python test_core.py` |
