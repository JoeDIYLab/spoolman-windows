"""Bambu Lab bridge for Spoolman.

Bambu Lab printers (A1, A1 mini, P1S, P1P, P2S, X1, H2D, ...) don't report filament use to
Spoolman themselves. This bridge watches each printer on the local network and records the
filament every print uses on the matching Spoolman spool.

How it works
  * Status: the printer's MQTT server (port 8883, TLS, user "bblp", password = the printer's
    LAN access code) reports print progress and what is loaded in each AMS slot.
  * Grams per filament: the print file (.3mf) on the printer contains the slicer's numbers in
    Metadata/slice_info.config. It's downloaded over the printer's FTPS server (port 990).
  * Which spool: the spool in Spoolman whose Location is "<printer name> <slot>", for example
    "P1S A1" (first AMS, slot 1), "H2D HT1" (first AMS HT) or "A1 Ext" (external spool holder).
  * Usage is sent while printing, in proportion to the progress, and topped up to the full
    amount when the print finishes. A failed or cancelled print is charged up to the progress
    it reached. Usage that can't be sent yet (Spoolman unreachable, no spool assigned) is kept
    and sent later.

Normally started by launcher.py together with Spoolman, using
%ProgramData%\\Spoolman\\bambu-printers.ini. It can also be run on its own:

    python bambu_bridge.py --test             check the connection to each printer
    python bambu_bridge.py                    run the bridge in this window

Standard library only (Python 3.8+).
"""

from __future__ import annotations

import argparse
import configparser
import ftplib
import json
import logging
import logging.handlers
import os
import re
import secrets
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path

log = logging.getLogger("spoolman.bambu")

DATA_ROOT = Path(
    os.environ.get("SPOOLMAN_WIN_DATA_ROOT")
    or Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Spoolman"
)
DEFAULT_CONFIG = DATA_ROOT / "bambu-printers.ini"

ACTIVE_STATES = {"PREPARE", "RUNNING", "PAUSE", "SLICING"}
# Tray numbers the printers use for the external spool holder(s). The H2D has two.
EXTERNAL_TRAYS = {254: "Ext", 255: "Ext2"}
NOTHING_LOADED = 255  # "tray_now" value when no AMS slot is loaded

BLOCKED_DOWNLOAD = (
    "the print file arrived empty or damaged (%d bytes). Antivirus software that inspects encrypted "
    "connections, such as Norton's Web/Mail Shield, can silently block it: allow "
    + sys.executable.replace("%", "%%")
    + " in your antivirus, or turn off its scanning of encrypted connections")
LIVE_UPDATE_GRAMS = 1.0  # send usage while printing in steps of at least this many grams
NO_DATA_TIMEOUT = 120  # reconnect when a printer sends nothing for this long (seconds)


def _int(value, default: int = -1) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _insecure_tls_context() -> ssl.SSLContext:
    # The printers use a certificate signed by Bambu Lab's own authority, issued to the
    # serial number, so it can't be checked like a website's. This is local-network traffic.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


# --- Slot names -------------------------------------------------------------------------------


def ams_slot_code(ams_id: int, tray_id: int) -> str:
    """A1..A4 for the first AMS, B1..B4 for the second, ...; HT1, HT2, ... for AMS HT units."""
    if ams_id in EXTERNAL_TRAYS:
        return EXTERNAL_TRAYS[ams_id]
    if ams_id >= 128:
        return "HT%d" % (ams_id - 127)
    if ams_id < 26:
        return "%s%d" % (chr(ord("A") + ams_id), tray_id + 1)
    return "AMS%d-%d" % (ams_id, tray_id + 1)


