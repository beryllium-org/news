"""Pure interpretation of smartctl JSON and its exit status."""

_ATTRIBUTES = {
    5: ({"reallocated_sector_ct", "reallocated_sector_count"}, "WARN"),
    10: ({"spin_retry_count", "spin_retry_ct"}, "WARN"),
    184: ({"end-to-end_error", "end_to_end_error"}, "CRIT"),
    187: ({"reported_uncorrect", "reported_uncorrectable_errors"}, "WARN"),
    197: ({"current_pending_sector", "current_pending_sector_count"}, "WARN"),
    198: ({"offline_uncorrectable", "offline_uncorrectable_sector_ct"}, "CRIT"),
    199: ({"udma_crc_error_count", "ultradma_crc_error_count"}, "WARN"),
}
_RANK = {"OK": 0, "UNKNOWN": 1, "WARN": 2, "CRIT": 3}


def _number(value):
    # JSON booleans are not measurements.
    return (
        value
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        else None
    )


def _dict(value):
    return value if isinstance(value, dict) else {}


def assess(data, returncode, device_type, previous):
    """Return (entry, counters) without performing I/O or changing inputs.

    Previous counters are from the same drive, normally keyed by serial by the caller.
    SCT temperature limits can be included in the smartctl JSON when supported.
    """
    entry = {"state": "OK", "reasons": []}
    counters = {}
    previous = _dict(previous)

    def finding(state, reason):
        entry["reasons"].append(reason)
        if _RANK[state] > _RANK[entry["state"]]:
            entry["state"] = state

    if not isinstance(data, dict):
        data = {}
        finding("UNKNOWN", "Unable to read or parse smartctl JSON")
    for key, target in (("model_name", "model"), ("serial_number", "serial")):
        if isinstance(data.get(key), str) and data[key]:
            entry[target] = data[key]

    if (
        not isinstance(returncode, int)
        or isinstance(returncode, bool)
        or returncode < 0
    ):
        finding("UNKNOWN", "smartctl execution failed")
    else:
        if returncode & 3:
            finding("UNKNOWN", "smartctl command or device open failed")
        if returncode & 4 and "megaraid" not in str(device_type).lower():
            finding("UNKNOWN", "smartctl could not read device data")
        if returncode & 0xF8:
            finding("CRIT", "smartctl reports a SMART health or error condition")

    status = _dict(data.get("smart_status")).get("passed")
    if status is False:
        finding("CRIT", "SMART overall health check failed")
    elif status is not True:
        finding("UNKNOWN", "SMART overall health status unavailable")

    table = _dict(data.get("ata_smart_attributes")).get("table")
    if isinstance(table, list):
        for attribute in table:
            attribute = _dict(attribute)
            ident = attribute.get("id")
            if not isinstance(ident, int) or ident not in _ATTRIBUTES:
                continue
            name = attribute.get("name")
            names, severity = _ATTRIBUTES[ident]
            if not isinstance(name, str) or name.lower() not in names:
                continue
            value = _number(_dict(attribute.get("raw")).get("value"))
            if value is None or value < 0:
                continue
            key = "ata_%d" % ident
            counters[key] = value
            old = _number(previous.get(key))
            increased = old is not None and value > old
            if ident == 199:
                if increased:
                    finding(
                        "WARN",
                        "%s increased from %s to %s; check the data cable and connections"
                        % (name, old, value),
                    )
            elif value > 0:
                finding(
                    "CRIT" if increased else severity,
                    "%s is %s%s" % (name, value, " (increased)" if increased else ""),
                )

    nvme = _dict(data.get("nvme_smart_health_information_log"))
    warning = _number(nvme.get("critical_warning"))
    if warning is not None and warning != 0:
        finding("CRIT", "NVMe critical warning: %s" % warning)
    used = _number(nvme.get("percentage_used"))
    if used is not None and used >= 80:
        finding("CRIT" if used >= 100 else "WARN", "NVMe endurance used: %s%%" % used)
    spare = _number(nvme.get("available_spare"))
    threshold = _number(nvme.get("available_spare_threshold"))
    if spare is not None and threshold is not None and spare < threshold:
        finding(
            "CRIT",
            "NVMe available spare %s%% is below threshold %s%%" % (spare, threshold),
        )
    errors = _number(nvme.get("media_errors"))
    if errors is not None and errors >= 0:
        counters["nvme_media_errors"] = errors
        old = _number(previous.get("nvme_media_errors"))
        if errors > 0:
            increased = old is not None and errors > old
            finding(
                "CRIT" if increased else "WARN",
                "NVMe media errors: %s%s"
                % (errors, " (increased)" if increased else ""),
            )

    temp = _dict(data.get("temperature"))
    sct = _dict(_dict(data.get("ata_sct_status")).get("temperature"))
    limits = _dict(data.get("nvme_composite_temperature_threshold"))
    current = _number(temp.get("current"))
    if current is None:
        current = _number(sct.get("current", nvme.get("temperature")))
    trip = _number(temp.get("critical_limit_max", limits.get("critical")))
    if trip is None:
        trip = _number(temp.get("drive_trip", sct.get("limit_max")))
    op_max = _number(
        temp.get("op_limit_max", limits.get("warning", sct.get("op_limit_max")))
    )
    if current is not None:
        # Prefer manufacturer limits; a trip point is critical and warn 5 C below.
        critical = trip if trip is not None and trip > 0 else None
        warning = op_max if op_max is not None and op_max > 0 else None
        if critical is None and warning is not None:
            critical = warning + 10
        if critical is None:
            critical = 85 if nvme or device_type == "nvme" else 60
        if warning is None or warning >= critical:
            warning = critical - 5 if trip is not None and trip > 0 else critical - 10
        if current >= critical:
            finding(
                "CRIT",
                "Temperature %s C reached critical limit %s C" % (current, critical),
            )
        elif current >= warning:
            finding(
                "WARN",
                "Temperature %s C reached warning limit %s C" % (current, warning),
            )

    return entry, counters
