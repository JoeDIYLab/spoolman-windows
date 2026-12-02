# Settings and maintenance

- [The Spoolman Manager](#the-spoolman-manager)
- [Where everything is kept](#where-everything-is-kept)
- [Changing settings](#changing-settings)
- [Changing the port](#changing-the-port)
- [Only allowing access from this PC](#only-allowing-access-from-this-pc)
- [Backups](#backups)
- [Restoring a backup](#restoring-a-backup)
- [Switching to the previous web interface](#switching-to-the-previous-web-interface)
- [Using MySQL or PostgreSQL instead of SQLite](#using-mysql-or-postgresql-instead-of-sqlite)
- [How it works (for the curious)](#how-it-works-for-the-curious)

---

## The Spoolman Manager

The Spoolman Manager is a small program on the **Windows PC** where Spoolman is installed. It's
not part of the Spoolman website, and you can't open it from a phone or another computer.

To open it:

1. Click the **Windows Start button** (the Windows logo on the taskbar), or press the **Windows key**.
2. Type **Spoolman Manager** and press **Enter**.
   Or, on Windows 11, click **All apps**, then scroll to the **Spoolman** folder and click
   **Spoolman Manager**. On Windows 10 the **Spoolman** folder is in the Start menu's app list.

A text window opens. It shows whether Spoolman is running and its addresses, then lets
you pick an option by typing its number and pressing **Enter**:

| Option | What it does |
|---|---|
| **1** Open Spoolman in my web browser | Opens <http://localhost:7912> (or your port) |
| **2** Show the address for my 3D printers | Shows and copies the network address and the Klipper config lines |
| **3** Restart Spoolman | Needed after changing settings |
| **4** Stop Spoolman | Stops it until you start it again or restart the PC |
| **5** Start Spoolman | |
| **6** Back up the database now | Makes a backup and opens the backups folder |
| **7** Edit settings | Opens the settings file in Notepad, then offers to restart |
| **8** Open the logs folder | For troubleshooting |
| **9** Open the data folder | Your database, backups, settings and logs |
| **B** Bambu Lab printers | Shows your Bambu Lab printers and what's loaded in each slot, edits their settings and tests the connection. See [Bambu Lab printers](bambu-lab.md). |
| **R** Repair Spoolman | Runs setup again: reinstalls packages, the service and the firewall rule |
| **Q** Quit | Closes the menu. Spoolman keeps running. |

Options that change the service or the printer settings (3, 4, 5, 7, B and R) ask for administrator permission.

## Where everything is kept

| What | Where |
|---|---|
| **Your database** | `C:\ProgramData\Spoolman\data\spoolman.db` |
| **Automatic backups** | `C:\ProgramData\Spoolman\backups\` |
| **Settings file** | `C:\ProgramData\Spoolman\spoolman.env` |
| **Bambu Lab printer settings** | `C:\ProgramData\Spoolman\bambu-printers.ini` (only administrators can open it, because it contains your printers' access codes) |
| **Logs** | `C:\ProgramData\Spoolman\logs\` (the Bambu Lab bridge writes `bambu-bridge.log`) |
| Program files | `C:\Program Files\Spoolman\` |

`C:\ProgramData` is a hidden folder. To browse to it, type the path into File Explorer's address bar,
or use **Spoolman Manager → 9**.

Upgrading or uninstalling never touches `C:\ProgramData\Spoolman` (unless you choose to delete it
when uninstalling).

## Changing settings

1. **Spoolman Manager → 7 – Edit settings.** Allow the permission prompt; the settings file opens in
   Notepad.
2. Change a setting. Lines starting with `#` are switched off – remove the `#` to switch one on.
3. Save (**Ctrl+S**) and close Notepad.
4. Answer **Yes** to restart Spoolman.

The file explains the most common settings. All available settings are listed in Spoolman's
[`.env.example`](https://github.com/Donkie/Spoolman/blob/master/.env.example). Ignore the Docker-only
ones (`PUID`, `PGID`).

Most everyday options – currency, QR code address, extra fields – are in Spoolman's own
**Settings** page in the browser instead. See [Using Spoolman](using-spoolman.md#first-time-setup-2-minutes).

## Changing the port

The easiest way: run the installer again and enter a different port on the **Network port**
screen. Your data is kept.

Or by hand:

1. **Spoolman Manager → 7**, change `SPOOLMAN_PORT=7912` to the new number, save, and choose **No**
   when asked to restart.
2. **Spoolman Manager → R – Repair Spoolman.** This updates the firewall and restarts Spoolman.
3. Update the address on your printers and bookmarks.

## Only allowing access from this PC

If you don't use Spoolman with printers or other devices, you can make it reachable only from this
PC: edit the settings, change `SPOOLMAN_HOST=0.0.0.0` to `SPOOLMAN_HOST=127.0.0.1`, and restart.

## Backups

**Automatic:** Spoolman backs up its database every night at midnight into
`C:\ProgramData\Spoolman\backups\` (as long as the PC is on). This is controlled by
`SPOOLMAN_AUTOMATIC_BACKUP` in the settings.

**Manual:** **Spoolman Manager → 6 – Back up the database now.**

**Off the PC:** backups on the same disk don't help if the disk fails. Now and then, copy the
`backups` folder – or `spoolman.db` – to a USB stick, a NAS, or a cloud folder like OneDrive.

## Restoring a backup

1. **Spoolman Manager → 4 – Stop Spoolman.**
2. **Spoolman Manager → 9 – Open the data folder.**
3. In the **data** folder, rename `spoolman.db` to e.g. `spoolman-broken.db`.
4. From the **backups** folder (or your own copy), copy the backup file into **data** and rename it
   to exactly `spoolman.db`. Click **Continue** if Windows asks for permission.
5. **Spoolman Manager → 5 – Start Spoolman.**

The same steps move your Spoolman to another PC: install Spoolman there, then restore your
`spoolman.db` onto it.

## Switching to the previous web interface

Spoolman ships with a newer and an older ("legacy") web interface. Both use the same data. If the new
one misbehaves on your setup:

1. **Spoolman Manager → 7**
2. Remove the `#` in front of `SPOOLMAN_LEGACY_CLIENT=TRUE`
3. Save, close, and restart

Please [report the problem to Spoolman](https://github.com/Donkie/Spoolman/issues) so it can be fixed.

## Using MySQL or PostgreSQL instead of SQLite

SQLite (the default) is the right choice for almost everyone: nothing to set up, and the whole
database is one file. If you already run a MySQL/MariaDB or PostgreSQL server and want to use it,
add the database settings to the settings file:

```ini
SPOOLMAN_DB_TYPE=postgres
SPOOLMAN_DB_HOST=192.168.1.20
SPOOLMAN_DB_PORT=5432
SPOOLMAN_DB_NAME=spoolman
SPOOLMAN_DB_USERNAME=spoolman
SPOOLMAN_DB_PASSWORD=your-password
```

`SPOOLMAN_DB_TYPE` can be `sqlite`, `mysql`, `postgres` or `cockroachdb`. Spoolman creates its tables
on first start. Note that the automatic nightly backup only covers SQLite.

## How it works (for the curious)

| Part | Details |
|---|---|
| **Python** | A private copy of the official Python "embeddable" package in `C:\Program Files\Spoolman\python`. It's not added to your PATH and doesn't affect any other Python on the PC. |
| **SQLite** | Built into Python (`sqlite3`); Spoolman uses it through `aiosqlite`. No separate database server runs. |
| **Spoolman** | The official Spoolman release, unmodified, in `C:\Program Files\Spoolman\server`. |
| **Windows service** | Named **Spoolman** (visible in `services.msc`). Runs [WinSW](https://github.com/winsw/winsw) (`service\SpoolmanService.exe`), which starts `service\launcher.py`. Starts automatically ("Automatic – Delayed Start") and restarts Spoolman if it ever crashes. Runs as the *Local System* account. |
| **Firewall** | An inbound rule named **Spoolman (TCP 7912)** allowing TCP on Spoolman's port, only from your local subnet. |
| **Install-time setup** | `tools\Configure.ps1` – installs the bundled Python packages offline, registers the service and firewall rule, and starts Spoolman. Its log is `C:\ProgramData\Spoolman\logs\install.log`. |
