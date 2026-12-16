#!/usr/bin/env python3
"""Find the RTSP address of your Swann DVR.

    python tools/probe_rtsp.py 192.168.1.20 --password YOURPASS

Tries the URL patterns Swann DVRs are known to use and prints the ones that give video.
Run it on a computer on the same Wi-Fi/network as the DVR.
"""
import argparse
import os
import socket
import sys
from urllib.parse import quote

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;4000000")
import cv2  # noqa: E402

PATTERNS = [
    "/ch{c2}/{s}",                 # most Swann DVRs: /ch01/0 main, /ch01/1 sub
    "/{c0}{s}",                    # newer Swann recorders: /00 main, /01 sub
    "/ch{c}/{s}",
    "/cam/realmonitor?channel={c}&subtype={s}",
    "/Streaming/Channels/{c}0{s1}",
    "/h264/ch{c}/{main_sub}/av_stream",
    "/live/ch{c0}_{s}",
]


def port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=3):
            return True
    except OSError:
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("host")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", required=True)
    ap.add_argument("--port", type=int, default=554)
    ap.add_argument("--channels", type=int, default=4)
    a = ap.parse_args()
    if not port_open(a.host, a.port):
        sys.exit(f"Port {a.port} on {a.host} is closed. Check the DVR's IP, and that RTSP is enabled "
                 f"under Main Menu > Network > Port Configuration (or similar).")
    auth = f"{quote(a.user)}:{quote(a.password)}@"
    found = []
    for pat in PATTERNS:
        c = 1
        for s in (0, 1):
            path = pat.format(c=c, c0=c - 1, c2=f"{c:02d}", s=s, s1=s + 1, main_sub="main" if s == 0 else "sub")
            url = f"rtsp://{auth}{a.host}:{a.port}{path}"
            cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
            ok, frame = cap.read() if cap.isOpened() else (False, None)
            cap.release()
            shown = url.replace(auth, f"{a.user}:***@")
            if ok:
                print(f"OK   {shown}  {frame.shape[1]}x{frame.shape[0]}")
                found.append((pat, s))
            else:
                print(f"--   {shown}")
        if found:
            break
    if not found:
        sys.exit("No working pattern. Send the output to Claude.")
    pat = found[0][0]
    print("\nPaste into config.yaml (main stream; use the sub stream if your computer is slow):")
    for c in range(1, a.channels + 1):
        path = pat.format(c=c, c0=c - 1, c2=f"{c:02d}", s=0, s1=1, main_sub="main")
        print(f"  - url: rtsp://{a.user}:${{DVR_PASSWORD}}@{a.host}:{a.port}{path}")


if __name__ == "__main__":
    main()
