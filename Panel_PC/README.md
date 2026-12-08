# Panel PC

> Turn an old phone into a private control panel for your Windows PC.

🇪🇸 [Leer en español](README.es.md)

Panel PC shows your PC's live status on your phone, lets you open and close apps, run quick actions, follow Steam / Epic / Windows downloads, and watch any window or screen of the PC (for example Discord with your friends' cameras) while you play on the main monitor. It runs only on **your** PC and **your** private network: there is no cloud server, no account, no telemetry.

**Languages:** English · Español · Français · Deutsch · Português · Italiano · 中文 · 日本語 · Русский · 한국어 (changeable from the PC window and from the phone).

---

## Features

| Tab | What it does |
|---|---|
| **Resources** | CPU, GPU (NVIDIA), RAM (used / total GB), GPU temperature, CPU chart for the last minute, **Ethernet** download/upload speed and link speed, **drives** with used space (internal, **external/USB** and network drives), top 4 processes by CPU. |
| **Control** | Pick your own apps (detected from the Start Menu, with their real icons) and launch them. List of apps open on the PC with their RAM; close them politely or force-close. Quick actions: mute / unmute, lock, screenshot, sleep, restart, shut down (with confirmation), volume down / up, play / pause. **Rotate 180°** flips the whole panel (handy when the phone rests upside down while charging). |
| **Downloads** | Steam (downloading, paused, pending updates, progress), Epic Games (installs in progress, approximate %), Windows Update (pending and downloaded updates, restart needed). Shown as **To install** first, then **Downloaded, ready to install** (✓), then **Completed** ("X has been installed / updated", with the game icon). |
| **Cameras** | Live video of any window or screen of the PC on the phone. Works with the window minimized or behind others (see *Known limitations*). Light / Normal / Smooth quality. Also shows whether [Spacedesk](https://www.spacedesk.net) is running and the PC's LAN address. |

Other details:

- Installed apps are found from the Start Menu shortcuts; the favourites you pick are stored on the PC, not on the phone.
- Closing an app asks for confirmation; if the app is still open a few seconds later the button becomes **Force**.
- Restart and shut down run after 5 seconds so the phone gets a reply first.
- The PC window lets you copy the address, change the PIN, re-scan apps, create the Discord shortcut, start with Windows, allow the local network and change language.

## How it works

```
 Phone (browser or Android app)  ──Tailscale (encrypted)──►  PanelPC.exe on your PC
        shows the panel page                                 · serves the panel page
        sends your taps                                      · reads CPU / disks / downloads…
                                                             · runs the actions you confirm
```

1. **`PanelPC.exe`** starts a small web server on port `8765`. It reads the PC's own data and executes the actions.
2. **Tailscale** creates a private, encrypted network between your phone and your PC, using your own account.
3. The **phone** opens the panel page served by the PC (in any browser, or in the optional Android app, which is just a full-screen window to that page).

Whoever installs it gets **their own PC** in the panel: everything is local to the machine where `PanelPC.exe` runs.

## Requirements

- Windows 10 / 11.
- [Tailscale](https://tailscale.com/download) on the PC and on the phone, signed in to the **same account** (the free personal plan is enough).
- A phone with a browser. Optional Android app: Android 7.0+.
- To build from source: [Python](https://www.python.org) 3.10+ (tick *Add Python to PATH*).

## Installation

### Option A – download the program
Go to **Releases** and download `PanelPC.exe` (and `PanelPC.apk` for Android). Windows or your antivirus may warn about an unsigned program: programs packaged with PyInstaller are sometimes flagged as false positives.

### Option B – build it yourself
1. Install Python (with *Add Python to PATH*).
2. Download or clone this repository.
3. Double-click **`build.bat`**. It installs the dependencies and creates `dist\PanelPC.exe`. If it asks to close a running copy, accept (the script also closes it).

### Option C – run from source
```bat
pip install -r requirements.txt
python panel_app.py     :: window + server
python server.py        :: server only, prints the address and PIN in the console
```

## First run

1. Install Tailscale on PC and phone and sign in with the same account. Keep it connected on the phone.
2. Run `PanelPC.exe`. If the Windows firewall asks, allow **private and public** networks (the program itself rejects anything that does not come from Tailscale).
3. The window shows the **address** (`http://100.x.y.z:8765`) and the **PIN**.
4. On the phone, open that address and enter the PIN. It is remembered on that phone.
5. In the window, tick **Start with Windows** so it starts minimized by itself.

Daily use: turn on the PC, open the panel on the phone.

## Android app (optional)

The `android/` folder is a tiny Android app: a full-screen window to the panel that keeps the screen on while it is open. On first launch it asks for the PC's Tailscale address (the PIN is remembered). Inside the app, **Control → This app → Change PC address** lets you change it later. The panel is loaded from the PC, so **the app does not need to be rebuilt when the panel changes**.

Build it for free with GitHub Actions:

1. Push this repository to GitHub.
2. The *Build APK* workflow runs on every push to `main` (the APK appears as an artifact of the run).
3. To get a download link, create a **Release** with a tag such as `v1.0`: `PanelPC.apk` and `PanelPC.exe` are attached automatically.
4. On the phone, download `PanelPC.apk` and install it (allow *install unknown apps* for your browser; choose *Install anyway* if Play Protect warns). It is a debug-signed build.

Tip: in Android, enable **Always-on VPN** for Tailscale and remove its battery restrictions so the connection is always ready.

## Security model

- **Network:** the server accepts connections only from the PC itself and from the Tailscale range (`100.64.0.0/10`). The local network is blocked unless you tick *Also allow the local network* in the window (less secure).
- **PIN:** every request needs the PIN. After 5 wrong attempts from a device, it is blocked for one minute. The PIN is generated randomly on first run and can be changed (4–8 digits).
- **Actions:** only a fixed list of actions can be executed. Sleep / restart / shut down require an explicit confirmation flag. Apps can only be launched or closed if they appear in the scanned / running lists.
- **Screen streaming** uses a temporary token (valid 1 hour) and at most 2 simultaneous streams.
- **Never** expose port 8765 to the internet: no port forwarding and no Tailscale Funnel. Traffic inside Tailscale is encrypted end to end.
- Remember that anyone with the PIN **and** access to your Tailscale network can control the PC.

## Privacy

No telemetry, no analytics, no accounts of its own. Nothing is sent to the author. The only external requests are made by the phone: Tailscale itself and, in the *Completed* list, the game image from Steam's CDN when the PC has no local icon for it.

## Configuration and files

Settings are stored in `%APPDATA%\PanelPC`:

| File | Contents |
|---|---|
| `config.json` | `pin`, `lang`, `favorites`, `allow_lan`, `spacedesk_port` (default 28252) |
| `apps_cache.json` | cache of the detected apps and their icons |
| `history.json` | completed installs / updates (up to 15, 7 days) |

You can edit `config.json` (close the program first). A `panel.html` or `lang.json` placed in that folder **overrides** the bundled one, so you can change the design or translations without rebuilding.

## Languages

All texts live in `lang.json`, shared by the phone panel and the PC window. To add a language:

1. Copy the `"en"` block, change the code (for example `"nl"`) and translate every value. Set `"_name"` to the language's own name.
2. Keep the placeholders (`{n}`, `{w}`, `{used}`…) unchanged.
3. It appears automatically in both language menus.

For the Android app's own messages, add `android/app/src/main/res/values-xx/strings.xml`.

## Project structure

```
server.py        local server: stats, actions, apps, downloads, screen streaming
panel.html       the phone panel (single file, no external dependencies)
lang.json        translations
panel_app.py     the PC window (becomes PanelPC.exe)
build.bat        builds dist\PanelPC.exe
requirements.txt psutil, pycaw (optional), pillow
android/         Android app (WebView) built by GitHub Actions
.github/workflows/release.yml   builds PanelPC.exe on tags (windows-latest)
.github/workflows/apk.yml       builds PanelPC.apk (ubuntu-latest)
```

## Internal HTTP API

All endpoints except `/`, `/lang.json` and `/stream` need the header `X-Pin`. They are an internal interface between the panel and the server and may change.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/stats` | CPU, GPU, RAM, temperature, mute state, processes, drives, Ethernet |
| GET | `/api/apps` · POST `/api/launch`, `/api/favorites` | installed apps, favourites, launch |
| GET | `/api/running` · POST `/api/close` | open apps, close / force-close |
| POST | `/api/action` | mute, volume, lock, screenshot, sleep, restart, shutdown… |
| GET | `/api/downloads` · POST `/api/clear_done` | Steam / Epic / Windows state and history |
| GET | `/api/sources`, `/api/stream_token` · `/stream` | windows and screens, MJPEG stream |
| GET | `/api/spacedesk` | Spacedesk status and LAN address |

## Troubleshooting

- **`PermissionError` / access denied when building:** `PanelPC.exe` is still running (closing the window only minimizes it). Use **Quit** in the window or end the process in Task Manager, then run `build.bat` again.
- **The phone cannot connect:** Tailscale must be on in the phone and the PC, with the same account. Check the address in the PC window. If the server answers *403*, the phone is not coming through Tailscale.
- **Windows firewall:** allow the program on private **and** public networks the first time.
- **GPU shows 0 %:** only NVIDIA cards are read (via `nvidia-smi`).
- **Mute button out of sync:** reading the real state needs `pycaw`; without it the button just toggles.
- **Discord video freezes or is grey when minimized or covered:** Discord stops drawing video in that case. In the PC window use **Create Discord shortcut for the panel**, quit Discord completely (also from the tray) and open it from that shortcut. If it still freezes, keep Discord visible on a second (or Spacedesk virtual) screen and stream that screen.
- **Discord not listed in Cameras:** minimize it with the *—* button; if it is hidden in the tray it has no window to capture.
- **Sleep hibernates instead:** that depends on Windows power settings (hibernation enabled).
- **Some Microsoft Store apps** have no icon or do not appear in *Open now*.
- **Antivirus warning on the .exe:** a known false positive of PyInstaller programs; you can always build it yourself.

## Known limitations

- Windows only. Several features depend on Windows APIs (window capture, drive detection, Steam / Epic / Windows Update, volume keys) and are best-effort: they may behave differently on some setups. Please open an issue with details.
- Epic Games percentage is an estimate; Steam progress combines several hints because Steam does not always update its manifest while downloading.
- Window capture of apps that use GPU rendering (like Discord) can come out black or frozen depending on the app.
- Spacedesk is meant for local networks; it may not work away from home.
- The Android app is a debug-signed build and uses plain HTTP inside the Tailscale network (which is already encrypted).

## FAQ

**If someone installs it, will they see my PC?** No. Each installation shows the PC where it runs, with its own PIN and its own Tailscale network.

**Does it work away from home?** Yes, through Tailscale (except Spacedesk).

**Can I use it without Tailscale?** Only on the local network, by ticking *Also allow the local network* (less secure).

**Several phones or several PCs?** Several phones can use the same address and PIN. For several PCs, install it on each one; each has its own address.

**Do I need the Android app?** No, any phone browser works. The app only adds full screen and keeps the screen on.

## Contributing

Issues and pull requests are welcome. The easiest way to help is to review or add translations in `lang.json`.
