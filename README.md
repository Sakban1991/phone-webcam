# 📱 Phone Webcam — use your phone camera as a wireless webcam on Windows

Turn your Android phone (or iPhone) into a full wireless webcam for **Zoom, Microsoft
Teams, Google Meet, Discord, OBS, and any other app that can select a webcam** —
with no app installed on the phone. Everything you need is a browser and this tiny
Python server.

```
┌───────────┐    WiFi (HTTPS + WebSocket)    ┌─────────────┐    ┌────────────────────┐
│   Phone   │ ─────────────────────────────► │  Python app │ ─► │ OBS Virtual Camera │
│ (browser) │      JPEG frames @ ~30 fps     │  server.py  │    │  → Zoom/Teams/Meet │
└───────────┘                                └─────────────┘    └────────────────────┘
```

## Features

- 🚫 **No phone app** — the phone side is just a web page served by the app
- 🔒 **HTTPS out of the box** — a self-signed certificate is generated automatically,
  which is required for camera access (`getUserMedia`) on non-localhost origins
- 🔁 **Flip camera** button (rear ↔ front)
- 🖥️ Optional **live preview window** on the PC (`--preview`)
- ⚙️ Configurable resolution, FPS and port
- 🪶 ~400 lines of Python, no account, no cloud, no telemetry — everything stays on your LAN

---

## Requirements

| What | Where to get it |
|---|---|
| Windows 10/11 | — |
| [Python 3.9+](https://www.python.org/downloads/) | during install, tick **"Add python.exe to PATH"** |
| [OBS Studio](https://obsproject.com/download) | provides the *OBS Virtual Camera* driver this app pipes frames into |
| Phone + PC on the **same WiFi network** | — |

> **Why OBS?** The `pyvirtualcam` library uses OBS's installed virtual camera driver.
> You never need to open OBS itself.

## Setup (one time)

```powershell
git clone https://github.com/Sakban1991/phone-webcam.git
cd phone-webcam

python -m venv venv
venv\Scripts\pip install -r requirements.txt
```

If you installed OBS after cloning, no extra steps are needed — the virtual camera
device is registered by the OBS installer.

## Run

**Option A — double-click `start.bat`**

**Option B — terminal:**

```powershell
venv\Scripts\python server.py --preview
```

You'll see something like:

```
[i] Virtual camera active: OBS Virtual Camera (obs backend, 1280x720 @ 30fps)
============================================================
  Open on your phone:  https://192.168.1.42:8000
============================================================
```

> The first run generates `certs/server.pem` + `key.pem` (self-signed). They are
> git-ignored and never leave your machine. Delete the `certs/` folder to regenerate.

### On the phone

1. Open the printed **`https://…`** URL in Chrome (Android) or Safari (iPhone)
2. The browser warns *"Your connection is not private"* — expected for a self-signed
   certificate. Tap **Advanced → Proceed anyway** (safe: the traffic never leaves your WiFi)
3. Allow the **camera permission**
4. Tap **Start Camera** — status becomes *Streaming ✔*
5. Keep the tab open; plug the phone into a charger for long meetings 😄

### In your meeting app

Select **"OBS Virtual Camera"** as the camera:

- **Zoom** — Settings → Video → Camera
- **Teams** — Settings → Devices → Camera
- **Meet** — ⋮ → Settings → Video → Camera
- **Discord** — User Settings → Voice & Video → Camera

> Some apps only scan for cameras at startup. If the device isn't listed, restart that app
> **while this server is running**.

---

## Command-line options

| Flag | Default | Description |
|---|---|---|
| `--port` | `8000` | Web server port |
| `--width` | `1280` | Virtual camera width |
| `--height` | `720` | Virtual camera height |
| `--fps` | `30` | Virtual camera frame rate |
| `--preview` | off | Show the incoming feed in a window on the PC (press `q` to close) |
| `--http` | off | Serve plain HTTP instead of HTTPS *(phone camera won't work — debug only)* |

## Troubleshooting

<details>
<summary><b>"Could not open OBS Virtual Camera"</b></summary>

- Another process is holding the camera. Close OBS itself, other instances of this app,
  or meeting apps using the camera, then retry.
- Make sure OBS Studio was installed (launch it once, then close it).
- Rebooting clears a stuck driver state.
</details>

<details>
<summary><b>Phone can't open the page at all</b></summary>

- Phone and PC must be on the same WiFi network (not a guest/hotspot-isolated one —
  router "AP/client isolation" blocks device-to-device traffic).
- Allow Python through **Windows Firewall** for *Private networks* when prompted.
- Try pinging the PC's IP from the phone (any network-tool app) to check reachability.
</details>

<details>
<summary><b>"cannot read properties of undefined (reading 'getUserMedia')"</b></summary>

You opened the page over plain `http://`. Use the `https://` URL the server prints —
browsers only allow camera access on secure origins.
</details>

<details>
<summary><b>Video is laggy or low quality</b></summary>

- Lower the stream resolution: `--width 960 --height 540`
- Get closer to the router / use 5 GHz WiFi
- The phone's browser caps capture rate when the screen turns off — keep it on,
  or reduce `--fps` to match reality
</details>

<details>
<summary><b>iPhone notes</b></summary>

Works in Safari, but iOS suspends camera capture when the screen locks or Safari goes to
the background. Keep the page open and the screen on (Settings → Display → Auto-Lock →
*Never*, while streaming).
</details>

## How it works (for the curious)

1. `server.py` starts an HTTPS server (built on the `websockets` library) that serves the
   phone page at `/` and speaks WebSocket at `/ws`.
2. The phone page grabs the camera with `getUserMedia`, draws frames onto a canvas,
   JPEG-encodes them and sends one frame per WebSocket message (~60–110 KB each).
3. The PC side decodes the latest frame, resizes it to the configured resolution, and
   pushes it into **OBS Virtual Camera** through [`pyvirtualcam`](https://github.com/letmaik/pyvirtualcam).
4. Any app on Windows can then select *OBS Virtual Camera* like a normal webcam.

## License

MIT — see [LICENSE](LICENSE).