def tray_number_code(number: int) -> str | None:
    """Slot for a tray number as used in "tray_now" and "ams_mapping" (ams_id * 4 + slot)."""
    if number < 0:
        return None
    if number in EXTERNAL_TRAYS:
        return EXTERNAL_TRAYS[number]
    if number >= 128:
        return ams_slot_code(number, 0)
    return ams_slot_code(number // 4, number % 4)


def mapping2_code(item) -> str | None:
    """Slot for an "ams_mapping2" entry ({"ams_id": .., "slot_id": ..}), used by newer printers."""
    if not isinstance(item, dict):
        return None
    ams_id, slot_id = _int(item.get("ams_id")), _int(item.get("slot_id"), 0)
    if ams_id < 0 or slot_id < 0 or slot_id >= 255:
        return None
    if ams_id == 255 and slot_id in (0, 1):
        return EXTERNAL_TRAYS[254 + slot_id]
    return ams_slot_code(ams_id, slot_id)


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def location_keys(printer: str, code: str) -> set:
    """Spool locations accepted for a slot: "P1S A1", "P1S - AMS A1", "p1s slot a1", ..."""
    p, c = _norm(printer), _norm(code)
    keys = {p + c, p + "ams" + c, p + "slot" + c, p + "amsslot" + c}
    if c.startswith("ext"):
        keys |= {p + "external" + c[3:], p + "externalspool" + c[3:]}
    return keys


def slots_from_report(report: dict) -> list:
    """What the printer says is loaded: [{code, type, color, name, remain}, ...]."""
    found = {}

    def add(code, tray):
        color = str(tray.get("tray_color") or "")
        remain = _int(tray.get("remain"))
        found[code] = {
            "code": code,
            "type": str(tray.get("tray_type") or ""),
            "color": ("#" + color[:6]) if len(color) >= 6 else "",
            "name": str(tray.get("tray_sub_brands") or ""),
            "remain": remain if 0 <= remain <= 100 else None,
        }

    ams = report.get("ams")
    if isinstance(ams, dict):
        for unit in ams.get("ams") or []:
            if not isinstance(unit, dict):
                continue
            ams_id = _int(unit.get("id"), 0)
            for tray in unit.get("tray") or []:
                if isinstance(tray, dict):
                    add(ams_slot_code(ams_id, _int(tray.get("id"), 0)), tray)
    for tray in [report.get("vt_tray")] + list(report.get("vir_slot") or []):
        if isinstance(tray, dict):
            add(EXTERNAL_TRAYS.get(_int(tray.get("id"), 254), "Ext"), tray)
    return list(found.values())


def job_key(report: dict) -> str:
    """Identifies a print. Reprinting a file from the printer's card can give the same key again."""
    return "|".join(str(report.get(k, "")) for k in
                    ("task_id", "subtask_id", "subtask_name", "gcode_file", "gcode_start_time"))


def deep_merge(target: dict, update: dict) -> None:
    """P1 and A1 printers only send what changed; keep a complete picture."""
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            deep_merge(target[key], value)
        else:
            target[key] = value


# --- Minimal MQTT 3.1.1 client ------------------------------------------------------------------


class MqttError(Exception):
    pass


CONNACK_ERRORS = {
    1: "the printer refused the MQTT protocol version",
    2: "the printer refused the connection (client id)",
    3: "the printer's MQTT server is unavailable",
    4: "wrong access code",
    5: "not authorized (wrong access code, or the printer blocks third-party access)",
}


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


class MqttClient:
    """Just enough MQTT to read a Bambu printer's reports and ask for a full status."""

    def __init__(self, host, port, username, password, use_tls=True, timeout=10.0):
        self.host, self.port = host, port
        self.username, self.password = username, password
        self.use_tls, self.timeout = use_tls, timeout
        self.sock = None
        self._buffer = b""
        self._packet_id = 0

    def connect(self) -> None:
        raw = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self.sock = _insecure_tls_context().wrap_socket(raw) if self.use_tls else raw
        body = (
            _mqtt_str("MQTT") + bytes([4, 0xC2]) + struct.pack("!H", 60)
            + _mqtt_str("spoolman-" + secrets.token_hex(4))
            + _mqtt_str(self.username) + _mqtt_str(self.password)
        )
        self._send(_mqtt_packet(0x10, body))
        packet = self.read_packet(self.timeout)
        if packet is None or packet[0] != 2 or len(packet[2]) < 2:
            raise MqttError("the printer did not answer the MQTT login")
        if packet[2][1]:
            raise MqttError(CONNACK_ERRORS.get(packet[2][1], "connection refused (code %d)" % packet[2][1]))

    def subscribe(self, topic: str) -> None:
        self._packet_id = self._packet_id % 65535 + 1
        self._send(_mqtt_packet(0x82, struct.pack("!H", self._packet_id) + _mqtt_str(topic) + b"\x00"))

    def publish(self, topic: str, payload: bytes) -> None:
        self._send(_mqtt_packet(0x30, _mqtt_str(topic) + payload))

    def ping(self) -> None:
        self._send(b"\xc0\x00")

    def close(self) -> None:
        if self.sock is not None:
            try:
                self._send(b"\xe0\x00")
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def _send(self, data: bytes) -> None:
        self.sock.settimeout(self.timeout)
        self.sock.sendall(data)

    def read_packet(self, timeout: float):
        """Returns (type, flags, body), or None if nothing arrived in time."""
        deadline = time.monotonic() + timeout
        while True:
            packet = self._take_packet()
            if packet is not None:
                return packet
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            self.sock.settimeout(min(remaining, 1.0))
            try:
                data = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not data:
                raise ConnectionError("the printer closed the connection")
            self._buffer += data

    def read_message(self, timeout: float):
        """Returns (topic, payload) for the next published message, or None."""
        packet = self.read_packet(timeout)
        if packet is None:
            return None
        ptype, flags, body = packet
        if ptype == 3:  # PUBLISH
            topic_len = struct.unpack("!H", body[:2])[0]
            topic = body[2:2 + topic_len].decode("utf-8", "replace")
            pos, qos = 2 + topic_len, (flags >> 1) & 3
            if qos:
                packet_id = body[pos:pos + 2]
                pos += 2
                self._send(_mqtt_packet(0x40 if qos == 1 else 0x50, packet_id))
            return topic, body[pos:]
        if ptype == 6:  # PUBREL (QoS 2)
            self._send(_mqtt_packet(0x70, body[:2]))
        return "", b""

    def _take_packet(self):
        buf = self._buffer
        if len(buf) < 2:
            return None
        length, multiplier, pos = 0, 1, 1
        while True:
            if pos >= len(buf):
                return None
            byte = buf[pos]
            length += (byte & 0x7F) * multiplier
            multiplier *= 128
            pos += 1
            if not byte & 0x80:
                break
            if pos > 4:
                raise MqttError("invalid data from the printer")
        if len(buf) < pos + length:
            return None
        self._buffer = buf[pos + length:]
        return buf[0] >> 4, buf[0] & 0x0F, buf[pos:pos + length]


# --- Files on the printer (implicit FTPS) -----------------------------------------------------


class ImplicitFTPS(ftplib.FTP_TLS):
    """FTPS where the connection is encrypted from the start (port 990), as Bambu printers use.

    The printers also require the data connection to reuse the control connection's TLS session.
    """

    def __init__(self, context: ssl.SSLContext):
        super().__init__(context=context)
        self._sock = None

    @property
    def sock(self):
        return self._sock

    @sock.setter
    def sock(self, value):
        if value is not None and not isinstance(value, ssl.SSLSocket):
            value = self.context.wrap_socket(value)
        self._sock = value

    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        if self._prot_p:
            conn = self.context.wrap_socket(conn, session=self.sock.session)
        return conn, size


# --- Print files ----------------------------------------------------------------------------------


def read_slice_info(path_3mf: Path, plate: int | None) -> tuple:
    """Grams per filament from a .3mf print file: (plate number, [{id, type, color, grams}])."""
    try:
        archive = zipfile.ZipFile(path_3mf)
    except zipfile.BadZipFile:
        raise ValueError(BLOCKED_DOWNLOAD % Path(path_3mf).stat().st_size)
    with archive:
        try:
            xml = archive.read("Metadata/slice_info.config")
        except KeyError:
            raise ValueError("the print file has no slicing information (Metadata/slice_info.config)")
    plates = []
    for element in ET.fromstring(xml).iter("plate"):
        index = 0
        for meta in element.findall("metadata"):
            if meta.get("key") == "index":
                index = _int(meta.get("value"), 0)
        filaments = []
        for fil in element.findall("filament"):
            try:
                grams = float(fil.get("used_g") or 0)
            except ValueError:
                grams = 0.0
            if grams > 0:
                filaments.append({
                    "id": _int(fil.get("id"), len(filaments) + 1),
                    "type": fil.get("type") or "",
                    "color": (fil.get("color") or "")[:7],
                    "grams": grams,
                })
        plates.append((index, filaments))
    if not plates:
        raise ValueError("the print file lists no plates")
    for index, filaments in plates:
        if plate is not None and index == plate:
            return index, filaments
    with_filament = [p for p in plates if p[1]]
    return (with_filament or plates)[0]


def plate_number(*texts) -> int | None:
    for text in texts:
        match = re.search(r"plate_(\d+)", str(text or ""))
        if match:
            return int(match.group(1))
    return None


def print_file_candidates(url: str, gcode_file: str, name: str) -> list:
    """Where the print file may be on the printer's storage."""
    paths = []
    match = re.match(r"^(?:ftp|file)://(.*)$", url or "")
    if match:
        path = urllib.parse.unquote(match.group(1))
        for prefix in ("/mnt/sdcard", "/sdcard", "/media/usb0"):
            if path.startswith(prefix + "/"):
                path = path[len(prefix):]
        paths.append("/" + path.lstrip("/"))
    if gcode_file and gcode_file.lower().endswith(".3mf"):
        base = gcode_file.replace("\\", "/").rsplit("/", 1)[-1]
        paths += ["/" + gcode_file.lstrip("/"), "/" + base, "/cache/" + base]
    if name:
        for folder in ("/", "/cache/", "/model/"):
            for ext in (".gcode.3mf", ".3mf"):
                paths.append(folder + name + ext)
    return list(dict.fromkeys(paths))


# --- Spoolman ---------------------------------------------------------------------------------


class Spoolman:
    def __init__(self, url: str):
        self.api = url.rstrip("/") + "/api/v1"
        self._spools = None
        self._spools_time = 0.0

    def _request(self, method: str, path: str, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.api + path, data=data, method=method)
        request.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read() or b"null")

    def spools(self, max_age: float = 10.0) -> list:
        if self._spools is None or time.monotonic() - self._spools_time > max_age:
            self._spools = self._request("GET", "/spool") or []
            self._spools_time = time.monotonic()
        return self._spools

    def spools_at(self, printer: str, code: str) -> list:
        keys = location_keys(printer, code)
        found = [s for s in self.spools() if _norm(s.get("location")) in keys]
        # Several spools with the same location: use the one used most recently.
        return sorted(found, key=lambda s: (s.get("last_used") or "", s.get("id", 0)), reverse=True)

    def use(self, spool_id: int, grams: float) -> dict:
        return self._request("PUT", "/spool/%d/use" % spool_id, {"use_weight": round(grams, 3)})


