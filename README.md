# Auto Trim for zMod

Automatic first-layer Z offset management for Flashforge AD5X, AD5M and AD5M Pro printers running zMod.

Version 3.9.29 (2027-01-01). Release history: [CHANGELOG.md](CHANGELOG.md). Downloads: [Releases](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/releases). Printers running Forge-X or Kiln OS have their own editions: see [Forge-X edition](#forge-x-edition) and [Kiln OS edition](#kiln-os-edition).

This page describes the newest release. If a setting in it is not in your `auto_trim.cfg`, your file is older: type `AUTO_TRIM_STATUS` in the console to see its version, and see [What an older version is missing](#what-an-older-version-is-missing).

## Contents

1. [What Auto Trim does](#what-auto-trim-does)
2. [Requirements](#requirements)
3. [Installation](#installation)
   - [1. Upload the file](#1-upload-the-file)
   - [2. Include it](#2-include-it)
   - [3. Set three zMod settings](#3-set-three-zmod-settings)
   - [4. Restart and check](#4-restart-and-check)
   - [5. Set up OrcaSlicer](#5-set-up-orcaslicer)
   - [6. Re-slice](#6-re-slice)
4. [Your first print](#your-first-print)
5. [What happens when a print starts](#what-happens-when-a-print-starts)
   - [How long it takes](#how-long-it-takes)
6. [How the offset is built and learned](#how-the-offset-is-built-and-learned)
   - [The calibration and the trims](#the-calibration-and-the-trims)
   - [Where a correction goes](#where-a-correction-goes)
   - [Starting adjustments per filament](#starting-adjustments-per-filament)
   - [When the first layers count as done](#when-the-first-layers-count-as-done)
   - [Nozzle sizes](#nozzle-sizes)
7. [Bed mesh](#bed-mesh)
   - [KAMP](#kamp)
   - [SAVED](#saved)
   - [AUTO](#auto)
   - [Which mesh to choose](#which-mesh-to-choose)
   - [Saving a mesh and choosing which one](#saving-a-mesh-and-choosing-which-one)
   - [One mesh per material](#one-mesh-per-material)
   - [Prints with several materials](#prints-with-several-materials)
   - [One mesh per bed temperature](#one-mesh-per-bed-temperature)
   - [Mesh checks](#mesh-checks)
   - [Optional bed check](#optional-bed-check)
   - [Denser mesh](#denser-mesh)
   - [Dense base mesh](#dense-base-mesh)
   - [Following the mesh more closely](#following-the-mesh-more-closely)
8. [Probe speed](#probe-speed)
9. [Bed heat soak](#bed-heat-soak)
   - [How SOAK=AUTO decides](#how-soakauto-decides)
   - [Measuring your bed](#measuring-your-bed)
10. [Nozzle cleaning and wipes](#nozzle-cleaning-and-wipes)
    - [On the AD5X: the trash chute](#on-the-ad5x-the-trash-chute)
    - [On the AD5M and AD5M Pro](#on-the-ad5m-and-ad5m-pro)
11. [Purge line](#purge-line)
12. [Safety stops and messages](#safety-stops-and-messages)
    - [Stops before the print](#stops-before-the-print)
    - [Stops of a command](#stops-of-a-command)
    - [Notices](#notices)
    - [Information lines](#information-lines)
13. [Build plate](#build-plate)
14. [Commands](#commands)
15. [Start options](#start-options)
16. [Advanced settings](#advanced-settings)
17. [zMod versions](#zmod-versions)
    - [zMod 1.7.5](#zmod-175)
    - [zMod 1.7.7 and Klipper 14](#zmod-177-and-klipper-14)
    - [zMod 1.7.8: no SKIP_LEVELING](#zmod-178-no-skip_leveling)
18. [Shape mesh addon (optional)](#shape-mesh-addon-optional)
    - [What the addon does](#what-the-addon-does)
    - [Addon requirements](#addon-requirements)
    - [Installing the addon](#installing-the-addon)
    - [Removing the addon](#removing-the-addon)
    - [Updates and the addon](#updates-and-the-addon)
19. [Updating Auto Trim](#updating-auto-trim)
    - [What an older version is missing](#what-an-older-version-is-missing)
20. [Forge-X edition](#forge-x-edition)
21. [Kiln OS edition](#kiln-os-edition)
22. [Deep Calibration](#deep-calibration)
23. [Reporting problems](#reporting-problems)
24. [Repository files](#repository-files)
25. [Credits](#credits)

## What Auto Trim does

Before a print, the printer touches the bed with the nozzle at a grid of points. That grid, the bed mesh, describes the shape of the bed, so the printer can follow its dips and rises while it prints. The mesh does not decide how far the nozzle sits above the bed on the first layer. That is the Z offset:

- **Too high:** the first layer comes out as round lines with gaps between them, and does not stick.
- **Too low:** the lines are squashed thin, the nozzle scrapes the bed, and the extruder can click or clog.
- **Right:** flat lines that just touch each other, with a smooth surface.

The right offset is not fixed. It differs between filaments (PETG usually wants a little more room than PLA), and it changes when you swap a nozzle or a build plate. Auto Trim takes care of it in four ways:

1. **It keeps a base offset for your printer**, the calibration, and a small adjustment for each filament, the trim. Every print starts at calibration + trim for the filament set in the slicer.
2. **It prepares the bed and nozzle before measuring:** it cleans the nozzle and lets it cool, so nothing oozing touches the bed, waits for the bed to settle if you want it to, and probes at a slow, precise speed.
3. **It checks the measurement:** a mesh that varies too much (a lifted plate, something under it) stops the print before anything is printed.
4. **It learns from you:** when you babystep during the first layer, Auto Trim saves that correction, so the next print with that filament starts where you left off.

Example: a PLA first layer looks slightly high, and you lower the nozzle by 0.02 mm while it prints. Auto Trim saves the correction, and the next PLA print starts 0.02 mm lower. After a few prints you rarely need to touch it.

## Requirements

| | |
|---|---|
| Printer | Flashforge AD5X, AD5M or AD5M Pro |
| Firmware | [zMod](https://github.com/ghzserg/zmod) 1.7.1 or newer, including 1.7.5, 1.7.7 (Klipper 14) and 1.7.8. See [zMod versions](#zmod-versions) |
| Tested on | AD5X with Flashforge firmware 3.1.0 and zMod 1.7.5 and 1.7.7 |
| Screen | GuppyScreen or HelixScreen. With the native Flashforge screen, zMod hands prints to the Flashforge firmware, which Auto Trim does not support |
| Slicer | OrcaSlicer. Any slicer works if it can fill in the same values; the G-code below uses OrcaSlicer placeholders |
| Slicer setting | Label objects turned on (recommended), so the mesh and the purge line can be placed around your parts |

Not for Forge-X or Kiln OS: see [Forge-X edition](#forge-x-edition) and [Kiln OS edition](#kiln-os-edition).

**Status:** tested in a Klipper simulation of the print start (fresh installs, restarts, every safety stop, every mesh mode, different temperatures and filaments) and in daily use on AD5X printers. Watch the console on your first few prints, and please report anything unexpected (see [Reporting problems](#reporting-problems)).

## Installation

### 1. Upload the file

Download `zmod_auto_trim_v<version>_release.zip` from [Releases](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/releases) (or `auto_trim.cfg` from this page). In Fluidd or Mainsail, open Configuration > `mod_data` and upload `auto_trim.cfg`.

### 2. Include it

Open `user.cfg` in the same folder and add this as the very first line, then save:
```
[include auto_trim.cfg]
```

### 3. Set three zMod settings

Run this once in the console:
```
SAVE_ZMOD_DATA DISABLE_PRIMING=1 MESH_TEST=0 PRINT_LEVELING=0
```

| Setting | Set to | Why |
|---|---|---|
| `DISABLE_PRIMING` | 1 | zMod would otherwise draw its own purge line inside `START_PRINT`, before Auto Trim has set the height. Auto Trim draws its own line after |
| `MESH_TEST` | 0 | Auto Trim checks the mesh itself. The zMod test would add another heat-and-cool cycle |
| `PRINT_LEVELING` | 0 | zMod would otherwise make its own mesh, with a hot nozzle and too early. Auto Trim makes the mesh at the right moment |

If one of these is wrong, Auto Trim stops the print before it cleans the nozzle or probes, and tells you which one to fix.

### 4. Restart and check

Type `RESTART` in the console. Then type `AUTO_TRIM_STATUS`: you should see a line starting `AUTO TRIM v` with the version number.

### 5. Set up OrcaSlicer

**Machine start G-code** (Printer settings > Machine G-code > Machine start G-code). Replace everything with:
```
START_PRINT EXTRUDER_TEMP=[nozzle_temperature_initial_layer] BED_TEMP=[bed_temperature_initial_layer_single] SKIP_LEVELING=True
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]}
SET_PRINT_STATS_INFO TOTAL_LAYER=[total_layer_count]
```

| Line | What it does |
|---|---|
| `START_PRINT ... SKIP_LEVELING=True` | zMod's own start: homes the printer and heats the bed and nozzle. It must not mesh here, because Auto Trim meshes later, after the nozzle has been cleaned and cooled. `SKIP_LEVELING=True` stops it on zMod 1.7.7 and older. zMod 1.7.8 removed `SKIP_LEVELING`; the same line still works there (see [zMod 1.7.8](#zmod-178-no-skip_leveling)) |
| `AUTO_TRIM_PREPARE MATERIAL=...` | Auto Trim's preparation: nozzle clean, optional bed soak, mesh, checks, offset and purge line. `MATERIAL` tells it which filament adjustment to use, and `NOZZLE` which nozzle size (see [Nozzle sizes](#nozzle-sizes)). `FIRST_LAYER_MIN` and `FIRST_LAYER_MAX` tell it where the whole first layer is, skirt and brim included, so the purge line stays clear of them (see [Purge line](#purge-line)). Other options go at the end of this line (see [Start options](#start-options)) |
| `SET_PRINT_STATS_INFO TOTAL_LAYER=...` | Tells the printer how many layers the print has |

Options such as `SOAK=` and `MESH=` always go at the end of the `AUTO_TRIM_PREPARE` line, never on `START_PRINT` (zMod reads `MESH=` there as the name of a saved mesh to load). For example, with the bed heat soak and the [shape mesh addon](#shape-mesh-addon-optional):
```
START_PRINT EXTRUDER_TEMP=[nozzle_temperature_initial_layer] BED_TEMP=[bed_temperature_initial_layer_single] SKIP_LEVELING=True
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=SHAPE
SET_PRINT_STATS_INFO TOTAL_LAYER=[total_layer_count]
```

**Keep each command on one line,** with all its options. The box in OrcaSlicer wraps long lines on the screen, which is fine, but a line break inside the `START_PRINT` or `AUTO_TRIM_PREPARE` line cuts off every option after it.

**Layer change G-code** (same page). Add:
```
SET_PRINT_STATS_INFO CURRENT_LAYER={layer_num + 1}
```
This tells Auto Trim exactly when the first layers are finished, which is when it saves your corrections. Without it, Auto Trim judges by nozzle height instead, which a colour change or a long lift on the first layer can confuse (see [When the first layers count as done](#when-the-first-layers-count-as-done)).

**Machine end G-code.** Replace everything with:
```
AUTO_TRIM_LEARN
END_PRINT
```
`AUTO_TRIM_LEARN` saves the corrections of prints too short to reach layer 3, and sets the offset back to 0.

Keep the `START_PRINT` and `END_PRINT` lines exactly as they are: zMod checks every print file for them. The same lines work on the AD5X, AD5M and AD5M Pro.

**Other OrcaSlicer settings:**
- **Label objects:** turn it on (Process > Others > Label objects). It tells the printer where your parts are, for the mesh and the purge line.
- **Filament type:** check that every filament profile has the right type (PLA, PETG, TPU...). That is how Auto Trim picks the adjustment and the saved mesh. Use letters, digits, `-`, `_` and `+` only, and no spaces.
- **Old offset lines:** if the Filament start G-code of any filament profile contains `SET_GCODE_OFFSET`, delete those lines. They would override Auto Trim.

### 6. Re-slice

Files sliced before the change contain the old start code. Slice them again.

## Your first print

The first print sets the base offset of your printer. Use PLA and something with a large flat first layer, for example a 100 x 100 mm square one layer thick.

**1. Start the print.** After the mesh, the console shows the offset it starts with:
```
AUTO TRIM: PLA offset = calibration 0.0 (default) + trim 0.0 + drift 0.0 = 0.0
```
`0.0` is a starting value (`default_calibration`), the same on every printer. Measured AD5X calibrations are close to it (0.005 at the stock probe speed, -0.013 at 1 mm/s), so the first layer usually needs little or no babystepping. Auto Trim does not take zMod's saved Z offset as a starting point: that value often comes from the stock firmware or the screen and changes with every babystep, so it says nothing reliable about the first layer.

**2. Watch the first layer** and adjust the nozzle height with babysteps of 0.01 to 0.02 mm (Fluidd, Mainsail or the screen) until it looks right. Hold each change for a few seconds of printing before judging it.

| What you see | It means | Do this |
|---|---|---|
| Round lines with gaps between them, lines not sticking | Too high | Babystep down (closer) |
| Thin, see-through lines, rough ridges, nozzle scraping, extruder clicking | Too low | Babystep up (away) |
| Flat lines that just touch each other, smooth surface | Right | Leave it |

**3. Keep printing.** When layer 3 starts, the correction is saved:
```
AUTO TRIM: first 2 layers printed (now on layer 3), learning the first-layer offset
AUTO TRIM: calibration 0.0 -> -0.02 (babysteps -0.02)
```
At the end of the print the offset is set back to 0. Your next print starts at `-0.02`.

If you already know the right offset, you can set it before the first print:
```
AUTO_TRIM_SET CALIBRATION=0.23
```

**Cancelled prints:** a print cancelled during the first two layers teaches nothing, so a failed first layer cannot store a bad value. If it was the first print (on this printer, or with a new nozzle size), the next one still counts as the first print. A print cancelled later keeps its first-layer correction, because it was already saved. If you found the right height on the first layer and then cancelled, read the current offset in Fluidd and save it with `AUTO_TRIM_SET CALIBRATION=<value>`.

## What happens when a print starts

Nothing needs to be done during these steps. They take a few minutes, longer with the bed soak on.

On the AD5X, the nozzle is cleaned at the trash chute, so nothing hot or oozing is ever held over the bed:

| Step | What the printer does | Why |
|---|---|---|
| 1 | Homes, heats the bed and nozzle | zMod's `START_PRINT`. zMod's own nozzle pre-clean is skipped, because Auto Trim cleans the nozzle in steps 2 to 4 |
| 2 | Rises to Z 20, moves to the trash chute, purges 10 mm (`trash_purge`, for a 0.4 nozzle, see [Nozzle sizes](#nozzle-sizes)) and wipes the nozzle on the rubber pad while it is hot | Clears old filament, and removes the purged strand before it can cool and fall onto the bed |
| 3 | Waits at the chute while the nozzle cools to 121 C, wiping it every 70 C on the way | Ooze is removed in stages as it forms, instead of building into one long string |
| 4 | Wipes the cooled nozzle a final time | The nozzle is clean and no longer oozing when probing starts |
| 5 | Optional: waits for the bed to settle (bed heat soak, off by default) | A freshly heated plate keeps moving for minutes. See [Bed heat soak](#bed-heat-soak) |
| 6 | Measures the bed: a KAMP mesh of your print area, by default | See [Bed mesh](#bed-mesh) |
| 7 | Checks the mesh | It must cover the print and stay within a normal range |
| 8 | Sets the Z offset | Calibration + filament trim (+ the shift found by the optional bed check or the saved-mesh check) |
| 9 | Rises to Z 20, returns to the chute, reheats, pushes the filament back to the tip, wipes, and re-zeroes the load cell | The nozzle reaches the print ready to extrude and clean, and zMod's collision protection starts from a fresh zero |
| 10 | Draws a purge line outside the print area | Primes the nozzle where it cannot touch your parts, supports, brims or skirts |
| 11 | Prints | You can babystep during the first layer |
| 12 | Saves the first-layer corrections when layer 3 starts, and sets the offset back to 0 at the end | Improves the start of the next print |

On the AD5M and AD5M Pro, which have no trash chute, steps 2 to 4 use zMod's standard nozzle clean (wipe hot, then cool), and in step 9 the nozzle reheats above the start of the purge line, outside the print area.

The nozzle is heated, cooled and reheated once each. That is the minimum: purging needs a hot nozzle, probing needs a cool one, and printing needs a hot one. For filaments printed above 230 C, the nozzle cools to 151 C instead of 121 C.

### How long it takes

Measured on an AD5X from a cold start, bed 55 C and nozzle 220 C:

| Part of the start | Time |
|---|---|
| Heating the bed and nozzle (`START_PRINT`) | 1.5 to 2 minutes. The nozzle heats together with the bed and is ready about 15 seconds after it |
| Nozzle clean and cool-down | 1.5 minutes, most of it cooling to 121 C |
| Probing a mesh at 1 mm/s | 11 to 14 seconds per point: about 2 minutes for 9 points, about 5 for 25 |
| Reheating and the last wipe | 1 minute |

**To make it shorter:**
- **Use a saved mesh for large prints.** Probing is the longest part. `MESH=AUTO` replaces a large KAMP mesh with a 5-point check, estimated at a minute and a half. It works best with [one mesh per material](#one-mesh-per-material).
- **Leave `CHECK` off** (the default). A freshly probed mesh does not need checking again.
- **`COOL_WIPE_STEP=0`** skips the wipes while the nozzle cools, for filaments that barely ooze.
- **With the bed heat soak on,** the soak is usually the longest wait, and the nozzle clean runs during it.

**The first heat-up cannot be skipped.** The nozzle is also the probe, so old plastic on its tip would be measured as bed. It has to be purged and wiped off while it is hot.

## How the offset is built and learned

### The calibration and the trims

The offset of every print is:

**offset = calibration + trim of the filament** (+ drift, only with the optional bed check or a saved mesh)

| Word | Meaning | Example |
|---|---|---|
| Calibration | The base offset of your printer, learned from PLA prints | `0.23` |
| Trim | How much a filament differs from PLA | PETG `+0.025` |
| Drift | How much the bed moved between the mesh and an optional re-check (`CHECK=AREA`), or since a saved mesh was made (`MESH=SAVED`). 0 otherwise | `0.004` |
| Babystep | A small change of the nozzle height while printing, from Fluidd, Mainsail or the screen | "lower by 0.01" |

Example: calibration `0.23` + PETG trim `0.025` = `0.255`.

### Where a correction goes

| You babystep while printing... | It changes... | Effect |
|---|---|---|
| PLA | the calibration | Every filament moves with it |
| Any other filament | only the trim of that filament | Only that filament changes |
| The first print after installation, or with a new nozzle size (any filament), until its first layers have been learned | the calibration | The starting value was only an estimate |

Example:
- Your calibration is `0.23`, and PETG starts at its default trim of `+0.025`, so PETG prints at `0.255`.
- PETG looks a little low, so you babystep up `+0.01`. Its trim becomes `+0.035`.
- Next PETG print: `0.23 + 0.035 = 0.265`. Your PLA is unaffected.
- Later you fit a new nozzle, and a PLA print needs `-0.02`. The calibration becomes `0.21`. Now PLA prints at `0.21` and PETG at `0.21 + 0.035 = 0.245`: both moved together.

Corrections can be any size, up or down. Negative values are fine (for example a calibration of `-0.05`).

### Starting adjustments per filament

Until a filament has been printed and corrected, it starts with a typical adjustment relative to PLA (positive values raise the nozzle):

| Filament | Starts at |
|---|---|
| PLA | 0 (the base) |
| PLA-CF | -0.01 |
| PETG | +0.025 |
| PETG-CF | +0.04 |
| ABS | 0 |
| ASA | +0.01 |
| TPU | +0.025 |
| PA, PA-CF, PA6-CF, PA12-CF, PC | 0 |
| Anything else | 0 |

These are approximate community values. Your babystep corrections replace them.

### When the first layers count as done

Only corrections made during the first layers are learned. A change made later (for example to fix a later layer) applies to the rest of that print, but is not learned, and the console says so at the end:
```
AUTO TRIM: offset changed by 0.05 after the first layers, not learned (first-layer offset 0.0711 was learned)
```

How Auto Trim knows the first layers are done:
- **With the Layer change G-code** (recommended): when layer 3 starts.
- **Without it:** when the nozzle stays above Z 1.0 mm (about layer 5 at 0.2 mm layers) for two checks in a row, after it has been on the first layer, while printing. A short Z-hop or a pause does not count, but a colour change or a long lift on the first layer can still end the first layers early. The console says when layer numbers are missing.
- **Prints too short to get there:** learned at the end, by `AUTO_TRIM_LEARN`.

### Nozzle sizes

Each nozzle size keeps its own calibration, filament trims and learned drifts, so swapping between, say, a 0.4 and a 0.6 nozzle does not undo what was learned on the other one.

**Which nozzle a print uses:** `NOZZLE={nozzle_diameter[0]}` on the `AUTO_TRIM_PREPARE` line ([Installation step 5](#5-set-up-orcaslicer)) passes the nozzle size of the OrcaSlicer printer profile the file was sliced with. Without it, Auto Trim uses `nozzle_diameter` from the printer config, which is 0.4 unless you changed it. The console shows the size at the start (`preparing (0.6 mm nozzle, ...)`).

**A size used for the first time** starts from the 0.4 nozzle's values: its calibration and trims. As on the very first print, the babysteps of its first print go into that nozzle's calibration, whatever the filament. From then on it learns like the 0.4 nozzle: PLA changes its calibration, other filaments their own trim, and a filament it has not printed yet starts from the 0.4 nozzle's trim.
```
AUTO TRIM: PETG (0.6 mm nozzle) offset = calibration 0.05 (from the 0.4 nozzle) + trim 0.03 + drift 0.0 = 0.08
AUTO TRIM: calibration (0.6 mm nozzle) 0.05 -> 0.03 (babysteps -0.02)
```

The difference between sizes is usually small: the load cell probes with the nozzle itself, so a nozzle that sits higher or lower is measured on every print. What a size changes is the first-layer squish it wants and how its tip triggers the probe, typically a few hundredths of a millimetre.

**Purge amounts follow the nozzle:** the purge line (30 mm of filament from 0.8 mm high for a 0.4 nozzle) and the trash-chute purge (`trash_purge`, 10 mm for a 0.4 nozzle) scale with the nozzle size divided by 0.4: a 0.6 nozzle purges 1.5 times as much, a 0.2 half as much. The purge line height is kept between 0.4 and 1.2 mm.

`AUTO_TRIM_STATUS` lists the values of every nozzle size. `AUTO_TRIM_SET ... NOZZLE=0.6` sets them by hand. They are saved as `trim_calibration`, `trim_petg` and so on for the 0.4 nozzle, and with the size in hundredths of a millimetre added for others (`trim_calibration_n060`, `trim_petg_n060`).

## Bed mesh

The `MESH=` option on the `AUTO_TRIM_PREPARE` line decides how the bed is measured for each print. Auto Trim does not make the mesh itself: it runs zMod's KAMP or a full-bed mesh at the right moment (after the nozzle clean and the bed soak, at probing temperature and at the `probe_speed`), and then checks the result.

| Option | What happens |
|---|---|
| none, or `MESH=KAMP` (default) | A fresh adaptive mesh of your print area, for every print (zMod KAMP) |
| `MESH=FULL` | A fresh full-bed mesh, for every print |
| `MESH=SAVED` | A saved full-bed mesh, checked at 5 points instead of probed |
| `MESH=AUTO` | The saved mesh of the print's material. Without one: KAMP for small prints, the usual saved mesh for large ones, KAMP when nothing is saved. Needs no addon |
| `MESH=SHAPE` | Like KAMP, but only the grid points near your parts are probed; the rest come from the saved mesh. Needs the optional [shape mesh addon](#shape-mesh-addon-optional) |
| `MESH=<name>` | The saved mesh with that name, checked at 5 points, for example `MESH=pei` |

`AUTO`, `SAVED` and `SHAPE` use the saved mesh named after the filament type of the print when there is one (see [One mesh per material](#one-mesh-per-material)). `SAVED_MESH=<name>` next to `MESH=` picks another for that print.

### KAMP

KAMP (adaptive meshing) measures only the part of the bed you are printing on, plus a few millimetres. A small part gets a small mesh with few points; a large part gets more. The mesh is always fresh, so it shows the bed exactly as it is for this print. KAMP comes with zMod; from zMod 1.7.5 it sizes the mesh from the print file itself.

### SAVED

Probing a fresh mesh takes time: about 6.6 seconds per point on an AD5X at the stock probe speed (about 5.5 minutes for a full 7 x 7 mesh), and 11 to 14 seconds per point at the 1 mm/s `probe_speed`. `MESH=SAVED` skips it. Auto Trim loads a saved full-bed mesh and probes only 5 of its points, the ones nearest the corners and centre of your print area, to measure how far the whole bed has moved since the mesh was saved. That shift is added to the offset.
```
AUTO TRIM: loaded saved mesh 'auto' instead of probing
AUTO TRIM: checking 5 points at the print area corners and centre (7x7 mesh)
AUTO TRIM: KAMP-area check: 5 points, drift (average) 0.03, spread 0.02
AUTO TRIM: saved mesh matches the bed under this print (spread 0.02 mm), offset corrected by 0.03 mm
```

The saved mesh is never used blindly. A fresh KAMP mesh is probed instead, still before reheating, when:
- the 5 points disagree with each other by more than `saved_max_spread` (0.15 mm): the bed has changed shape since the mesh was saved, or
- the whole bed has moved by more than `max_drift` (0.3 mm): usually a different plate, or
- the saved mesh was replaced in this session (for example by a mesh zMod built under the same name).

To make a saved mesh, see [Saving a mesh and choosing which one](#saving-a-mesh-and-choosing-which-one).

### AUTO

`MESH=AUTO` works without the shape mesh addon. It takes the first of these that applies:
1. **The material has its own saved mesh** ([One mesh per material](#one-mesh-per-material)): that mesh, for every print size. In a print with several materials it is the mesh made for the bed temperature ([Prints with several materials](#prints-with-several-materials)).
2. **The print is small:** a KAMP mesh would need 16 points or fewer (`auto_kamp_points`), at the point spacing of the `probe_count` in your printer config: KAMP.
3. **There is a usual saved mesh:** the one chosen with `AUTO_TRIM_SAVED_MESH`, else `saved_profile` (`auto`), else `default`.
4. **Nothing is saved:** KAMP.

A saved mesh is always checked at 5 points first, as with `MESH=SAVED`, and a fresh KAMP mesh is probed when it no longer matches the bed. `SAVED_MESH=<name>` on the line replaces the meshes in steps 1 and 3 for that print.

Save your mesh as `auto` rather than `default`. zMod uses the name `default` for its own meshes and removes that mesh at the end of a print, so Auto Trim can only use it until then.

For example, with a 7 x 7 `probe_count` (points about 36 mm apart on an AD5X) and saved meshes named `auto` and `ASA`:

| Print | A KAMP mesh would need | `MESH=AUTO` uses |
|---|---|---|
| ASA, any size | | `ASA` (5-point check) |
| PLA, a 60 x 40 mm part | 3 x 3 = 9 points | KAMP |
| PLA, a 150 x 150 mm part | 6 x 6 = 36 points | `auto` (5-point check) |

The console shows the choice:
```
AUTO TRIM: preparing (0.4 mm nozzle, SAVED mesh (AUTO: ASA has its own saved mesh), TRASH clean, print 250/100 C)
AUTO TRIM: preparing (0.4 mm nozzle, SAVED mesh (AUTO: saved mesh for a bed at 100 C), TRASH clean, print 240/100 C)
AUTO TRIM: preparing (0.4 mm nozzle, KAMP mesh (AUTO: KAMP would need 9 points), TRASH clean, print 220/60 C)
AUTO TRIM: preparing (0.4 mm nozzle, KAMP mesh (AUTO: no saved mesh, so a new one is probed), TRASH clean, print 220/60 C)
```

### Which mesh to choose

- **`KAMP`** is the most accurate for each print, because the mesh is always fresh. Large prints take longer to probe, especially at 1 mm/s.
- **`AUTO`** is about as accurate for small prints and much faster for large ones, as long as the saved mesh was made in the same conditions: the same bed temperature, on a settled bed (`AUTO_TRIM_MESH_CALIBRATE` does both). If you print several materials, save [one mesh for each](#one-mesh-per-material). If the bed has changed, the 5-point check notices and a fresh KAMP mesh is probed anyway.
- **`SAVED`** always uses the saved mesh, whatever the print size.
- **`SHAPE`** (with the [addon](#shape-mesh-addon-optional)) is as accurate as KAMP under your parts and faster for parts that fill their rectangle only partly: diagonal, curved or L-shaped parts, or several small parts far apart.
- **`FULL`** measures the whole bed every print. Slower than KAMP and rarely needed: the first layer only touches the area KAMP measures.

Running a full mesh and KAMP together does not help: KAMP does not refine a full mesh, it builds its own, so the same area would be probed twice and only the KAMP mesh used. Choose one with `MESH=`.

### Saving a mesh and choosing which one

`MESH=SAVED`, `MESH=AUTO` and `MESH=SHAPE` use a saved full-bed mesh. The easiest way to make one, from a cold bed:
```
AUTO_TRIM_MESH_CALIBRATE BED=60
```
Use the bed temperature you print at. This cleans the nozzle, measures how long your bed takes to settle (see [Bed heat soak](#bed-heat-soak)), then probes a full mesh once the bed has settled, saves it and keeps it with `SAVE_CONFIG` (Klipper restarts). `NAME=` saves it under another name. `EXTRUDER=` is the nozzle temperature for the clean, 220 C unless you give one: raise it when a filament that prints hotter is loaded. If the bed never settles, no mesh is saved and your existing one is kept.

Or by hand: heat the bed to your printing temperature and let it settle for several minutes, run a full bed leveling from the zMod menu or `AUTO_FULL_BED_LEVEL` (saved as `auto`), then `SAVE_CONFIG`.

Save a new mesh after changing plates or re-levelling the bed screws.

**Which saved mesh is used:** the one named after the material of the print when there is one ([One mesh per material](#one-mesh-per-material)), else `auto`. To use another one instead of `auto`, for example one per build plate:
```
AUTO_TRIM_SAVED_MESH NAME=pei
```
The choice is kept across restarts, is the mesh `AUTO_TRIM_MESH_CALIBRATE` saves to, and is the mesh kept loaded while the printer is idle (see [zMod 1.7.8](#zmod-178-no-skip_leveling)). `AUTO_TRIM_SAVED_MESH` on its own shows which one is in use and lists the saved meshes; `AUTO_TRIM_SAVED_MESH RESET=1` goes back to `saved_profile` (set in `auto_trim.cfg`, `auto` by default). To use another mesh for one print only, name it on the start line with `SAVED_MESH=`.

### One mesh per material

A bed heated to 100 C does not have the same shape as one at 60 C, so each material can have its own saved mesh. Name the mesh after the filament type in OrcaSlicer and Auto Trim picks it for every print with that material:
```
AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=ASA EXTRUDER=250
AUTO_TRIM_MESH_CALIBRATE BED=60 NAME=PLA
```
Run each one from a cold bed (below 40 C). `BED=` is the first-layer bed temperature you print that material at. `EXTRUDER=` is the print temperature of the filament that is loaded, for the nozzle clean (220 C without it).

`MESH=SHAPE` is then the only mesh setting the start G-code needs, for every material:
```
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=SHAPE
```
Without the [shape mesh addon](#shape-mesh-addon-optional), use `MESH=AUTO` instead. It picks the mesh by material in the same way. Remove `SAVED_MESH=` from the line if it is there.

- **The name has to match the filament type**, the value `MATERIAL=` gets from OrcaSlicer (`PLA`, `PETG`, `ASA`, `PLA-CF`), not the name of the filament profile. Capitals do not matter, and `-` and `_` count as the same. A mesh called `asa_100` or `my ASA` is not matched.
- It applies to prints that use a saved mesh: `MESH=SHAPE`, `MESH=SAVED` and `MESH=AUTO`. `KAMP` and `FULL` probe a new mesh every time.
- It does not matter which mesh is loaded before the print.
- `SAVED_MESH=<name>` or `MESH=<name>` on the `AUTO_TRIM_PREPARE` line still decides for that print. Leave both out to have the mesh picked by material.
- Only meshes saved in `printer.cfg` count.

`material_mesh` in `auto_trim.cfg` sets what happens when a material has no mesh of its own. `MATERIAL_MESH=` on the `AUTO_TRIM_PREPARE` line changes it for the files sliced with it:

| `material_mesh` | The material has its own mesh | It has none |
|---|---|---|
| `AUTO` (default) | its mesh is used | the usual saved mesh is used (`AUTO_TRIM_SAVED_MESH`, else `saved_profile`) |
| `REQUIRED` | its mesh is used | the print stops before probing, and the message gives the command that saves one. Small prints with `MESH=AUTO` go on, because they use a KAMP mesh |
| `OFF` | not looked at | the usual saved mesh is used |

The console shows the choice:
```
AUTO TRIM: saved mesh 'ASA' picked for ASA
AUTO TRIM: saved mesh 'auto' (no saved mesh is named PETG)
```

### Prints with several materials

The start line stays the same. OrcaSlicer heats the bed for the hottest material on the first layer, and Auto Trim uses the saved mesh made for that temperature, whichever material the print starts with.

**In OrcaSlicer, set "Bed temperature type" to "By Highest Temp", and save a mesh for each material you print.**

For example, with saved meshes named `PLA`, `PETG` and `ASA`:

| Print | Bed | Mesh |
|---|---|---|
| PLA | 60 C | `PLA` |
| PLA and PETG | 80 C | `PETG` |
| PLA and ASA | 100 C | `ASA` |

The console shows it when the mesh is not the one of the first material:
```
AUTO TRIM: saved mesh 'ASA' picked for the bed temperature of this print, 100 C (it starts with PLA, which needs less)
```

**When another mesh is used:** the bed is more than 5 C above the temperature the first material's own mesh was made at, and the other mesh was made closer to the bed temperature, within 15 C.

- **Save the meshes with `AUTO_TRIM_MESH_CALIBRATE`.** From 3.9.28 it remembers the bed temperature of each mesh. For meshes saved before 3.9.28, or in zMod, Auto Trim goes by the usual bed temperature of the material (`material_beds` in `auto_trim.cfg`), and the bed has to be more than 10 C above it.
- **The usual bed temperatures** are 50 C for TPU, 60 C for PLA and SILK, 80 C for PETG and PCTG, 100 C for ABS, ASA and HIPS, and 110 C for PC. Change them in `material_beds` if you print at others. PA and PET are set to 0, which means only a remembered temperature counts.
- **Set the material of each IFS slot in zMod.** Up to 15 C above, another material's mesh is only used when that material is loaded, so a print with one material that is a little hotter than usual keeps its own mesh. When several meshes fit, one of a loaded material comes first, then the closest.
- **Materials with nearly the same bed temperature,** for example PETG and ASA at 90 C, can only be told apart when both meshes have a remembered temperature. Otherwise the mesh of the material the print starts with is used.
- **Materials that are not in `material_beds`** (PVA, for example) keep their own mesh until it is saved with `AUTO_TRIM_MESH_CALIBRATE`. Add the material to `material_beds` if your prints start with it.
- **No saved mesh fits:** the print is treated like one whose material has no mesh. The usual saved mesh is used and the console shows the command that saves one for the hottest material. The first material's own mesh is kept when it is known to be closer to the bed temperature, or when there is no usual mesh. `MESH=AUTO` also goes by the print size and can probe a KAMP mesh.
- **A hotter material that only starts on a higher layer does not count,** because OrcaSlicer does not heat the bed for it on the first layer.
- Only meshes named after a material are picked this way. Other meshes, for example one per build plate, are used with `SAVED_MESH=` or `AUTO_TRIM_SAVED_MESH`.
- The offset always goes by `MATERIAL=`, the filament the print starts with.

### One mesh per bed temperature

Instead of one mesh per material, the start line can name the mesh by bed temperature. This is for meshes that are already named that way; with [one mesh per material](#one-mesh-per-material) it is not needed.

The bed changes shape a little as it gets hotter, so a mesh saved at 60 C fits a print at 60 C best. If you print at several bed temperatures, save a mesh for each one and let the start G-code pick the right one.

**1. Save the meshes,** each from a cold bed, named after its bed temperature (Klipper restarts after each one):
```
AUTO_TRIM_MESH_CALIBRATE BED=60 NAME=60
AUTO_TRIM_MESH_CALIBRATE BED=80 NAME=80
```
Meshes you already saved in zMod under the bed temperature work too.

**2. Add this to the end of the `AUTO_TRIM_PREPARE` line** in the OrcaSlicer start G-code:
```
MESH=AUTO SAVED_MESH=[bed_temperature_initial_layer_single]
```
OrcaSlicer fills in the bed temperature of the print, so a large print at 60 C uses the mesh named `60`, and one at 80 C the mesh named `80`. The 5-point check still runs.

- `SAVED_MESH=` works with `MESH=AUTO`, `MESH=SAVED` and `MESH=SHAPE`, for that print only. `MESH=<name>` is short for `MESH=SAVED SAVED_MESH=<name>`: that mesh for every print size.
- **No mesh with that name yet:** the print uses a KAMP mesh, and the console shows the command that saves one.
- **Use it in the slicer only.** OrcaSlicer replaces `[bed_temperature_initial_layer_single]` when it slices. In `auto_trim.cfg` or `variables.cfg` it is just text, and no mesh has that name.
- **`MESH=` on the `START_PRINT` line does not do this.** There it is zMod's own option, and Auto Trim clears that mesh before it measures the bed. Best leave it off: when zMod has no mesh with that name, it probes a whole new one first.
- **Keep one of them as the saved mesh in use,** for example `AUTO_TRIM_SAVED_MESH NAME=60`, unless you also have a mesh named `auto`. It is the one kept loaded while the printer is idle, so that zMod 1.7.8 does not probe its own (see [zMod 1.7.8](#zmod-178-no-skip_leveling)).

### Mesh checks

Right after the mesh, Auto Trim checks it before setting the offset:
```
AUTO TRIM: KAMP area X77.0-143.0 Y87.0-133.0 (print X80-140 Y90-130)
AUTO TRIM: mesh range 0.087 mm over 9 points
AUTO TRIM: bed check off, using the KAMP mesh only (drift 0)
AUTO TRIM: PLA offset = calibration 0.23 (saved) + trim 0.0 + drift 0.0 = 0.23
```

- **KAMP area:** the region that was measured, your parts plus a few millimetres.
- **Mesh range:** the difference between the highest and lowest point. Under a single print area it is usually well under 0.3 mm. Above `max_mesh_range` (0.6 mm) the print stops, because that usually means a lifted plate or something under it.
- **Coverage:** the mesh must reach under your parts. A part that is wider higher up than on its first layer (a flared base, a bowl, an overhang) gives an information line and the print continues, because KAMP measures the first layer and only the first layer needs the mesh. A saved mesh that does not cover the print stops it. `mesh_coverage: STOP` makes every mesh strict.

### Optional bed check

`CHECK=AREA` on the `AUTO_TRIM_PREPARE` line re-probes 5 points of the measured area (the four corners and the middle) after the mesh, and adds the average difference to the offset as drift. `CHECK=ALL` re-probes every mesh point. `CHECK=AREA` adds an estimated minute and a half per print at the default 1 mm/s `probe_speed` (35 to 40 seconds measured at the stock 5 mm/s).

It is off by default for a reason: the check runs seconds after the mesh, at the same temperature, so what it measures is mostly how repeatable the probe is, not movement of the plate. On an AD5X the difference is usually a steady few hundredths of a millimetre, which the calibration absorbs anyway.
```
AUTO TRIM:   X77.0 Y87.0: probe -1.4342 mesh -1.4382 difference 0.004
...
AUTO TRIM: KAMP-area check: 5 points, drift (average) 0.004, spread 0.0
AUTO TRIM: PLA drift this print 0.004 (5 points, spread 0.0), learned 0.002, difference 0.002
```

With the check on, each filament keeps a learned drift, used for comparison only. If you switch the check off after using it, the first print may start a few hundredths of a millimetre higher than before; one babystep corrects it.

### Denser mesh

The printer measures at most 5 x 5 = 25 points by default. For a denser mesh, add `probe_count` to the `[bed_mesh]` section of `user.cfg` (add the section if it is not there), then `RESTART`:
```
[bed_mesh]
probe_count: 7, 7
```

| `probe_count` | Full-bed points | Points at most this far apart |
|---|---|---|
| 5, 5 (default) | 25 | 54 mm |
| 7, 7 | 49 | 36 mm |

More points take longer: 49 points take about twice as long as 25. KAMP uses the closer spacing too, so large parts get more points while small parts still need only a few.

7 x 7 is the recommended maximum for every print on the AD5X. After probing, Klipper interpolates the mesh into a much finer one (`mesh_pps: 5, 5` turns 9 x 9 into 41 x 41 points), and that work has been seen to stop the printer with `MCU 'mcu' shutdown: Timer too close`. It happens again whenever a saved mesh is loaded (`MESH=SAVED`, or `MESH=AUTO` choosing it), and the pause after the mesh (`settle_ms`) does not prevent it, because the work happens inside the mesh command. A smaller `move_check_distance` adds to the load: with a mesh this dense, keep the stock value (see [Following the mesh more closely](#following-the-mesh-more-closely)). If you want 9 x 9 anyway, reduce the interpolation:
```
[bed_mesh]
probe_count: 9, 9
mesh_pps: 2, 2
```

### Dense base mesh

The probe grid measures the bed every 36 to 54 mm (7 x 7 and 5 x 5), but a build plate has hills and valleys smaller than that: on one AD5X, neighbouring mesh points differed by up to 0.05 mm. Between probe points the mesh just smooths over them. A dense saved mesh, measured once, captures them, and the [shape mesh addon](#shape-mesh-addon-optional) (1.2.0 or later) uses it for every print:
```
AUTO_TRIM_MESH_CALIBRATE BED=60 PROBE_COUNT=21,21
```
`PROBE_COUNT` takes 3 to 41 points per axis (`X,Y` or one number for both). 21 x 21 measures every 10.75 mm; 41 x 41 every 5.4 mm. It runs the usual calibration (nozzle clean, bed soak, mesh) and saves the mesh. It takes a while: about 14 seconds per point on an AD5X, so roughly 100 minutes for 21 x 21 and 6.5 hours for 41 x 41. Meshes of 11 x 11, 15 x 15 and 25 x 25 have been made this way on an AD5X. It is a one-off: redo it when you change the plate or re-level.

**Interpolation is kept in check.** For 9 points per axis or more, the calibration passes Klipper a `MESH_PPS` that keeps the interpolated mesh at most 41 points per axis (1 for 21 x 21, 0 for 41 x 41), saved with the profile. zMod's `mesh_pps: 5` on 21 x 21 would mean 121 x 121 points, and large interpolations have stopped AD5X printers with `Timer too close` (see [Denser mesh](#denser-mesh)).

With `MESH=SHAPE`, the final mesh then uses the dense mesh's grid over the print area: each point is the plate's measured height from the dense mesh, plus today's offset and tilt from the fresh probes, plus a local correction where today's probes differ from it. The console says so:
```
AUTO TRIM SHAPE MESH: probed 48 points; final mesh 19x19 on the saved mesh 'auto' grid (its hills and valleys), aligned by the probes (shift +0.015 mm, local differences 0.004 mm, largest 0.009 mm)
```
`MESH=SAVED` and `MESH=AUTO` can load the dense mesh as well (its interpolation is saved with it).

### Following the mesh more closely

Klipper's mesh compensation is already at full strength on zMod: fading is off (`fade_end` is not set), so every layer follows the mesh, not only the first ones. There is no setting that makes it correct more than the bed measured, and that would only trade one error for the opposite one. What can be changed is how closely the nozzle tracks the mesh between and along moves, and how detailed the mesh is.

**Detail of the mesh.** Compensation can only follow what was measured. A denser mesh ([Denser mesh](#denser-mesh)) or a dense saved mesh used by `MESH=SHAPE` ([Dense base mesh](#dense-base-mesh)) gives it more to follow. This usually matters most.

**Corrections along each move.** Klipper does not change Z continuously along a move: it checks the mesh every `move_check_distance` mm and splits the move when the height has changed by `split_delta_z` mm or more. zMod's AD5X and AD5M configuration raises `move_check_distance` from Klipper's default of 5 mm to 8 mm, so a long first-layer line can cut across a dip or a rise. Lowering it to Klipper's default of 5 mm, and `split_delta_z` to 0.01 mm, makes the nozzle follow the mesh more closely along each line.

**Curvier interpolation.** Between probe points Klipper interpolates the mesh with bicubic curves. `bicubic_tension` (0.2 by default) sets how sharply the curves bend between points: higher values follow the measured points' changes more closely, and can overshoot a little, mostly at the edges of the mesh. 0.3 to 0.4 is a reasonable range to try.

Add them to the `[bed_mesh]` section of `user.cfg` (add the section if it is not there), then `RESTART`:
```
[bed_mesh]
move_check_distance: 5
split_delta_z: 0.01
bicubic_tension: 0.3
```

| Setting | zMod (AD5X, AD5M) | Klipper's limits | What it does |
|---|---|---|---|
| `move_check_distance` | 8 mm | 3 mm or more | How often along a move the mesh height is checked. Smaller follows the mesh more closely |
| `split_delta_z` | 0.025 mm (Klipper's default) | 0.01 mm or more | The height change that splits a move. Smaller splits more often |
| `bicubic_tension` | 0.2 | 0 to 2 | How sharply the interpolated mesh bends between points |

Things to know:
- **More work for the printer.** Smaller `move_check_distance` and `split_delta_z` mean more, shorter moves on the first layers. On the AD5X a heavy mesh load has stopped the printer with `MCU 'mcu' shutdown: Timer too close` (see [Denser mesh](#denser-mesh)). Go to 5 mm first, and only lower it further with a mesh of 7 x 7 or fewer probe points and a few clean prints behind you.
- **`bicubic_tension` only applies where Klipper interpolates.** It needs `algorithm: bicubic` (zMod's default) and `mesh_pps` above 0. A dense saved mesh with interpolation off (41 x 41, `MESH_PPS=0`) is used as measured, so the tension does not change it.
- **Saved meshes keep their own tension.** It is stored with each profile, so a saved mesh (`MESH=SAVED`, `MESH=AUTO`) uses the tension it was saved with until you save it again with `AUTO_TRIM_MESH_CALIBRATE`. KAMP and `MESH=SHAPE` meshes use the current setting.
- **Check the first layer afterwards.** These change how the nozzle follows the bed, not the offset. If the first layer looks different, babystep; Auto Trim learns the correction as usual.

## Probe speed

Every bed mesh is probed at 1 mm/s (`probe_speed`): KAMP and full meshes from Auto Trim, meshes zMod starts itself, and the saved-mesh and bed checks. On a load cell probe, a slower touch gives a more repeatable measurement than the stock 5 mm/s.

Only the probing move down is slower. Travel over the bed, lifts, homing and zMod's other probing keep their normal speeds.

How it works: every zMod mesh goes through one command, `_BED_MESH_CALIBRATE` (zMod's KAMP included, which passes no speed of its own). Auto Trim adds its probe speed to that command whenever no speed is given; a `PROBE_SPEED=` written on a mesh command is kept. This needs Auto Trim to be included after zMod's own configuration, which the first line of `user.cfg` is. If it were not, Klipper would report at start that `_BED_MESH_CALIBRATE` was not found.

**Zeroing while probing:** the load cell reading creeps while the bed is hot, so the later points of a long mesh would read too high. Once 120 seconds have passed (`probe_zero_every`), Auto Trim zeroes the load cell again at the next new point, which takes about 2 seconds each time. It does this for every mesh and check, but not with zMod's older Klipper on the AD5M. `probe_zero_every: 0` turns it off.

**After changing the probe speed:** a load cell probe triggers at a slightly different height at another speed. Check the first layer of the next print and babystep if needed; Auto Trim learns it.

`probe_speed: 0` uses Klipper's own probe speed again.

## Bed heat soak

When the bed heater reaches its target, the plate is not done moving. It keeps warming through and changes shape for several more minutes, often by a few hundredths of a millimetre, sometimes more at the corners. A mesh taken during that time measures a bed that is still moving. The soak waits for it to settle before the mesh is probed.

The soak is off by default (`soak: OFF`). Turn it on for one print with `SOAK=` on the `AUTO_TRIM_PREPARE` line, or for every print by changing `soak`:

| Setting | What happens |
|---|---|
| `SOAK=OFF` (default) | No soak |
| `SOAK=AUTO` | Waits as long as your bed needs: the measured time if you calibrated it, otherwise an estimate from how far the bed rose |
| `SOAK=300` | Waits that many seconds |

### How SOAK=AUTO decides

1. **The bed was already hot** (it started within 5 C of its target, for example back-to-back prints): it depends on **how long** it has been hot. Auto Trim records when the bed reached its target, if it saw it below the target first. Hot for at least the full calibrated soak: no soak. Hot for less: the rest of the full soak. Not known (the bed was already hot when Klipper started, or Klipper was restarted): the **full** soak, because the plate may not have settled.
2. **A calibration exists** (from `AUTO_TRIM_SOAK_CALIBRATE` or `AUTO_TRIM_MESH_CALIBRATE`): it uses the calibration at the nearest bed temperature, and the slowest of the measured points, centre or corners. It is scaled by how far the bed rose this time compared with during the calibration: a bed that rose half as far soaks half as long. Measured soaks are limited to 2700 s (`soak_cal_max`).
3. **No calibration:** 3 s per degree the bed rose (`soak_per_degree`), at most 600 s (`soak_max`).

Time the bed already spent hot counts (during the nozzle clean, or before the print when it was preheated), so the printer only waits for what is left.

Example, with a calibration at 60 C from a 20 C bed that settled after 900 s at its slowest corner:

| This print | Bed rose | Soak |
|---|---|---|
| 60 C from a cold bed (20 C) | 40 C, as much as the calibration | 900 s |
| 60 C from a warm bed (40 C) | 20 C, half as much | 450 s |
| 60 C, straight after another print, bed hot for 20 minutes | under 5 C, hot longer than 900 s | none |
| 60 C, preheated from the screen 5 minutes ago | under 5 C, hot for 300 s | 600 s (the rest of 900 s) |
| 60 C right after a Klipper restart, or already hot when Klipper started | unknown | 900 s (full) |
| 60 C without any calibration, from 20 C | 40 C x 3 s | 120 s |

The console shows the decision and counts down:
```
AUTO TRIM: bed heat soak 900 s (calibrated at 60 C, slowest point, bed started at 20 C), 180 s covered by the nozzle clean, waiting 720 s
```

### Measuring your bed

From a cold bed (below 40 C):
```
AUTO_TRIM_SOAK_CALIBRATE BED=60
```
Use the bed temperature you print at. The nozzle is held at probing temperature for 5 minutes, then the bed is heated, and the centre and four points near the corners are probed every minute until all of them stay within 0.02 mm for 4 minutes (at most 25 minutes). The settling time is saved for that bed temperature, and the heaters are switched off. `AUTO_TRIM_SOAK_ABORT` stops it.

`AUTO_TRIM_MESH_CALIBRATE BED=60` does the same and then saves a full mesh (see [Saving a mesh](#saving-a-mesh-and-choosing-which-one)).

Calibrate each bed temperature you use often (for example 60 C for PLA and 80 C for PETG). A print at another temperature uses the nearest calibration.

All soak probes use the `probe_speed` (1 mm/s), and a print cannot start while a soak calibration is running. If a calibration stops with an error, the heaters are turned off.

More options, for special cases:

| Option | Default | What it does |
|---|---|---|
| `POINTS=1` | 5 | Probes only the centre, every 30 seconds |
| `NOZZLE=` | 121 C (zMod's `temp_test_min`) | Nozzle temperature while probing |
| `NOZZLE_SOAK=` | 300 s | How long the nozzle is held at that temperature before the bed is heated |
| `INTERVAL=` | 60 s | Time between two rounds of probing (30 s with `POINTS=1`) |
| `STABLE=` / `WINDOW=` | 0.02 mm / 240 s | The bed counts as settled when every point stays within `STABLE` for `WINDOW` seconds |
| `MAX=` | 1500 s | Stops measuring after this long |
| `FORCE=1` | | Starts with a bed above 40 C. The result is then not measured from cold |

## Nozzle cleaning and wipes

### On the AD5X: the trash chute

The nozzle is purged and cleaned at the trash chute, then cooled there before probing, so nothing hot or oozing is held over the bed (steps 2 to 4 of the print start). While it cools, it is wiped on the rubber pad in stages.

**How much it purges** (Auto Trim 3.9.29 or newer): `trash_purge` (default 10, 0 to 200) is the filament purged into the chute before the first wipe, in mm, for a 0.4 nozzle. Other sizes purge in proportion (see [Nozzle sizes](#nozzle-sizes)). Raise it when the purged bit is too light to drop, so the wipe flicks it past the chute; this happens mostly with PETG, and 40 mm is a good value to try. There is no fixed step: decimals work, and changing it by 10 mm at a time is a good way to tune it. Every 10 mm more takes 1.5 seconds and about 0.03 g of filament. `0` purges nothing and only wipes. Two ways to set it, for example to 40:
- **In `auto_trim.cfg`:** under `[gcode_macro AUTO_TRIM_PREPARE]`, change `variable_trash_purge: 10.0` to `variable_trash_purge: 40`, then `RESTART`. It also applies to the nozzle clean of `AUTO_TRIM_MESH_CALIBRATE`.
- **In the start G-code:** add `TRASH_PURGE=40` at the end of the `AUTO_TRIM_PREPARE` line (not `START_PRINT`). It applies to the files sliced with that line, whatever `auto_trim.cfg` says.

The console shows the amount: `AUTO TRIM: nozzle clean at the trash chute: purge 40.0 mm and wipe at 240 C`. The purge line next to the print has its own setting, `purge_amount`.

**How often it is wiped** (`cool_wipe_step`, 70 C): after the purge, every 70 C on the way down, and once more at probing temperature. For PLA at 220 C that means wipes at 220, 150 and 121 C.

| Setting | Wipes while cooling from 220 C | When to use |
|---|---|---|
| `COOL_WIPE_STEP=70` (default) | 220, 150, 121 C | Most filaments |
| `COOL_WIPE_STEP=25` | 220, 195, 170, 145, 121 C | Stringy filaments that ooze a lot while cooling |
| `COOL_WIPE_STEP=0` | 220, 121 C only | Filaments that barely ooze; the shortest start |

**How it wipes:** every wipe is zMod's full rubber wipe: three knocks at the chute, then the fast and slow side-to-side passes over the rubber.

**More passes per wipe** (Auto Trim 3.9.22 or newer): `wipe_count` (default 1, 1 to 10) sets how many times each wipe goes over the rubber, for every wipe Auto Trim does: after the purge, while cooling, at probing temperature and after the reheat. Two ways to set it, for example to 2:
- **In `auto_trim.cfg`:** under `[gcode_macro AUTO_TRIM_PREPARE]`, change `variable_wipe_count: 1` to `variable_wipe_count: 2`, then `RESTART`.
- **In the start G-code:** add `WIPE_COUNT=2` at the end of the `AUTO_TRIM_PREPARE` line (not `START_PRINT`). It applies to the files sliced with that line, whatever `auto_trim.cfg` says.

The console shows it at each wipe: `AUTO TRIM: rubber wipe (2 passes)`. If it shows `gentle side-to-side rubber wipe` instead, or your file has no `variable_wipe_count` line, the printer runs 3.9.21 or older, which has no such setting and ignores `WIPE_COUNT=`: [update](#updating-auto-trim).

**Filament at the tip:** every wipe pulls the filament back 2 mm, once, whatever the `wipe_count`, so it cannot drip. When the nozzle is reheated before printing, Auto Trim pushes back all of it (the 3 mm retracted after the purge, plus 2 mm per wipe), so the purge line starts with filament at the tip. With the defaults that is 11 mm.

Before every move to the chute, the nozzle first rises to Z 20, as zMod does, so it never travels low over the bed.

**zMod's own pre-clean:** zMod normally cleans the nozzle inside `START_PRINT`. Auto Trim replaces that step (`zmod_preclean: SKIP`), because it cleans the nozzle itself later, after heating. `zmod_preclean: KEEP` runs zMod's pre-clean as well. Because the replacement applies to every print, prints sliced without `AUTO_TRIM_PREPARE` also skip zMod's pre-clean while it is set to `SKIP`.

**An extra wipe macro of your own:** `WIPE=<macro>` on the `AUTO_TRIM_PREPARE` line (or `wipe_macro` in `auto_trim.cfg`) runs that macro after the reheat. If it does not exist, the print stops before the nozzle clean.

### On the AD5M and AD5M Pro

There is no trash chute, so Auto Trim uses zMod's standard nozzle clean (wipe hot, then cool) before probing, and reheats the nozzle above the start of the purge line, outside the print area, so any ooze lands where the line begins. `CLEAN=ZMOD` selects this on the AD5X too.

## Purge line

Before printing, Auto Trim draws a purge line to prime the nozzle. It is placed outside your whole print area, so it cannot run into parts, supports, brims or skirts.

**Where it goes:**
1. The area to keep clear is every labelled part plus 10 mm (`purge_clearance`), and everything else printed on the first layer (skirt, brim, supports, wipe tower) plus 5 mm (`footprint_clearance`).
2. The line is drawn in the side strip between that area and the edge of the bed with the most room (the front when it ties), halfway across the strip, so it is as far from the print as the bed allows.

**Skirts and brims:** Klipper only knows the outlines of the parts; a skirt or brim is not a part. The slicer knows where they are: OrcaSlicer's `first_layer_print_min` and `first_layer_print_max` are the corners of the box around everything printed on the first layer, skirt, brim, supports and wipe tower included. The start line in [Installation step 5](#5-set-up-orcaslicer) passes them as `FIRST_LAYER_MIN` and `FIRST_LAYER_MAX`. Without them, only the parts plus `purge_clearance` are kept clear, so a skirt or brim wider than 10 mm can meet the line: add them to your start line, or raise `purge_clearance`. Values the macro cannot read (another slicer that does not fill them in) are ignored with an information line.

The console shows where it goes:
```
AUTO TRIM: purge line planned on the front side, outside the print area (parts X80 to 140 Y90 to 130 plus 10.0 mm, first layer with skirt and brim X73.0 to 147.0 Y83.0 to 137.0 plus 5.0 mm), from X95.0 Y39.0 to X125.0 Y39.0
```

**When there is no room** (your parts plus clearance fill the bed): on the AD5X, one of zMod's stock edge lines at the very edge of the bed is used instead. It tries your zMod `CLEAR=` choice first, then the rear line `_CLEAR1` (which loops back to catch strings), the right-side line `_CLEAR4` and the front lines, and uses the first that stays 3 mm clear of your parts (`edge_clearance`). An edge line also has to stay clear of the skirt and brim, when the start line passes them. If your parts reach every edge line, the purge is skipped with a notice and the print continues. On the AD5M there are no edge lines, so the purge is skipped with a notice. `purge_fallback: OFF` always skips instead of using an edge line.

**Without labelled objects:** the first-layer box from the start line is enough to plan the line. Without it, with zMod 1.7.5 or newer, Auto Trim uses the first-layer area zMod finds in the print file and plans the line outside it. With older zMod, or when zMod found no area, the print area is unknown, and a line across the bed could run under the print: a stock edge line is used instead on the AD5X, and the purge is skipped on the AD5M. Turning Label objects on gives the best placement.

**Your own purge macro:** `PURGE_MACRO=<macro>` on the `AUTO_TRIM_PREPARE` line runs your macro instead of the built-in line, for example one that loops back to catch the string PETG leaves:
```
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} PURGE_MACRO=MY_PURGE
```
It runs at the same point as the built-in line: after the reheat, at print temperature, with the offset set. It receives the planned position outside the print area as `X0`, `Y0`, `X1` and `Y1`, which it can use or ignore. If the macro does not exist, the print stops before the nozzle clean. zMod's stock edge lines (`_CLEAR1` to `_CLEAR4`) draw outside the bed, so with `PURGE_MACRO=_CLEAR1`, for example, nothing is planned inside the bed and the purge always runs.

**No purge:** `PURGE=0` skips the purge line.

## Safety stops and messages

### Stops before the print

Auto Trim stops the print before anything is printed, and the console says why. Most of these are checked at the start of `AUTO_TRIM_PREPARE`: `START_PRINT` has heated the bed and nozzle by then, but nothing has been cleaned or probed yet.

| Message contains | What it means | What to do |
|---|---|---|
| `MESH_TEST must be 0`, `PRINT_LEVELING must be 0` or `priming must be off` | A zMod setting is wrong | Run the command from [Installation step 3](#3-set-three-zmod-settings), then `RESTART` |
| `no print temperatures` | `AUTO_TRIM_PREPARE` could not find the print temperatures | Put it right after the `START_PRINT` line, as in [Installation step 5](#5-set-up-orcaslicer) |
| `is not a filament type Auto Trim can use` | The filament type has other characters than letters, digits, `-`, `_` and `+`, or is one of Auto Trim's own names (`CALIBRATION`, `SAVED_MESH`, or a name ending like `_N060`) | Give the filament profile a normal type in OrcaSlicer (PLA, PETG, TPU...) |
| `CHECK must be`, `CLEAN must be`, `MATERIAL_MESH must be` | A start option has a value it does not know | Fix the option on the `AUTO_TRIM_PREPARE` line (see [Start options](#start-options)) |
| `COOL_WIPE_STEP must be` or `wipe_count must be 1 to 10` | A wipe setting is out of range | Use 0 to 200 C, and 1 to 10 wipes |
| `trash_purge must be 0 to 200 mm` | `trash_purge` or `TRASH_PURGE=` is out of range or not a number | Use 0 to 200, without a unit |
| `is not a nozzle diameter` | `NOZZLE=` is not a size between 0.1 and 1.5 mm, or the slicer did not fill it in | Use `NOZZLE={nozzle_diameter[0]}` in OrcaSlicer, or a size such as `NOZZLE=0.6` |
| `MESH=SAVED needs a saved bed mesh named` | There is no saved mesh with that name | Save one ([Saving a mesh](#saving-a-mesh-and-choosing-which-one)) or use `MESH=KAMP` |
| `no saved bed mesh named ... and material_mesh is REQUIRED` | The material has no mesh of its own (see [One mesh per material](#one-mesh-per-material)) | Save one with the command in the message, or set `material_mesh` to `AUTO` |
| `no saved bed mesh fits a bed at ... C, and material_mesh is REQUIRED` | A print with several materials, and none of the saved meshes was made within 15 C of its bed temperature | Save one for the hottest material with the command in the message, or set `material_mesh` to `AUTO` |
| `purge macro ... not found` or `wipe macro ... not found` | `PURGE_MACRO=` or `WIPE=` names a macro that does not exist | Check the name, or remove the option |
| `CLEAN=TRASH needs the AD5X trash chute` | `CLEAN=TRASH` on a printer without the chute | Use `CLEAN=AUTO` or `CLEAN=ZMOD` |
| `the rubber wipe needs the AD5X park coordinates` | zMod's chute positions could not be read | Update zMod, or use `CLEAN=ZMOD` |
| `a bed soak calibration is running` | A soak calibration is still measuring | Wait for it, or stop it with `AUTO_TRIM_SOAK_ABORT` |
| `the mesh varies by` | The mesh range is above `max_mesh_range` (0.6 mm) | Check that the plate is seated flat with nothing under it, then print again |
| `does not cover this print` | A saved mesh, or any mesh with `mesh_coverage: STOP`, does not reach under the whole print | Make sure Label objects is on and re-slice, or save a new full-bed mesh |
| `no bed mesh` | The mesh failed | Look further up the console for a probing error |
| `differs from the fresh mesh by` (with `CHECK=AREA`) | One spot measured very differently seconds after the mesh | Clean the plate and check it is seated flat |
| `the KAMP-area check produced no readings` | The check probes failed | Look further up the console for a probing error |
| `check points disagree by` (with `CHECK=AREA`) | The checked spots disagree by more than 0.4 mm | Look for something under the plate, or a bent or lifted plate |
| `outside safe range` | The final offset would be beyond -0.8 or +0.8 mm | Check your values with `AUTO_TRIM_STATUS` and fix them with `AUTO_TRIM_SET` |
| `not found. Is this zMod?` | A zMod command is missing | Update zMod, or check you are not on Forge-X |
| `this printer has no [save_variables]` | Auto Trim for zMod is installed on Forge-X | Install the [Forge-X edition](#forge-x-edition) instead |

Klipper's own message `Malformed command 'AUTO_TRIM_PREPARE MATERIAL=...'` means that the filament type has a space in it. Take the space out in the OrcaSlicer filament profile and slice again.

### Stops of a command

| Message contains | What to do |
|---|---|
| `AUTO_TRIM_SOAK_CALIBRATE: the bed is at ... Start from a cold bed` | Let the bed cool below 40 C, or add `FORCE=1` |
| `AUTO_TRIM_MESH_CALIBRATE: let the bed cool below 40 C first` | Let it cool, or add `FORCE=1` to start anyway (the soak is then not measured from cold) |
| `BED=` ... `40 to 110` | Give the bed temperature you print at |
| `EXTRUDER is your print temperature` | `EXTRUDER=` is the nozzle temperature for the clean, 170 C or more |
| `PROBE_COUNT` | `PROBE_COUNT=X,Y` or one number, 3 to 41 points per axis |
| `already running`, `not while printing` | Wait for the print or calibration to finish |
| `POINTS is 1 or 5` | Use `POINTS=1` (the centre only) or `POINTS=5` |
| `AUTO_TRIM_SET: ... is the baseline filament` | Use `AUTO_TRIM_SET CALIBRATION=<mm>` for PLA |
| `AUTO_TRIM_SET: ... is not an offset in mm`, `is not a trim in mm` | Give a number in millimetres, for example `0.02`. A calibration has to be inside the safety limits (-0.8 to 0.8) |
| `AUTO_TRIM_SET: ... is not a filament`, `is not a filament type` | Use the filament type from OrcaSlicer, for example `MATERIAL=PETG` |
| `NOZZLE is the nozzle diameter in mm` | `NOZZLE=` is a size between 0.1 and 1.5 mm, for example `NOZZLE=0.6` |
| `Use AUTO_TRIM_SET CALIBRATION=` | Give `CALIBRATION=`, or `MATERIAL=` together with `TRIM=` (see [Commands](#commands)) |
| `NAME is a bed mesh profile name` | Use letters, digits, `_`, `-` and `.` only |

### Notices

Lines starting `!!` do not stop the print:
- `drift is 0.15 mm away from its learned value` (with `CHECK=AREA`): the bed check found a bigger change than usual for this filament. Expected after swapping or moving the plate; otherwise check that it is clean.
- `saved mesh does not match the bed under this print`: the 5-point check of `MESH=SAVED` or `MESH=AUTO` failed, and a fresh KAMP mesh is probed instead. Save a new mesh if it keeps happening.
- `no labelled objects, so KAMP cannot size the mesh to the print`: Label objects is off and zMod found no print area, so the whole bed is measured. Turn Label objects on.
- `MESH=SHAPE needs the shape mesh addon` or `MESH=SHAPE needs object outlines`: a KAMP mesh is used instead. Install the [addon](#shape-mesh-addon-optional) or turn Label objects on.
- `no room for a purge line`: your parts, skirt and brim fill the bed and reach every stock edge line, or `purge_fallback` is `OFF`, or the AD5M has no edge lines. The purge is skipped and the print continues. Lower `purge_clearance` if your prints have no supports, brims or skirts.
- `saved mesh is now '...', but printer.cfg has no mesh with that name yet`: after `AUTO_TRIM_SAVED_MESH NAME=`. Save a mesh under that name.
- `the bed did not settle within the soak calibration, so no mesh was saved`: from `AUTO_TRIM_MESH_CALIBRATE`. The saved mesh is unchanged; check the plate and try again.
- `stopped with an error (see above) and saved nothing. Heaters off`: a soak or mesh calibration failed, for example on a probing error, and Auto Trim turned the heaters off. The error itself is further up the console. If a print is running, the heaters are left as they are.
- `bed soak calibration stopped because a print is running`: a print was started during a soak calibration. Nothing was saved; run the calibration again from a cold bed.

### Information lines

- `the mesh ... is smaller than the part outlines`: the part is wider higher up than on its first layer (see [Mesh checks](#mesh-checks)). The print continues.
- `saved mesh 'ASA' picked for ASA`, `picked for the bed temperature of this print` or `no saved mesh is named PETG`: which saved mesh the print uses, and why (see [One mesh per material](#one-mesh-per-material) and [Prints with several materials](#prints-with-several-materials)).
- `printer.cfg has no saved mesh named '80'`: the start line asks for a saved mesh that does not exist, so the print uses a KAMP mesh. Save one with the command shown, or check the spelling of `MESH=` or `SAVED_MESH=` (see [One mesh per bed temperature](#one-mesh-per-bed-temperature)).
- `no bed heat soak`: `SOAK=AUTO` found that the bed needs no more time, and the line says why (see [How SOAK=AUTO decides](#how-soakauto-decides)).
- `FIRST_LAYER_MIN=... not understood`: the slicer did not fill in the first-layer box, so the purge line only keeps clear of the labelled parts (see [Purge line](#purge-line)).
- `purge with the stock edge line` or `using a stock edge line`: there was no room for the planned line, or the print area is unknown (see [Purge line](#purge-line)).
- `print ended (cancelled), Z offset reset to 0, nothing learned`: the print stopped before its first layers were learned. Without `nothing learned`, they had been learned already.
- `no learned drift yet` (with `CHECK=AREA`): the first print of this filament with the bed check on.
- `the slicer does not report layer numbers`: add the Layer change G-code (see [Installation step 5](#5-set-up-orcaslicer)).
- `no labelled objects: zMod sized the mesh from the first-layer area it found in the file`: zMod 1.7.5 or newer handled the missing labels.

## Build plate

The measurements are only as good as the plate under the nozzle:

- **One plate, seated flat, with nothing under it:** no filament bits, dust or lifted corner. Anything under the plate is measured as if it were the bed.
- **A clean surface:** fingerprints, glue or blobs change where the nozzle "feels" the bed.
- **A firm, undamaged surface:** very soft coatings, gouges or peeled spots give uneven readings.
- **A reasonably level bed:** the mesh corrects tilt, but if one corner is several tenths of a millimetre off, level it first with zMod's `BED_LEVEL_SCREWS_TUNE`.

**Heat-sensitive plates** (PC, some G10 and coated plates) can get small marks from probing at 121 C. Lower the probing temperature:
```
SAVE_VARIABLE VARIABLE=temp_test_min VALUE=110
SAVE_VARIABLE VARIABLE=temp_test_max VALUE=140
```
`temp_test_max` is used for filaments printed above 230 C. On the AD5X these are used by Auto Trim's trash-chute clean on any zMod version. With zMod's standard clean (AD5M, AD5M Pro, or `CLEAN=ZMOD`) they need zMod 1.7.4 or newer; zMod 1.7.1 always cools to 121 C and 151 C.

**Swapping plates:** the mesh accounts for the thickness of a different plate automatically. A different surface may still want a different first-layer height (textured plates often print best slightly lower). A babystep correction on a PLA print with the new plate applies to every filament. If you alternate between plates, note the calibration for each and set it before printing, for example `AUTO_TRIM_SET CALIBRATION=0.21`, and keep a saved mesh per plate: save it with `AUTO_TRIM_MESH_CALIBRATE BED=60 NAME=pei` and switch with `AUTO_TRIM_SAVED_MESH NAME=pei`.

## Commands

Run these in the Fluidd or Mainsail console.

| Command | What it does | Example |
|---|---|---|
| `AUTO_TRIM_STATUS` | Shows the version, and for each nozzle size the calibration, and the trim and learned drift of every filament | `AUTO_TRIM_STATUS` |
| `AUTO_TRIM_SET CALIBRATION=<value>` | Sets your base offset by hand | `AUTO_TRIM_SET CALIBRATION=0.23` |
| `AUTO_TRIM_SET MATERIAL=<type> TRIM=<value>` | Sets the adjustment of one filament by hand (not PLA: use `CALIBRATION=` for that) | `AUTO_TRIM_SET MATERIAL=PETG TRIM=0.03` |
| `AUTO_TRIM_SET ... NOZZLE=<mm>` | The same, for another nozzle size (without `NOZZLE=`: the printer config's `nozzle_diameter`) | `AUTO_TRIM_SET CALIBRATION=0.02 NOZZLE=0.6` |
| `AUTO_TRIM_SOAK_CALIBRATE BED=<C> [POINTS=5]` | Measures how long your bed takes to settle, from a cold bed. More options: [Measuring your bed](#measuring-your-bed) | `AUTO_TRIM_SOAK_CALIBRATE BED=60` |
| `AUTO_TRIM_SOAK_ABORT` | Stops a running soak calibration, also the one in `AUTO_TRIM_MESH_CALIBRATE`. Nothing is saved, and the heaters are turned off | `AUTO_TRIM_SOAK_ABORT` |
| `AUTO_TRIM_MESH_CALIBRATE BED=<C> [EXTRUDER=220] [POINTS=5] [SAVE=1] [PROBE_COUNT=X,Y] [NAME=<profile>] [FORCE=1]` | From a cold bed: nozzle clean, soak calibration, then a full mesh saved for `MESH=SAVED`, `AUTO` and `SHAPE`, as the saved mesh in use or under `NAME=` | `AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=ASA` |
| `AUTO_TRIM_SAVED_MESH [NAME=<profile>] [RESET=1]` | Shows or picks the saved mesh (see [Saving a mesh](#saving-a-mesh-and-choosing-which-one)) | `AUTO_TRIM_SAVED_MESH NAME=pei` |
| `AUTO_TRIM_SHAPE_MESH` | With the [shape mesh addon](#shape-mesh-addon-optional): a mesh probing only the grid points near the parts (`MESH=SHAPE` runs it) | `AUTO_TRIM_SHAPE_MESH PROFILE=auto` |

`AUTO_TRIM_PREPARE` and `AUTO_TRIM_LEARN` run from the start and end G-code; you do not type them.

## Start options

Add these at the end of the `AUTO_TRIM_PREPARE` line in the OrcaSlicer start G-code. Most have a setting in `auto_trim.cfg` that applies to every print without the option (see [Advanced settings](#advanced-settings)); the option wins for the files sliced with it. An option your version does not know does nothing, without a message (see [What an older version is missing](#what-an-older-version-is-missing)).

| Add | What it does |
|---|---|
| `MESH=KAMP` | A fresh adaptive mesh of the print area (the default) |
| `MESH=FULL` | A fresh full-bed mesh. Slower |
| `MESH=SAVED` | The saved mesh, checked at 5 points |
| `MESH=AUTO` | The saved mesh of the print's material. Without one: KAMP for small prints, the usual saved mesh for large ones (see [AUTO](#auto)) |
| `MESH=SHAPE` | Probe only the grid points near your parts (needs the [shape mesh addon](#shape-mesh-addon-optional)) |
| `MESH=<name>` | The saved mesh with that name, checked at 5 points. Short for `MESH=SAVED SAVED_MESH=<name>` |
| `MATERIAL_MESH=OFF`, `AUTO` or `REQUIRED` | Whether the saved mesh named after the material is used (default `material_mesh`, see [One mesh per material](#one-mesh-per-material)). 3.9.28 or newer |
| `SAVED_MESH=<name>` | Which saved mesh `MESH=AUTO`, `SAVED` and `SHAPE` use for this print, instead of the one named after the material. For one mesh per bed temperature, in OrcaSlicer: `[bed_temperature_initial_layer_single]` (see [One mesh per bed temperature](#one-mesh-per-bed-temperature)) |
| `SOAK=AUTO`, `SOAK=300`, `SOAK=OFF` | Bed heat soak: as long as the bed needs, a fixed time, or none |
| `CHECK=AREA` | Re-probes 5 points after the mesh and applies the drift. An estimated minute and a half longer at the default `probe_speed` |
| `CHECK=ALL` | Re-probes every mesh point. Slower |
| `TRASH_PURGE=40` | AD5X: filament purged into the trash chute before the first wipe, in mm for a 0.4 nozzle, 0 to 200 (default `trash_purge`). 3.9.29 or newer |
| `COOL_WIPE_STEP=70` | AD5X: wipe every this many degrees while the nozzle cools; 0 = only after the purge and at probing temperature |
| `WIPE_COUNT=2` | AD5X: passes over the rubber for every wipe of this print, 1 to 10 (default `wipe_count`). 3.9.22 or newer |
| `CLEAN=ZMOD` | Use zMod's standard nozzle clean instead of the trash chute on the AD5X (`AUTO`, `TRASH` or `ZMOD`) |
| `WIPE=<macro>` | Your own wipe macro, run after the reheat |
| `RESTORE_TIP=<mm>` | Filament pushed back to the tip after the purge retraction (default `restore_tip`) |
| `NOZZLE=<mm>` | The nozzle size of this print, for its own calibration and trims and the purge amounts. In OrcaSlicer: `{nozzle_diameter[0]}` (see [Nozzle sizes](#nozzle-sizes)) |
| `FIRST_LAYER_MIN=x,y`, `FIRST_LAYER_MAX=x,y` | The box around the whole first layer (skirt, brim, supports, wipe tower), kept clear by the purge line. In OrcaSlicer: `{first_layer_print_min[0]},{first_layer_print_min[1]}` and `{first_layer_print_max[0]},{first_layer_print_max[1]}` |
| `PURGE=0` | No purge line |
| `PURGE_MACRO=<macro>` | Your own purge macro instead of the built-in line |

Example: soak as long as the bed needs, then use the saved mesh of the material:
```
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=AUTO
```

The same, with a saved mesh for each bed temperature (see [One mesh per bed temperature](#one-mesh-per-bed-temperature)):
```
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=AUTO SAVED_MESH=[bed_temperature_initial_layer_single]
```

## Advanced settings

These rarely need changing. They are at the top of each macro in `auto_trim.cfg`, with comments that explain them. In the file every name starts with `variable_`: `wipe_count` in the `AUTO_TRIM_PREPARE` table below is the line `variable_wipe_count: 1` under `[gcode_macro AUTO_TRIM_PREPARE]`. To change one, change the value on that line, save and run `RESTART`. If a line is missing, do not add it: your file is older than this page (see [What an older version is missing](#what-an-older-version-is-missing)).

In `AUTO_TRIM`:

| Setting | Default | What it does |
|---|---|---|
| `baseline` | `pla` | The filament whose corrections change the calibration |
| `default_calibration` | 0.0 | Starting offset for the first print, if nothing is saved |
| `min_offset` / `max_offset` | -0.8 / 0.8 | Safety limits for the final offset |
| `seed_trims` | see [Starting adjustments](#starting-adjustments-per-filament) | Starting adjustment for each filament |
| `drift_learn_rate` | 0.5 | With the bed check: how far each print's drift moves the learned value (0.5 = halfway) |
| `drift_jump` | 0.1 | With the bed check: how far from normal the drift may be before a notice |

In `AUTO_TRIM_LEARN`:

| Setting | Default | What it does |
|---|---|---|
| `learn_after_layers` | 2 | Corrections are learned once this many layers are printed (with layer numbers) |
| `learn_above_z` | 1.0 mm | Without layer numbers: learned once the nozzle stays above this height |

In `AUTO_TRIM_PREPARE`:

| Setting | Default | What it does |
|---|---|---|
| `mesh` | `KAMP` | `KAMP`, `FULL`, `SAVED`, `AUTO`, `SHAPE` or the name of a saved mesh |
| `saved_profile` | `auto` | The saved mesh used by `SAVED`, `AUTO` and `SHAPE` for materials without a mesh of their own, unless `AUTO_TRIM_SAVED_MESH NAME=` picked another, or `SAVED_MESH=` does for one print |
| `material_mesh` | `AUTO` | Use the saved mesh named after the material. `REQUIRED` stops a print that would use a saved mesh when its material has none, `OFF` never picks by material (see [One mesh per material](#one-mesh-per-material)) |
| `material_beds` | see [Prints with several materials](#prints-with-several-materials) | The usual bed temperature of each material, for meshes without a remembered one |
| `keep_saved_mesh` | `True` | Keep the saved mesh loaded while the printer is idle, so zMod 1.7.8's `START_PRINT` does not build its own mesh. Loads only a mesh that matches `printer.cfg`, and only when no mesh is loaded |
| `saved_max_spread` | 0.15 mm | Saved mesh: probe a fresh KAMP mesh if the 5 points disagree by more than this |
| `auto_kamp_points` | 16 | `AUTO`: the largest KAMP mesh, in points, before the saved mesh is used |
| `check` | `OFF` | `OFF` (mesh only), `AREA` (re-probe 5 points) or `ALL` (every point) |
| `max_mesh_range` | 0.6 mm | Stop if the mesh varies by more than this |
| `mesh_coverage` | `WARN` | A mesh probed for this print that is smaller than the part outlines: `WARN` and print on, or `STOP` |
| `probe_speed` | 1 mm/s | Probe speed for every bed mesh and Auto Trim's probes. 0 = Klipper's own speed |
| `probe_zero_every` | 120 s | While probing, zero the load cell again at the next new point once this much time has passed, about 2 s each time. The reading creeps while the bed is hot, so the later points of a long mesh would read too high. 0 = off. Not used with zMod's older Klipper on the AD5M |
| `soak` | `OFF` | Bed heat soak: `OFF`, `AUTO` or a number of seconds |
| `soak_per_degree` / `soak_max` | 3 s / 600 s | `SOAK=AUTO` without a calibration: seconds per degree risen, and the most |
| `soak_cal_max` | 2700 s | `SOAK=AUTO` with a calibration: the longest soak taken from it |
| `clean` | `AUTO` | `AUTO` (trash chute on the AD5X, zMod's clean on the AD5M and AD5M Pro), `TRASH` or `ZMOD` |
| `trash_purge` | 10 mm | AD5X: filament purged into the trash chute before the first wipe, for a 0.4 nozzle (0 to 200, see [the trash chute](#on-the-ad5x-the-trash-chute)). 3.9.29 or newer |
| `cool_wipe_step` | 70 C | AD5X: wipe every this many degrees while the nozzle cools |
| `wipe_count` | `1` | AD5X: how many full passes over the rubber each wipe makes, for every wipe (1 to 10). 3.9.22 or newer |
| `zmod_preclean` | `SKIP` | AD5X: `SKIP` zMod's pre-clean inside `START_PRINT`, or `KEEP` it. `KEEP` runs a copy of zMod 1.7's sequence, so check it after a zMod update |
| `wipe_macro` | none | Your own wipe macro, run after the reheat |
| `restore_tip` | automatic | Filament pushed back to the tip after the purge retraction, in mm: 3 on the AD5X, 0 on the AD5M. The wipes' retraction is added to it |
| `purge` | on | Draw the purge line |
| `purge_macro` | none | Your own purge macro |
| `purge_fallback` | `EDGE` | No room for the line: a stock edge line (`EDGE`) or no purge (`OFF`) |
| `purge_clearance` | 10 mm | Space kept clear around your parts. Covers skirts and brims up to that width when the start line does not pass the first-layer box |
| `footprint_clearance` | 5 mm | Space kept clear around the first-layer box (skirt, brim, supports, wipe tower) from `FIRST_LAYER_MIN` / `FIRST_LAYER_MAX` |
| `edge_clearance` | 3 mm | Space an edge line must keep from your parts. Small on purpose: edge lines are only used when the parts nearly fill the bed, so a brim wider than this near the edge can still meet one |
| `purge_length` | 30 mm | Length of the purge line |
| `purge_amount` | 30 mm | Filament extruded for it, for a 0.4 nozzle (scaled with the nozzle size) |
| `purge_height` | 0.8 mm | Nozzle height for it, for a 0.4 nozzle (scaled with the nozzle size, kept 0.4 to 1.2 mm) |
| `purge_flow` | 12 | Line speed in mm/s is this divided by 5 (about 6 mm3/s with the default line) |
| `max_drift` | 0.3 mm | Bed check and saved mesh: the largest shift accepted |
| `max_spread` | 0.4 mm | Bed check: stop if the checked spots disagree by more than this |
| `kamp_slack` | 10 mm | How much bigger than your parts a mesh may be before it counts as a full-bed mesh |
| `settle_ms` | 1000 | Pause in milliseconds after the mesh, before the bed check |

Notes:
- Values are stored in zMod's existing `[save_variables]` section. Do not add a second one.
- `LOAD_ZOFFSET` in zMod can be on or off. Auto Trim sets the offset itself on every print, and never uses zMod's saved offset.
- On multi-colour AD5X prints, the adjustment follows the filament in the first slot used. The saved mesh follows the bed temperature (see [Prints with several materials](#prints-with-several-materials)).
- Filament names come from the OrcaSlicer filament type, lowercased, with `-` turned into `_` (`PLA-CF` is stored as `pla_cf`). Use letters, digits, `-`, `_` and `+` only: with a space in the type, Klipper cannot read the start line and stops with `Malformed command`.

## zMod versions

Auto Trim works on zMod 1.7.1 and newer. What later versions changed, and what it means:

### zMod 1.7.5

- **The print dialog's leveling option** is saved as `PRINT_LEVELING`. Leave leveling unticked: Auto Trim makes its own mesh, and stops before printing (with a message) if `PRINT_LEVELING` is on.
- **Fast KAMP:** zMod sizes the KAMP mesh from the print file. With labelled objects, the mesh covers your parts and their first layer. With a `.gcode.3mf` file it covers the first layer, so a part that is wider higher up gives the information line about part outlines, and the print continues.
- **Labelled objects** are no longer needed by zMod, and Auto Trim works without them too: the purge line is planned outside the first-layer area zMod found in the file. Labels are still better, because they include the whole part outline.
- **3MF files** (Orca sending `.gcode.3mf`) work: zMod unpacks the G-code and runs it, start G-code included.

### zMod 1.7.7 and Klipper 14

zMod 1.7.7 moves the AD5X and AD5M to Klipper 14.

- **`klipper13` becomes `klippernew`.** zMod 1.7.5 and 1.7.6 save `klipper13 = 1` when the new Klipper is in use; zMod 1.7.7 renames the setting to `klippernew` and removes the old one. Auto Trim reads `klippernew` when that setting exists and `klipper13` when it does not, so it works on every version, and a stale `klipper13` left beside `klippernew = 0` (native Klipper) is ignored.
- **What the setting decides:** where the probe result comes from. The new Klipper reports the contact estimate as `printer.probe.last_probe_position` (the probe's offsets already applied); native Klipper 12 has only `last_z_result`, which Klipper 14 marks as deprecated.
- **Nothing else in Auto Trim depends on what Klipper 14 changed.** The other changes (position lists with extra components, removed `max_accel_to_decel`, the PID calibration fix, input shaper definitions) are not used by it.
- **The shape mesh addon** needs no change: its tests run against Klipper 14's `bed_mesh.py`, byte for byte as zMod ships it.

### zMod 1.7.8: no SKIP_LEVELING

zMod 1.7.8 removed `SKIP_LEVELING` from `START_PRINT`. Its `START_PRINT` probes a full mesh whenever no mesh is loaded, at print temperature, before Auto Trim starts, and stores it as `auto`. Auto Trim clears the mesh at the end of every print, so without help this would happen on every print, and the mesh zMod stored would replace your saved `auto` mesh for the session.

The usual start line is enough on every zMod version:
```
START_PRINT EXTRUDER_TEMP=[nozzle_temperature_initial_layer] BED_TEMP=[bed_temperature_initial_layer_single] SKIP_LEVELING=True
```
Auto Trim keeps your saved mesh loaded whenever the printer is idle: about 5 s after Klipper starts, and about 5 s after each print ends (zMod unloads the print's mesh then). zMod's `START_PRINT` finds a mesh loaded (`No need for leveling. Loaded profile: auto`) and skips its own; Auto Trim then clears it and meshes as before. It loads only a mesh that matches the one in `printer.cfg` and only when no mesh is loaded, so it never loads a mesh zMod built. It needs a saved mesh: make one once with `AUTO_TRIM_MESH_CALIBRATE BED=60` (your bed temperature). `keep_saved_mesh: False` turns it off.

`MESH=auto` on `START_PRINT` (zMod's option: load that saved mesh) also works and covers a print started within a few seconds of a restart, but is not needed.

If zMod does probe its own mesh (a print started within a few seconds of a restart), Auto Trim says nothing about it and carries on; a mesh zMod built under the saved name is not used by `MESH=SAVED` or `MESH=AUTO` (they use a KAMP mesh for that print).

## Shape mesh addon (optional)

An optional addon for zMod that adds `MESH=SHAPE`: a mesh that probes only the grid points near your parts, instead of every point of the rectangle around them. Auto Trim works exactly as before without it. Use addon 1.2.1 or later (the current version is in its [README](addons/auto_trim_shape_mesh/README.md) and its release zip).

### What the addon does

KAMP measures the **rectangle** around everything you print. Klipper's bed mesh has to be a full rectangular grid, so every point of that rectangle is probed, even where nothing is printed. For a part that runs diagonally across the bed, that rectangle is almost the whole bed.

Example: a side panel running from one corner of an AD5X bed to the other covers 17,100 mm² of plate, but its rectangle is 41,000 mm². KAMP probes all 81 points of a 9 x 9 grid.

`MESH=SHAPE`:
1. Reads your parts' outlines from the print file (Orca writes them when **Label objects** is on).
2. Lays out the same grid KAMP would, then probes only the points under or near the parts: within one grid spacing, so the mesh is anchored right up to the parts' edges. For the side panel: **48 of the 81 points**.
3. Fills the other points from your saved full-bed mesh (made by `AUTO_TRIM_MESH_CALIBRATE`; the one [named after the material](#one-mesh-per-material) when there is one, and `SAVED_MESH=` picks another for one print), first aligned to the fresh points: the saved mesh is shifted and tilted to match them, so it fits the bed as it is today.
4. Hands Klipper the complete 9 x 9 mesh.

Under the parts the mesh comes from fresh probing; nothing is printed at the filled points. With a saved mesh denser than the probe grid (see [Dense base mesh](#dense-base-mesh)), the final mesh is built on that mesh's grid instead, so it carries the plate's finer hills and valleys, aligned to today's probes. In testing with Klipper's own mesh code, the side panel's mesh was as accurate under the part as probing all 81 points (largest error 0.005 mm against 0.006 mm), with 40% fewer touches.

The console shows what it did:
```
AUTO TRIM SHAPE MESH: 9x9 grid over X4.3-215.0 Y5.4-211.6, probing 48 of 81 points (within 26 mm of the print)
AUTO TRIM SHAPE MESH: probed 48 points, filled 33 from the saved mesh 'auto' (shift +0.015 mm, residual 0.004 mm, largest 0.009 mm)
```
If the saved mesh is off from the fresh points by more than 0.06 mm anywhere, it no longer matches the bed (a different plate, re-levelled screws), and you are told to refresh it with `AUTO_TRIM_MESH_CALIBRATE`. Without a saved mesh, the other points are filled from the probed points; that works, but a saved mesh fills them better.

### Addon requirements

- zMod (AD5X or AD5M). The addon is a small Klipper module (Python); it is not available for the Forge-X edition.
- **Label objects** on in OrcaSlicer (Others > Label objects), so the print file contains the parts' outlines. Without them `MESH=SHAPE` uses a KAMP mesh, with a warning.
- Recommended: a saved full-bed mesh, `AUTO_TRIM_MESH_CALIBRATE BED=60` (your bed temperature).

### Installing the addon

1. Download `auto_trim_shape_mesh_addon_<version>.zip` from [Releases](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/releases) (or the `addons/auto_trim_shape_mesh` folder of this repository) and upload the whole `auto_trim_shape_mesh` folder to `mod_data` (Fluidd or Mainsail: Configuration), so you have `mod_data/auto_trim_shape_mesh/`.
2. Over SSH, run its installer:
   ```sh
   sh /usr/data/config/mod_data/auto_trim_shape_mesh/install_shape_mesh.sh
   ```
   It links the module into zMod's Klipper. It never overwrites a real file and never edits your config.
3. Add this line to `mod_data/user.cfg`, after the Auto Trim include:
   ```
   [include auto_trim_shape_mesh/auto_trim_shape_mesh.cfg]
   ```
4. **Reboot the printer.** Klipper's `RESTART` does not load new Python code.
5. Use it on the `AUTO_TRIM_PREPARE` line in Orca's start G-code:
   ```
   AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=SHAPE
   ```

`AUTO_TRIM_SHAPE_MESH` can also be run on its own during a print setup, like a mesh command. Its settings (how far from the parts to probe, the saved profile, the warning limit) are in `auto_trim_shape_mesh.cfg`, all with working defaults.

### Removing the addon

1. Remove the `[include auto_trim_shape_mesh/auto_trim_shape_mesh.cfg]` line from `mod_data/user.cfg` **first**.
2. Over SSH:
   ```sh
   sh /usr/data/config/mod_data/auto_trim_shape_mesh/uninstall_shape_mesh.sh
   ```
   It removes only the links the installer made.
3. Reboot. You can then delete the `auto_trim_shape_mesh` folder.

Without the addon, `MESH=SHAPE` uses a KAMP mesh and says so (`MESH=SHAPE needs the shape mesh addon`), so a print never fails because the addon is missing. Change the start line back to `MESH=KAMP` to remove the warning.

### Updates and the addon

- **Auto Trim:** replacing `auto_trim.cfg` does not touch the addon. If an Auto Trim release changes the addon, its release notes say so: upload the new folder, rerun the installer and reboot.
- **zMod updates** (from Fluidd or Mainsail): the addon's link is an extra file in zMod's Klipper folder; zMod's update keeps it and is not blocked by it. Nothing to do.
- **Reinstalling zMod, or anything that replaces its whole Klipper folder** (for example a fresh install from USB): the link is gone, and Klipper stops at start with an error about an unknown `[auto_trim_shape_mesh]` section. Rerun the installer and reboot, or remove the include line.
- **A Klipper or zMod change to how meshes or probing work inside Klipper:** the addon uses Klipper's own mesh and probing code, so such a change could stop `MESH=SHAPE` working, with an error at the mesh step. Switch the start line to `MESH=KAMP` until an updated addon is out.
- **Deep Calibration 10.2.4 or later** includes the same module and installs it with its own installer: there is no need to install the addon separately. If you do both, the last installer's copy is used (they are the same file).
- **Stock firmware updates** and new **OrcaSlicer** versions do not affect the addon, as long as Label objects stays on.

## Updating Auto Trim

1. Download the latest `zmod_auto_trim_v<version>_release.zip` from [Releases](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/releases).
2. Upload its `auto_trim.cfg` to `mod_data`, replacing the old one. The name must be exactly `auto_trim.cfg`: a browser can save a second download as `auto_trim (1).cfg`, and the printer would then keep using the old file.
3. `RESTART`, then check the version with `AUTO_TRIM_STATUS`.

Your calibration, trims, soak calibrations, saved-mesh choice and the bed temperatures of your saved meshes are kept: they live in zMod's `variables.cfg`, not in `auto_trim.cfg`. If you changed settings at the top of `auto_trim.cfg`, set them again in the new file. Compare your OrcaSlicer start G-code with [Installation step 5](#5-set-up-orcaslicer): recent versions added `NOZZLE=` and `FIRST_LAYER_MIN`/`FIRST_LAYER_MAX` to the `AUTO_TRIM_PREPARE` line. Read the [CHANGELOG](CHANGELOG.md) entry for anything to do after updating.

New releases are published automatically: when the version in `auto_trim.cfg` changes on `main`, a GitHub workflow creates the release with the notes from `CHANGELOG.md`, and a second one attaches the two zips (Auto Trim and the shape mesh addon).

### What an older version is missing

`AUTO_TRIM_STATUS` shows the version the printer runs. Added in the last releases:

| Added in | Settings, options and commands |
|---|---|
| 3.9.29 | `trash_purge`, and `TRASH_PURGE=` on the start line |
| 3.9.28 | `material_mesh`, `material_beds`, `probe_zero_every`, and `MATERIAL_MESH=` on the start line |
| 3.9.26 | `SAVED_MESH=<name>` and `MESH=<name>` on the start line, `NAME=` for `AUTO_TRIM_MESH_CALIBRATE` |
| 3.9.25 | `NOZZLE=` on the start line and for `AUTO_TRIM_SET` |
| 3.9.23 | `FIRST_LAYER_MIN=` and `FIRST_LAYER_MAX=` on the start line, `footprint_clearance` |
| 3.9.22 | `wipe_count`, and `WIPE_COUNT=` on the start line (they replace `rubber_wipe`) |
| 3.9.21 | `AUTO_TRIM_SAVED_MESH` |
| 3.9.20 | `keep_saved_mesh` |

An older version ignores these start options without a message, except a mesh name in `MESH=`, which stops the print there. Adding a missing setting to an old file does nothing either, because the macros that use it are not in that file: update instead.

## Forge-X edition

Printers running [Forge-X](https://github.com/DrA1ex/ff5m) (AD5M and AD5M Pro) use their own edition of Auto Trim, kept on the [`forge-x-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/forge-x-auto-trim) branch of this repository. It works the same way (calibration plus trims, learning from babysteps, KAMP, saved meshes with one per material, the bed soak and the purge line), using Forge-X's own nozzle clean, KAMP, load cell and settings. It has its own version numbers; its README on that branch has the installation steps and lists what differs from this edition. This zMod edition stops with a message if it is installed on Forge-X.

## Kiln OS edition

AD5X printers running [Kiln OS](https://github.com/kilnos-labs/kiln-os) use their own edition, a Kiln OS plugin kept on the [`kiln-os-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/kiln-os-auto-trim) branch of this repository. Kiln OS's own print start already cleans the nozzle, soaks the bed, makes the mesh and draws the prime line, so that edition leaves those to Kiln and adds what Kiln does not have: a calibration and trims for each filament and nozzle size, learned from your babysteps, and the saved mesh of each material where Kiln prints on a saved mesh. It installs from git or from the zip of a `kiln-v...` release; its README on that branch has the steps. Do not use this zMod edition on Kiln OS.

## Deep Calibration

[Deep Calibration](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/beta), on the `beta` branch of this repository, is an optional first-layer research suite for the AD5X that works alongside Auto Trim. It records what the load cell, the accelerometer and the motion system measure during the first layer, labels it from your babysteps, can find the first-layer offset automatically with the load cell (knee search, which Auto Trim then learns), and measures the bed soak more strictly than `AUTO_TRIM_SOAK_CALIBRATE` (Auto Trim's `SOAK=AUTO` uses its result).

It is a development beta and not needed for Auto Trim. See its README on the `beta` branch for what it does and how to install it.

The earlier Auto Trim 4.0 betas (`v4.0.0-beta.5`, `v4.0.0-beta.6`) remain available under Releases.

## Reporting problems

Please include:
- the output of `AUTO_TRIM_STATUS`,
- your zMod version,
- the console lines from the print start, from `START_PRINT` to `AUTO TRIM: ready to print` (all lines starting `AUTO TRIM` are the most useful),
- your OrcaSlicer start, layer change and end G-code.

## Repository files

| Path | What it is |
|---|---|
| `auto_trim.cfg` | The Auto Trim macros. Its header lists the sections of the file |
| `README.md` | This document |
| `CHANGELOG.md` | Release history; each release's notes come from here |
| `tests/` | Tests that render Auto Trim's macros with Klipper's template engine: the probe field under zMod 1.7.5 to 1.7.8, the saved mesh kept loaded for zMod 1.7.8's `START_PRINT`, `AUTO_TRIM_SAVED_MESH`, the purge at the chute with `trash_purge`, the rubber wipe with `wipe_count`, where the purge line goes, nozzle sizes, a saved mesh chosen by name, by material or by bed temperature, the fixes from the 3.9.25 audit, and this README against `auto_trim.cfg` (every setting, default, option and command). Run with `pip install -r tests/requirements.txt`, then `python3 -m pytest tests` |
| `addons/auto_trim_shape_mesh/` | The optional [shape mesh addon](#shape-mesh-addon-optional): Klipper module, config, installer, uninstaller, its own README and tests (`python3 -m pytest addons/auto_trim_shape_mesh/tests`) |
| `.github/workflows/publish-release.yml` | Creates a release when the version in `auto_trim.cfg` changes on `main` |
| `.github/workflows/release-assets.yml` | Builds the release zips and attaches them to a release |

The Auto Trim release zip holds `auto_trim.cfg`, `README.md`, `CHANGELOG.md` and the addon folder; `tests/` and `.github/` stay in the repository. Other branches: [`beta`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/beta) (Deep Calibration), [`forge-x-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/forge-x-auto-trim) (the Forge-X edition) and [`kiln-os-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/kiln-os-auto-trim) (the Kiln OS edition).

## Credits

- [zMod](https://github.com/ghzserg/zmod) by ghzserg: the firmware whose nozzle cleaning, KAMP integration and probing Auto Trim builds on.
- [KAMP (Klipper Adaptive Meshing & Purging)](https://github.com/kyleisah/Klipper-Adaptive-Meshing-Purging) by kyleisah: adaptive meshing.
- [Klipper](https://www.klipper3d.org/): the underlying firmware.
