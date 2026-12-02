"""Bambu Lab printer simulator for Spoolman for Windows.

Pretends to be four Bambu Lab printers (P1S, A1, P2S, H2D) with AMS units and external spools.
They print a few jobs - multi-colour prints started from Bambu Studio, prints started on the
printer's screen, a reprint, cancelled prints - and the Bambu Lab bridge records the filament on
the matching Spoolman spools. Afterwards the simulator checks every gram.

Use it to test the Bambu Lab bridge without owning (or being near) a Bambu printer.
Only the Python standard library is used; run it with the Python bundled with Spoolman:

    "C:\\Program Files\\Spoolman\\python\\python.exe" bambu_simulator.py

Two ways to test:
    bambu_simulator.py               runs its own copy of the bridge (nothing to set up)
    bambu_simulator.py --serve       only plays the printers, for the bridge inside the
                                     installed Spoolman service; prints the settings to add
                                     to bambu-printers.ini first
    bambu_simulator.py --cleanup     remove all Bambu simulator test data

The simulated printers talk without encryption (the real ones use TLS), and the bridge is told
so with "tls = no". Everything else is the same as with real printers.

Everything the simulator creates in Spoolman belongs to the manufacturer
"Bambu Simulator (test data)", so it is easy to spot and to remove.
"""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import logging
import os
import random
import socket
import struct
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from printer_simulator import Results, Spoolman, SpoolmanError, check_connection, log, normalize_url  # noqa: E402

VENDOR_NAME = "Bambu Simulator (test data)"
MARKER = "Created by the Bambu Lab printer simulator - safe to delete."
ACCESS_CODE = "12345678"

# name, material, colour, density
FILAMENTS = {
    "white": ("BSIM PLA Basic White", "PLA", "FFFFFF", 1.24),
    "red": ("BSIM PLA Basic Red", "PLA", "C12E1F", 1.24),
    "blue": ("BSIM PLA Matte Marine Blue", "PLA", "0A2CA5", 1.24),
    "black": ("BSIM PETG HF Black", "PETG", "000000", 1.27),
    "grey": ("BSIM ABS Grey", "ABS", "8E9089", 1.04),
    "pacf": ("BSIM PA6-CF Black", "PA-CF", "101010", 1.20),
    "tpu": ("BSIM TPU 95A Orange", "TPU", "FF6A13", 1.21),
}

# "p1": AMS / AMS lite and one external spool, sends only what changed (P1S, P1P, A1, A1 mini).
# "h2": newer printers with AMS 2 Pro / AMS HT and the newer slot mapping (P2S, H2D).
# Jobs: (file name, started from, slots used, plate, ends at %)
PRINTERS = [
    {"name": "SIM-P1S", "model": "P1S", "style": "p1", "serial": "01P00ASIM000001",
     "slots": {"A1": "white", "A2": "red", "A3": "black", "Ext": "tpu"},
     "jobs": [("dragon_two_colour", "studio", ["A1", "A2"], 2, 100),
              ("phone_stand", "printer", ["A3"], 1, 40)]},
    {"name": "SIM-A1", "model": "A1", "style": "p1", "serial": "03900ASIM000002",
     "slots": {"A1": "blue", "A2": "white"},
     "jobs": [("keychain", "printer", ["A1"], 1, 100),
              ("keychain", "printer", ["A1"], 1, 100)]},
    {"name": "SIM-P2S", "model": "P2S", "style": "h2", "serial": "22E00ASIM000003",
     "slots": {"A1": "black", "A2": "blue", "Ext": "white"},
     "jobs": [("cable_clips", "studio", ["A2", "A1"], 1, 100),
              ("spool_holder", "studio", ["Ext"], 1, 100)]},
    {"name": "SIM-H2D", "model": "H2D", "style": "h2", "serial": "0948ADSIM000004",
     "slots": {"A1": "white", "A2": "red", "HT1": "pacf", "Ext": "grey", "Ext2": "tpu"},
     "jobs": [("drone_frame_3_materials", "studio", ["A1", "HT1", "Ext2"], 1, 100),
              ("tool_holder", "studio", ["Ext"], 1, 60)]},
]
PROGRESS_STEP = 5  # percent per update


# --- Slot numbering (the printers' own numbers for AMS slots) -----------------------------------

