# Using Spoolman

A beginner's guide to keeping track of your filament with Spoolman.

- [How Spoolman organizes things](#how-spoolman-organizes-things)
- [A quick tour](#a-quick-tour)
- [First-time setup (2 minutes)](#first-time-setup-2-minutes)
- [Adding your first spool](#adding-your-first-spool)
- [Keeping the remaining weight up to date](#keeping-the-remaining-weight-up-to-date)
- [Locations: where is that spool?](#locations-where-is-that-spool)
- [Labels and QR codes](#labels-and-qr-codes)
- [Finding spools: search, group and filter](#finding-spools-search-group-and-filter)
- [Empty spools and archiving](#empty-spools-and-archiving)
- [Extra fields](#extra-fields)
- [Using Spoolman on your phone or another computer](#using-spoolman-on-your-phone-or-another-computer)
- [Tips](#tips)

> Spoolman's screens are updated regularly, so a button may look slightly different from what's
> described here. The ideas stay the same. The official
> [Spoolman wiki](https://github.com/Donkie/Spoolman/wiki) has more in-depth information.

---

## How Spoolman organizes things

Spoolman uses three kinds of records. Understanding them makes everything else easy:

```
Manufacturer        Filament                         Spool
(the brand)    →    (the product, one per color) →   (the physical roll on your shelf)

Prusament      →    Prusament PLA Galaxy Black   →   Spool #12 – 640 g left – Shelf A
                                                 →   Spool #13 – 1000 g left – Dry box
```

| Record | What it is | Example |
|---|---|---|
| **Manufacturer** | The company that makes the filament. Also remembers how much its *empty* spools weigh. | Prusament, eSun, Bambu Lab, Polymaker |
| **Filament** | A specific product **in one color**: material, color, diameter, density, price, print temperatures. | *eSun PLA+ Fire Engine Red, 1.75 mm, 1 kg* |
| **Spool** | One physical roll you own. Tracks how much is left, where it is, and when you used it. | *Spool #7: 312 g remaining, in the dry box* |

If you buy five rolls of the same red PLA, that's **one filament** and **five spools**.

## A quick tour

Spoolman has a few main pages, available from the menu:

| Page | What it's for |
|---|---|
| **Library** | Your inventory. Switch between **Spools**, **Filaments** and **Manufacturers** to view, add, edit and delete them. |
| **Dashboard** | Your spools as cards, grouped by location (or another field). Drag a card to move a spool to a different location. |
| **Labels** | The **Label designer**: design and print stickers with QR codes for your spools. |
| **Settings** | Currency, the address used in QR codes, extra fields, and more. |

## First-time setup (2 minutes)

Open **Settings** and check these:

1. **Currency** – enter your three-letter currency code, such as `USD`, `EUR`, `GBP` or `AUD`. Used
   for filament prices.
2. **Base URL** (the address used for QR codes) – set this to the address from
   **Start menu → Spoolman → Spoolman address for printers**, for example
   `http://192.168.1.50:7912`.
   **This matters on Windows:** if you leave it empty, the QR codes on your labels may point to
   `localhost`, which only works on the PC itself – not when you scan them with your phone.

## Adding your first spool

Click **Add spools** (on the **Library → Spools** page). Spoolman guides you through two steps.

### Step 1 – Choose the filament

Start typing the brand and product, e.g. `esun pla+ red`.

Spoolman searches its own catalog **and** the free community catalog
[**SpoolmanDB**](https://github.com/Donkie/SpoolmanDB), which lists thousands of filaments with
their correct weight, density, diameter, color and spool weight already filled in. Pick the right
one and Spoolman adds the filament (and the manufacturer) to your catalog for you.

Can't find it? Create a new filament yourself. Fill in at least:

- **Manufacturer** – type a name; a new one is created if it doesn't exist yet
- **Name** – include the color (*"PLA+ Fire Engine Red"*) – it's what tells your filaments apart
- **Material** – PLA, PETG, ABS, TPU…
- **Color**
- **Diameter** – almost always 1.75 mm
- **Density** – used to convert between length and weight. PLA ≈ 1.24, PETG ≈ 1.27,
  ABS ≈ 1.04, TPU ≈ 1.21 g/cm³
- **Net weight** – the weight of filament on a new spool, e.g. 1000 g
- **Spool weight** – what the *empty* spool weighs (often 150–250 g). Needed if you want to weigh
  spools on a scale – see below.

### Step 2 – Spool details

- **How many** spools of this filament you're adding
- **Remaining weight** – leave as-is for a brand-new spool. For a partly used spool, see
  [weighing a spool](#option-1--weigh-the-spool-on-a-kitchen-scale)
- **Location** – where you keep it, e.g. *Shelf A* or *Dry box 1* (optional, but very handy)
- **Price**, **Lot Nr** (batch number from the box) and a **comment** – all optional

Save, and your spool appears in the library with an **ID number** (#1, #2, …). Printers and labels
use this number to identify the spool.

> 💡 **Adding many spools at once?** Add one, then use **Duplicate** on it, or set the quantity in
> step 2.

## Keeping the remaining weight up to date

Spoolman can only show what's left if it knows what you used. There are three ways:

### Option 1 – Weigh the spool on a kitchen scale

The most accurate way, especially for spools you already own.

1. Put the whole spool (filament + spool) on a scale.
2. In Spoolman, open the spool and choose **Adjust weight**.
3. Enter the scale reading as the **Measured weight**. Spoolman subtracts the empty spool weight
   and calculates the remaining filament.

This only works if the filament (or its manufacturer) has a **spool weight** set. Filaments from
SpoolmanDB usually do.

### Option 2 – Enter what a print used

After a print, open the spool, choose **Adjust weight**, and enter the grams (or length) the print
used – your slicer shows this before you print.
A **positive** number uses filament up; a **negative** number adds it back (e.g. to correct a
mistake).

### Option 3 – Let your printer do it automatically ⭐

If your printer runs **Klipper** (Mainsail/Fluidd) or **OctoPrint**, it can tell Spoolman exactly how
much filament every print uses, in real time. You just choose which spool is loaded – the rest is
automatic.

See [**Connecting your 3D printers**](connecting-printers.md).

## Locations: where is that spool?

Give every spool a **Location**, like *Shelf A*, *Dry box*, *Drawer 2*, or *Printer – MK4*.

- The **Dashboard** shows spools grouped by location. **Drag** a spool card to another location
  when you move it.
- On the **Library** page you can group and filter by location.

## Labels and QR codes

Stick a label on each spool so you can identify it instantly – and open it in Spoolman by scanning
it with your phone.

1. Go to **Labels** and click **Create your first label** to open the **Label designer**.
2. Choose the **Label size** (for example 50 × 25 mm) and **Label type**, and add what you want on it:
   the QR code, filament name, material, color swatch, spool ID and so on. Any spool, filament or
   manufacturer field can be used.
3. Select the spools to print labels for (tip: *"Select spools added in the last 24 hours"*), and
   click **Print**.

Works with regular printers on sticker sheets, or with label printers – use your browser's print
dialog to pick the printer and paper size.

**Scanning:** point your phone's camera at a label and tap the link that appears – the spool opens
in Spoolman. (Your phone must be on the same Wi-Fi, and the
[Base URL](#first-time-setup-2-minutes) must be set.) Spoolman also has a built-in
**QR Code Scanner**, but browsers only allow camera access on secure (`https://`) pages, so on most
home setups your phone's normal camera app is the easier way.

**NFC tags:** Spoolman can also link NFC tags (**Tags**) to spools or filaments, so tapping a tag on
a reader opens the spool. See the [Spoolman wiki](https://github.com/Donkie/Spoolman/wiki) for
supported readers.

## Finding spools: search, group and filter

On the **Library** page:

- **Search spools…** – type any part of a name, material, color or location
- **Group** by filament, material, manufacturer, location and more
- **Sort** by last used, remaining weight, and so on
- **Show Archived** / **Show lot numbers** – show extra information when you need it

Spools that are running low are highlighted, so you know what to reorder. You can set the
"running low" weight in **Settings**.

## Empty spools and archiving

When a spool is finished, **Archive** it instead of deleting it. It disappears from your everyday
views but keeps its history (how much it cost, when you used it). Turn on **Show Archived** to see
archived spools again, and **Unarchive** to bring one back.

> A filament can't be deleted while spools still use it (archiving them isn't enough). That's to
> protect your history.

## Extra fields

Want to track something Spoolman doesn't have a field for – drying date, nozzle used, the store you
bought it from, "opened" yes/no? Go to **Settings → Extra Fields** and add your own text, number,
date or choice fields to spools, filaments or manufacturers. Text and choice fields can also be used
for grouping in the library.

## Using Spoolman on your phone or another computer

Any device on your home network can use Spoolman – just open the address from
**Start menu → Spoolman → Spoolman address for printers** in its web browser, e.g.
`http://192.168.1.50:7912`.

On a phone, use your browser's **Add to Home Screen** option to get an app-like icon.

Several people and printers can use Spoolman at the same time, and changes appear on every screen
right away.

## Tips

- **Weigh partly used spools** when you first add them – it's the fastest way to get an accurate
  inventory.
- **Set spool weights** on your manufacturers, so weighing works for all their filaments.
- **Check your backups** – Spoolman makes one every night automatically. See
  [Settings and maintenance](settings-and-maintenance.md#backups).
- **Old interface:** if the new interface misbehaves, you can switch back to the previous one – see
  [Settings and maintenance](settings-and-maintenance.md#switching-to-the-previous-web-interface).
- **Language:** Spoolman follows your browser's language, and is available in many languages.
