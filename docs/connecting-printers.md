# Connecting your 3D printers

When a printer is connected to Spoolman, it reports how much filament every print uses, and
Spoolman updates the spool automatically. You only tell the printer which spool is loaded.

- [Step 1 – Get Spoolman's address](#step-1--get-spoolmans-address)
- [Step 2 – Check the printer can reach Spoolman](#step-2--check-the-printer-can-reach-spoolman)
- [Using Spoolman on your phone](#using-spoolman-on-your-phone)
- [Klipper with Mainsail or Fluidd (Moonraker)](#klipper-with-mainsail-or-fluidd-moonraker)
- [OctoPrint](#octoprint)
- [Home Assistant](#home-assistant)
- [Bambu Lab](bambu-lab.md) (separate page)
- [Other printers and software](#other-printers-and-software)

---

## Step 1 – Get Spoolman's address

Open **Start menu → Spoolman → Spoolman address for printers**. You'll see something like:

```
http://192.168.1.50:7912
```

That's the address you'll enter on your printer (it's also copied to your clipboard).

> ⚠️ **Don't use `localhost` or `127.0.0.1` on the printer.** Those words mean "this same
> device", so on a printer they point at the printer itself, not at your PC.

> 💡 Set up a **fixed address** for your PC so this address never changes. See
> [Installation guide → Recommended: give your PC a fixed address](installation.md#recommended-give-your-pc-a-fixed-address).

## Step 2 – Check the printer can reach Spoolman

The easiest test: on **your phone**, connected to the **same Wi-Fi as the printer**, open the address
from step 1 in the browser. If Spoolman appears, your printer can reach it too.

If it doesn't load, see
[Troubleshooting → My printer or phone can't connect](troubleshooting.md#my-printer-or-phone-cant-connect).

For a full test without a printer, run the [printer simulator](testing-with-simulated-printers.md#testing-over-the-network)
from another computer on the network.

---

## Using Spoolman on your phone

Spoolman works in your phone's web browser, so you can check spools, adjust weights or scan labels
standing next to the printer. Nothing needs to be installed on the phone.

### 1. Set the PC's network to Private

Windows treats **Public** networks (cafés, airports) as untrusted and can block phones and printers
from reaching the PC. Your home network should be **Private**:

1. On the Spoolman PC, open **Settings → Network & internet**.
2. Click **Wi-Fi** (or **Ethernet** if the PC is plugged in with a cable), then click the network
   you're connected to (on Wi-Fi: **[your network] properties**).
3. Under **Network profile type**, choose **Private network**.

   On Windows 10 this is called **Network profile → Private**.

> 💡 Only do this for your own home network, never for public Wi-Fi.

### 2. Open Spoolman on the phone

1. Connect the phone to the **same Wi-Fi** as the PC (not mobile data, and not a guest network).
2. In the phone's browser, type the address from
   [step 1](#step-1--get-spoolmans-address), e.g. `http://192.168.1.50:7912`.
3. **Add it to your home screen** so it opens like an app:
   - **iPhone (Safari):** Share button → **Add to Home Screen**
   - **Android (Chrome):** ⋮ menu → **Add to Home screen**

If the page doesn't load, turn off any VPN on the phone and the PC, and see
[Troubleshooting → My printer or phone can't connect](troubleshooting.md#my-printer-or-phone-cant-connect).
For QR labels that open on the phone, see
[QR codes open "localhost"](troubleshooting.md#qr-codes-open-localhost-or-dont-work-on-my-phone).

---

## Klipper with Mainsail or Fluidd (Moonraker)

Works with any Klipper printer that uses Moonraker – including Voron, RatRig, Sovol, Elegoo
Neptune 4, Creality K1 / K2 with Klipper access, and printers running Mainsail, Fluidd or
KlipperScreen.

### 1. Tell Moonraker where Spoolman is

1. Open Mainsail or Fluidd in your browser.
2. Go to the configuration files:
   - **Mainsail:** **Machine** (in the left menu)
   - **Fluidd:** **Configuration** (the `{ }` icon)
3. Open **`moonraker.conf`** and add these lines at the end, using **your** address from step 1:

   ```ini
   [spoolman]
   server: http://192.168.1.50:7912
   #   How often (in seconds) Moonraker sends filament use to Spoolman while printing.
   sync_rate: 5
   ```

4. Click **Save & Restart**.

Mainsail and Fluidd now show a **Spoolman** panel (or a spool icon) on the dashboard where you can
pick the loaded spool.

### 2. (Optional) Choose the spool from G-code or macros

Add these macros to `printer.cfg` to switch spools from the console, macros, or your slicer's
filament start G-code:

```ini
[gcode_macro SET_ACTIVE_SPOOL]
gcode:
  {% if params.ID %}
    {% set id = params.ID|int %}
    {action_call_remote_method(
       "spoolman_set_active_spool",
       spool_id=id
    )}
  {% else %}
    {action_respond_info("Parameter 'ID' is required")}
  {% endif %}

[gcode_macro CLEAR_ACTIVE_SPOOL]
gcode:
  {action_call_remote_method(
    "spoolman_set_active_spool",
    spool_id=None
  )}
```

Now `SET_ACTIVE_SPOOL ID=12` selects spool #12. The spool ID is shown in Spoolman and on your
labels.

**Tip:** in your slicer, put `SET_ACTIVE_SPOOL ID=12` in each filament profile's *start G-code*, so
choosing the filament in the slicer also selects the right spool.

### 3. Print!

Select the loaded spool, start a print, and watch its remaining weight go down in Spoolman.

More details: [Moonraker's Spoolman documentation](https://moonraker.readthedocs.io/en/latest/configuration/#spoolman).

### Fluidd/Mainsail shows a "CORS" or "blocked" error

Normally Mainsail and Fluidd talk to Spoolman *through* Moonraker, so this isn't needed. If they
show an error about a blocked request or CORS anyway, allow their address in Spoolman's settings:

1. **Spoolman Manager → 7 – Edit settings**
2. Find the `SPOOLMAN_CORS_ORIGIN` line, remove the `#` at the start, and enter the address you
   use to open Mainsail/Fluidd, with `http://` and without a slash at the end:
   ```ini
   SPOOLMAN_CORS_ORIGIN=http://192.168.1.60
   ```
   Several addresses can be separated with commas.
3. Save, close Notepad, and choose **Yes** to restart Spoolman.

---

## OctoPrint

1. In OctoPrint, open **Settings (🔧) → Plugin Manager → Get More…**
2. Search for **Spoolman** and install the
   [Spoolman plugin](https://github.com/mdziekon/octoprint-spoolman). Restart OctoPrint when asked.
3. Open **Settings → Spoolman** and enter your address from step 1 as the **Spoolman server
   URL**, e.g. `http://192.168.1.50:7912`. Save.
4. A **Spoolman** panel appears in the sidebar. Select the spool for each tool before printing.

---

## Home Assistant

The [Spoolman integration for Home Assistant](https://github.com/Disane87/spoolman-homeassistant)
(install via HACS) shows your spools as sensors – great for "running low" notifications. When it
asks for the Spoolman URL, enter your address from step 1.

---

## Other printers and software

| Printer / software | Status |
|---|---|
| **Klipper** (Mainsail, Fluidd, KlipperScreen) | ✅ Built in via Moonraker (see above) |
| **OctoPrint** (any printer) | ✅ With the Spoolman plugin (see above) |
| **[OctoEverywhere](https://octoeverywhere.com/spoolman)** | ✅ Supported |
| **Bambu Lab** (A1, A1 mini, P1S, P1P, P2S, X1, H2D) | ✅ With the built-in Bambu Lab bridge – see [Bambu Lab printers](bambu-lab.md) |
| **Prusa (PrusaLink/Connect), stock Creality OS** | ❌ No built-in Spoolman support. Use Spoolman manually (weigh spools, or enter the grams each print used), or look for community add-ons. |
| **Your own scripts** | ✅ Spoolman has a full [REST API](https://donkie.github.io/Spoolman/). On Windows it's at `http://<address>:7912/api/v1/` |

See the "Spoolman integrates with" list in the
[official Spoolman README](https://github.com/Donkie/Spoolman#readme) for the latest integrations.

Whatever software you connect: always use the **network address** from step 1, never `localhost`.