def spool_label(spool: dict) -> str:
    fil = spool.get("filament") or {}
    vendor = (fil.get("vendor") or {}).get("name") or ""
    parts = [p for p in (vendor, fil.get("name") or fil.get("material") or "") if p]
    return "#%s %s" % (spool.get("id"), " ".join(parts) or "spool")


# --- One printer ------------------------------------------------------------------------------


class BambuPrinter:
    """Keeps a connection to one printer and an up-to-date copy of its status."""

    def __init__(self, name, host, serial, access_code, mqtt_port=8883, ftp_port=990, use_tls=True):
        self.name, self.host = name, host
        self.serial, self.access_code = serial, access_code
        self.mqtt_port, self.ftp_port, self.use_tls = mqtt_port, ftp_port, use_tls
        self.connected = False
        self.error = ""
        self.last_message = 0.0
        self._report: dict = {}
        # Copies of the status at every change of print or print state, so a print's end is never
        # missed even when the bridge falls behind (slow PC, slow Spoolman).
        self._changes: list = []
        self._last_change = None
        self._print_commands: list = []  # recent "project_file" commands (how a print was started)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    # The connection runs in its own thread so a slow download never delays reading reports.
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="bambu-" + self.name, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def snapshot(self) -> tuple:
        with self._lock:
            return json.loads(json.dumps(self._report)), list(self._print_commands)

    def take_reports(self) -> tuple:
        """The status at every change since the last call, then the current status, oldest first."""
        with self._lock:
            reports = self._changes + [json.loads(json.dumps(self._report))]
            self._changes = []
            return reports, list(self._print_commands)

    def _run(self) -> None:
        delay = 5
        while not self._stop.is_set():
            try:
                self._session()
                delay = 5
            except Exception as exc:  # keep retrying whatever goes wrong
                message = describe_connection_error(exc)
                if message != self.error:
                    log.warning("%s: %s", self.name, message)
                self.error = message
            if self.connected:
                log.info("%s: disconnected, reconnecting", self.name)
            self.connected = False
            self._stop.wait(delay)
            delay = min(delay * 2, 60)

    def _session(self) -> None:
        client = MqttClient(self.host, self.mqtt_port, "bblp", self.access_code, self.use_tls)
        try:
            client.connect()
            client.subscribe("device/%s/report" % self.serial)
            client.publish("device/%s/request" % self.serial, json.dumps(
                {"pushing": {"sequence_id": "0", "command": "pushall", "version": 1, "push_target": 1}}).encode())
            self.connected, self.error = True, ""
            log.info("%s: connected to %s", self.name, self.host)
            last_ping = last_data = time.monotonic()
            while not self._stop.is_set():
                message = client.read_message(1.0)
                now = time.monotonic()
                if message and message[1]:
                    last_data = now
                    self._handle(message[1])
                if now - last_ping > 30:
                    client.ping()
                    last_ping = now
                if now - last_data > NO_DATA_TIMEOUT:
                    raise ConnectionError("no status from the printer for %d seconds" % NO_DATA_TIMEOUT)
        finally:
            client.close()

    def _handle(self, payload: bytes) -> None:
        try:
            data = json.loads(payload.decode("utf-8", "replace"))
        except ValueError:
            return
        report = data.get("print") if isinstance(data, dict) else None
        if not isinstance(report, dict):
            return
        command = report.get("command")
        with self._lock:
            if command == "project_file":
                self._print_commands = (self._print_commands + [(time.time(), report)])[-5:]
            elif command in (None, "push_status"):
                previous = dict(self._report)
                deep_merge(self._report, report)
                self.last_message = time.time()
                change = (self._report.get("gcode_state"), job_key(self._report))
                if change != self._last_change:
                    if self._last_change is not None and previous.get("gcode_state"):
                        # Keep the status just before the change too, with the progress reached.
                        self._changes.append(json.loads(json.dumps(previous)))
                    self._changes = (self._changes + [json.loads(json.dumps(self._report))])[-200:]
                    self._last_change = change

    def download_print_file(self, candidates: list, name: str, dest: Path) -> str:
        """Downloads the first candidate that exists; returns its path on the printer."""
        ftp = ImplicitFTPS(_insecure_tls_context()) if self.use_tls else ftplib.FTP()
        ftp.connect(self.host, self.ftp_port, timeout=30)
        try:
            ftp.login("bblp", self.access_code)
            if self.use_tls:
                ftp.prot_p()
            for path in candidates:
                try:
                    self._retrieve(ftp, path, dest)
                    return path
                except ftplib.error_perm:
                    continue
            # Not where we expected: look for a .3mf file named like the print.
            wanted = _norm(name)
            for folder in ("/", "/cache", "/model"):
                try:
                    names = ftp.nlst(folder)
                except ftplib.error_perm:
                    continue
                for entry in names:
                    base = entry.replace("\\", "/").rsplit("/", 1)[-1]
                    if base.lower().endswith(".3mf") and wanted and _norm(base).startswith(wanted):
                        path = folder.rstrip("/") + "/" + base
                        self._retrieve(ftp, path, dest)
                        return path
            raise FileNotFoundError("print file for '%s' not found on the printer" % name)
        finally:
            try:
                ftp.quit()
            except Exception:
                ftp.close()

    @staticmethod
    def _retrieve(ftp, path: str, dest: Path) -> None:
        ftp.voidcmd("TYPE I")
        conn = ftp.transfercmd("RETR " + path)
        try:
            with open(dest, "wb") as out:
                while True:
                    try:
                        chunk = conn.recv(65536)
                    except ssl.SSLEOFError:
                        break
                    if not chunk:
                        break
                    out.write(chunk)
        finally:
            conn.close()  # no TLS goodbye: some printers never answer it
        ftp.voidresp()


