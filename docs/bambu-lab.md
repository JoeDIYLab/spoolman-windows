# Bambu Lab printers

Bambu Lab printers can't send their filament use to Spoolman by themselves. Spoolman for Windows
includes a small **Bambu Lab bridge** that does it for them. It watches your printers over your
home network, and every time a print runs it takes the grams from the slicer and subtracts them
from the right spool in Spoolman.

Nothing is installed on the printer, and the bridge never controls it. It only reads the
printer's status and print files.

- [Supported printers](#supported-printers)
- [No printer nearby? Test with simulated printers](#no-printer-nearby-test-with-simulated-printers)
- [Before you start](#before-you-start)
- [Step 1 – Add your printers](#step-1--add-your-printers)
- [Step 2 – Test the connection](#step-2--test-the-connection)
- [Step 3 – Tell Spoolman which spool is in which slot](#step-3--tell-spoolman-which-spool-is-in-which-slot)
- [How filament use is recorded](#how-filament-use-is-recorded)
- [Checking that it works](#checking-that-it-works)
- [Troubleshooting](#troubleshooting)

---

## Supported printers

All current Bambu Lab printers talk to the bridge in the same way, with small differences that
the bridge handles for you:

| Printer | AMS | Notes |
|---|---|---|
| **A1, A1 mini** | AMS lite | Prints from the printer's microSD card. Insert one. |
| **P1S, P1P** | AMS (up to 4) | Prints from the printer's microSD card. Insert one. |
| **X1 Carbon, X1E** | AMS (up to 4) | |
| **P2S** | AMS 2 Pro, AMS HT | Newer printer – please [report](../../../issues) how it works for you |
| **H2D** | AMS 2 Pro, AMS HT, two external spools | Two nozzles. Newer printer – please [report](../../../issues) how it works for you |

> The bridge is built on Bambu Lab's local network protocol as documented by the community.
> Bambu Lab doesn't officially document it, and firmware updates can change it.

## No printer nearby? Test with simulated printers

The **Bambu Lab simulator** pretends to be four printers: a **P1S**, an **A1**, a **P2S** and an
**H2D**, with AMS units, an AMS HT and external spools. They run a few prints for about two
minutes:

- multi-colour prints started from Bambu Studio
- prints started on the printer's screen
- a reprint of the same file
- two cancelled prints

Then it checks that every gram ended up on the right spool in Spoolman.

1. Open **Start menu → Spoolman → Test Bambu Lab bridge (simulated printers)**.
2. Press **Enter** for the quick test. It needs no setup.
3. Open Spoolman in your browser while it runs. The test spools (manufacturer
   **"Bambu Simulator (test data)"**, locations like `SIM-P1S A1`) go down as the printers print.
4. At the end, look for:

   ```
   RESULT: ALL 7 CHECKS PASSED - the Bambu Lab bridge is working correctly.
   ```

5. Answer **y** to remove the test spools. You can also remove them later with
   `Test-Bambu.bat --cleanup`.

**Option 2 – test the bridge inside the Spoolman service.** The quick test runs its own copy of the
bridge. Option 2 tests the one that will talk to your real printers:

1. Choose **2**. The simulator prints a `[SIM-P1S]` … `[SIM-H2D]` section for each simulated printer.
2. Add those sections to your printer settings (**Spoolman Manager → B → 2**) and restart
   Spoolman.
3. The simulator waits until Spoolman connects, then prints and checks as before.
4. **Afterwards, remove the `[SIM-…]` sections again and restart Spoolman.**

The simulated printers don't use encryption, so their sections in `bambu-printers.ini` have three
extra lines: `tls = no`, `mqtt_port` and `ftp_port`. **Your real printers' sections only need
`ip`, `serial` and `access_code`** (as in [step 1](#step-1--add-your-printers)). Real printers use
encryption and the standard ports automatically, and `tls = no` would stop them from connecting.

**More options.** Run it from a command prompt in `C:\Program Files\Spoolman\tools`, e.g.
`Test-Bambu.bat --verbose`:

| Option | Default | Meaning |
|---|---|---|
| `--url ADDRESS` | `http://localhost:7912` | Which Spoolman to test |
| `--serve` | | Option 2: only simulate the printers, for the bridge inside the Spoolman service |
| `--port N` | `18883` | With `--serve`: first network port the simulated printers use |
| `--interval N` | `2` | Seconds between progress updates (each print has 20), so lower is faster |
| `--verbose` | | Show every update the bridge sends to Spoolman |
| `--seed N` | random | Repeat a run with exactly the same prints |
| `--cleanup` | | Remove all Bambu simulator test data and exit |
| `--yes` | | Don't ask for confirmation when cleaning up |

It exits with code `0` when all checks pass, `1` when a check fails and `2` when Spoolman can't be
reached.

> The simulator tests the bridge's logic and its connection to Spoolman, without a printer.
> It can't test the parts that depend on your real printer: its network connection, the access
> code, the firmware, or antivirus software blocking encrypted connections. The
> [connection test](#step-2--test-the-connection) checks those once you have a printer at hand.

## Before you start

You need three things from each printer. All of them are on the printer's screen:

| What | Where to find it |
|---|---|
| **IP address** | **Settings → Network** (or **WLAN**). Looks like `192.168.1.60`. |
| **Serial number** | **Settings → Device** (or in Bambu Studio → Device). The **printer's** serial, not the AMS's. |
| **Access code** | **Settings → Network** (or **WLAN**) → **Access Code**. 8 characters. |

Also:

- The printer and this PC must be on the **same home network**.
- **A1 and P1 printers:** insert a **microSD card**. The bridge reads how much filament a print
  uses from the print file, and these printers keep print files on the card.
- 💡 Give the printer a **fixed IP address** in your router (a "DHCP reservation"), so the
  address in your settings stays right.

**LAN Only and Developer Mode.** On current firmware, Bambu Lab limits what other programs may do
with the printer. The bridge only *reads*, which normally works without changing anything. If
the [connection test](#step-2--test-the-connection) fails with "not authorized" or can't read files,
turn on **LAN Only** mode and then **Developer Mode** in the printer's network settings. Note that
LAN Only mode disconnects the printer from Bambu's cloud (Bambu Handy app and cloud printing).

## Step 1 – Add your printers

1. Open **Start menu → Spoolman → Spoolman Manager**.
2. Choose **B – Bambu Lab printers**, then **2 – Add or edit printers**. Windows asks for
   administrator permission, because the file holds your access codes.
3. Notepad opens `bambu-printers.ini`. Add one section per printer at the end, like this:

   ```ini
   [P1S]
   ip = 192.168.1.60
   serial = 01P00A123456789
   access_code = 12345678

   [H2D]
   ip = 192.168.1.61
   serial = 0948AD123456789
   access_code = 87654321
   ```

   The name in square brackets is up to you. Keep it short, because you'll type it in Spoolman.
   Use a different name for each printer.

4. Save and close Notepad, then choose **Yes** to restart Spoolman.

## Step 2 – Test the connection

In the Bambu Lab menu, choose **3 – Test the connection to my printers**. For each printer you'll
see something like:

```
=== P1S (192.168.1.60, serial 01P00A123456789) ===
  [ OK ] Status connection (MQTT)
  [ OK ] Status received: IDLE, 100%, print: benchy

  Slot   Loaded                      Spool location to use       Spool in Spoolman
  -----  --------------------------  --------------------------  -----------------
  A1     PLA #FFFFFF PLA Basic       P1S A1                      - none -
  A2     PETG #000000                P1S A2                      - none -
  A3     (empty)                     P1S A3                      - none -
  A4     PLA #FF6A13 PLA Matte       P1S A4                      - none -
  Ext    (empty)                     P1S Ext                     - none -

  [ OK ] File access (FTPS, port 990): 12 print files found
  [ OK ] Read a print file (/benchy.gcode.3mf): plate 1 uses 14.6 g PLA
```

If a line says **[FAIL]**, see [Troubleshooting](#troubleshooting).

## Step 3 – Tell Spoolman which spool is in which slot

The bridge uses each spool's **Location** to find out where it is loaded. Set the location to
the **printer name + slot**, exactly as the test shows it under *Spool location to use*:

1. Open Spoolman and click the spool.
2. Click **Edit**, set **Location** to e.g. `P1S A1`, and save.

| Slot name | Means |
|---|---|
| `A1` … `A4` | First AMS (or AMS lite), slots 1–4 |
| `B1` … `B4`, `C1` … | Second AMS, third AMS, … |
| `HT1`, `HT2`, … | AMS HT units (one slot each) |
| `Ext` | External spool holder |
| `Ext2` | H2D: the second external spool holder (the test shows which one has which filament) |

Spaces, dashes and capitals don't matter: `P1S A1`, `p1s-a1` and `P1S AMS A1` all work.

**When you swap a spool**, change the old spool's location (e.g. to `Shelf`) and give the new
spool the slot's location. If you forget and a print uses a slot with no spool, the bridge
remembers the grams. It records them as soon as a spool gets that location, up until the next print on
that printer.

## How filament use is recorded

- **Where the numbers come from:** the slicer (Bambu Studio / OrcaSlicer) writes the grams of each
  filament into the print file. The bridge reads them when a print starts.
- **While printing:** the spool goes down in steps as the print progresses, so you can watch it
  in Spoolman.
- **When the print finishes:** the spool is topped up to the full amount the slicer calculated.
- **Failed or cancelled prints:** only the part that was printed is recorded. For example, a print
  cancelled at 40% records 40% of its filament.
- **Multi-colour prints:** each colour is recorded on the spool in the slot it was printed from.
- **Any way you start a print** works: Bambu Studio, OrcaSlicer, the Bambu Handy app, or the
  printer's screen.
- **PC switched off or restarted:** the bridge picks up where it left off. If Spoolman is running
  when a print ends, the whole print is recorded, even if the PC was off when it started.
  Prints that start and finish while the PC is off are not recorded.

Good to know:

- The grams are the **slicer's estimate**. They're usually very close. To correct a spool, weigh it
  and use **Adjust weight → Measured Weight** in Spoolman.
- **AMS backup / auto-refill:** if the AMS switches to a backup spool in another slot during a print,
  the whole print is still recorded on the original slot's spool.
- Don't use the bridge **together with** another tool that also updates Spoolman for the same
  printer (such as OpenSpoolMan or a Home Assistant automation). Each print would be recorded
  twice.

## Checking that it works

- **Spoolman Manager → B – Bambu Lab printers** shows each printer, what's loaded in each slot,
  which spool it matches in Spoolman, and what the last print recorded.
- The bridge's log, **`C:\ProgramData\Spoolman\logs\bambu-bridge.log`** (menu option **4**), lists
  every print and every gram recorded:

  ```
  P1S: print started: benchy
  P1S: 'benchy' plate 1 uses 14.6 g PLA #FFFFFF
  P1S: PLA #FFFFFF -> slot A1 (from the print job)
  P1S: recorded 1.02 g on spool #7 Bambu Lab PLA Basic White (slot A1)
  ...
  P1S: 'benchy' finished at 100%: 14.6 g PLA on #7 Bambu Lab PLA Basic White
  ```

## Troubleshooting

**"NOT CONNECTED – no answer" or "network unreachable"**
The PC can't reach the printer. Check the IP address on the printer's screen, that the printer is on,
and that both are on the same network (not a guest Wi-Fi).

**"wrong access code" / "not authorized"**
Check the access code on the printer's screen. It changes when you switch LAN Only mode on or
off. If it's right, turn on **LAN Only** and **Developer Mode** (see [Before you start](#before-you-start)).

**"Connected, but the printer sent no status"**
The serial number is wrong. Use the printer's serial from **Settings → Device**.

**"File access" fails**
- A1 / P1: is a microSD card inserted?
- Try LAN Only + Developer Mode.

**"the print file arrived empty or damaged" (antivirus)**
Some antivirus programs check encrypted connections and silently block the print files, because
they are zip archives. **Norton** does this with its *Web/Mail Shield*. Allow
`C:\Program Files\Spoolman\python\python.exe` in your antivirus (in Norton: add it under the
exclusions in the antivirus settings), or turn off the scanning of encrypted connections. Then run
the connection test again.

**"no spool in Spoolman has the location 'P1S A1'"**
Set that location on the spool in that slot ([step 3](#step-3--tell-spoolman-which-spool-is-in-which-slot)).
The grams are recorded as soon as you do.

**"don't know which slot … is printed from"**
This can happen for prints started from the printer's screen with several colours, when the AMS
doesn't report matching filaments. Starting the print from Bambu Studio or OrcaSlicer avoids it.

**Something else?** [Open an issue](../../../issues) and attach `bambu-bridge.log`. Also run the
connection test and attach the `bambu-report-<printer>.json` file it saves in
`C:\ProgramData\Spoolman\logs`. It contains your printer's status, which helps add support for new
models and firmware. It doesn't contain your access code.