def tray_number(slot: str) -> int:
    if slot == "Ext":
        return 254
    if slot == "Ext2":
        return 255
    if slot.startswith("HT"):
        return 127 + int(slot[2:])
    return (ord(slot[0]) - ord("A")) * 4 + int(slot[1:]) - 1


def mapping2(slot: str) -> dict:
    if slot in ("Ext", "Ext2"):
        return {"ams_id": 255, "slot_id": 0 if slot == "Ext" else 1}
    if slot.startswith("HT"):
        return {"ams_id": tray_number(slot), "slot_id": 0}
    number = tray_number(slot)
    return {"ams_id": number // 4, "slot_id": number % 4}


def make_3mf(plates: list) -> bytes:
    """A print file as Bambu Studio writes it: grams per filament in Metadata/slice_info.config."""
    lines = ["<?xml version='1.0' encoding='UTF-8'?>", "<config>", "  <header/>"]
    for index, filaments in plates:
        lines.append("  <plate>")
        lines.append('    <metadata key="index" value="%d"/>' % index)
        for fid, material, color, grams in filaments:
            lines.append('    <filament id="%d" type="%s" color="#%s" used_m="%.2f" used_g="%.2f"/>'
                         % (fid, material, color, grams / 3.0, grams))
        lines.append("  </plate>")
    lines.append("</config>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Metadata/slice_info.config", "\n".join(lines))
        archive.writestr("Metadata/plate_1.gcode", "; simulated G-code\n")
    return buf.getvalue()


# --- A simulated printer: MQTT broker + FTP server + a print queue ------------------------------

def _mqtt_str(text: str) -> bytes:
    data = text.encode("utf-8")
    return struct.pack("!H", len(data)) + data


def _mqtt_packet(first_byte: int, body: bytes) -> bytes:
    length, encoded = len(body), bytearray()
    while True:
        digit, length = length % 128, length // 128
        encoded.append(digit | (0x80 if length else 0))
        if not length:
            break
    return bytes([first_byte]) + bytes(encoded) + body


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("closed")
        data += chunk
    return data


def _deep_merge(target: dict, update: dict) -> None:
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = value


class SimulatedBambu:
    def __init__(self, spec: dict, mqtt_port: int, ftp_port: int, rng: random.Random):
        self.spec = spec
        self.name = spec["name"]
        self.serial = spec["serial"]
        self.files: dict = {}
        self.clients: list = []
        self.lock = threading.Lock()
        self.state = self._initial_state(rng)
        self.mqtt_port = self._listen(mqtt_port, self._mqtt_client)
        self.ftp_port = self._listen(ftp_port, self._ftp_client)

    # status
    def _tray(self, tray_id: str, slot: str, rng: random.Random) -> dict:
        key = self.spec["slots"].get(slot)
        if key is None:
            return {"id": tray_id, "tray_type": "", "tray_color": ""}
        name, material, color, _ = FILAMENTS[key]
        return {"id": tray_id, "tray_type": material, "tray_color": color + "FF", "remain": rng.randint(30, 95),
                "tray_sub_brands": name.replace("BSIM ", "")}

    def _initial_state(self, rng: random.Random) -> dict:
        units = []
        letters = sorted({s[0] for s in self.spec["slots"] if s[0] in "ABCD"}) or ["A"]
        for letter in letters:
            ams_id = ord(letter) - ord("A")
            units.append({"id": str(ams_id), "humidity": "4",
                          "tray": [self._tray(str(i), "%s%d" % (letter, i + 1), rng) for i in range(4)]})
        for slot in sorted(s for s in self.spec["slots"] if s.startswith("HT")):
            units.append({"id": str(tray_number(slot)), "tray": [self._tray("0", slot, rng)]})
        state = {
            # Still showing the previous print: the bridge must not count this as a new print.
            "gcode_state": "FINISH", "mc_percent": 100, "subtask_name": "previous_print",
            "gcode_file": "previous_print.gcode.3mf", "task_id": "1000", "subtask_id": "1000",
            "ams": {"ams": units, "tray_now": "255", "ams_exist_bits": "1"},
        }
        if self.spec["style"] == "h2":
            state["vir_slot"] = [self._tray("254", "Ext", rng), self._tray("255", "Ext2", rng)]
        else:
            state["vt_tray"] = self._tray("254", "Ext", rng)
        return state

    def report(self, delta: dict, command: str = "push_status") -> None:
        """Send a report. P1/A1-style printers send only what changed, like the real ones."""
        with self.lock:
            if command == "push_status":
                _deep_merge(self.state, delta)
            message = dict(self.state if self.spec["style"] == "h2" and command == "push_status" else delta,
                           command=command)
            for sock in list(self.clients):
                try:
                    self._publish(sock, {"print": message})
                except OSError:
                    self.clients.remove(sock)

    def connected_clients(self) -> int:
        with self.lock:
            return len(self.clients)

    # network
    def _listen(self, port: int, handler) -> int:
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", port))
        listener.listen(5)

        def accept_loop():
            while True:
                conn, _ = listener.accept()
                threading.Thread(target=handler, args=(conn,), daemon=True).start()

        threading.Thread(target=accept_loop, daemon=True).start()
        return listener.getsockname()[1]

    def _publish(self, sock, message: dict) -> None:
        sock.sendall(_mqtt_packet(0x30, _mqtt_str("device/%s/report" % self.serial) + json.dumps(message).encode()))

    def _mqtt_client(self, sock: socket.socket) -> None:
        try:
            first = _recv_exact(sock, 1)[0]
            length, multiplier = 0, 1
            while True:
                byte = _recv_exact(sock, 1)[0]
                length += (byte & 0x7F) * multiplier
                multiplier *= 128
                if not byte & 0x80:
                    break
            body = _recv_exact(sock, length)
            fields, pos = [], 10
            while pos < len(body):
                size = struct.unpack("!H", body[pos:pos + 2])[0]
                fields.append(body[pos + 2:pos + 2 + size].decode("utf-8", "replace"))
                pos += 2 + size
            ok = first >> 4 == 1 and fields[1:3] == ["bblp", ACCESS_CODE]
            sock.sendall(bytes([0x20, 2, 0, 0 if ok else 5]))
            if not ok:
                return
            while True:
                first = _recv_exact(sock, 1)[0]
                length, multiplier = 0, 1
                while True:
                    byte = _recv_exact(sock, 1)[0]
                    length += (byte & 0x7F) * multiplier
                    multiplier *= 128
                    if not byte & 0x80:
                        break
                body = _recv_exact(sock, length) if length else b""
                kind = first >> 4
                if kind == 8:  # SUBSCRIBE
                    size = struct.unpack("!H", body[2:4])[0]
                    sock.sendall(bytes([0x90, 3]) + body[:2] + b"\x00")
                    if body[4:4 + size].decode() == "device/%s/report" % self.serial:
                        with self.lock:
                            self.clients.append(sock)
                elif kind == 3 and b"pushall" in body:  # the bridge asks for the full status
                    with self.lock:
                        self._publish(sock, {"print": dict(self.state, command="push_status")})
                elif kind == 12:  # PINGREQ
                    sock.sendall(b"\xd0\x00")
                elif kind == 14:  # DISCONNECT
                    break
        except (OSError, ConnectionError, IndexError, struct.error):
            pass
        finally:
            with self.lock:
                if sock in self.clients:
                    self.clients.remove(sock)
            sock.close()

    def _ftp_client(self, sock: socket.socket) -> None:
        reader = sock.makefile("rb")
        data_listener = None

        def reply(text: str) -> None:
            sock.sendall((text + "\r\n").encode())

        try:
            reply("220 Simulated Bambu printer storage")
            logged_in = False
            while True:
                line = reader.readline().decode("utf-8", "replace").strip()
                if not line:
                    break
                cmd, _, arg = line.partition(" ")
                cmd = cmd.upper()
                if cmd == "USER":
                    reply("331 Password required")
                elif cmd == "PASS":
                    logged_in = arg == ACCESS_CODE
                    reply("230 Logged in" if logged_in else "530 Login incorrect")
                elif not logged_in:
                    reply("530 Please log in")
                elif cmd in ("TYPE", "PBSZ", "PROT", "OPTS"):
                    reply("200 OK")
                elif cmd == "PASV":
                    data_listener = socket.socket()
                    data_listener.bind(("127.0.0.1", 0))
                    data_listener.listen(1)
                    port = data_listener.getsockname()[1]
                    reply("227 Entering Passive Mode (127,0,0,1,%d,%d)" % (port // 256, port % 256))
                elif cmd in ("RETR", "NLST") and data_listener is not None:
                    with self.lock:
                        files = dict(self.files)
                    if cmd == "RETR" and arg not in files:
                        data_listener.close()
                        data_listener = None
                        reply("550 No such file")
                        continue
                    conn, _ = data_listener.accept()
                    data_listener.close()
                    data_listener = None
                    reply("150 Opening data connection")
                    if cmd == "RETR":
                        conn.sendall(files[arg])
                    else:
                        folder = arg.rstrip("/")
                        names = [p.rsplit("/", 1)[1] for p in files if p.rsplit("/", 1)[0] == folder]
                        conn.sendall("".join(n + "\r\n" for n in names).encode())
                    conn.close()
                    reply("226 Transfer complete")
                elif cmd == "QUIT":
                    reply("221 Bye")
                    break
                else:
                    reply("502 Not implemented")
        except OSError:
            pass
        finally:
            sock.close()


# --- Spoolman test data -----------------------------------------------------------------------

class TestSpools:
    def __init__(self, api: Spoolman):
        self.api = api
        self.by_location: dict = {}   # "SIM-P1S A1" -> spool
        self.baseline: dict = {}      # spool id -> used_weight at the start
        self.expected: dict = {}      # spool id -> grams the prints should have used
        self.lock = threading.Lock()

    def spool_for(self, printer: str, slot: str) -> dict:
        return self.by_location["%s %s" % (printer, slot)]

    def add_expected(self, spool_id: int, grams: float) -> None:
        with self.lock:
            self.expected[spool_id] = self.expected.get(spool_id, 0.0) + grams

    def used_since_start(self, spool_id: int) -> float:
        return self.api.get("/spool/%d" % spool_id)["used_weight"] - self.baseline[spool_id]


def find_vendor(api: Spoolman):
    for vendor in api.get("/vendor"):
        if vendor["name"] == VENDOR_NAME:
            return vendor
    return None


def setup_spoolman(api: Spoolman, results: Results, rng: random.Random) -> TestSpools:
    vendor = find_vendor(api)
    if vendor is None:
        vendor = api.post("/vendor", {"name": VENDOR_NAME, "comment": MARKER, "empty_spool_weight": 250})
        log("SETUP", "created manufacturer '%s' (#%d)" % (VENDOR_NAME, vendor["id"]))
    else:
        old = api.get("/spool?filament.vendor.id=%d&allow_archived=true" % vendor["id"])
        for spool in old:
            api.delete("/spool/%d" % spool["id"])
        if old:
            log("SETUP", "removed %d spool(s) left over from an earlier run" % len(old))

    existing = {f["name"]: f for f in api.get("/filament?vendor.id=%d" % vendor["id"])}
    filaments = {}
    for key, (name, material, color, density) in FILAMENTS.items():
        filaments[key] = existing.get(name) or api.post("/filament", {
            "name": name, "vendor_id": vendor["id"], "material": material, "density": density,
            "diameter": 1.75, "weight": 1000, "spool_weight": 250, "color_hex": color, "comment": MARKER})

    spools = TestSpools(api)
    for spec in PRINTERS:
        for slot, key in spec["slots"].items():
            location = "%s %s" % (spec["name"], slot)
            if spec["name"] == "SIM-H2D" and slot == "Ext2":
                location = "SIM-H2D - External 2"  # other ways of writing the location work too
            spool = api.post("/spool", {"filament_id": filaments[key]["id"], "initial_weight": 1000,
                                        "remaining_weight": rng.randint(300, 1000), "location": location,
                                        "comment": MARKER})
            spools.by_location["%s %s" % (spec["name"], slot)] = spool
            spools.baseline[spool["id"]] = spool["used_weight"]
            spools.expected[spool["id"]] = 0.0
    results.check(True, "created %d test spools, each with the location of its printer slot (e.g. 'SIM-P1S A1')"
                  % len(spools.by_location))
    return spools


# --- Playing the prints -----------------------------------------------------------------------

class PrintQueue(threading.Thread):
    """Plays a printer's jobs, step by step, the way a real printer reports them."""

    def __init__(self, printer: SimulatedBambu, spools: TestSpools, interval: float, rng: random.Random):
        super().__init__(name=printer.name, daemon=True)
        self.printer, self.spools, self.interval, self.rng = printer, spools, interval, rng
        self.live_seen = False
        self.done = threading.Event()

    def say(self, message: str) -> None:
        log(self.printer.name, message)

    def run(self) -> None:
        spec, printer = self.printer.spec, self.printer
        for number, (name, started_from, slots, plate, end) in enumerate(spec["jobs"], 1):
            grams = [round(self.rng.uniform(6, 35), 2) for _ in slots]
            fids = [1, 3][:len(slots)] if len(slots) == 2 and plate == 2 else list(range(1, len(slots) + 1))
            filaments = [(fid, FILAMENTS[spec["slots"][slot]][1], FILAMENTS[spec["slots"][slot]][2], g)
                         for fid, slot, g in zip(fids, slots, grams)]
            plates = [(plate, filaments)]
            if plate == 2:  # another plate in the same project, which this print doesn't use
                plates.insert(0, (1, [(1, "PETG", "123456", 99.0)]))
            path = "/%s.gcode.3mf" % name
            with printer.lock:
                printer.files[path] = make_3mf(plates)

            task = "0" if started_from == "printer" else str(2000 + number)
            if started_from == "studio":
                mapping = [-1] * max(fids)
                mapping_2 = [{"ams_id": 255, "slot_id": 255}] * max(fids)
                for fid, slot in zip(fids, slots):
                    mapping[fid - 1] = tray_number(slot)
                    mapping_2[fid - 1] = mapping2(slot)
                command = {"param": "Metadata/plate_%d.gcode" % plate, "url": "ftp://" + path,
                           "subtask_name": name, "ams_mapping": mapping, "use_ams": True,
                           "task_id": task, "subtask_id": task}
                if spec["style"] == "h2":
                    command["ams_mapping2"] = mapping_2
                printer.report(command, command="project_file")
            how = "from Bambu Studio" if started_from == "studio" else "on the printer's screen"
            used = ", ".join("%.1f g %s (%s)" % (g, FILAMENTS[spec["slots"][s]][0].replace("BSIM ", ""), s)
                             for s, g in zip(slots, grams))
            self.say("started %s %s: %s" % (name, how, used))

            printer.report({"gcode_state": "PREPARE", "subtask_name": name,
                            "gcode_file": path.lstrip("/") if started_from == "printer"
                            else "/data/Metadata/plate_%d.gcode" % plate,
                            "task_id": task, "subtask_id": task})
            time.sleep(self.interval * 2)
            printer.report({"gcode_state": "RUNNING", "ams": {"tray_now": str(tray_number(slots[0]))}})
            progress = 0
            while progress < end:
                time.sleep(self.interval)
                progress = min(progress + PROGRESS_STEP, end)
                printer.report({"mc_percent": progress})
                if progress % 25 == 0 and progress < 100:
                    self.say("%s %d%%" % (name, progress))
                if not self.live_seen and progress >= 50:
                    spool = self.spools.spool_for(spec["name"], slots[0])
                    try:
                        self.live_seen = self.spools.used_since_start(spool["id"]) > 0
                    except SpoolmanError:
                        pass
            if end >= 100:
                printer.report({"gcode_state": "FINISH", "mc_percent": 100})
                self.say("finished %s" % name)
            else:
                printer.report({"gcode_state": "FAILED"})
                self.say("cancelled %s at %d%% (on purpose: only %d%% of its filament should be recorded)"
                         % (name, end, end))
            for slot, g in zip(slots, grams):
                self.spools.add_expected(self.spools.spool_for(spec["name"], slot)["id"], g * end / 100.0)
            printer.report({"ams": {"tray_now": "255"}})
            time.sleep(self.interval * 3)
        self.done.set()


# --- Test run ---------------------------------------------------------------------------------

def load_bridge():
    for candidate in (HERE.parent / "service" / "bambu_bridge.py",
                      HERE.parent / "installer" / "service" / "bambu_bridge.py",
                      HERE / "bambu_bridge.py",
                      Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Spoolman" / "service" / "bambu_bridge.py"):
        if candidate.exists():
            spec = importlib.util.spec_from_file_location("bambu_bridge", candidate)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module, candidate
    return None, None


class _BridgeToConsole(logging.Handler):
    def __init__(self, verbose: bool):
        super().__init__()
        self.verbose = verbose

    def emit(self, record):
        message = record.getMessage()
        if not self.verbose and record.levelno < logging.WARNING and ": recorded " in message:
            return  # one line per update is a lot; the summary at the end of each print is shown
        log("  bridge", ("WARNING: " + message) if record.levelno >= logging.WARNING else message)


def verify(spools: TestSpools, results: Results) -> bool:
    print()
    print("  %-26s %-28s %10s %13s  %s" % ("Printer slot", "Spool", "Printed", "Spoolman has", "Result"))
    print("  %s %s %s %s  ------" % ("-" * 26, "-" * 28, "-" * 10, "-" * 13))
    all_ok = True
    for location, spool in sorted(spools.by_location.items()):
        expected = spools.expected[spool["id"]]
        try:
            stored = spools.used_since_start(spool["id"])
        except SpoolmanError as exc:
            print("  %-26s could not read: %s" % (location, exc))
            all_ok = False
            continue
        ok = abs(stored - expected) <= 0.05
        all_ok &= ok
        label = "#%d %s" % (spool["id"], spool["filament"]["name"].replace("BSIM ", ""))
        print("  %-26s %-28.28s %8.2f g %11.2f g  %s" % (location, label, expected, stored, "OK" if ok else "MISMATCH"))
    print()
    return all_ok


def run(args: argparse.Namespace) -> int:
    url = normalize_url(args.url)
    api = Spoolman(url)
    results = Results()
    rng = random.Random(args.seed)
    if not check_connection(api, url, results):
        return 2

    bridge_module = None
    if not args.serve:
        bridge_module, bridge_path = load_bridge()
        if not results.check(bridge_module is not None, "found the Bambu Lab bridge (%s)" % (bridge_path or "missing")):
            print("  Run this from Spoolman's tools folder (C:\\Program Files\\Spoolman\\tools).")
            return 1

    try:
        spools = setup_spoolman(api, results, rng)
    except SpoolmanError as exc:
        results.check(False, "creating test data failed: %s" % exc)
        return 1

    printers = []
    for i, spec in enumerate(PRINTERS):
        ports = (args.port + i, args.port + 100 + i) if args.serve else (0, 0)
        printers.append(SimulatedBambu(spec, ports[0], ports[1], random.Random(rng.random())))

    bridge = None
    if args.serve:
        print()
        print("  The simulated printers are running. Add this to bambu-printers.ini")
        print("  (Spoolman Manager > B > 2), save, and choose Yes to restart Spoolman:")
        print()
        for p in printers:
            print("  [%s]" % p.name)
            print("  ip = 127.0.0.1")
            print("  serial = %s" % p.serial)
            print("  access_code = %s" % ACCESS_CODE)
            print("  tls = no")
            print("  mqtt_port = %d" % p.mqtt_port)
            print("  ftp_port = %d" % p.ftp_port)
            print()
        log("SETUP", "waiting for Spoolman's Bambu Lab bridge to connect to all %d printers ..." % len(printers))
        try:
            while not all(p.connected_clients() for p in printers):
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nStopped.")
            return 1
        results.check(True, "Spoolman's Bambu Lab bridge connected to all %d simulated printers" % len(printers))
    else:
        handler = _BridgeToConsole(args.verbose)
        bridge_module.log.addHandler(handler)
        bridge_module.log.setLevel(logging.INFO)
        bridge_module.log.propagate = False
        state_dir = Path(tempfile.mkdtemp(prefix="bambu-simulator-"))
        bridge_printers = [bridge_module.BambuPrinter(p.name, "127.0.0.1", p.serial, ACCESS_CODE, mqtt_port=p.mqtt_port,
                                                      ftp_port=p.ftp_port, use_tls=False) for p in printers]
        bridge = bridge_module.Bridge(bridge_printers, url, state_dir)
        bridge.start()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not all(bp.connected for bp in bridge_printers):
            time.sleep(0.5)
        connected = sum(bp.connected for bp in bridge_printers)
        if not results.check(connected == len(printers),
                             "the bridge connected to %d of %d simulated printers" % (connected, len(printers))):
            return 1
        time.sleep(3)  # let the bridge read each printer's starting status

    print()
    log("SETUP", "printing: %s. This takes about %d minutes." % (
        ", ".join("%s (%s)" % (p.name, p.spec["model"]) for p in printers),
        max(1, round(len(PRINTERS[0]["jobs"]) * (100 / PROGRESS_STEP + 5) * args.interval / 60))))
    log("SETUP", "open Spoolman in your browser to watch the test spools go down.")
    print()
    queues = [PrintQueue(p, spools, args.interval, random.Random(rng.random())) for p in printers]
    for q in queues:
        q.start()
    try:
        for q in queues:
            while not q.done.wait(0.5):
                pass
    except KeyboardInterrupt:
        print()
        log("SETUP", "Ctrl+C pressed - stopping without checking.")
        return 1

    log("VERIFY", "waiting for the bridge to record the last prints ...")
    deadline = time.monotonic() + 60
    ok = False
    while time.monotonic() < deadline:
        try:
            ok = all(abs(spools.used_since_start(s["id"]) - spools.expected[s["id"]]) <= 0.05
                     for s in spools.by_location.values())
        except SpoolmanError:
            ok = False
        if ok:
            break
        time.sleep(2)

    results.check(all(q.live_seen for q in queues), "spools went down while printing, not only at the end")
    results.check(verify(spools, results), "every gram of every print was recorded on the right spool "
                                           "(multi-colour, cancelled prints, reprints, AMS HT, 2nd external spool)")
    if bridge is not None:
        bridge.stop()

    passed = len(results.checks) - results.failed
    print("  " + "=" * 72)
    if results.failed == 0:
        print("  RESULT: ALL %d CHECKS PASSED - the Bambu Lab bridge is working correctly." % passed)
    else:
        print("  RESULT: %d CHECK(S) FAILED, %d passed. See the FAIL lines above." % (results.failed, passed))
    print("  " + "=" * 72)
    print()
    print("  The test spools are still in Spoolman (manufacturer '%s')" % VENDOR_NAME)
    print("  so you can look at them. Remove them with:  bambu_simulator.py --cleanup")
    if args.serve:
        print("  Remove the [SIM-...] printers from bambu-printers.ini again and restart Spoolman.")
    return 0 if results.failed == 0 else 1


def run_cleanup(args: argparse.Namespace) -> int:
    url = normalize_url(args.url)
    api = Spoolman(url)
    try:
        vendor = find_vendor(api)
        if vendor is None:
            print("No Bambu simulator test data found. Nothing to remove.")
            return 0
        spools = api.get("/spool?filament.vendor.id=%d&allow_archived=true" % vendor["id"])
        filaments = api.get("/filament?vendor.id=%d" % vendor["id"])
        print("This removes %d spool(s), %d filament(s) and the manufacturer '%s' from %s."
              % (len(spools), len(filaments), VENDOR_NAME, url))
        print("Nothing else in Spoolman is touched.")
        if not args.yes and input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 0
        for spool in spools:
            api.delete("/spool/%d" % spool["id"])
        for filament in filaments:
            api.delete("/filament/%d" % filament["id"])
        api.delete("/vendor/%d" % vendor["id"])
    except SpoolmanError as exc:
        print("Cleanup failed: %s" % exc)
        return 1
    print("Bambu simulator test data removed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Simulate Bambu Lab printers and check that Spoolman's Bambu Lab bridge records their filament use.")
    parser.add_argument("--url", default="http://localhost:7912", help="Spoolman address (default: http://localhost:7912)")
    parser.add_argument("--interval", type=float, default=2,
                        help="seconds between progress updates; each print has 20 (default: 2)")
    parser.add_argument("--serve", action="store_true",
                        help="only simulate the printers, for the bridge inside the installed Spoolman service")
    parser.add_argument("--port", type=int, default=18883,
                        help="with --serve: first port to use (default: 18883)")
    parser.add_argument("--seed", type=int, help="random seed, to repeat a run exactly")
    parser.add_argument("--verbose", action="store_true", help="show every update the bridge sends to Spoolman")
    parser.add_argument("--cleanup", action="store_true", help="remove all Bambu simulator test data and exit")
    parser.add_argument("--yes", action="store_true", help="don't ask for confirmation when cleaning up")
    args = parser.parse_args()
    if args.cleanup:
        return run_cleanup(args)
    if args.interval < 0.5:
        parser.error("--interval must be at least 0.5")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
