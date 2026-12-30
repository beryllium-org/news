"""Local disk monitoring, independent of package checks and network availability."""

import json
import os
import subprocess
from pathlib import Path
from time import sleep, time

from smart_metrics import assess
from storage_arrays import array_report

HISTORY = Path("/var/lib/beryllium-news/drives.json")
REPORT = Path("/run/beryllium-news/health.json")
DAY = 86400
READ_ERRORS = (
    OSError,
    subprocess.SubprocessError,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
)


def unknown(reason):
    return {"state": "UNKNOWN", "reasons": [reason]}


def publish(path, payload, mode):
    # Both parent directories are owned by the service, never writable by users.
    path.parent.mkdir(mode=0o700 if mode == 0o600 else 0o755, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as stream:
        os.fchmod(stream.fileno(), mode)
        json.dump(payload, stream)
    tmp.replace(path)


def scan():
    raw = subprocess.check_output(["smartctl", "--scan-open", "-j"], timeout=90)
    devices = json.loads(raw).get("devices", [])
    if not isinstance(devices, list):
        raise ValueError("Invalid SMART inventory")
    return devices


def read_device(path, kind, standby):
    args = ["smartctl", "-j", "-i", "-H", "-A"]
    if kind.startswith("nvme"):
        args.append("-c")  # Controller warning and critical temperatures.
    if standby and kind in ("ata", "sat"):
        args.extend(["-n", "standby,200"])
    if kind:
        args.extend(["-d", kind])
    proc = subprocess.run([*args, path], capture_output=True, timeout=20)
    data = json.loads(proc.stdout)
    if "ata_smart_attributes" in data and kind and not proc.returncode & 3:
        # Optional SCT failures must not invalidate an otherwise good SMART read.
        try:
            raw = subprocess.check_output(
                ["smartctl", "-j", "-l", "scttempsts", "-d", kind, path], timeout=10
            )
            data.setdefault("temperature", {}).update(
                json.loads(raw).get("temperature", {})
            )
        except READ_ERRORS:
            pass
    return data, proc.returncode


def smart_report(history, now):
    try:
        devices = scan()
    except READ_ERRORS:
        return {"SMART": unknown("Drive scan failed; inventory unchanged.")}

    report = {}
    seen = set()
    by_label = {row["label"]: key for key, row in history.items()}
    for device in devices:
        if (
            not isinstance(device, dict)
            or not isinstance(device.get("name"), str)
            or not isinstance(device.get("type", ""), str)
        ):
            report["SMART"] = unknown("Invalid device in SMART inventory.")
            continue
        path = device["name"]
        kind = device.get("type") or ""
        label = (
            f"{path} {kind}"
            if path.startswith("/dev/bus/") or "megaraid," in kind
            else path
        )
        previous_key = by_label.get(label)
        previous = history.get(previous_key, {})
        try:
            if device.get("open_error"):
                raise OSError("Device open failed")
            standby = bool(previous) and 0 <= now - previous["seen"] < DAY
            data, code = read_device(path, kind, standby)
            if (
                standby
                and code == 200
                and kind in ("ata", "sat")
                and "smart_status" not in data
            ):
                report[label] = previous.get("entry") or unknown("Drive in standby.")
                seen.add(previous_key)
                continue
            serial = str(data.get("serial_number") or "").strip()
            key = f"serial:{serial}" if serial else f"path:{label}"
            if key in seen:
                # USB bridges can expose the same placeholder serial for several disks.
                key = f"path:{label}"
            old = history.get(key, {})
            baseline = old.get("baseline", {})
            if now - old.get("since", 0) >= DAY:
                baseline = old.get("counters", {})
            entry, counters = assess(data, code, kind, baseline if serial else {})
        except READ_ERRORS:
            entry = unknown("SMART query failed or returned unreadable data.")
            serial = ""
        report[label] = entry
        if not serial and previous_key and entry["state"] == "UNKNOWN":
            seen.add(previous_key)
            for field in ("serial", "model"):
                if previous.get("entry", {}).get(field):
                    entry[field] = previous["entry"][field]
            continue
        if entry["state"] == "UNKNOWN" and not serial:
            continue
        seen.add(key)
        if serial and key.startswith("serial:"):
            history.pop(f"path:{label}", None)
        since = old.get("since", now)
        if now - since >= DAY or now < since:
            since = now
        history[key] = {
            "label": label,
            "seen": now,
            "entry": entry,
            "since": since,
            "baseline": {**counters, **baseline},
            "counters": {**old.get("counters", {}), **counters},
        }

    for key, old in list(history.items()):
        if key in seen:
            continue
        if now - old["seen"] > 30 * DAY:
            del history[key]
            continue
        label = old["label"]
        missing = unknown(
            f"Previously monitored drive not detected (last seen at {label})."
        )
        for field in ("serial", "model"):
            if old.get("entry", {}).get(field):
                missing[field] = old["entry"][field]
        report[f"Missing {key}"] = missing
    return report


def load_history():
    try:
        history = json.loads(HISTORY.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(history, dict):
        raise ValueError("Expected drive history object")
    for row in history.values():
        if not isinstance(row.get("label"), str) or not isinstance(
            row.get("seen"), (int, float)
        ):
            raise ValueError("Invalid drive history")
    return history


def monitor(emmc_report):
    while True:
        report = {}
        now = int(time())
        try:
            history = load_history()
        except READ_ERRORS as exc:
            print(f"Disk history unavailable: {exc}")
            report["History"] = unknown("Cannot read previous disk counters.")
            history = {}
        try:
            report.update(smart_report(history, now))
            if "History" not in report:
                publish(HISTORY, history, 0o600)
        except Exception as exc:
            print(f"SMART monitoring error: {exc}")
            report["SMART"] = unknown(
                "Could not complete SMART monitoring or save history."
            )
        for name, check in [("eMMC", emmc_report), ("Storage arrays", array_report)]:
            try:
                report.update(check())
            except Exception as exc:
                print(f"{name} monitoring error: {exc}")
                report[name] = unknown("Monitoring unavailable.")
        try:
            publish(REPORT, {"timestamp": now, "smart": report}, 0o644)
        except OSError as exc:
            print(f"Cannot publish disk health: {exc}")
        sleep(1800)
