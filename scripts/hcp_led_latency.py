"""
Measures how long an LED message takes to go through HCP, by sending it the
way vermosa-api does (services/hik.js setLEDDisplay) and timing each step.

    us --PUT--> HCP --(HCP's own link)--> camera / LED

Per run it records:
  hcp_ack_ms     from our PUT until HCP answered
  camera_ms      from our PUT until the camera itself holds the new text
                 (only with --camera-ip and --camera-path)
  after_ack_ms   camera_ms - hcp_ack_ms: how long after HCP said "done" the
                 camera had it. Near 0 or below means HCP waits for the camera
                 before it answers, so hcp_ack_ms already includes that leg.

Each run puts a unique marker (run number and time, e.g. "3-114113") on line 3
of the screen, so the camera poll knows the new text has arrived. Before the
first run the screen's setup is read from HCP and saved to
hcp_screen_<n>_before.json; after every run (also on Ctrl+C) that saved setup
is written back (unless --no-restore). If it can't be read, nothing is sent.

The call (same as vermosa-api):
    PUT {HCP_ADDRESS}/ISAPI/Bumblebee/VehicleBiz/V1/PLM/Screens/{screen}?MT=PUT
It needs a logged-in HCP web session (SID / CRYPTO cookies), not the app-key
signature. Either:
  - copy SID and CRYPTO from a browser logged in to HCP (DevTools > Application
    > Cookies) into HCP_SID / HCP_CRYPTO below, or
  - fill HCP_SESSION_USERNAME / HCP_SESSION_PASSWORD below and install
    Playwright (pip install playwright && playwright install chromium): it logs
    in through the real login page, as vermosa-api does with Puppeteer.

Standalone: one file, needs only Python 3 and requests (pip install requests).
Fill in SETTINGS below, then run it from anywhere:
    python hcp_led_latency.py
Command-line options override the settings for one run, e.g.
    python hcp_led_latency.py --runs 20 --screen 55 --lane 21

SCREEN and LANE are the gate's hcp_led_screen_no and hcp_kiosk_id in
vermosa-api's gates_information table.

Results are also appended to hcp_led_latency.csv next to this file.
"""

import argparse
import csv
import json
import os
import statistics
import sys
import time
from datetime import datetime

import requests
import urllib3
from requests.auth import HTTPDigestAuth

# =========================================================
# SETTINGS: fill these in
# =========================================================
HCP_ADDRESS = "https://192.168.0.61"   # HCP web portal, no trailing slash

# HCP login: either a session copied from a logged-in browser...
HCP_SID = ""
HCP_CRYPTO = ""
# ...or a username/password (only used when HCP_SID is empty; needs Playwright)
HCP_SESSION_USERNAME = ""
HCP_SESSION_PASSWORD = ""

# The gate to test (vermosa-api gates_information: hcp_led_screen_no, hcp_kiosk_id, gate_name)
SCREEN = 0
LANE = 0
GATE_NAME = "TEST"
DIRECTION = "entry"                    # "entry" or "exit": which idle words to put back
PARKING_LOT_ID = 3                     # vermosa-api sends 3

RUNS = 5
INTERVAL_SECONDS = 3.0

# Optional: watch the camera directly to time the HCP -> camera leg.
# Leave CAMERA_IP empty to time only us -> HCP.
CAMERA_IP = ""                         # e.g. "192.168.0.160"
CAMERA_PATH = ""                       # the camera's ISAPI path that holds the LED text
CAMERA_USERNAME = ""                   # the camera's own login (Digest)
CAMERA_PASSWORD = ""
# =========================================================

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hcp_led_latency.csv")
LOGIN_PATH = "/ISAPI/Bumblebee/Platform/V1/Login"

# vermosa-api's default LED words (utils/ledText.js). ${1} is the live slot count the LED fills in.
SAVED_LINES = {
    "entry": ["{gate}", "${1}", "!  GO  !", "N'PARK"],
    "exit": ["{gate}", "Parking Exit", "${1}", "Thankyou"],
}
IDLE_LINES = {
    "entry": ["{gate}", "PARKING ENTRY", "! STOP !", "Wait for BARRIER to OPEN"],
    "exit": ["{gate}", "PARKING EXIT", "! STOP !", "Wait for BARRIER to OPEN"],
}


def fill(lines, gate_name):
    return [ln.replace("{gate}", gate_name) for ln in lines]


