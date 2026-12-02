# Testing with simulated printers

No printer nearby? The **printer simulator** pretends to be several 3D printers printing at the
same time. They report their filament use to Spoolman just like real printers do. When it's
finished, it checks that Spoolman recorded every gram on the right spool and tells you whether
everything works.

> 🎋 **Bambu Lab printers** are tested with their own simulator:
> [Bambu Lab printers → Test with simulated printers](bambu-lab.md#no-printer-nearby-test-with-simulated-printers).

It's a good way to:

- check a new installation before connecting real printers
- check that other devices on your network can reach Spoolman
- see what Spoolman looks like with spools being used, without wasting filament

- [Running it (the easy way)](#running-it-the-easy-way)
- [What you'll see](#what-youll-see)
- [What it checks](#what-it-checks)
- [Testing over the network](#testing-over-the-network)
- [Removing the test data](#removing-the-test-data)
- [More options](#more-options)
- [Things to try](#things-to-try)

---

## Running it (the easy way)

1. Open **Start menu → Spoolman → Test Spoolman (simulated printers)**.
2. Press **Enter** to test Spoolman on this PC.
3. While it runs (3 minutes), open Spoolman in your browser and watch the test spools in the
   **Library** or on the **Dashboard**. Their remaining weight goes down as the "printers" print.
4. At the end, look for this line:

   ```
   RESULT: ALL 7 CHECKS PASSED - Spoolman is working correctly.
   ```

   (The number of checks can be 6 or 7. The spool-swap check only runs when a printer used up a spool.)

5. Answer **y** to remove the test spools, or **n** to keep them so you can look around. You can
   remove them later.

## What you'll see

```
[19:11:09] Voron 2.4         started benchy.gcode (59.5 g / 20.0 m) on spool #1 PLA Galaxy Black
[19:11:15] Prusa MK4         vase_mode_vase.gcode 32% - spool #2 PETG Signal Orange: 819.1 g left
[19:11:45] Voron 2.4         spool #1 PLA Galaxy Black has only 6 g left, the next print needs 58 g -> swapping spool
[19:11:45] Voron 2.4         archived spool #1, loaded spool #5 TPU Lime (1000 g)
...
  Spool   Filament                Printers sent  Spoolman has      Left  Result
  ------- ---------------------- -------------- ------------- ---------  ------
  #1      PLA Galaxy Black              59.52 g       59.52 g     6.1 g  OK  (archived)
  #2      PETG Signal Orange           116.31 g      116.31 g   702.8 g  OK
...
  RESULT: ALL 7 CHECKS PASSED - Spoolman is working correctly.
```

The printers print 30 times faster than real life, so you don't have to wait hours to see
filament being used.

There are two kinds of simulated printers:

| Kind | Behaves like | How it reports |
|---|---|---|
| **live** (Voron 2.4, Ender 3 V2, …) | Klipper / Moonraker | Sends the length of filament used every few seconds while printing |
| **end** (Prusa MK4, Bambu X1C, …) | Entering usage by hand, or integrations that report at the end of a print | Sends the total weight when each print finishes |

The printer names are only labels. The simulator doesn't connect to any real printer.

## What it checks

| Check | What it means if it fails |
|---|---|
| Spoolman answers | Spoolman isn't running, or the address is wrong / blocked (see [network test](#testing-over-the-network)) |
| The web interface loads | Spoolman is running but its web files are missing. Try **Spoolman Manager → R – Repair** |
| Test filaments and spools can be created | Spoolman can't write to its database. Check the logs |
| Every gram was recorded on the right spool | Usage updates are lost or miscalculated. Please report this |
| Used-up spools were archived | Editing spools doesn't work |
| Kitchen-scale weighing works | The "measured weight" feature doesn't calculate correctly |

The simulator also tests what happens when Spoolman is briefly unreachable. Like Moonraker, the
printers keep usage that couldn't be sent and send it with the next update, so nothing is lost. You'll
see `could not reach Spoolman, will retry` messages if this happens.

## Testing over the network

This is the best way to check that your **printers** will be able to connect. It goes through the
network and Windows Firewall, exactly like a printer would.

**From another Windows PC:** copy `printer_simulator.py` and `Test-Spoolman.bat` (from
`C:\Program Files\Spoolman\tools` or from the [`simulator`](../simulator) folder of this project)
to the other PC. The other PC needs [Python](https://www.python.org/downloads/) installed. Run
`Test-Spoolman.bat` and type the Spoolman PC's network address, for example
`http://192.168.1.50:7912`.

(Find the address with **Start menu → Spoolman → Spoolman address for printers** on the Spoolman PC.)

**From a Mac, Linux PC or Raspberry Pi** (including a Klipper printer's own computer, over SSH):
Python is usually already installed.

```bash
python3 printer_simulator.py --url http://192.168.1.50:7912
```

If it can't connect, the simulator prints what to check. Also see
[Troubleshooting → My printer or phone can't connect](troubleshooting.md#my-printer-or-phone-cant-connect).

## Removing the test data

Everything the simulator creates belongs to the manufacturer **"Spoolman Simulator (test data)"**,
and its spools have **"Simulator: …"** locations. Your own spools are never changed.

- Each new run removes the previous run's test spools automatically.
- To remove all simulator data: run `Test-Spoolman.bat --cleanup`, or answer **y** at the end of a
  run.

## More options

Run it from a command prompt in `C:\Program Files\Spoolman\tools`:

```bat
Test-Spoolman.bat --printers 5 --minutes 10
```

| Option | Default | Meaning |
|---|---|---|
| `--url ADDRESS` | `http://localhost:7912` | Which Spoolman to test |
| `--printers N` | `3` | Number of printers (1–20) |
| `--minutes N` | `3` | How long to print |
| `--speed N` | `30` | How much faster than real life the printers print |
| `--interval N` | `5` | Seconds between updates from "live" printers (Moonraker's default is 5) |
| `--seed N` | random | Repeat a run with exactly the same prints |
| `--cleanup` | | Remove all simulator test data and exit |
| `--yes` | | Don't ask for confirmation when cleaning up |

The simulator is a single Python file with no extra packages needed. On any computer with Python
3.8 or newer: `python printer_simulator.py --help`.

It exits with code `0` when all checks pass, `1` when a check fails and `2` when Spoolman can't be
reached, so you can use it in scripts.

## Things to try

- **Watch live:** open the **Dashboard** in your browser and the simulator side by side.
- **Restart test:** while the simulator runs, use **Spoolman Manager → 3 – Restart Spoolman**. The
  printers report `could not reach Spoolman`, then catch up. The final check should still pass.
- **Reboot test:** restart the PC, wait two minutes without logging in, then run the network test
  from another device. This shows Spoolman starts on its own.
- **Phone test:** while it runs, open the network address on your phone and watch the spools change.
- **Many printers:** `--printers 10 --minutes 5` to see Spoolman handle lots of printers at once.
