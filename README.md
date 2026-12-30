# Beryllium News
Beryllium OS News and system information utility

Displays system information, available updates *(including -git packages)* and news pushed to this repository by the Beryllium OS team.<br />
<br />
Update info can be disabled by creating `~/.hush_updates`.<br />
News messages can be disabled by creating `~/.hush_news`.<br />
The whole package can be disabled by creating `~/.hush_login`, or by simply removing it.

## Disk health

The Linux service checks local disks and arrays on startup and every 30 minutes after each scan, even offline. eMMC lifetime is checked daily. `~/.hush_smart` hides the alerts, not the checks. The monitor does not repair disks, reset counters or start self-tests. Discovery and queries can wake some drives.

- **UNKNOWN:** unavailable SMART readings and disconnected drives are silent. Unavailable array checks still appear at login. Stale reports only show previously reported alerts.
- **WARN:** investigate the listed cause. Rising interface CRC errors suggest checking the cable or backplane. NVMe wear warnings begin at 80%.
- **CRIT:** back up immediately and investigate. Examples include failed SMART health, growing media errors, depleted spare capacity or NVMe wear at 100%.

Press `=` while storage alerts are visible to acknowledge that exact set. This takes precedence over a configured `=` shortcut. The client adds one `Smart_Ack` line to `~/.newsrc` and updates only its checksum thereafter. A change in device, severity, reasons or report freshness brings the alerts back. To reset manually, remove just the `Smart_Ack` line.

The service compares error counters against a daily baseline by serial number, not `/dev` assignment. It retains disconnected drives in private history for 30 days without reporting them as faults. The private history is `/var/lib/beryllium-news/drives.json`. The login report at `/run/beryllium-news/health.json` is readable by local users and may include model names and serial numbers.

Linux MD, Btrfs, MegaRAID and ZFS checks complement individual disk readings. MegaRAID virtual drives require `storcli` or `storcli64`; ZFS requires `zpool`. A healthy array does not replace backups.