def led_payload(lane_id, saved_lines, lines, parking_lot_id):
    """The body vermosa-api's setLEDDisplay sends, area styles included."""
    def area(no, roll, color, text, saved):
        a = {"LEDAreaNo": no, "RollType": roll, "FontColor": color, "AlignStyle": 1, "TextTemplate": text,
             "DisplayParkingLotIDs": "", "VehicleListID": "", "DisplayFloorIDs": "", "ParkingLotID": parking_lot_id}
        return a if saved else {k: a[k] for k in ("LEDAreaNo", "RollType", "FontColor", "AlignStyle", "TextTemplate",
                                                  "VehicleListID", "ParkingLotID", "DisplayParkingLotIDs", "DisplayFloorIDs")}
    return {
        "Screen": {
            "RelateLane": {"ID": lane_id},
            "ScreenConfig": {
                "EnteanceAndExitGuidanceScreen": [  # HCP's own spelling
                    {"VehicleCategory": -1, "ConfigType": 1, "LEDAreaConfig": [
                        area(1, 1, 2, saved_lines[0], True), area(2, 1, 2, saved_lines[1], True),
                        area(3, 1, 1, saved_lines[2], True), area(4, 1, 1, saved_lines[3], True)]},
                    {"VehicleCategory": -1, "ConfigType": 2, "LEDAreaConfig": [
                        area(1, 1, 2, lines[0], False), area(2, 4, 3, lines[1], False),
                        area(3, 1, 1, lines[2], False), area(4, 4, 1, lines[3], False)]},
                ]
            },
        }
    }


def login_via_browser(base_url, username, password):
    """Logs in through HCP's real login page with Playwright and returns (sid, crypto)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Playwright is not installed. Run: pip install playwright && playwright install chromium\n"
                 "Or copy SID / CRYPTO from a logged-in browser into HCP_SID / HCP_CRYPTO.")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--ignore-certificate-errors", "--no-sandbox"])
        try:
            ctx = browser.new_context(ignore_https_errors=True)
            page = ctx.new_page()
            page.goto(base_url, wait_until="networkidle", timeout=20000)
            # The real Element-UI fields; a generic text input matches a hidden decoy first.
            page.wait_for_selector("input#username", state="visible", timeout=15000)
            page.fill("input#username", username)
            page.fill("input#password", password)
            with page.expect_response(lambda r: LOGIN_PATH in r.url, timeout=15000):
                page.press("input#password", "Enter")
            cookies = {c["name"]: c["value"] for c in ctx.cookies()}
        finally:
            browser.close()
    if "SID" not in cookies:
        sys.exit("HCP login did not give a SID cookie (wrong password, or the login page changed).")
    return cookies["SID"], cookies.get("CRYPTO")


def hcp_session(base_url):
    sid, crypto = HCP_SID, HCP_CRYPTO
    if not sid:
        if not HCP_SESSION_USERNAME or not HCP_SESSION_PASSWORD:
            sys.exit("Fill in HCP_SID (and HCP_CRYPTO), or HCP_SESSION_USERNAME / HCP_SESSION_PASSWORD, at the top of this file.")
        print("[HCP] Logging in through the web portal...", flush=True)
        sid, crypto = login_via_browser(base_url, HCP_SESSION_USERNAME, HCP_SESSION_PASSWORD)
    s = requests.Session()
    s.verify = False
    s.headers.update({"Content-Type": "application/json"})
    s.cookies.set("SID", sid, path="/")
    if crypto:
        s.cookies.set("CRYPTO", crypto, path="/")
    return s


def send_led(session, base_url, screen, payload, timeout):
    """PUTs the screen. Returns (ok, detail) where detail is HCP's ResponseStatus or the error."""
    try:
        r = session.put(f"{base_url}/ISAPI/Bumblebee/VehicleBiz/V1/PLM/Screens/{screen}?MT=PUT",
                        json=payload, timeout=timeout)
    except requests.RequestException as e:
        return False, f"request failed: {e}"
    try:
        status = r.json().get("ResponseStatus")
    except ValueError:
        return False, f"HTTP {r.status_code}, not JSON: {r.text[:200]}"
    if (status or {}).get("ErrorCode") != 0:
        return False, f"HTTP {r.status_code}, refused: {status}"
    return True, status


def find_screen(data):
    """The Screen object (the one holding ScreenConfig) anywhere in HCP's answer."""
    if isinstance(data, dict):
        if isinstance(data.get("Screen"), dict) and "ScreenConfig" in data["Screen"]:
            return data["Screen"]
        for v in data.values():
            found = find_screen(v)
            if found:
                return found
    elif isinstance(data, list):
        for v in data:
            found = find_screen(v)
            if found:
                return found
    return None


