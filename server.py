"""
Phone Webcam Server
-------------------
Receives video frames from your phone's browser over WiFi and pipes them
into a virtual webcam (OBS Virtual Camera) that Zoom/Teams/Meet can use.

Usage:
    venv\\Scripts\\python server.py [--port 8000] [--fps 30] [--width 1280] [--height 720] [--preview]

Then:
    1. Open http://<your-pc-ip>:8000 on your phone (same WiFi network).
    2. Tap "Start Camera".
    3. Select "OBS Virtual Camera" in Zoom/Teams/Meet.
"""

import argparse
import asyncio
import os
import socket
import ssl
import sys
import threading
import time

import cv2
import numpy as np
import pyvirtualcam
from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Response

# ---------------------------------------------------------------- HTTPS cert
CERT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs")
CERT_FILE = os.path.join(CERT_DIR, "server.pem")
KEY_FILE = os.path.join(CERT_DIR, "key.pem")


def ensure_selfsigned_cert():
    """Generate a self-signed cert (IP SAN included) if we don't have one yet."""
    if os.path.exists(CERT_FILE) and os.path.exists(KEY_FILE):
        return True
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        import datetime
        import ipaddress

        os.makedirs(CERT_DIR, exist_ok=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Phone Webcam")])
        now = datetime.datetime.now(datetime.timezone.utc)
        sans = [x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.ip_address(local_ip()))]
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)  # self-signed
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=825))  # iOS Safari max
            .add_extension(x509.SubjectAlternativeName(sans), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None),
                           critical=True)
            .sign(key, hashes.SHA256())
        )
        with open(KEY_FILE, "wb") as f:
            f.write(key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            ))
        with open(CERT_FILE, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
        return True
    except ImportError:
        print("[!] 'cryptography' package missing - HTTPS unavailable.")
        print("    Run: venv\\Scripts\\pip install cryptography")
        return False
    except Exception as e:
        print(f"[!] Could not generate self-signed certificate: {e}")
        return False

HTML_PAGE = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Phone Webcam</title>
<style>
  body { margin:0; background:#111; color:#eee; font-family:system-ui,sans-serif;
         display:flex; flex-direction:column; align-items:center; min-height:100vh; }
  h1 { font-size:1.1rem; margin:12px 0 4px; }
  #status { font-size:0.85rem; color:#9ad; margin-bottom:8px; }
  video { width:100%; max-width:480px; background:#000; border-radius:8px; }
  button { margin:12px; padding:14px 28px; font-size:1rem; border:none; border-radius:24px;
           background:#2d7ff9; color:#fff; }
  button:disabled { background:#555; }
  #switch { background:#444; }
</style>
</head>
<body>
<h1>Phone &rarr; PC Webcam</h1>
<div id="status">Tap Start Camera</div>
<video id="v" autoplay playsinline muted></video>
<button id="start">Start Camera</button>
<button id="switch">Flip Camera</button>
<script>
const statusEl = document.getElementById('status');
const video    = document.getElementById('v');
const startBtn = document.getElementById('start');
const switchBtn= document.getElementById('switch');

let ws = null, stream = null, sending = false, facing = 'environment';
let canvas = document.createElement('canvas');
let ctx = canvas.getContext('2d', { willReadFrequently: true });

function setStatus(s, bad) { statusEl.textContent = s; statusEl.style.color = bad ? '#f77' : '#9ad'; }
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function startCamera() {
  stopStream();
  stream = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: facing, width: { ideal: 1280 }, height: { ideal: 720 } },
    audio: false
  });
  video.srcObject = stream;
  await video.play();
}

function stopStream() {
  if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
}

function connect() {
  return new Promise((resolve, reject) => {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(proto + '//' + location.host + '/ws');
    ws.binaryType = 'arraybuffer';
    ws.onopen = () => resolve();
    ws.onclose = () => { setStatus('Disconnected - reconnecting...', true); sending = false; setTimeout(connect, 1500); };
    ws.onerror = () => {};
  });
}

async function senderLoop() {
  const MIN_INTERVAL = 33; // cap at ~30 fps
  let lastSend = 0;
  while (sending) {
    if (!ws || ws.readyState !== 1 || video.readyState < 2) { await sleep(50); continue; }
    const vw = video.videoWidth, vh = video.videoHeight;
    if (!vw) { await sleep(50); continue; }

    // Scale so a busy scene's JPEG stays ~60-120 KB (fine over WiFi LAN)
    const scale = Math.min(1, Math.sqrt(110000 / (vw * vh * 0.08)));
    canvas.width  = Math.round(vw * scale);
    canvas.height = Math.round(vh * scale);
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', 0.8));
    const buf  = await blob.arrayBuffer();

    const now = performance.now();
    if (now - lastSend < MIN_INTERVAL) { await sleep(MIN_INTERVAL - (now - lastSend)); }
    lastSend = performance.now();

    if (ws.readyState === 1) {
      try { ws.send(buf); } catch (e) { break; }
    }
  }
}

startBtn.onclick = async () => {
  startBtn.disabled = true;
  try {
    await startCamera();
    setStatus('Connecting to PC...');
    await connect();
    sending = true;
    senderLoop();
    setStatus('Streaming \u2714  (keep this tab open)');
  } catch (e) { setStatus('Error: ' + e.message, true); startBtn.disabled = false; }
};

switchBtn.onclick = async () => {
  facing = facing === 'environment' ? 'user' : 'environment';
  if (stream) { try { await startCamera(); } catch (e) { setStatus('Flip failed: ' + e.message, true); } }
};
</script>
</body>
</html>"""


def local_ip():
    """Find the LAN IP of this PC so the phone knows where to connect."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


class StreamState:
    def __init__(self):
        self.latest_jpeg = None
        self.frame_event = threading.Event()  # safe to set from async, wait from thread


state = StreamState()


def process_request(connection, request):
    """Serve the HTML page over plain HTTP on the same port as the WebSocket."""
    path = request.path.split("?")[0]
    if path == "/" or path == "/index.html":
        return Response(
            200, "OK",
            Headers([("Content-Type", "text/html; charset=utf-8")]),
            HTML_PAGE.encode(),
        )
    if path == "/favicon.ico":
        return Response(404, "Not Found", Headers([]), b"")
    return None  # anything else (e.g. /ws) -> normal WebSocket handshake


async def ws_handler(websocket):
    print(f"[+] Phone connected from {websocket.remote_address[0]}")
    state.latest_jpeg = None
    try:
        async for message in websocket:
            if isinstance(message, (bytes, bytearray)):
                state.latest_jpeg = bytes(message)
                state.frame_event.set()
    except ConnectionClosed:
        pass
    finally:
        print("[-] Phone disconnected")


def stream_loop(cam, width, height, preview):
    """Worker thread: decode latest JPEG -> resize -> push to virtual cam."""
    target_frame_time = 1.0 / cam.fps
    frames, last_stat = 0, time.time()
    while True:
        if not state.frame_event.wait(timeout=0.5):
            continue  # no frames arriving; loop and check again
        state.frame_event.clear()

        jpeg = state.latest_jpeg
        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue
        frame = cv2.resize(img, (width, height), interpolation=cv2.INTER_AREA)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        try:
            cam.send(frame_rgb)
            cam.sleep_until_next_frame()  # pace to virtual cam fps
        except Exception as e:
            print(f"[!] virtual cam error: {e}")
            time.sleep(0.2)

        if preview:
            cv2.imshow("Phone Webcam (preview)", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

        frames += 1
        now = time.time()
        if now - last_stat >= 5:
            print(f"[i] ~{frames / (now - last_stat):.1f} fps -> {cam.device}")
            frames, last_stat = 0, now


async def main():
    ap = argparse.ArgumentParser(description="Phone -> PC virtual webcam")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--preview", action="store_true",
                    help="show a preview window on the PC (press q to quit)")
    ap.add_argument("--http", action="store_true",
                    help="serve plain HTTP instead of HTTPS (no camera on phone!)")
    args = ap.parse_args()

    try:
        cam = pyvirtualcam.Camera(width=args.width, height=args.height,
                                  fps=args.fps, backend="obs")
    except Exception as e:
        print("\n[!] Could not open OBS Virtual Camera.")
        print("    - Make sure OBS Studio is installed and was launched at least once.")
        print(f"    Details: {e}\n")
        return

    print(f"[i] Virtual camera active: {cam.device} ({cam.backend} backend, "
          f"{args.width}x{args.height} @ {args.fps}fps)")

    worker = threading.Thread(target=stream_loop,
                              args=(cam, args.width, args.height, args.preview),
                              daemon=True)
    worker.start()

    ip = local_ip()
    ssl_ctx = None
    scheme = "https"
    if not args.http:
        if ensure_selfsigned_cert():
            ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ssl_ctx.load_cert_chain(CERT_FILE, KEY_FILE)
        else:
            print("[!] Falling back to HTTP (camera will NOT work on the phone).")
            scheme = "http"

    print("\n" + "=" * 60)
    print(f"  Open on your phone:  {scheme}://{ip}:{args.port}")
    print("=" * 60)
    if scheme == "https":
        print("  * Phone browser will warn 'connection not private'.")
        print("    Tap Advanced > Proceed anyway (self-signed cert, LAN only).")
    print("  Phone and PC must be on the same WiFi network.")
    print("  Press Ctrl+C here to stop.\n")

    async with serve(ws_handler, "0.0.0.0", args.port,
                     max_size=2 * 1024 * 1024, process_request=process_request,
                     ssl=ssl_ctx):
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBye!")
