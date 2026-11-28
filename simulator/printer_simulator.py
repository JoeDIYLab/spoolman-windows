"""Spoolman printer simulator.

Pretends to be several 3D printers printing at the same time and reports their
filament use to Spoolman, the same way Klipper/Moonraker and other integrations
do. Afterwards it checks that Spoolman recorded every gram correctly.

Use it to test a Spoolman installation without owning (or being near) a printer.
Only the Python standard library is used, so any Python 3.8+ works, including the
one bundled with Spoolman for Windows:

    "C:\\Program Files\\Spoolman\\python\\python.exe" printer_simulator.py

Examples:
    python printer_simulator.py                          # 3 printers, 3 minutes, this PC
    python printer_simulator.py --url http://192.168.1.50:7912   # test over the network
    python printer_simulator.py --printers 5 --minutes 10
    python printer_simulator.py --cleanup                # remove all simulator test data

Everything the simulator creates belongs to the manufacturer
"Spoolman Simulator (test data)", so it is easy to spot and to remove.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

VENDOR_NAME = "Spoolman Simulator (test data)"
MARKER = "Created by the Spoolman printer simulator - safe to delete."

# name, material, density (g/cm3), color, empty spool weight (g)
FILAMENTS = [
    ("SIM PLA Galaxy Black", "PLA", 1.24, "1A1A2E", 200),
    ("SIM PETG Signal Orange", "PETG", 1.27, "FF6F00", 210),
    ("SIM ABS Arctic White", "ABS", 1.04, "F5F5F5", 190),
    ("SIM PLA+ Fire Red", "PLA", 1.24, "C62828", 200),
    ("SIM TPU Lime", "TPU", 1.21, "AEEA00", 180),
]
DIAMETER = 1.75
NET_WEIGHT = 1000.0

# name, how it reports usage
PRINTERS = [
    ("Voron 2.4", "live"),
    ("Prusa MK4", "end"),
    ("Ender 3 V2", "live"),
    ("Bambu X1C", "end"),
    ("RatRig V-Core", "live"),
    ("Sovol SV08", "live"),
    ("Elegoo Neptune 4", "end"),
    ("Creality K1", "live"),
]
REPORT_STYLE = {
    "live": "reports every few seconds while printing (like Klipper/Moonraker)",
    "end": "reports the total when each print finishes (like entering it by hand)",
}

JOBS = [
    "benchy.gcode", "calibration_cube.gcode", "phone_stand.gcode", "cable_clips_x10.gcode",
    "planter_pot.gcode", "gridfinity_bins.gcode", "headphone_hook.gcode", "lithophane.gcode",
    "spool_holder.gcode", "articulated_dragon.gcode", "desk_organizer.gcode", "vase_mode_vase.gcode",
]

print_lock = threading.Lock()


def log(who: str, message: str) -> None:
    with print_lock:
        print(f"[{datetime.now():%H:%M:%S}] {who:<17} {message}", flush=True)


def weight_from_length(length_mm: float, density: float, diameter: float = DIAMETER) -> float:
    """Grams of filament in a length, the same formula Spoolman uses."""
    return length_mm * math.pi * (diameter / 2) ** 2 / 1000 * density


class SpoolmanError(Exception):
    pass


class Spoolman:
    """A very small client for Spoolman's REST API."""

    def __init__(self, base_url: str, timeout: float = 15):
        self.base = base_url.rstrip("/") + "/api/v1"
        self.timeout = timeout
        self.calls = 0
        self.errors = 0
        self._lock = threading.Lock()

    def request(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        with self._lock:
            self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            with self._lock:
                self.errors += 1
            detail = e.read().decode(errors="replace")[:300]
            raise SpoolmanError(f"{method} {path} -> HTTP {e.code}: {detail}") from None
        except (urllib.error.URLError, OSError) as e:
            with self._lock:
                self.errors += 1
            reason = getattr(e, "reason", e)
            raise SpoolmanError(f"{method} {path} -> could not connect ({reason})") from None

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, body):
        return self.request("POST", path, body)

    def put(self, path, body):
        return self.request("PUT", path, body)

    def patch(self, path, body):
        return self.request("PATCH", path, body)

    def delete(self, path):
        return self.request("DELETE", path)