def describe_connection_error(exc: Exception) -> str:
    if isinstance(exc, MqttError):
        return str(exc)
    if isinstance(exc, socket.timeout):
        return "no answer (is the printer on, and is the IP address right?)"
    if isinstance(exc, ConnectionRefusedError):
        return "connection refused (is LAN access enabled on the printer?)"
    if isinstance(exc, OSError) and getattr(exc, "winerror", None) in (10051, 10065):
        return "network unreachable (is the IP address right?)"
    return "%s: %s" % (type(exc).__name__, exc)


# --- The bridge -------------------------------------------------------------------------------


class Bridge:
    def __init__(self, printers: list, spoolman_url: str, data_dir: Path):
        self.printers = printers
        self.spoolman = Spoolman(spoolman_url)
        self.data_dir = Path(data_dir)
        self.state_file = self.data_dir / "bambu-bridge-state.json"
        self.status_file = self.data_dir / "bambu-status.json"
        self.jobs: dict = {}
        self._warned: set = set()
        self._last_status = 0.0
        self._stop = threading.Event()
        try:
            self.jobs = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.jobs = {}

    def start(self) -> None:
        for printer in self.printers:
            printer.start()
        threading.Thread(target=self.run, name="bambu-bridge", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        for printer in self.printers:
            printer.stop()

    def run(self) -> None:
        log.info("Bambu bridge started for %s, Spoolman at %s",
                 ", ".join("%s (%s)" % (p.name, p.host) for p in self.printers), self.spoolman.api)
        while not self._stop.wait(2.0):
            for printer in self.printers:
                try:
                    reports, commands = printer.take_reports()
                    for report in reports:
                        self.process(printer, report, commands)
                except Exception:
                    log.exception("%s: unexpected error", printer.name)
            if time.monotonic() - self._last_status > 5:
                self._last_status = time.monotonic()
                self.write_status()

    # -- state machine --

    def process(self, printer: BambuPrinter, report: dict, commands: list) -> None:
        state = str(report.get("gcode_state") or "").upper()
        if not state:
            return
        progress = max(0, min(100, _int(report.get("mc_percent"), 0)))
        key = job_key(report)
        job = self.jobs.get(printer.name)

        if state in ACTIVE_STATES:
            # A finished job means this is a new print, even of the same file.
            if job and (job["done"] or job["key"] != key):
                if not job["done"]:
                    log.warning("%s: did not see the end of '%s'; recording it up to %d%%",
                                printer.name, job["name"], job["progress"])
                    self.charge(printer, report, job, job["progress"], final=True)
                self.forget(printer, job)
                job = None
            if job is None:
                job = self.new_job(printer, report, commands, key, progress)
            if state != "PREPARE":
                # Right after a print starts the printer can still report the previous print's
                # progress; wait for it to change.
                if job.get("stale_progress") is not None and progress == job["stale_progress"] and progress > 0:
                    pass
                else:
                    job["stale_progress"] = None
                    job["progress"] = max(job["progress"], progress)
            if state == "RUNNING":
                self.charge(printer, report, job, job["progress"])
            else:
                self.ensure_filaments(printer, job)
        elif job and not job["done"]:
            if state == "FINISH" and job["key"] == key:
                end = 100
            elif state == "FAILED" and job["key"] == key:
                end = max(job["progress"], progress)
            else:  # back to idle, or a print we never saw ran in between
                end = job["progress"]
            self.charge(printer, report, job, end, final=True)
            job["done"] = True
            self.save()
            self.summarize(printer, job, state)
        elif job and job["done"] and any(f["pending"] >= 0.001 for f in job.get("filaments") or []):
            # Finished print with usage still to send (Spoolman was down, or no spool assigned yet).
            self.charge(printer, report, job, job["end_progress"], final=True)

    def new_job(self, printer, report, commands, key, progress) -> dict:
        name = str(report.get("subtask_name") or "")
        source = {}
        for received, command in reversed(commands):
            if time.time() - received < 1800 and (not name or command.get("subtask_name") in (name, None)):
                source = command
                break
        job = {
            "key": key,
            "name": name or str(report.get("gcode_file") or "print"),
            "gcode_file": str(report.get("gcode_file") or ""),
            "plate": plate_number(source.get("param"), report.get("gcode_file")),
            "url": str(source.get("url") or ""),
            "ams_mapping": source.get("ams_mapping"),
            "ams_mapping2": source.get("ams_mapping2"),
            "use_ams": source.get("use_ams"),
            "started": _now(),
            "progress": 0,
            "stale_progress": progress,
            "end_progress": 0,
            "done": False,
            "filaments": None,
            "fetch_attempts": 0,
            "next_fetch": 0.0,
        }
        self.jobs[printer.name] = job
        self.save()
        log.info("%s: print started: %s", printer.name, job["name"])
        return job

    def forget(self, printer, job) -> None:
        for fil in job.get("filaments") or []:
            if fil["pending"] >= 0.01:
                log.warning("%s: %.1f g of %s from '%s' (slot %s) was never recorded",
                            printer.name, fil["pending"], fil["type"], job["name"], fil.get("slot") or "?")
        self.jobs.pop(printer.name, None)
        self._warned = {w for w in self._warned if not w.startswith(printer.name + "|")}

    def ensure_filaments(self, printer, job, force=False) -> bool:
        if job["filaments"] is not None:
            return True
        if job["fetch_attempts"] >= 6 or (not force and time.time() < job["next_fetch"]):
            return False
        job["fetch_attempts"] += 1
        job["next_fetch"] = time.time() + 60 * job["fetch_attempts"]
        try:
            plate, filaments = self.fetch_slice_info(printer, job)
        except Exception as exc:
            level = logging.ERROR if job["fetch_attempts"] >= 6 else logging.WARNING
            log.log(level, "%s: could not read the print file for '%s' (attempt %d of 6): %s",
                    printer.name, job["name"], job["fetch_attempts"], exc)
            if job["fetch_attempts"] >= 6:
                log.error("%s: filament use of '%s' can't be recorded", printer.name, job["name"])
            self.save()
            return False
        job["plate"] = plate
        job["filaments"] = [dict(f, slot=None, slot_how="", charged=0.0, pending=0.0, recorded=0.0, spool=None)
                            for f in filaments]
        log.info("%s: '%s' plate %s uses %s", printer.name, job["name"], plate,
                 ", ".join("%.1f g %s %s" % (f["grams"], f["type"], f["color"]) for f in filaments) or "no filament")
        self.save()
        return True

    def fetch_slice_info(self, printer, job) -> tuple:
        temp = self.data_dir / ("bambu-download-%s.3mf" % _norm(printer.name))
        try:
            if job["url"].startswith(("http://", "https://")):
                try:  # started from Bambu Studio / Handy via the cloud: the file is still online
                    urllib.request.urlretrieve(job["url"], str(temp))
                    return read_slice_info(temp, job["plate"])
                except Exception as exc:
                    log.info("%s: cloud download failed (%s), trying the printer", printer.name, exc)
            candidates = print_file_candidates(job["url"], job["gcode_file"], job["name"])
            found = printer.download_print_file(candidates, job["name"], temp)
            log.info("%s: read %s from the printer", printer.name, found)
            return read_slice_info(temp, job["plate"])
        finally:
            try:
                temp.unlink()
            except OSError:
                pass

    def resolve_slots(self, printer, report, job) -> None:
        filaments = [f for f in job["filaments"] if not f["slot"]]
        if not filaments:
            return
        slots = slots_from_report(report)
        for fil in filaments:
            index = fil["id"] - 1
            mapping2, mapping = job.get("ams_mapping2"), job.get("ams_mapping")
            code = None
            if isinstance(mapping2, list) and 0 <= index < len(mapping2):
                code = mapping2_code(mapping2[index])
            if code is None and isinstance(mapping, list) and 0 <= index < len(mapping):
                code = tray_number_code(_int(mapping[index]))
            if code:
                fil["slot"], fil["slot_how"] = code, "from the print job"
                continue
            if job.get("use_ams") is False:
                fil["slot"], fil["slot_how"] = "Ext", "print job doesn't use the AMS"
                continue
            if len(job["filaments"]) == 1:
                tray_now = _int((report.get("ams") or {}).get("tray_now"))
                if tray_now >= 0 and tray_now != NOTHING_LOADED:
                    fil["slot"], fil["slot_how"] = tray_number_code(tray_now), "the slot that is printing"
                    continue
            matches = [s["code"] for s in slots
                       if s["type"].upper() == fil["type"].upper() and s["color"].upper() == fil["color"].upper()[:7]]
            if matches:
                fil["slot"], fil["slot_how"] = matches[0], "matched by material and colour"
            elif not any(not s["code"].startswith("Ext") for s in slots):
                fil["slot"], fil["slot_how"] = "Ext", "no AMS"
        for fil in filaments:
            if fil["slot"]:
                log.info("%s: %s %s -> slot %s (%s)", printer.name, fil["type"], fil["color"], fil["slot"], fil["slot_how"])

    def charge(self, printer, report, job, progress, final=False) -> None:
        if final:
            job["end_progress"] = progress
        if not self.ensure_filaments(printer, job, force=final):
            return
        self.resolve_slots(printer, report, job)
        changed = False
        for fil in job["filaments"]:
            target = fil["grams"] * progress / 100.0
            if target > fil["charged"]:
                fil["pending"] += target - fil["charged"]
                fil["charged"] = target
                changed = True
            if fil["pending"] < (0.001 if final else LIVE_UPDATE_GRAMS):
                continue
            if not fil["slot"]:
                self.warn_once(printer, job, "slot", fil,
                               "%s: don't know which slot %s %s is printed from; its usage can't be recorded",
                               printer.name, fil["type"], fil["color"])
                continue
            try:
                spools = self.spoolman.spools_at(printer.name, fil["slot"])
            except Exception as exc:
                self.warn_once(printer, job, "spoolman", None,
                               "%s: could not reach Spoolman (%s), will retry", printer.name, exc)
                break
            if not spools:
                self.warn_once(printer, job, "nospool", fil,
                               "%s: no spool in Spoolman has the location '%s %s'. Set it on the spool in slot %s "
                               "and the usage will be recorded.", printer.name, printer.name, fil["slot"], fil["slot"])
                continue
            spool = spools[0]
            try:
                self.spoolman.use(spool["id"], fil["pending"])
            except Exception as exc:
                self.warn_once(printer, job, "spoolman", None,
                               "%s: could not reach Spoolman (%s), will retry", printer.name, exc)
                break
            log.info("%s: recorded %.2f g on spool %s (slot %s)", printer.name, fil["pending"], spool_label(spool), fil["slot"])
            fil["recorded"] += fil["pending"]
            fil["pending"] = 0.0
            fil["spool"] = spool_label(spool)
            changed = True
        if changed:
            self.save()

    def summarize(self, printer, job, state) -> None:
        how = {"FINISH": "finished", "FAILED": "was cancelled or stopped"}.get(state, "ended")
        parts = []
        for fil in job.get("filaments") or []:
            text = "%.1f g %s on %s" % (fil["recorded"], fil["type"], fil["spool"] or ("slot " + str(fil["slot"])))
            if fil["pending"] >= 0.01:
                text += " (%.1f g still to record)" % fil["pending"]
            parts.append(text)
        log.info("%s: '%s' %s at %d%%: %s", printer.name, job["name"], how, job["end_progress"],
                 "; ".join(parts) or "usage unknown")

    def warn_once(self, printer, job, kind, fil, message, *args) -> None:
        key = "%s|%s|%s|%s" % (printer.name, job["key"], kind, fil["id"] if fil else "")
        if key not in self._warned:
            self._warned.add(key)
            log.warning(message, *args)

    # -- files --

    def save(self) -> None:
        temp = self.state_file.with_suffix(".tmp")
        temp.write_text(json.dumps(self.jobs, indent=1), encoding="utf-8")
        os.replace(str(temp), str(self.state_file))

    def write_status(self) -> None:
        try:
            spools = self.spoolman.spools(max_age=30)
        except Exception:
            spools = None
        printers = []
        for printer in self.printers:
            report, _ = printer.snapshot()
            slots = slots_from_report(report)
            for slot in slots:
                slot["location"] = "%s %s" % (printer.name, slot["code"])
                if spools is not None:
                    keys = location_keys(printer.name, slot["code"])
                    match = [s for s in spools if _norm(s.get("location")) in keys]
                    slot["spool"] = spool_label(match[0]) if match else None
            job = self.jobs.get(printer.name) or {}
            printers.append({
                "name": printer.name,
                "host": printer.host,
                "connected": printer.connected,
                "error": printer.error,
                "state": report.get("gcode_state") or "",
                "progress": _int(report.get("mc_percent"), 0),
                "print": report.get("subtask_name") or "",
                "last_status": datetime.fromtimestamp(printer.last_message).isoformat(timespec="seconds")
                if printer.last_message else "",
                "slots": slots,
                "last_job": {
                    "name": job.get("name"),
                    "done": job.get("done"),
                    "filaments": [{k: f.get(k) for k in ("type", "color", "grams", "slot", "spool", "recorded", "pending")}
                                  for f in job.get("filaments") or []],
                } if job else None,
            })
        status = {"updated": _now(), "spoolman_reachable": spools is not None, "printers": printers}
        temp = self.status_file.with_suffix(".tmp")
        try:
            temp.write_text(json.dumps(status, indent=1), encoding="utf-8")
            os.replace(str(temp), str(self.status_file))
        except OSError as exc:
            log.debug("could not write %s: %s", self.status_file, exc)


# --- Settings ---------------------------------------------------------------------------------


def load_printers(config_file: Path) -> list:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(str(config_file), encoding="utf-8-sig")
    except configparser.Error as exc:
        log.error("Can't read %s: %s", config_file, exc)
        return []
    printers = []
    for name in parser.sections():
        section = parser[name]
        if section.get("enabled", "yes").strip().lower() in ("no", "false", "0", "off"):
            continue
        host = (section.get("ip") or section.get("host") or "").strip()
        serial = (section.get("serial") or "").strip().upper()
        code = (section.get("access_code") or "").strip()
        missing = [k for k, v in (("ip", host), ("serial", serial), ("access_code", code)) if not v]
        if missing:
            log.error("Printer [%s] in %s is missing: %s", name, config_file, ", ".join(missing))
            continue
        use_tls = section.get("tls", "yes").strip().lower() not in ("no", "false", "0", "off")
        printers.append(BambuPrinter(name.strip(), host, serial, code,
                                     mqtt_port=_int(section.get("mqtt_port"), 8883),
                                     ftp_port=_int(section.get("ftp_port"), 990),
                                     use_tls=use_tls))
    return printers


def setup_logging(log_dir: Path | None, console: bool = False) -> None:
    log.setLevel(logging.INFO)
    log.propagate = False
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    if log_dir is not None:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            str(Path(log_dir) / "bambu-bridge.log"), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(formatter)
        log.addHandler(handler)
    if console:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(formatter)
        log.addHandler(stream)


def start_in_background(config_file: Path, spoolman_url: str, data_dir: Path, log_dir: Path):
    """Called by launcher.py. Returns the running Bridge, or None when no printers are set up."""
    setup_logging(log_dir)
    status_file = Path(data_dir) / "bambu-status.json"
    printers = load_printers(Path(config_file)) if Path(config_file).exists() else []
    if not printers:
        try:
            status_file.unlink()
        except OSError:
            pass
        return None
    bridge = Bridge(printers, spoolman_url, data_dir)
    bridge.start()
    return bridge


# --- Command line -----------------------------------------------------------------------------


def test_printer(printer: BambuPrinter, spoolman: Spoolman | None, save_dir: Path) -> bool:
    print("\n=== %s (%s, serial %s) ===" % (printer.name, printer.host, printer.serial))
    client = MqttClient(printer.host, printer.mqtt_port, "bblp", printer.access_code, printer.use_tls)
    try:
        client.connect()
    except Exception as exc:
        print("  [FAIL] Status connection (MQTT, port %d): %s" % (printer.mqtt_port, describe_connection_error(exc)))
        print("         Check the IP address and access code on the printer's screen, and that this PC")
        print("         is on the same network. If it still fails, turn on 'LAN Only' mode and")
        print("         'Developer Mode' in the printer's network settings.")
        return False
    print("  [ OK ] Status connection (MQTT)")
    try:
        client.subscribe("device/%s/report" % printer.serial)
        client.publish("device/%s/request" % printer.serial, json.dumps(
            {"pushing": {"sequence_id": "0", "command": "pushall", "version": 1, "push_target": 1}}).encode())
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and "gcode_state" not in printer._report:
            message = client.read_message(1.0)
            if message and message[1]:
                printer._handle(message[1])
    except Exception as exc:
        print("  [FAIL] Reading status: %s" % describe_connection_error(exc))
        return False
    finally:
        client.close()
    report = printer._report
    if "gcode_state" not in report:
        print("  [FAIL] Connected, but the printer sent no status. Check the serial number: it must be")
        print("         the printer's serial (Settings > Device on the printer), not the AMS serial.")
        return False
    print("  [ OK ] Status received: %s, %s%%, print: %s" % (
        report.get("gcode_state"), report.get("mc_percent", "?"), report.get("subtask_name") or "-"))
    save_dir.mkdir(parents=True, exist_ok=True)
    saved = save_dir / ("bambu-report-%s.json" % _norm(printer.name))
    saved.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("         Full status saved to %s" % saved)

    spools = None
    if spoolman is not None:
        try:
            spools = spoolman.spools()
        except Exception as exc:
            print("  [WARN] Could not reach Spoolman at %s: %s" % (spoolman.api, exc))
    slots = slots_from_report(report)
    print("\n  Slot   Loaded                      Spool location to use       Spool in Spoolman")
    print("  -----  --------------------------  --------------------------  -----------------")
    for slot in slots:
        loaded = " ".join(p for p in (slot["type"], slot["color"], slot["name"]) if p) or "(empty)"
        spool = ""
        if spools is not None:
            keys = location_keys(printer.name, slot["code"])
            match = [s for s in spools if _norm(s.get("location")) in keys]
            spool = spool_label(match[0]) if match else "- none -"
        print("  %-5s  %-26s  %-26s  %s" % (slot["code"], loaded[:26], "%s %s" % (printer.name, slot["code"]), spool))
    if not slots:
        print("  (the printer reported no AMS or external spool)")

    try:
        ftp = ImplicitFTPS(_insecure_tls_context()) if printer.use_tls else ftplib.FTP()
        ftp.connect(printer.host, printer.ftp_port, timeout=20)
        ftp.login("bblp", printer.access_code)
        if printer.use_tls:
            ftp.prot_p()
        print_files = []
        for folder in ("/", "/cache"):
            try:
                print_files += [folder.rstrip("/") + "/" + n.replace("\\", "/").rsplit("/", 1)[-1]
                                for n in ftp.nlst(folder) if n.lower().endswith(".3mf")]
            except ftplib.error_perm:
                pass
        print("\n  [ OK ] File access (FTPS, port %d): %d print files found" % (printer.ftp_port, len(print_files)))
        if print_files:
            # Download one for real: antivirus software can block these files even when the connection works.
            sample = save_dir / "bambu-test-download.3mf"
            try:
                printer._retrieve(ftp, print_files[0], sample)
                plate, filaments = read_slice_info(sample, None)
                print("  [ OK ] Read a print file (%s): plate %d uses %s" % (
                    print_files[0], plate, ", ".join("%.1f g %s" % (f["grams"], f["type"]) for f in filaments) or "-"))
            except Exception as exc:
                print("  [FAIL] Reading %s: %s" % (print_files[0], exc))
                return False
            finally:
                try:
                    sample.unlink()
                except OSError:
                    pass
        else:
            print("         (No print files on the printer yet, so reading one couldn't be tested.)")
        try:
            ftp.quit()
        except Exception:
            ftp.close()
    except Exception as exc:
        print("\n  [FAIL] File access (FTPS, port %d): %s" % (printer.ftp_port, describe_connection_error(exc)))
        print("         The bridge needs this to read how much filament a print uses. Make sure a")
        print("         storage card is inserted (P1/A1), and try 'LAN Only' + 'Developer Mode'.")
        return False
    return True


def default_spoolman_url() -> str:
    port = "7912"
    try:
        for line in (DATA_ROOT / "spoolman.env").read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("SPOOLMAN_PORT") and "=" in line:
                port = line.split("=", 1)[1].strip() or port
    except OSError:
        pass
    return "http://127.0.0.1:%s" % port


def main() -> int:
    parser = argparse.ArgumentParser(description="Record Bambu Lab filament use in Spoolman.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="printer settings (default: %(default)s)")
    parser.add_argument("--spoolman", default=None, help="Spoolman address (default: this PC)")
    parser.add_argument("--test", action="store_true", help="check the connection to each printer and exit")
    args = parser.parse_args()
    spoolman_url = args.spoolman or default_spoolman_url()

    if not args.config.exists():
        print("No printer settings found at %s" % args.config)
        return 2
    setup_logging(None, console=True)
    printers = load_printers(args.config)
    if not printers:
        print("No Bambu Lab printers are set up in %s" % args.config)
        return 2

    if args.test:
        print("Testing %d Bambu Lab printer(s). Spoolman: %s" % (len(printers), spoolman_url))
        save_dir = DATA_ROOT / "logs" if (DATA_ROOT / "logs").exists() else Path.cwd()
        results = [test_printer(p, Spoolman(spoolman_url), save_dir) for p in printers]
        print("\nRESULT: %s" % ("all printers OK" if all(results) else "%d of %d printers have problems"
                                % (results.count(False), len(results))))
        return 0 if all(results) else 1

    data_dir = DATA_ROOT / "data" if (DATA_ROOT / "data").exists() else Path.cwd()
    bridge = Bridge(printers, spoolman_url, data_dir)
    bridge.start()
    print("Running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        bridge.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
