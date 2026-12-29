# Phone Webcam 📱➡️🖥️

Use your Android phone's camera as a webcam in Zoom, Teams, Google Meet, Discord, OBS — any app that can select a webcam.

Phone (browser) → WiFi → this Python server → OBS Virtual Camera.

## One-time setup (already done ✅)

- OBS Studio installed (provides the "OBS Virtual Camera" device driver)
- Python venv in `venv/` with: opencv-python, pyvirtualcam, websockets, numpy

## Every time you want to use it

**1. Start the server** (double-click `start.bat`, or in a terminal):

```
venv\Scripts\python server.py
```

Add `--preview` to also see the feed on your PC monitor.

**2. Open the address it prints** (e.g. `http://192.168.1.42:8000`) in Chrome on your
phone — both devices must be on the **same WiFi network**. Tap **Start Camera**.

> Tip: on the phone, add the page to your home screen for one-tap access.

**3. In Zoom / Teams / Meet**, pick **"OBS Virtual Camera"** as your camera.

## Options

```
--port 8000        web server port
--width 1280       virtual camera resolution
--height 720
--fps 30           virtual camera framerate
--preview          show preview window on PC (q to close)
```

## Troubleshooting

- **"Could not open OBS Virtual Camera"** → launch OBS once; if needed, in OBS press
  **Start Virtual Camera** (Controls dock), then stop OBS and run this script again.
- **Phone can't reach the page** → make sure both are on the same WiFi; on some networks
  "AP/client isolation" blocks device-to-device traffic (router setting).
- **Laggy** → lower resolution: `venv\Scripts\python server.py --width 960 --height 540`.
- **Windows Firewall prompt** on first run → allow access on Private networks.
