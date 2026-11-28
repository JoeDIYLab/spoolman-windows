# Troubleshooting

- [Spoolman doesn't open on this PC](#spoolman-doesnt-open-on-this-pc)
- [My printer or phone can't connect](#my-printer-or-phone-cant-connect)
- [It worked, but stopped after a restart](#it-worked-but-stopped-after-a-restart)
- [The installer says setup failed](#the-installer-says-setup-failed)
- ["Windows protected your PC" / antivirus warnings](#windows-protected-your-pc--antivirus-warnings)
- [Port 7912 is already in use](#port-7912-is-already-in-use)
- [QR codes open "localhost" or don't work on my phone](#qr-codes-open-localhost-or-dont-work-on-my-phone)
- [The filament catalog (SpoolmanDB) is empty](#the-filament-catalog-spoolmandb-is-empty)
- [Where are the logs?](#where-are-the-logs)
- [Starting completely fresh](#starting-completely-fresh)
- [Getting help](#getting-help)

The **Spoolman Manager** (Start menu → Spoolman) is the first place to look: the top of its window
shows whether Spoolman is **RUNNING**, **STARTING** or **STOPPED**.

---

## Spoolman doesn't open on this PC

1. Open the **Spoolman Manager** and look at the status.
   - **STOPPED** → choose **5 – Start Spoolman**.
   - **STARTING** → wait a minute (the first start after installing or upgrading takes longer),
     then try again.
   - **"service is not installed"** → choose **R – Repair Spoolman**.
2. Make sure you're using the right address: `http://localhost:7912` – with `http`, not `https`,
   and the right port if you changed it.
3. Still not working? Choose **3 – Restart Spoolman**. If that doesn't help, choose
   **R – Repair Spoolman**.
4. Check the logs (see [below](#where-are-the-logs)) – the last lines of `spoolman.log` and
   `SpoolmanService.err.log` usually say what's wrong.

## My printer or phone can't connect

Work through this list – it's almost always one of these.

**☐ Does it work on the PC itself?** Open <http://localhost:7912> on the PC. If not, fix that first
([above](#spoolman-doesnt-open-on-this-pc)).

**☐ Are you using the network address, not `localhost`?** On the printer you need the address
from **Start menu → Spoolman → Spoolman address for printers**, like `http://192.168.1.50:7912`.

**☐ Is the PC's network set to Private?** Windows treats *Public* networks as untrusted and can
block other devices from reaching the PC. On the Spoolman PC open **Settings → Network & internet →
Wi-Fi** (or **Ethernet**) → click your network → set **Network profile type** to **Private**. See
[Using Spoolman on your phone](connecting-printers.md#using-spoolman-on-your-phone).

**☐ Has the PC's address changed?** Open the address window again and compare it with what's on
the printer. If it changed, update the printer, and set up a
[fixed address](installation.md#recommended-give-your-pc-a-fixed-address) so it doesn't happen again.

**☐ Are they on the same network?** The printer, phone and PC must be connected to the same
router. Guest Wi-Fi networks usually block devices from seeing each other – don't put the printer
or PC on guest Wi-Fi. Some mesh systems and routers have an "AP isolation" or "client isolation"
option that does the same; it must be off.

**☐ Is the printer on a different subnet?** The firewall rule only allows devices from the same
local subnet as the PC (e.g. PC `192.168.1.x` and printer `192.168.1.y`). If your printer's address
starts differently (e.g. PC `192.168.1.50`, printer `192.168.2.30`), they're on different subnets.
Either move them onto the same network, or open **Windows Defender Firewall with Advanced Security →
Inbound Rules → Spoolman (TCP 7912) → Properties → Scope** and add the printer's address under
*Remote IP address*.

**☐ Is another firewall blocking it?** Antivirus suites like Norton, McAfee, Bitdefender, ESET or
Kaspersky often have their own firewall that replaces Windows Firewall. Add an exception there that
allows incoming connections on **TCP port 7912** (or allow
`C:\Program Files\Spoolman\python\python.exe`).

**☐ Is a VPN running on the PC?** Some VPN apps block local network access. Look for an option
called "Allow LAN access" / "local network sharing", or pause the VPN to test.

**☐ Is the firewall rule there?** **Spoolman Manager → R – Repair Spoolman** recreates it.

**Test from your phone:** connect the phone to the same Wi-Fi as the printer and open the network
address in its browser. If the phone works but the printer doesn't, re-check what you typed on the
printer (`http://`, the dots, the `:7912`).

## It worked, but stopped after a restart

- **The PC's address changed.** See [fixed address](installation.md#recommended-give-your-pc-a-fixed-address).
- **Spoolman starts a little after Windows.** It's set to *delayed start*, so it may take one or two
  minutes after the PC boots before Spoolman is available.
- **The PC went to sleep.** See [stop the PC from sleeping](installation.md#recommended-stop-the-pc-from-sleeping).

## The installer says setup failed

The files were copied, but the final setup step didn't finish.

1. Open `C:\ProgramData\Spoolman\logs\install.log` – the last lines show the error.
2. Try **Start menu → Spoolman → Spoolman Manager → R – Repair Spoolman**.
3. Common causes:
   - **Antivirus blocked something.** Allow `python.exe` / `SpoolmanService.exe` in
     `C:\Program Files\Spoolman`, then repair.
   - **Another installation is in the way.** If you previously ran Spoolman some other way on this
     PC (e.g. Docker Desktop, or by hand with Python), stop it first so it isn't using port 7912.
   - **".NET Framework" error.** The service needs .NET Framework 4.6.1 or later, which is built into
     Windows 10 and 11. If it was removed, turn it back on in **Control Panel → Programs → Turn
     Windows features on or off → .NET Framework 4.8 Advanced Services**.

## "Windows protected your PC" / antivirus warnings

The installer is not signed with a paid code-signing certificate, so Windows SmartScreen doesn't
recognize it yet. Click **More info → Run anyway**.

Only download the installer from this project's [Releases page](../../../releases). Each release lists
the file's SHA-256 checksum; you can compare it with:

```powershell
Get-FileHash .\SpoolmanSetup-0.27.1.exe
```

## Port 7912 is already in use

If `spoolman.log` says *"address already in use"*, or another program needs port 7912, run the
installer again and choose another port (for example `7913` or `8090`). See
[Changing the port](settings-and-maintenance.md#changing-the-port).

To see which program uses the port, open PowerShell and run:

```powershell
Get-NetTCPConnection -LocalPort 7912 -State Listen | ForEach-Object { Get-Process -Id $_.OwningProcess }
```

## QR codes open "localhost" or don't work on my phone

In Spoolman's **Settings** page, set the **base URL** to your network address, e.g.
`http://192.168.1.50:7912`, then reprint the labels. See
[Using Spoolman → First-time setup](using-spoolman.md#first-time-setup-2-minutes).

Scan labels with your phone's normal camera app. Spoolman's own in-browser scanner needs camera
access, which browsers only allow on `https://` pages.

## The filament catalog (SpoolmanDB) is empty

When searching for a filament, Spoolman uses the online catalog [SpoolmanDB](https://donkie.github.io/SpoolmanDB/).
It's downloaded when Spoolman starts and then every hour, so the PC needs internet access. Wait a
few minutes after the first start, or restart Spoolman. A proxy or strict firewall may block it –
check `spoolman.log` for "external DB" messages.

## Where are the logs?

**Spoolman Manager → 8 – Open the logs folder** (`C:\ProgramData\Spoolman\logs`):

| File | Contains |
|---|---|
| `spoolman.log` | Spoolman's own log (rotated daily) |
| `SpoolmanService.out.log`, `SpoolmanService.err.log` | Everything Spoolman printed while starting and running – look here if `spoolman.log` is missing or empty |
| `SpoolmanService.wrapper.log` | The Windows service starting/stopping |
| `install.log` | What the installer's setup step did |

For more detail, set `SPOOLMAN_LOGGING_LEVEL=DEBUG` in the settings and restart.

## Starting completely fresh

This deletes **all** your Spoolman data. Make a copy of `C:\ProgramData\Spoolman` first if you
might want it back.

1. Uninstall Spoolman and answer **Yes** to deleting the database, backups and settings.
2. Restart the PC.
3. Install again.

## Getting help

- **Problems with the Windows installer** (installing, the service, firewall, Spoolman Manager):
  [open an issue on this project](../../../issues). Please attach `install.log` and the
  `SpoolmanService.*.log` files, and tell us your Windows version.
- **Questions about using Spoolman itself**, or bugs in Spoolman's screens: see the
  [Spoolman wiki](https://github.com/Donkie/Spoolman/wiki) and
  [Spoolman's issues](https://github.com/Donkie/Spoolman/issues).