class Results:
    """Collects pass/fail checks for the final report."""

    def __init__(self):
        self.checks: list[tuple[bool, str]] = []

    def check(self, ok: bool, text: str) -> bool:
        self.checks.append((ok, text))
        log("CHECK", f"{'PASS' if ok else 'FAIL'}  {text}")
        return ok

    @property
    def failed(self) -> int:
        return sum(1 for ok, _ in self.checks if not ok)


class Inventory:
    """The simulator's spools, and how much each one should have used according to the printers."""

    def __init__(self, api: Spoolman, filaments: list[dict]):
        self.api = api
        self.filaments = filaments
        self.lock = threading.Lock()
        self.spares: list[dict] = []
        self.baseline_used: dict[int, float] = {}   # used_weight when the simulator took the spool
        self.expected_used: dict[int, float] = {}   # grams the printers reported since then
        self.archived: list[int] = []

    def create_spool(self, filament: dict, remaining: float, location: str) -> dict:
        spool = self.api.post("/spool", {
            "filament_id": filament["id"],
            "initial_weight": NET_WEIGHT,
            "remaining_weight": round(remaining, 1),
            "location": location,
            "lot_nr": f"SIM-{random.randint(1000, 9999)}",
            "comment": MARKER,
        })
        with self.lock:
            self.baseline_used[spool["id"]] = spool["used_weight"]
            self.expected_used[spool["id"]] = 0.0
        return spool

    def take_spare(self, location: str) -> dict:
        """Hand out a spare spool, or make a new full one if none are left."""
        with self.lock:
            spool = self.spares.pop(0) if self.spares else None
        if spool is None:
            return self.create_spool(random.choice(self.filaments), NET_WEIGHT, location)
        return self.api.patch(f"/spool/{spool['id']}", {"location": location})

    def record_use(self, spool_id: int, grams: float) -> None:
        with self.lock:
            self.expected_used[spool_id] += grams


