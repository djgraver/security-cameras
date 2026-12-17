# camwatch

A browser app for your Swann cameras that replaces the Swann app. It runs on a Linux
computer at home and you open it in any browser: phone, tablet or computer.

- **Live**: all cameras at once, tap one for full screen, swipe between cameras.
- **Smart alerts**: only when a **person** (or a moving vehicle, bicycle or animal, if you want)
  is inside the zone you draw. Shadows, leaves, rain and insects are ignored. It also catches someone
  **standing still or working in one spot**, like the neighbour at the gate. Parked cars never alert.
- **Notifications** with a snapshot, straight to your phone's lock screen, plus a chime while the app is open.
- **Events**: a timeline of everything detected, with a clip of each one (starting 4 seconds before).
  Mark events as real or false. Events you mark real are kept until you delete them.
- **Playback**: 24/7 recording with a scrubbable timeline, event markers and 1× to 16× speed.
- **Everything is set up in the browser**: enter the DVR's IP and password and it finds the cameras.
- **Pause alerts** with one tap when you're out in the yard. Recording carries on.
- Password protected.

Your DVR keeps recording as before. camwatch reads the same video over the network.

![Live view](docs/screenshots/live.png)
![On a phone](docs/screenshots/phone.png)

## Install (Linux)

You need a computer that stays on, on the same network as the DVR. Any recent Ubuntu, Debian, Mint,
Fedora or Raspberry Pi OS works. camwatch is light: with 4 cameras it uses roughly a quarter of one CPU core and about 300 MB
of memory. Plan on 10 to 20 GB of disk per camera per week for 24/7 recording.

```bash
sudo apt install git            # if you don't have git yet (Fedora: sudo dnf install git)
git clone https://github.com/djgraver/security-cameras.git
cd security-cameras
./install.sh                    # or: ./install.sh /path/to/big/disk/camwatch
```

`install.sh` installs ffmpeg and Python if needed, then sets camwatch up as a background service
that starts at boot. Settings, events and recordings go in `data/` (or the folder you gave it),
which updates never touch.

Prefer Docker? Instead of `./install.sh`, run `docker compose up -d --build`.

## Updating, stopping and starting

| To | Run (in the `security-cameras` folder) |
|---|---|
| **Update to the latest version** | `./update.sh` (pulls from GitHub and restarts) |
| Stop camwatch | `systemctl --user stop camwatch` |
| Start it again | `systemctl --user start camwatch` |
| Restart it | `systemctl --user restart camwatch` |
| See whether it's running | `systemctl --user status camwatch` |
| Watch the log | `journalctl --user -u camwatch -f` |
| Stop it starting at boot | `systemctl --user disable camwatch` |

With Docker: update with `git pull && docker compose up -d --build`, stop with `docker compose stop`,
start with `docker compose start`, and see the log with `docker compose logs -f`.

## First run

Open `http://<that-computer's-IP>:8080` in a browser and:

1. **Choose a password.**
2. **Connect your recorder**: enter the DVR's IP address and its password (the one you use on the DVR
   itself), then click *Find cameras*. Name the cameras and click *Use these cameras*.
   If nothing is found, turn on **RTSP** in the DVR menu (Main Menu → Network, often under
   *Port Configuration*, port 554).
3. **Draw zones**: Settings → tap a camera → tap around the driveway, path or gate. Leave out the
   street and the neighbours. Pick what to alert about and the sensitivity.
4. **Turn on notifications** on your phone: see below.

## Phone notifications

Browsers only allow notifications from secure (https) addresses. The easiest way to get one is
**Tailscale**. It's free for personal use, takes about 5 minutes, and also lets you open camwatch
securely when you're away from home, with no router changes.

1. On the camwatch computer: install Tailscale (`curl -fsSL https://tailscale.com/install.sh | sh`),
   run `sudo tailscale up`, then `sudo tailscale serve --bg 8080`. It prints an address like
   `https://camwatch-pc.tail1234.ts.net`.
2. On your phone: install the Tailscale app and sign in with the same account.
3. Open that https address on the phone.
   - **iPhone**: tap Share → *Add to Home Screen*, then open camwatch from the Home Screen icon.
     Apple only allows notifications that way (iOS 16.4 or newer).
   - **Android**: Chrome works directly. *Add to Home screen* gives it an app icon too.
4. In camwatch: Settings → *Notifications on this device* → *Turn on*, then *Send test*.

Each phone or computer you turn it on for gets alerts, even when camwatch isn't open.
Without https, you still get on-screen alerts and the chime while camwatch is open in a tab.

## Detection testing

`tools/detect_test.py` runs recorded clips through the same detection the app uses, and through
DVR-style motion detection, then writes an HTML report: a timeline per clip, snapshots, and
caught, missed and false-alert counts.

```bash
.venv/bin/python tools/detect_test.py clips/ --out report --truth truth.csv --sweep
```

`truth.csv` (optional) lists what really happened: `file,start_s,end_s,what`.

## Tuning

| Problem | Fix (Settings) |
|---|---|
| Misses people far away or at night | Camera → Sensitivity *High*, or Detection → *Accurate* |
| Alerts for things that aren't there | Camera → Sensitivity *Low*, or tighten the zone |
| Too many alerts for one visit | Alerts → *Wait between alerts* |
| Playback shows an error | Recording → *Make recordings playable in any browser* |
| Computer too busy | Detection → *Checks per second* ½ |

## How it stays light

- **One ffmpeg process per camera, one connection to the DVR.** It copies the video straight to
  the 24/7 recording (no re-encoding) and decodes only the keyframes, about one a second, for
  detection. Python never sees the other frames.
- **A small ONNX detector** (YOLO11n on ONNX Runtime, one thread). No PyTorch.
- **Event clips are cut from the recording** with a stream copy, so they cost almost nothing.
- **Live view runs only while someone is watching**, and stops 15 seconds after the last viewer
  leaves or locks their phone.

## Files

```
camwatch/            the app (Python backend + browser UI in camwatch/static)
models/              detection models (ONNX)
tools/detect_test.py test bench for recorded clips
tools/probe_rtsp.py  command-line helper to find the DVR's stream address
install.sh           first-time setup as a background service
update.sh            pull the latest version and restart
data/                settings, events and recordings (created on first run)
```

The YOLO11 detection models are AGPL-3.0 licensed, which is fine for personal home use.
