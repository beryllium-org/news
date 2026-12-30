"""Read-only, best-effort health reporting for local storage arrays."""

import json
from pathlib import Path
import re
import shutil
import subprocess

MDSTAT = Path("/proc/mdstat")
BLOCK_SYSFS = Path("/sys/block")
BTRFS_SYSFS = Path("/sys/fs/btrfs")
TIMEOUT = 5


def _entry(state, *reasons):
    return {"state": state, "reasons": list(reasons)}


def _read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return None


def _children(path):
    try:
        return list(path.iterdir())
    except OSError:
        return []


def _command(argv):
    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
        return result.stdout if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _md_report():
    report = {}
    text = _read(MDSTAT)
    if text is None:
        return report
    sections = re.split(r"(?m)^(?=md\S+\s*:)", text)
    for section in sections:
        match = re.match(r"(md\S+)\s*:\s*(.*)", section)
        if not match:
            continue
        name, description = match.groups()
        reasons = []
        degraded = _read(BLOCK_SYSFS / name / "md" / "degraded")
        if degraded is not None:
            try:
                count = int(degraded)
                if count > 0:
                    reasons.append(f"{count} degraded member(s)")
            except ValueError:
                degraded = None
        if re.search(r"\(F\)", section):
            reasons.append("failed member reported by mdstat")
        if re.search(r"\[[U_]*_[U_]*\]", section):
            reasons.append("missing member reported by mdstat")
        if "inactive" in description.split():
            reasons.append("array is inactive")
        if reasons:
            report["md:" + name] = _entry("CRIT", *reasons)
        elif degraded is None:
            report["md:" + name] = _entry("UNKNOWN", "degraded count unavailable")
        else:
            report["md:" + name] = _entry("OK")
    return report


def _btrfs_report():
    report = {}
    for filesystem in _children(BTRFS_SYSFS):
        for device in _children(filesystem / "devinfo"):
            label = f"btrfs:{filesystem.name}:{device.name}"
            if _read(device / "missing") == "1":
                report[label] = _entry("CRIT", "Btrfs member is missing")
                continue
            stats = device / "error_stats"
            counters = {}
            if stats.is_dir():
                for item in _children(stats):
                    value = _read(item)
                    try:
                        counters[item.name] = int(value)
                    except (ValueError, TypeError):
                        pass
            else:
                text = _read(stats)
                if text:
                    values = text.split()
                    if len(values) == 5 and all(value.isdigit() for value in values):
                        counters = dict(
                            zip(
                                (
                                    "write_errs",
                                    "read_errs",
                                    "flush_errs",
                                    "corruption_errs",
                                    "generation_errs",
                                ),
                                map(int, values),
                            )
                        )
                    for line in text.splitlines():
                        match = re.match(r"\s*([\w_]+)\s*[:\s]\s*(\d+)\s*$", line)
                        if match:
                            counters[match.group(1)] = int(match.group(2))
            if not counters:
                report[label] = _entry("UNKNOWN", "device error counters unavailable")
                continue
            reasons = [
                f"{name}: {count}"
                for name, count in sorted(counters.items())
                if count > 0
            ]
            report[label] = _entry("WARN" if reasons else "OK", *reasons)
    return report


def _storcli_report():
    executable = shutil.which("storcli") or shutil.which("storcli64")
    if not executable:
        return {}
    failure = {
        "megaraid": _entry("UNKNOWN", "Cannot read MegaRAID virtual drive status")
    }
    output = _command([executable, "/call", "show", "J"])
    if output is None:
        return failure
    try:
        data = json.loads(output)
    except (ValueError, TypeError):
        return failure
    report = {}
    if not isinstance(data, dict) or not isinstance(data.get("Controllers"), list):
        return failure
    for controller in data["Controllers"]:
        if not isinstance(controller, dict) or "Command Status" not in controller:
            report.update(failure)
            continue
        status = controller.get("Command Status") or {}
        response = controller.get("Response Data") or {}
        if not isinstance(status, dict) or not isinstance(response, dict) or not status:
            report.update(failure)
            continue
        number = status.get("Controller", "?")
        if status.get("Status", "Success") != "Success":
            report[f"megaraid:{number}"] = _entry("UNKNOWN", "Controller query failed")
            continue
        drives = response.get("VD LIST")
        if drives is None and str(response.get("Virtual Drives")) == "0":
            continue
        if not isinstance(drives, list):
            report[f"megaraid:{number}"] = _entry(
                "UNKNOWN", "Virtual drive list unavailable"
            )
            continue
        for drive in drives:
            if not isinstance(drive, dict) or "DG/VD" not in drive:
                report[f"megaraid:{number}"] = _entry(
                    "UNKNOWN", "Malformed virtual drive entry"
                )
                continue
            state = str(drive.get("State", "")).strip()
            normalized = state.lower()
            if normalized in ("optl", "optimal"):
                entry = _entry("OK")
            elif normalized in (
                "dgrd",
                "degraded",
                "offln",
                "offline",
                "pdgd",
                "partially degraded",
            ):
                entry = _entry("CRIT", f"virtual drive state: {state}")
            else:
                entry = _entry(
                    "UNKNOWN", f'virtual drive state: {state or "unavailable"}'
                )
            report[f'megaraid:{number}:{drive["DG/VD"]}'] = entry
    return report


def _zfs_report():
    executable = shutil.which("zpool")
    if not executable:
        return {}
    output = _command([executable, "list", "-H", "-o", "name,health"])
    if output is None:
        return {"zfs": _entry("UNKNOWN", "Cannot read ZFS pool health")}
    report = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) != 2:
            if parts:
                report["zfs"] = _entry("UNKNOWN", "Malformed ZFS pool status")
            continue
        name, health = parts
        state = health.upper()
        if state == "ONLINE":
            entry = _entry("OK")
        elif state in ("DEGRADED", "FAULTED", "OFFLINE", "UNAVAIL", "REMOVED"):
            entry = _entry("CRIT", f"pool health: {health}")
        else:
            entry = _entry("UNKNOWN", f"pool health: {health}")
        report["zfs:" + name] = entry
    return report


def array_report():
    """Return independently collected array health entries keyed by stable labels."""
    report = {}
    for collector in (_md_report, _storcli_report, _btrfs_report, _zfs_report):
        try:
            report.update(collector())
        except (OSError, ValueError, TypeError):
            # A broken source must not prevent other array types from reporting.
            continue
    return report
