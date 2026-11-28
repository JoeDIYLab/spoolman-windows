# Installation guide

This guide walks you through installing Spoolman on Windows 10 or 11, step by step. It takes about
five minutes and you don't need any technical knowledge.

- [Before you start](#before-you-start)
- [Step 1 – Download the installer](#step-1--download-the-installer)
- [Step 2 – Run the installer](#step-2--run-the-installer)
- [Step 3 – Open Spoolman](#step-3--open-spoolman)
- [Step 4 – Find the address for your printers](#step-4--find-the-address-for-your-printers)
- [Recommended: give your PC a fixed address](#recommended-give-your-pc-a-fixed-address)
- [Recommended: stop the PC from sleeping](#recommended-stop-the-pc-from-sleeping)
- [Upgrading to a newer version](#upgrading-to-a-newer-version)
- [Moving an existing Spoolman database to Windows](#moving-an-existing-spoolman-database-to-windows)
- [Uninstalling](#uninstalling)
- [Installing without the wizard (silent install)](#installing-without-the-wizard-silent-install)

---

## Before you start

You need:

- A PC with **Windows 10 or Windows 11 (64-bit)**
- An account that can install programs (an *administrator* account – on most home PCs, yours is)
- An internet connection is **not** required to install, but Spoolman uses it later to download
  the community filament catalog

Pick a PC that is usually switched on when you print. Your printers can only update Spoolman while
this PC is running.

## Step 1 – Download the installer

1. Go to the [**Releases page**](../../../releases/latest) of this project.
2. Under **Assets**, click **`SpoolmanSetup-x.y.z.exe`** (the numbers are the Spoolman version).
3. Your browser may warn that the file "isn't commonly downloaded". Choose **Keep** (in Edge: click
   the **…** next to the download, then **Keep** → **Show more** → **Keep anyway**).

## Step 2 – Run the installer

Double-click the downloaded file.

**"Windows protected your PC"** – this blue window appears because the installer isn't signed with a
paid certificate. Click **More info**, then **Run anyway**.

**"Do you want to allow this app to make changes to your device?"** – click **Yes**. The installer
needs this to set up the background service and the firewall.

Then go through the wizard:

| Screen | What to do |
|---|---|
| **Select Destination Location** | Keep the default (`C:\Program Files\Spoolman`) and click **Next**. |
| **Network port** | Keep **7912** unless you know another program uses that port. Click **Next**. |
| **Select Additional Tasks** | Tick **Create a desktop shortcut** if you want one. Click **Next**. |
| **Ready to Install** | Click **Install**. |
| **Installing** | Wait. The last part – *"Setting up Spoolman and starting it for the first time"* – takes a minute or two. |
| **Completing the Spoolman Setup Wizard** | Leave both boxes ticked and click **Finish**. |

> 💡 If your antivirus asks about `python.exe` or `SpoolmanService.exe`, allow it. These are the
> parts that run Spoolman.

## Step 3 – Open Spoolman

After clicking **Finish**, Spoolman opens in your web browser at <http://localhost:7912>.

Later, you can open it any time from:

- **Start menu → Spoolman → Open Spoolman**
- the **Spoolman** icon on your desktop (if you created one)
- or by typing `localhost:7912` into your browser's address bar

You **don't** need to keep any window open. Spoolman runs in the background as a Windows service and
starts automatically whenever the PC starts – even before anyone logs in.

New to Spoolman? Continue with [**Using Spoolman**](using-spoolman.md).

## Step 4 – Find the address for your printers

A window titled **Spoolman address** appears after installing. It shows the address that your
printers, phone and other computers use to reach Spoolman, for example:

```
http://192.168.1.50:7912
```

The text is also copied to your clipboard, so you can paste it straight into your printer's
settings. You can show this window again at any time from
**Start menu → Spoolman → Spoolman address for printers**.

Now follow [**Connecting your 3D printers**](connecting-printers.md).

## Recommended: give your PC a fixed address

Your router normally hands out addresses automatically, and your PC's address (the
`192.168.1.50` part) **can change** after a restart. If it does, your printers lose their connection
to Spoolman.

To prevent this, set up a **DHCP reservation** (sometimes called *static lease*, *address
reservation* or *fixed IP*) for this PC in your router:

1. Open your router's settings page. The address is usually printed on a sticker on the router
   (often `192.168.0.1` or `192.168.1.1`), or check your router's app.
2. Look for **LAN**, **DHCP**, **Connected devices** or **Address reservation**.
3. Find your PC in the list (by its name) and choose **Reserve**, **Always use this IP**, or
   similar.

Every router is different – search the web for *"DHCP reservation"* plus your router's brand.

**Alternative:** many printers can use the PC's name instead of its number, e.g.
`http://my-pc.local:7912` (the Spoolman address window shows this too). This keeps working when the
number changes, but doesn't work on every network.

## Recommended: stop the PC from sleeping

A sleeping PC can't receive updates from your printers. If you use a laptop or a PC that goes to
sleep:

1. Open **Settings → System → Power & battery** (Windows 11) or **Settings → System → Power &
   sleep** (Windows 10).
2. Under **Screen and sleep**, set *"When plugged in, put my device to sleep after"* to **Never**.
   The screen can still turn off – that doesn't affect Spoolman.

## Upgrading to a newer version

1. Download the new `SpoolmanSetup-x.y.z.exe` from the [Releases page](../../../releases/latest).
2. Run it. You don't need to uninstall first, and you don't need to stop Spoolman.
3. Click through the wizard. Your port and settings are remembered.

Your database, settings and backups are kept. Spoolman automatically updates the database to the
new version the first time it starts.

> 💡 Spoolman shows a notice at the bottom of its web page when a new version of Spoolman exists.
> A matching Windows installer usually follows on this project's Releases page shortly after.

## Moving an existing Spoolman database to Windows

Already using Spoolman with Docker or on a Raspberry Pi? You can bring all your spools along.

> Only for the default **SQLite** database (a file called `spoolman.db`). If you used PostgreSQL or
> MySQL, see [Settings and maintenance](settings-and-maintenance.md#using-mysql-or-postgresql-instead-of-sqlite).

1. On the old installation, find `spoolman.db`:
   - **Docker:** in the folder you mapped to `/home/app/.local/share/spoolman` (often `./data`)
   - **Raspberry Pi / Linux:** `~/.local/share/spoolman/spoolman.db`

   Stop the old Spoolman first (so the file isn't being written), then copy the file to the Windows
   PC, e.g. with a USB stick.
2. On Windows, open **Start menu → Spoolman → Spoolman Manager**, choose **4 – Stop Spoolman**
   and allow the permission prompt.
3. Choose **9 – Open the data folder**, then open the **data** folder.
4. Rename the existing `spoolman.db` to `spoolman-new-install.db` (to keep it, just in case), then
   paste your old `spoolman.db` here. Windows may ask for administrator permission – click
   **Continue**.
5. Back in the Spoolman Manager, choose **5 – Start Spoolman**.
6. Open Spoolman – all your spools should be there. Update your printers to the new address.

The Windows version must be the **same or newer** than the one you came from. Older databases are
upgraded automatically.

## Uninstalling

1. Open **Settings → Apps → Installed apps** (Windows 11) or **Settings → Apps → Apps & features**
   (Windows 10).
2. Find **Spoolman**, click **…** (or click it) and choose **Uninstall**.
3. You'll be asked: *"Do you also want to DELETE your Spoolman database, backups and settings?"*
   - **No** (recommended) keeps your data in `C:\ProgramData\Spoolman`, so a later reinstall picks
     up where you left off.
   - **Yes** deletes everything permanently.

Uninstalling removes the background service and the firewall rule too.

## Installing without the wizard (silent install)

For setting up several PCs, or scripting: run the installer from an administrator command prompt.

```bat
SpoolmanSetup-0.27.1.exe /VERYSILENT /PORT=7912
```

| Option | Meaning |
|---|---|
| `/SILENT` | Show only a progress window |
| `/VERYSILENT` | Show nothing at all |
| `/PORT=8080` | Use a different port (default: 7912, or the port of an existing installation) |
| `/DIR="D:\Spoolman"` | Install the program somewhere else (data still goes to `C:\ProgramData\Spoolman`) |
| `/TASKS=desktopicon` | Also create the desktop shortcut |
| `/LOG="install.log"` | Write a log of the installation |

To uninstall silently: `"C:\Program Files\Spoolman\unins000.exe" /VERYSILENT` (your data is kept).