def read_screen(session, base_url, screen, timeout):
    """Reads the screen's current setup from HCP. Returns (screen_dict, None) or (None, reason)."""
    try:
        r = session.get(f"{base_url}/ISAPI/Bumblebee/VehicleBiz/V1/PLM/Screens/{screen}?MT=GET", timeout=timeout)
        found = find_screen(r.json())
    except (requests.RequestException, ValueError) as e:
        return None, str(e)
    return (found, None) if found else (None, f"HTTP {r.status_code}, no screen setup in the answer: {r.text[:300]}")


def snapshot_before(session, base_url, screen, timeout):
    """
    The screen as it was before the first test, kept in hcp_screen_<n>_before.json next to this file.
    It is read from HCP only when that file does not exist yet; after that the file is always what
    gets put back, so a screen an earlier run left wrong is never saved as the original.
    Delete the file to take a new copy (only when the screen shows its real text).
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"hcp_screen_{screen}_before.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            print(f"[TEST] Will put back the saved setup in {path}", flush=True)
            return json.load(f)
    current, reason = read_screen(session, base_url, screen, timeout)
    if not current:
        sys.exit(f"Could not read screen {screen}'s current setup from HCP ({reason}), so it could not be put back "
                 f"afterwards. Nothing was sent. Run with --no-restore to test anyway.")
    if "LATENCY" in json.dumps(current):
        sys.exit(f"Screen {screen} still shows this test's text, so it is not saved as the original. "
                 f"Put its real text back first (e.g. vermosa-api's POST /api/general/led). Nothing was sent.")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2)
    print(f"[TEST] Saved the screen's current setup to {path}", flush=True)
    return current


def wait_on_camera(cam, url, marker, start, poll_s, timeout_s, verbose):
    """Polls the camera until its answer contains marker. Returns (seconds since start, polls) or (None, polls)."""
    polls = 0
    deadline = start + timeout_s
    while time.perf_counter() < deadline:
        polls += 1
        try:
            r = cam.get(url, timeout=3)
            if verbose and polls == 1:
                print(f"    [camera first answer] HTTP {r.status_code}: {r.text[:500]}", flush=True)
            if marker in r.text:
                return time.perf_counter() - start, polls
        except requests.RequestException as e:
            if verbose:
                print(f"    [camera poll {polls}] {e}", flush=True)
        time.sleep(poll_s)
    return None, polls


def summarize(name, values):
    vals = [v for v in values if v is not None]
    if not vals:
        return f"  {name:<13} no data"
    return (f"  {name:<13} min {min(vals):8.1f}  avg {statistics.mean(vals):8.1f}  "
            f"max {max(vals):8.1f} ms  ({len(vals)} of {len(values)})")


def main():
    ap = argparse.ArgumentParser(description="Time an LED message sent through HCP, as vermosa-api sends it. "
                                             "Defaults come from SETTINGS at the top of this file.")
    ap.add_argument("--screen", type=int, default=SCREEN, help="HCP screen number (gate's hcp_led_screen_no)")
    ap.add_argument("--lane", type=int, default=LANE, help="HCP lane id (gate's hcp_kiosk_id)")
    ap.add_argument("--gate-name", default=GATE_NAME, help="shown on line 1, as vermosa-api shows the gate name")
    ap.add_argument("--direction", choices=["entry", "exit"], default=DIRECTION, help="which idle/saved words to use")
    ap.add_argument("--parking-lot", type=int, default=PARKING_LOT_ID, help="ParkingLotID in the payload")
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--interval", type=float, default=INTERVAL_SECONDS, help="seconds between runs")
    ap.add_argument("--hcp-timeout", type=float, default=10.0)
    ap.add_argument("--camera-ip", default=CAMERA_IP or None, help="poll this camera directly to see when the text arrives")
    ap.add_argument("--camera-path", default=CAMERA_PATH or None, help="ISAPI path on the camera that holds the LED text")
    ap.add_argument("--poll-ms", type=float, default=100.0)
    ap.add_argument("--camera-timeout", type=float, default=10.0, help="seconds to wait for the camera per run")
    ap.add_argument("--no-restore", action="store_true", help="leave the last test text on the screen")
    ap.add_argument("--verbose", action="store_true", help="print the camera's first answer each run")
    args = ap.parse_args()

    base_url = (HCP_ADDRESS or "").rstrip("/")
    if not base_url:
        sys.exit("Fill in HCP_ADDRESS at the top of this file, e.g. https://192.168.0.61")
    if not args.screen or not args.lane:
        sys.exit("Fill in SCREEN and LANE at the top of this file (or pass --screen / --lane).")
    if args.direction not in IDLE_LINES:
        sys.exit('DIRECTION must be "entry" or "exit".')
    if bool(args.camera_ip) != bool(args.camera_path):
        sys.exit("--camera-ip and --camera-path go together.")

    session = hcp_session(base_url)
    cam = cam_url = None
    if args.camera_ip:
        cam = requests.Session()
        cam.verify = False
        cam.auth = HTTPDigestAuth(CAMERA_USERNAME, CAMERA_PASSWORD)
        cam_url = f"http://{args.camera_ip}{args.camera_path if args.camera_path.startswith('/') else '/' + args.camera_path}"

    saved = fill(SAVED_LINES[args.direction], args.gate_name)
    rows = []
    print(f"[TEST] {args.runs} run(s) to screen {args.screen} (lane {args.lane}) via {base_url}"
          + (f", watching camera {args.camera_ip}" if cam else ""), flush=True)

    original = None if args.no_restore else snapshot_before(session, base_url, args.screen, args.hcp_timeout)
    try:
        run_tests(args, session, base_url, cam, cam_url, saved, rows)
    finally:
        # Also on Ctrl+C or an error: the gate must not be left showing the test.
        if not args.no_restore:
            restore(args, session, base_url, saved, original)

    if not rows:
        return
    print("[RESULT]")
    print(summarize("hcp_ack", [r["hcp_ack_ms"] if r["hcp_ok"] else None for r in rows]))
    if cam:
        print(summarize("camera", [r["camera_ms"] for r in rows]))
        print(summarize("after_ack", [r["after_ack_ms"] for r in rows]))

    os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
    new_file = not os.path.exists(CSV_PATH)
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if new_file:
            w.writeheader()
        w.writerows(rows)
    print(f"[TEST] Appended to {CSV_PATH}")


def restore(args, session, base_url, saved, original):
    """Puts back the setup read before the test, or the default idle words if it could not be read."""
    if original:
        ok, detail = send_led(session, base_url, args.screen, {"Screen": original}, args.hcp_timeout)
        if ok:
            print("[TEST] Screen put back as it was before the test", flush=True)
            return
        print(f"[TEST] HCP refused the saved setup ({detail}); sending the default idle words instead", flush=True)
    ok, detail = send_led(session, base_url, args.screen,
                          led_payload(args.lane, saved, fill(IDLE_LINES[args.direction], args.gate_name), args.parking_lot),
                          args.hcp_timeout)
    print(f"[TEST] Default idle words {'sent' if ok else 'NOT sent: ' + str(detail)}", flush=True)


def run_tests(args, session, base_url, cam, cam_url, saved, rows):
    for n in range(1, args.runs + 1):
        marker = f"{n}-{datetime.now().strftime('%H%M%S')}"
        payload = led_payload(args.lane, saved, [args.gate_name, "LATENCY", marker, "TEST"], args.parking_lot)
        sent_at = datetime.now().isoformat(timespec="milliseconds")
        start = time.perf_counter()
        ok, detail = send_led(session, base_url, args.screen, payload, args.hcp_timeout)
        ack_ms = (time.perf_counter() - start) * 1000

        cam_ms = after_ms = None
        polls = 0
        if ok and cam:
            seen, polls = wait_on_camera(cam, cam_url, marker, start, args.poll_ms / 1000, args.camera_timeout, args.verbose)
            if seen is not None:
                cam_ms = seen * 1000
                after_ms = cam_ms - ack_ms

        line = f"  run {n}: marker {marker}  HCP {'ok' if ok else 'FAILED'} in {ack_ms:.1f} ms"
        if cam and ok:
            line += (f", camera had it at {cam_ms:.1f} ms ({after_ms:+.1f} ms after HCP's answer, {polls} polls)"
                     if cam_ms is not None else f", camera never showed it within {args.camera_timeout:g}s ({polls} polls)")
        if not ok:
            line += f": {detail}"
        print(line, flush=True)

        rows.append({"sent_at": sent_at, "screen": args.screen, "lane": args.lane, "marker": marker,
                     "hcp_ok": ok, "hcp_ack_ms": round(ack_ms, 1),
                     "camera_ip": args.camera_ip or "", "camera_ms": None if cam_ms is None else round(cam_ms, 1),
                     "after_ack_ms": None if after_ms is None else round(after_ms, 1), "polls": polls,
                     "detail": "" if ok else str(detail)})
        if n < args.runs:
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