class SimulatedPrinter(threading.Thread):
    def __init__(self, name: str, style: str, api: Spoolman, inventory: Inventory, spool: dict,
                 args: argparse.Namespace, stop: threading.Event, seed: int):
        super().__init__(name=name, daemon=True)
        self.printer_name = name
        self.style = style
        self.api = api
        self.inventory = inventory
        self.spool = spool
        self.args = args
        self.stop_event = stop
        self.rng = random.Random(seed)
        self.jobs_done = 0
        self.grams_used = 0.0
        self.meters_used = 0.0
        self.swaps = 0
        self.send_failures = 0
        self.status = "starting"
        # Like Moonraker, usage that could not be sent is kept and sent with the next update.
        self.pending_mm = 0.0

    @property
    def density(self) -> float:
        return self.spool["filament"]["density"]

    @property
    def spool_label(self) -> str:
        return f"spool #{self.spool['id']} {self.spool['filament']['name'].replace('SIM ', '')}"

    def say(self, message: str) -> None:
        log(self.printer_name, message)

    def send_use(self, length_mm: float) -> bool:
        """Report filament use. 'live' printers send length, 'end' printers send weight."""
        total_mm = self.pending_mm + length_mm
        grams = weight_from_length(total_mm, self.density)
        body = {"use_length": round(total_mm, 3)} if self.style == "live" else {"use_weight": round(grams, 4)}
        sent_grams = weight_from_length(body["use_length"], self.density) if "use_length" in body else body["use_weight"]
        try:
            self.spool = self.api.put(f"/spool/{self.spool['id']}/use", body)
        except SpoolmanError as e:
            self.pending_mm = total_mm
            self.send_failures += 1
            self.say(f"could not reach Spoolman, will retry with the next update ({e})")
            return False
        self.pending_mm = 0.0
        self.inventory.record_use(self.spool["id"], sent_grams)
        self.grams_used += sent_grams
        self.meters_used += total_mm / 1000
        return True

    def flush_pending(self) -> None:
        for _ in range(5):
            if self.pending_mm <= 0 or self.send_use(0.0):
                return
            time.sleep(2)

    def swap_spool(self, needed_g: float) -> None:
        old = self.spool
        self.say(f"{self.spool_label} has only {old['remaining_weight']:.0f} g left, "
                 f"the next print needs {needed_g:.0f} g -> swapping spool")
        try:
            self.api.patch(f"/spool/{old['id']}", {"archived": True, "location": "Simulator: empty spools"})
            with self.inventory.lock:
                self.inventory.archived.append(old["id"])
            self.spool = self.inventory.take_spare(f"Simulator: {self.printer_name}")
            self.swaps += 1
            self.say(f"archived spool #{old['id']}, loaded {self.spool_label} ({self.spool['remaining_weight']:.0f} g)")
        except SpoolmanError as e:
            self.say(f"spool swap failed: {e}")

    def run(self) -> None:
        interval = self.args.interval
        while not self.stop_event.is_set():
            job = self.rng.choice(JOBS)
            job_mm = self.rng.uniform(3_000, 20_000)
            job_g = weight_from_length(job_mm, self.density)
            if self.spool["remaining_weight"] is not None and self.spool["remaining_weight"] < job_g + 5:
                self.swap_spool(job_g)
                job_g = weight_from_length(job_mm, self.density)

            rate = self.rng.uniform(2.0, 6.0) * self.args.speed   # mm of filament per second
            self.status = f"printing {job}"
            self.say(f"started {job} ({job_g:.1f} g / {job_mm / 1000:.1f} m) on {self.spool_label}")
            done_mm = 0.0
            unsent_mm = 0.0
            next_milestone = 25
            while done_mm < job_mm and not self.stop_event.wait(interval):
                step = min(rate * interval, job_mm - done_mm)
                done_mm += step
                unsent_mm += step
                if self.style == "live":
                    if self.send_use(unsent_mm):
                        unsent_mm = 0.0
                pct = int(done_mm / job_mm * 100)
                if pct >= next_milestone and pct < 100:
                    self.say(f"{job} {pct}% - {self.spool_label}: {self.spool['remaining_weight']:.1f} g left")
                    next_milestone = (pct // 25 + 1) * 25

            if self.stop_event.is_set() and done_mm < job_mm:
                self.say(f"cancelled {job} at {done_mm / job_mm * 100:.0f}%")
            if unsent_mm > 0:
                self.send_use(unsent_mm)
            if done_mm >= job_mm:
                self.jobs_done += 1
                self.say(f"finished {job} - {self.spool_label}: {self.spool['remaining_weight']:.1f} g left")
            self.flush_pending()

            self.status = "idle"
            self.stop_event.wait(self.rng.uniform(2, 6))
        self.flush_pending()
        self.status = "stopped"


def normalize_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url


def check_connection(api: Spoolman, url: str, results: Results) -> bool:
    log("SETUP", f"connecting to Spoolman at {url} ...")
    try:
        health = api.get("/health")
        info = api.get("/info")
    except SpoolmanError as e:
        results.check(False, f"Spoolman answers at {url}")
        print()
        print("  Could not reach Spoolman. Things to check:")
        print("   - Is Spoolman running? (Start menu > Spoolman > Spoolman Manager)")
        print("   - Is the address right? Default on the Spoolman PC: http://localhost:7912")
        print("   - Testing from another device? Use the PC's network address, e.g. http://192.168.1.50:7912")
        print("     and see docs/troubleshooting.md > 'My printer or phone can't connect'.")
        print(f"  Details: {e}")
        return False
    results.check(health.get("status") == "healthy", f"Spoolman answers at {url} (health: {health.get('status')})")
    log("SETUP", f"Spoolman {info.get('version')}, database: {str(info.get('db_type', '')).split('.')[-1]}, "
                 f"data folder: {info.get('data_dir')}")
    try:
        with urllib.request.urlopen(url + "/", timeout=15) as resp:
            results.check(resp.status == 200, "the web interface loads")
    except (urllib.error.URLError, OSError) as e:
        results.check(False, f"the web interface loads ({e})")
    return True


def find_vendor(api: Spoolman) -> dict | None:
    for vendor in api.get("/vendor"):
        if vendor["name"] == VENDOR_NAME:
            return vendor
    return None


def remove_simulator_spools(api: Spoolman, vendor: dict) -> int:
    spools = api.get(f"/spool?filament.vendor.id={vendor['id']}&allow_archived=true")
    for spool in spools:
        api.delete(f"/spool/{spool['id']}")
    return len(spools)


def setup_inventory(api: Spoolman, results: Results) -> list[dict]:
    """Create (or reuse) the simulator's manufacturer and filaments. Old simulator spools are removed."""
    vendor = find_vendor(api)
    if vendor is None:
        vendor = api.post("/vendor", {"name": VENDOR_NAME, "comment": MARKER, "empty_spool_weight": 200})
        log("SETUP", f"created manufacturer '{VENDOR_NAME}' (#{vendor['id']})")
    else:
        removed = remove_simulator_spools(api, vendor)
        if removed:
            log("SETUP", f"removed {removed} spool(s) left over from an earlier simulator run")

    existing = {f["name"]: f for f in api.get(f"/filament?vendor.id={vendor['id']}")}
    filaments = []
    for name, material, density, color, spool_weight in FILAMENTS:
        if name in existing:
            filaments.append(existing[name])
            continue
        filaments.append(api.post("/filament", {
            "name": name, "vendor_id": vendor["id"], "material": material, "density": density,
            "diameter": DIAMETER, "weight": NET_WEIGHT, "spool_weight": spool_weight,
            "color_hex": color, "price": 24.99, "comment": MARKER,
        }))
    results.check(len(filaments) == len(FILAMENTS), f"{len(filaments)} test filaments are in Spoolman")
    return filaments


def verify(api: Spoolman, inventory: Inventory, results: Results) -> None:
    log("VERIFY", "comparing what the printers reported with what Spoolman stored ...")
    print()
    print(f"  {'Spool':<7} {'Filament':<22} {'Printers sent':>14} {'Spoolman has':>13} {'Left':>9}  Result")
    print(f"  {'-' * 7} {'-' * 22} {'-' * 14} {'-' * 13} {'-' * 9}  ------")
    all_ok = True
    for spool_id, expected in sorted(inventory.expected_used.items()):
        try:
            spool = api.get(f"/spool/{spool_id}")
        except SpoolmanError as e:
            all_ok = False
            print(f"  #{spool_id:<6} could not read: {e}")
            continue
        stored = spool["used_weight"] - inventory.baseline_used[spool_id]
        ok = abs(stored - expected) <= 0.05 + expected * 1e-6
        if expected > 0 and not spool.get("last_used"):
            ok = False
        all_ok &= ok
        name = spool["filament"]["name"].replace("SIM ", "")
        left = f"{spool['remaining_weight']:.1f} g" if spool.get("remaining_weight") is not None else "-"
        print(f"  #{spool_id:<6} {name:<22} {expected:>12.2f} g {stored:>11.2f} g {left:>9}  "
              f"{'OK' if ok else 'MISMATCH'}{'  (archived)' if spool['archived'] else ''}")
    print()
    results.check(all_ok, "every gram reported by the printers was recorded on the right spool")

    archived_ok = all(api.get(f"/spool/{sid}")["archived"] for sid in inventory.archived)
    if inventory.archived:
        results.check(archived_ok, f"{len(inventory.archived)} used-up spool(s) were archived")


def scale_test(api: Spoolman, spool: dict, results: Results) -> None:
    """Pretend to put a spool on a kitchen scale, like 'Adjust weight > Measured weight' in the UI."""
    spool = api.get(f"/spool/{spool['id']}")
    empty = spool.get("spool_weight") or spool["filament"].get("spool_weight")
    if empty is None or spool.get("remaining_weight") is None:
        return
    target_remaining = max(spool["remaining_weight"] - 10.0, 0.0)
    gross = target_remaining + empty
    try:
        measured = api.put(f"/spool/{spool['id']}/measure", {"weight": round(gross, 2)})
    except SpoolmanError as e:
        results.check(False, f"kitchen-scale weighing works ({e})")
        return
    results.check(abs(measured["remaining_weight"] - target_remaining) < 0.1,
                  f"kitchen-scale weighing: {gross:.1f} g on the scale -> {measured['remaining_weight']:.1f} g left "
                  f"on spool #{spool['id']} (expected {target_remaining:.1f} g)")


def print_board(printers: list[SimulatedPrinter], started: float, final: bool = False) -> None:
    elapsed = time.monotonic() - started
    title = "final status" if final else f"status after {elapsed / 60:.1f} min"
    with print_lock:
        print()
        print(f"  ---- {title} " + "-" * (66 - len(title)))
        for p in printers:
            left = p.spool.get("remaining_weight")
            left_txt = f"{left:7.1f} g left" if left is not None else ""
            print(f"  {p.printer_name:<17} {p.status:<32.32} #{p.spool['id']:<4} {left_txt}  "
                  f"jobs: {p.jobs_done}  used: {p.grams_used:.1f} g")
        print()


def run_simulation(args: argparse.Namespace) -> int:
    url = normalize_url(args.url)
    api = Spoolman(url)
    results = Results()
    if not check_connection(api, url, results):
        return 2

    try:
        filaments = setup_inventory(api, results)
        inventory = Inventory(api, filaments)
        printers: list[SimulatedPrinter] = []
        stop = threading.Event()
        seed = args.seed if args.seed is not None else random.randrange(1_000_000)
        rng = random.Random(seed)

        for i in range(args.printers):
            base, style = PRINTERS[i % len(PRINTERS)]
            name = base if i < len(PRINTERS) else f"{base} #{i // len(PRINTERS) + 1}"
            # The first printer starts on an almost empty spool so a spool swap happens early.
            remaining = rng.uniform(40, 80) if i == 0 else rng.uniform(300, 1000)
            spool = inventory.create_spool(filaments[i % len(filaments)], remaining, f"Simulator: {name}")
            printers.append(SimulatedPrinter(name, style, api, inventory, spool, args, stop, rng.randrange(1 << 30)))
        for _ in range(2):
            inventory.spares.append(inventory.create_spool(rng.choice(filaments), NET_WEIGHT, "Simulator: shelf"))
        results.check(True, f"created {len(printers) + 2} test spools ({len(printers)} loaded, 2 spares)")
    except SpoolmanError as e:
        results.check(False, f"creating test data failed: {e}")
        return 1

    print()
    log("SETUP", f"starting {len(printers)} simulated printers for {args.minutes:g} minute(s) "
                 f"at {args.speed:g}x print speed (seed {seed}). Press Ctrl+C to stop early.")
    for p in printers:
        log("SETUP", f"  {p.printer_name:<17} {REPORT_STYLE[p.style]}")
    log("SETUP", "open Spoolman in your browser to watch the spools change while this runs.")
    print()

    started = time.monotonic()
    for p in printers:
        p.start()
    try:
        deadline = started + args.minutes * 60
        next_board = started + 30
        while time.monotonic() < deadline:
            time.sleep(0.5)
            if time.monotonic() >= next_board:
                print_board(printers, started)
                next_board += 30
    except KeyboardInterrupt:
        print()
        log("SETUP", "Ctrl+C pressed - finishing up ...")
    stop.set()
    for p in printers:
        p.join(timeout=60)
    print_board(printers, started, final=True)

    try:
        verify(api, inventory, results)
        scale_test(api, printers[0].spool, results)
    except SpoolmanError as e:
        results.check(False, f"verification could not finish: {e}")

    failures = sum(p.send_failures for p in printers)
    total_g = sum(p.grams_used for p in printers)
    total_m = sum(p.meters_used for p in printers)
    print()
    print("  " + "=" * 72)
    print(f"  Printers: {len(printers)}   prints finished: {sum(p.jobs_done for p in printers)}   "
          f"spool swaps: {sum(p.swaps for p in printers)}")
    print(f"  Filament reported: {total_g:.1f} g ({total_m:.1f} m)   API calls: {api.calls}   "
          f"failed calls: {api.errors}")
    if failures:
        print(f"  {failures} update(s) could not be delivered at first and were retried (like Moonraker does).")
    passed = len(results.checks) - results.failed
    if results.failed == 0:
        print(f"  RESULT: ALL {passed} CHECKS PASSED - Spoolman is working correctly.")
    else:
        print(f"  RESULT: {results.failed} CHECK(S) FAILED, {passed} passed. See the FAIL lines above.")
    print("  " + "=" * 72)
    print()
    print(f"  The test spools are still in Spoolman (manufacturer '{VENDOR_NAME}', locations 'Simulator: ...')")
    print("  so you can look at them. Remove them with:  printer_simulator.py --cleanup")
    return 0 if results.failed == 0 else 1


def run_cleanup(args: argparse.Namespace) -> int:
    url = normalize_url(args.url)
    api = Spoolman(url)
    try:
        vendor = find_vendor(api)
        if vendor is None:
            print("No simulator test data found. Nothing to remove.")
            return 0
        spools = api.get(f"/spool?filament.vendor.id={vendor['id']}&allow_archived=true")
        filaments = api.get(f"/filament?vendor.id={vendor['id']}")
        print(f"This removes {len(spools)} spool(s), {len(filaments)} filament(s) and the manufacturer "
              f"'{VENDOR_NAME}' from {url}.")
        print("Nothing else in Spoolman is touched.")
        if not args.yes and input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 0
        for spool in spools:
            api.delete(f"/spool/{spool['id']}")
        for filament in filaments:
            api.delete(f"/filament/{filament['id']}")
        api.delete(f"/vendor/{vendor['id']}")
    except SpoolmanError as e:
        print(f"Cleanup failed: {e}")
        return 1
    print("Simulator test data removed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Simulate 3D printers sending filament usage to Spoolman, then check the results.")
    parser.add_argument("--url", default="http://localhost:7912",
                        help="Spoolman address (default: http://localhost:7912)")
    parser.add_argument("--printers", type=int, default=3, help="number of printers, 1-20 (default: 3)")
    parser.add_argument("--minutes", type=float, default=3, help="how long to run (default: 3)")
    parser.add_argument("--speed", type=float, default=30,
                        help="print speed multiplier, so you don't wait hours for filament to be used (default: 30)")
    parser.add_argument("--interval", type=float, default=5,
                        help="seconds between updates from 'live' printers (default: 5, like Moonraker)")
    parser.add_argument("--seed", type=int, help="random seed, to repeat a run exactly")
    parser.add_argument("--cleanup", action="store_true", help="remove all simulator test data and exit")
    parser.add_argument("--yes", action="store_true", help="don't ask for confirmation when cleaning up")
    args = parser.parse_args()

    if args.cleanup:
        return run_cleanup(args)
    if not 1 <= args.printers <= 20:
        parser.error("--printers must be between 1 and 20")
    if args.minutes <= 0 or args.speed <= 0 or args.interval < 0.5:
        parser.error("--minutes and --speed must be positive and --interval at least 0.5")
    return run_simulation(args)


if __name__ == "__main__":
    sys.exit(main())
