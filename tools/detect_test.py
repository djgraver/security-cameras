#!/usr/bin/env python3
"""Detection test bench.

Runs recorded clips through (a) the camwatch person/vehicle detector, using the exact
event logic the live app uses, and (b) a classic pixel-motion detector similar to what
the DVR does. Writes an HTML report with a timeline per clip, event thumbnails, and
(optionally) scoring against your own notes of what really happened.

    python tools/detect_test.py clips/*.mp4 --out report
    python tools/detect_test.py clips/ --zone zones.yaml --truth truth.csv --sweep

truth.csv (optional) lists real events:  file,start_s,end_s,what
    driveway_0915.mp4,12,140,neighbour fixing gate
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import cv2
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from camwatch.detector import Detection, MotionDetector, ObjectDetector, draw  # noqa: E402
from camwatch.events import EventTracker  # noqa: E402

VIDEO_EXT = {".mp4", ".avi", ".mkv", ".mov", ".264", ".h264", ".ts", ".m4v"}


def find_videos(paths: list[str]) -> list[Path]:
    out = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(f for f in p.rglob("*") if f.suffix.lower() in VIDEO_EXT)
        elif p.exists():
            out.append(p)
    return out


def load_zones(path: str | None) -> dict[str, list]:
    """zones.yaml maps a filename prefix (e.g. 'driveway') or '*' to a polygon."""
    if not path:
        return {}
    return yaml.safe_load(Path(path).read_text()) or {}


def zone_for(zones: dict, name: str):
    for k, v in zones.items():
        if k != "*" and name.lower().startswith(k.lower()):
            return v
    return zones.get("*", [])


def analyze(video: Path, det: ObjectDetector, args, zone) -> dict:
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    if fps > 120 or fps < 1:
        fps = 25
    step = max(1, round(fps / args.fps))
    motion = MotionDetector(args.motion_sensitivity)
    tracker = EventTracker(video.stem, hits=args.hits, window=args.window, end_after_s=args.end_after)
    m_tracker_on, m_start, m_last = False, 0.0, 0.0
    samples, events, motion_events, thumbs = [], [], [], {}
    i, t0 = 0, time.time()
    frame_shape = None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = i / fps
        # Motion runs on every 2nd frame so its background model behaves like a DVR's.
        if i % max(1, step // 4 or 1) == 0:
            ms = motion.score(frame, zone)
        if i % step == 0:
            frame_shape = frame.shape
            dets = det.detect(frame, args.classes, args.min_conf * 0.5, args.min_box_height, zone)
            strong = [d for d in dets if d.conf >= args.min_conf]
            kind, ev = tracker.update(strong, t)
            if kind == "start":
                ev.id = f"{video.stem}-{len(events)}"
            if kind in ("start", "update") and ev.best_frame_t == t:
                thumbs[ev.id] = draw(frame, dets, zone)
            if kind == "end":
                events.append(ev)
            top = {}
            for d in dets:
                if d.in_zone:
                    top[d.label] = max(top.get(d.label, 0), d.conf)
            samples.append({"t": round(t, 2), "motion": round(ms, 5), "top": top,
                            "n": len([d for d in strong if d.in_zone]),
                            "dets": [[d.label, round(d.conf, 3), [round(v, 1) for v in d.box]] for d in dets if d.in_zone]})
            # motion baseline events (same debounce)
            trig = motion.triggered(ms)
            if trig and not m_tracker_on:
                m_tracker_on, m_start = True, t
            if trig:
                m_last = t
            if m_tracker_on and t - m_last > args.end_after:
                motion_events.append({"start": m_start, "end": m_last})
                m_tracker_on = False
        i += 1
    dur = i / fps
    ev = tracker.flush(dur)
    if ev:
        events.append(ev)
    if m_tracker_on:
        motion_events.append({"start": m_start, "end": m_last})
    cap.release()
    return {
        "file": video.name, "duration": dur, "fps": fps, "frames": i,
        "secs": time.time() - t0, "shape": frame_shape, "zone": zone,
        "samples": samples, "events": [asdict(e) for e in events],
        "motion_events": motion_events, "thumbs": thumbs,
    }


def overlap(a0, a1, b0, b1, slack=3.0):
    return a0 - slack <= b1 and b0 - slack <= a1


def score(result: dict, truth: list[dict]) -> dict:
    real = [r for r in truth if r["file"] == result["file"]]
    out = {}
    for key, evs in (("ai", result["events"]), ("motion", result["motion_events"])):
        caught = [r for r in real if any(overlap(r["start"], r["end"], e["start"], e["end"] or e["start"]) for e in evs)]
        false = [e for e in evs if not any(overlap(r["start"], r["end"], e["start"], e["end"] or e["start"]) for r in real)]
        out[key] = {"real": len(real), "caught": len(caught), "missed": len(real) - len(caught), "false": len(false)}
    return out


def load_truth(path: str | None) -> list[dict]:
    if not path:
        return []
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows.append({"file": r["file"].strip(), "start": float(r["start_s"]), "end": float(r["end_s"]),
                         "what": r.get("what", "")})
    return rows


def svg_timeline(res: dict, truth: list[dict], width=900) -> str:
    dur = max(res["duration"], 1)
    x = lambda t: 40 + (width - 50) * t / dur  # noqa: E731
    rows = []
    h = 150
    rows.append(f'<svg width="{width}" height="{h}" class="tl">')
    # lanes
    lanes = [("truth", 10, "#7c3aed"), ("AI", 34, "#16a34a"), ("motion", 58, "#d97706")]
    for name, y, col in lanes:
        rows.append(f'<text x="0" y="{y+11}" font-size="11">{name}</text>')
        rows.append(f'<rect x="40" y="{y}" width="{width-50}" height="14" fill="#f1f1f1"/>')
    for r in truth:
        if r["file"] == res["file"]:
            rows.append(f'<rect x="{x(r["start"]):.1f}" y="10" width="{max(2, x(r["end"])-x(r["start"])):.1f}" height="14" fill="#7c3aed"><title>{html.escape(r["what"])}</title></rect>')
    for e in res["events"]:
        rows.append(f'<rect x="{x(e["start"]):.1f}" y="34" width="{max(2, x(e["end"] or e["start"])-x(e["start"])):.1f}" height="14" fill="#16a34a"/>')
    for e in res["motion_events"]:
        rows.append(f'<rect x="{x(e["start"]):.1f}" y="58" width="{max(2, x(e["end"])-x(e["start"])):.1f}" height="14" fill="#d97706"/>')
    # confidence line (best person/vehicle conf per sample)
    base, ch = 140, 55
    pts = " ".join(f'{x(s["t"]):.1f},{base - ch*max(s["top"].values(), default=0):.1f}' for s in res["samples"])
    rows.append(f'<line x1="40" x2="{width-10}" y1="{base}" y2="{base}" stroke="#ccc"/>')
    rows.append(f'<text x="0" y="{base-ch/2}" font-size="11">conf</text>')
    rows.append(f'<polyline fill="none" stroke="#2563eb" stroke-width="1.2" points="{pts}"/>')
    rows.append("</svg>")
    return "\n".join(rows)


def write_report(results: list[dict], truth: list[dict], out: Path, args, sweep_rows=None):
    out.mkdir(parents=True, exist_ok=True)
    (out / "thumbs").mkdir(exist_ok=True)
    tot = {"ai": {"real": 0, "caught": 0, "missed": 0, "false": 0}, "motion": {"real": 0, "caught": 0, "missed": 0, "false": 0}}
    parts = []
    for res in results:
        sc = score(res, truth) if truth else None
        if sc:
            for k in tot:
                for m in tot[k]:
                    tot[k][m] += sc[k][m]
        imgs = []
        for eid, img in res["thumbs"].items():
            p = out / "thumbs" / f"{eid}.jpg"
            cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 80])
            e = next((e for e in res["events"] if e["id"] == eid), None)
            cap = f'{e["start"]:.0f}s–{(e["end"] or e["start"]):.0f}s: {e["summary"] if "summary" in e else ", ".join(e["labels"])}' if e else eid
            imgs.append(f'<figure><img src="thumbs/{eid}.jpg"><figcaption>{html.escape(cap)}</figcaption></figure>')
        sc_html = ""
        if sc:
            sc_html = (f'<p>AI caught {sc["ai"]["caught"]}/{sc["ai"]["real"]} real events, {sc["ai"]["false"]} false. '
                       f'Motion caught {sc["motion"]["caught"]}/{sc["motion"]["real"]}, {sc["motion"]["false"]} false.</p>')
        parts.append(f'''<section><h2>{html.escape(res["file"])}</h2>
<p class="meta">{res["duration"]:.0f}s, analysed in {res["secs"]:.0f}s. AI events: {len(res["events"])}. Motion events: {len(res["motion_events"])}.</p>
{sc_html}{svg_timeline(res, truth)}<div class="thumbs">{"".join(imgs) or "<p>No AI events.</p>"}</div></section>''')
    summary = ""
    if truth:
        a, m = tot["ai"], tot["motion"]
        summary = f'''<table><tr><th></th><th>Real events caught</th><th>Missed</th><th>False alerts</th></tr>
<tr><td>Person/vehicle AI</td><td>{a["caught"]}/{a["real"]}</td><td>{a["missed"]}</td><td>{a["false"]}</td></tr>
<tr><td>Pixel motion (DVR-style)</td><td>{m["caught"]}/{m["real"]}</td><td>{m["missed"]}</td><td>{m["false"]}</td></tr></table>'''
    sweep = ""
    if sweep_rows:
        sweep = "<h2>Confidence sweep</h2><table><tr><th>min confidence</th><th>AI events</th>" + \
            ("<th>caught</th><th>missed</th><th>false</th>" if truth else "") + "</tr>" + "".join(
            f'<tr><td>{r["conf"]:.2f}</td><td>{r["events"]}</td>' + (f'<td>{r["caught"]}</td><td>{r["missed"]}</td><td>{r["false"]}</td>' if truth else "") + "</tr>"
            for r in sweep_rows) + "</table>"
    doc = f'''<!doctype html><meta charset="utf-8"><title>Detection test report</title>
<style>body{{font:14px system-ui;margin:24px;max-width:1000px}}figure{{display:inline-block;margin:4px;width:300px}}
img{{width:300px}}figcaption{{font-size:12px}}table{{border-collapse:collapse}}td,th{{border:1px solid #ddd;padding:4px 10px}}
.meta{{color:#666}}section{{border-top:1px solid #ddd;margin-top:20px}}</style>
<h1>Detection test report</h1>
<p>Settings: model {args.model}, min confidence {args.min_conf}, {args.fps} frames/s analysed, event needs {args.hits} of {args.window} frames,
motion sensitivity {args.motion_sensitivity}. Lanes: purple = what really happened (truth.csv), green = AI events, orange = pixel-motion events. Blue line = best person/vehicle confidence.</p>
{summary}{sweep}{"".join(parts)}'''
    (out / "report.html").write_text(doc)
    slim = [{k: v for k, v in r.items() if k != "thumbs"} for r in results]
    (out / "results.json").write_text(json.dumps(slim, indent=1, default=str))
    return tot


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", default="report")
    ap.add_argument("--model", default="yolo11n.pt", help="yolo11n.pt (fast) / yolo11s.pt / yolo11m.pt (more accurate)")
    ap.add_argument("--min-conf", type=float, default=0.35)
    ap.add_argument("--min-box-height", type=float, default=0.04)
    ap.add_argument("--classes", default="person,car,truck,motorcycle,bicycle")
    ap.add_argument("--fps", type=float, default=2.0, help="frames per second to analyse")
    ap.add_argument("--hits", type=int, default=2)
    ap.add_argument("--window", type=int, default=4)
    ap.add_argument("--end-after", type=float, default=8.0)
    ap.add_argument("--motion-sensitivity", type=float, default=0.5)
    ap.add_argument("--zone", help="zones.yaml: filename prefix -> polygon")
    ap.add_argument("--truth", help="truth.csv of real events, for scoring")
    ap.add_argument("--sweep", action="store_true", help="also try several confidence thresholds")
    args = ap.parse_args()
    args.classes = [c.strip() for c in args.classes.split(",")]

    videos = find_videos(args.paths)
    if not videos:
        sys.exit("No video files found.")
    det = ObjectDetector(args.model)
    zones, truth = load_zones(args.zone), load_truth(args.truth)
    results = []
    for v in videos:
        print(f"Analysing {v} ...", flush=True)
        r = analyze(v, det, args, zone_for(zones, v.stem))
        print(f"  {len(r['events'])} AI events, {len(r['motion_events'])} motion events, {r['secs']:.0f}s", flush=True)
        results.append(r)

    sweep_rows = None
    if args.sweep:
        # Re-run the event logic on stored samples at each threshold (no re-detection needed).
        sweep_rows = []
        for c in (0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6):
            agg = {"conf": c, "events": 0, "caught": 0, "missed": 0, "false": 0}
            for r in results:
                tr = EventTracker(r["file"], hits=args.hits, window=args.window, end_after_s=args.end_after)
                evs = []
                for s in r["samples"]:
                    ds = [Detection(lbl, cf, tuple(box)) for lbl, cf, box in s["dets"] if cf >= c]
                    kind, e = tr.update(ds, s["t"])
                    if kind == "end":
                        evs.append(asdict(e))
                e = tr.flush(r["duration"])
                if e:
                    evs.append(asdict(e))
                agg["events"] += len(evs)
                if truth:
                    sc = score({**r, "events": evs}, truth)["ai"]
                    for k in ("caught", "missed", "false"):
                        agg[k] += sc[k]
            sweep_rows.append(agg)

    tot = write_report(results, truth, Path(args.out), args, sweep_rows)
    print(f"Report: {Path(args.out) / 'report.html'}")
    if truth:
        print(json.dumps(tot))


if __name__ == "__main__":
    main()
