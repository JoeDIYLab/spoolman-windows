# Spoolman for Windows

**Keep track of your 3D printer filament – on a normal Windows PC, no Docker, no command line.**

[Spoolman](https://github.com/Donkie/Spoolman) is a free, popular tool for keeping track of your
filament spools: what you own, how much is left on each spool, where it's stored, and what it cost.
Connected printers (Klipper/Moonraker, OctoPrint, **Bambu Lab** and others) update the remaining
filament automatically while they print.

Spoolman is normally installed with Docker or on a Raspberry Pi. **This project packages it as a
regular Windows installer** so anyone can set it up in a few clicks.

> This is an unofficial community package. Spoolman itself is made by
> [Donkie and contributors](https://github.com/Donkie/Spoolman). This project only makes it easy
> to install on Windows.

---

## What the installer does for you

| | |
|---|---|
| ✅ **Everything included** | Spoolman, its own private copy of Python and the **SQLite database** are bundled. You don't need to install anything else, and it won't interfere with other software. |
| ✅ **Runs in the background** | Spoolman is installed as a Windows service. It starts automatically when your PC turns on – no window to keep open, and no need to log in. |
| ✅ **Ready for your printers** | Windows Firewall is set up so 3D printers, phones, tablets and other computers **on your home network** can reach Spoolman. It stays blocked from the internet. |
| ✅ **Safe with your data** | Your database is kept separate from the program and backed up automatically every night. Upgrades and reinstalls keep your data. |
| ✅ **Simple to manage** | A **Spoolman Manager** in the Start menu lets you start/stop, make a backup, see the address for your printers and change settings. |

## Requirements

- Windows 10 or Windows 11, 64-bit
- About 150 MB of disk space
- Administrator permission to install (you'll be asked once)
- For printers to connect: the PC and the printers must be on the same home network, and the PC
  must be switched on (and not asleep) while printing

## Install in 3 steps

1. **Download** `SpoolmanSetup-x.y.z.exe` from the
   [**Releases page**](../../releases/latest).
2. **Run it.** If Windows shows *"Windows protected your PC"*, click **More info** → **Run anyway**
   (the installer isn't code-signed; this is normal for free community projects).
3. **Click Next** through the wizard. When it finishes, Spoolman opens in your web browser. 🎉

Then connect your printer – see [Connecting your 3D printers](docs/connecting-printers.md).
No printer nearby? **Start menu → Spoolman → Test Spoolman (simulated printers)** checks that
everything works – see [Testing with simulated printers](docs/testing-with-simulated-printers.md).
For Bambu Lab printers use **Test Bambu Lab bridge (simulated printers)** – see
[Bambu Lab printers](docs/bambu-lab.md#no-printer-nearby-test-with-simulated-printers).

The full walk-through, with every screen explained, is in the
[**Installation guide**](docs/installation.md).

## Documentation

| Guide | What's in it |
|---|---|
| 📥 [Installation guide](docs/installation.md) | Installing, upgrading, uninstalling, moving an existing Spoolman database to Windows |
| 🧵 [Using Spoolman](docs/using-spoolman.md) | Beginner's guide: adding filaments and spools, tracking usage, locations, labels & QR codes |
| 🖨️ [Connecting your 3D printers](docs/connecting-printers.md) | Klipper (Mainsail/Fluidd), OctoPrint, Home Assistant and others, plus [using Spoolman on your phone](docs/connecting-printers.md#using-spoolman-on-your-phone) |
| 🎋 [Bambu Lab printers](docs/bambu-lab.md) | Record filament use from A1, P1S, P2S, X1 and H2D printers and their AMS |
| 🧪 [Testing with simulated printers](docs/testing-with-simulated-printers.md) | No printer handy? Simulate several printers and check that Spoolman records everything correctly |
| ⚙️ [Settings and maintenance](docs/settings-and-maintenance.md) | Spoolman Manager, changing the port, backups and restoring, where files are kept |
| 🛟 [Troubleshooting](docs/troubleshooting.md) | Spoolman won't open, printer can't connect, and other common problems |
| 🛠️ [Building the installer](docs/building.md) | For developers: how to build and publish a new release |

## Quick reference

| | |
|---|---|
| Open Spoolman on this PC | **Start menu → Spoolman → Open Spoolman**, or go to <http://localhost:7912> |
| Address for printers and other devices | **Start menu → Spoolman → Spoolman address for printers** (looks like `http://192.168.1.50:7912`) |
| Start / stop / back up / settings | **Start menu → Spoolman → Spoolman Manager** |
| Your database, backups and logs | `C:\ProgramData\Spoolman` |
| The program files | `C:\Program Files\Spoolman` |

## Frequently asked questions

**Do I need to install Python, SQLite or Docker?**
No. Everything Spoolman needs is inside the installer. SQLite is built into the bundled Python,
and your database is a single file: `C:\ProgramData\Spoolman\data\spoolman.db`.

**Does it cost anything? Does it send my data anywhere?**
It's free and open source. Your data stays on your PC. Spoolman does connect to the internet to
download the community filament catalog ([SpoolmanDB](https://github.com/Donkie/SpoolmanDB)) and to
check for new versions.

**Can people on the internet see my Spoolman?**
No. The firewall rule only allows devices on your own local network. Spoolman has no login, so
don't forward its port on your router.

**Does my PC have to stay on?**
Only while you want printers to report filament use, or while you want to use Spoolman. If the PC
is off, your printers keep printing – they just can't update Spoolman during that time.

**Which version of Spoolman is included?**
Each installer is named after the Spoolman version inside it, e.g. `SpoolmanSetup-0.27.1.exe`.

## Credits and license

- [Spoolman](https://github.com/Donkie/Spoolman) by Donkie and contributors – MIT License
- [Python](https://www.python.org/) (includes [SQLite](https://sqlite.org/)) – PSF License
- [WinSW](https://github.com/winsw/winsw) Windows service wrapper – MIT License
- [Inno Setup](https://jrsoftware.org/isinfo.php) installer

The scripts in this repository are released under the [MIT License](LICENSE).
