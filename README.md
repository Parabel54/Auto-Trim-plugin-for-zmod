# Auto Trim for Forge-X

Automatic first-layer Z offset management for Flashforge AD5M and AD5M Pro printers running Forge-X.

Forge-X edition, version 1.8.0 (2027-01-01). In line with Auto Trim for zMod 3.9.29. Release history: [CHANGELOG.md](CHANGELOG.md). This is the [`forge-x-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/forge-x-auto-trim) branch; for printers running zMod, use [Auto Trim for zMod](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod) on the `main` branch, and for an AD5X running Kiln OS the [`kiln-os-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/kiln-os-auto-trim) branch.

This page describes the newest version of this edition. If a setting in it is not in your `auto_trim.cfg`, your file is older: type `AUTO_TRIM_STATUS` in the console to see its version, and see [What an older version is missing](#what-an-older-version-is-missing). Settings that only the zMod edition has are listed in [What is different from the zMod edition](#what-is-different-from-the-zmod-edition).

## Contents

1. [What Auto Trim does](#what-auto-trim-does)
2. [Requirements](#requirements)
3. [Installation](#installation)
   - [1. Upload the file](#1-upload-the-file)
   - [2. Include it](#2-include-it)
   - [3. Set the Forge-X settings](#3-set-the-forge-x-settings)
   - [4. Restart and check](#4-restart-and-check)
   - [5. Set up OrcaSlicer](#5-set-up-orcaslicer)
   - [6. Re-slice](#6-re-slice)
4. [Your first print](#your-first-print)
5. [What happens when a print starts](#what-happens-when-a-print-starts)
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
   - [Following the mesh more closely](#following-the-mesh-more-closely)
8. [Probe speed](#probe-speed)
9. [Bed heat soak](#bed-heat-soak)
   - [How SOAK=AUTO decides](#how-soakauto-decides)
   - [Measuring your bed](#measuring-your-bed)
10. [Purge line](#purge-line)
11. [Safety stops and messages](#safety-stops-and-messages)
    - [Stops before the print](#stops-before-the-print)
    - [Stops of a command](#stops-of-a-command)
    - [Notices](#notices)
    - [Information lines](#information-lines)
12. [Build plate](#build-plate)
13. [Commands](#commands)
14. [Start options](#start-options)
15. [Advanced settings](#advanced-settings)
16. [What is different from the zMod edition](#what-is-different-from-the-zmod-edition)
17. [Forge-X versions](#forge-x-versions)
18. [Updating Auto Trim](#updating-auto-trim)
    - [What an older version is missing](#what-an-older-version-is-missing)
    - [From 1.4.0](#from-140)
19. [Reporting problems](#reporting-problems)
20. [Repository files](#repository-files)
21. [Credits](#credits)

## What Auto Trim does

Before a print, the printer touches the bed with the nozzle at a grid of points. That grid, the bed mesh, describes the shape of the bed, so the printer can follow it while printing. The mesh does not decide how far the nozzle sits above the bed on the first layer. That is the Z offset:

- **Too high:** the first layer comes out as round lines with gaps between them, and does not stick.
- **Too low:** the lines are squashed thin, the nozzle scrapes the bed, and the extruder can click or clog.
- **Right:** flat lines that just touch each other, with a smooth surface.

The right offset is not fixed. It differs between filaments (PETG usually wants a little more room than PLA), and it changes when you swap a nozzle or a build plate. Auto Trim takes care of it in four ways:

1. **It keeps a base offset for your printer**, the calibration, and a small adjustment for each filament, the trim. Every print starts at calibration + trim for the filament set in the slicer.
2. **It prepares the bed and nozzle before measuring:** Forge-X's nozzle clean, then a cool nozzle, an optional wait for the bed to settle, and probing at a slow, precise speed.
3. **It checks the measurement:** a mesh that varies too much (a lifted plate, something under it) stops the print before anything is printed.
4. **It learns from you:** when you babystep during the first layer, Auto Trim saves that correction, so the next print with that filament starts where you left off.

Example: a PLA first layer looks slightly high, and you lower the nozzle by 0.02 mm while it prints. Auto Trim saves the correction, and the next PLA print starts 0.02 mm lower.

## Requirements

| | |
|---|---|
| Printer | Flashforge AD5M or AD5M Pro |
| Firmware | [Forge-X](https://github.com/DrA1ex/ff5m) 1.4.2 (built against it), or 1.4.1. See [Forge-X versions](#forge-x-versions) |
| Screen | Feather, GuppyScreen or headless. Prints started from the stock Flashforge screen have not been tested |
| Slicer | OrcaSlicer (any slicer works if it can fill in the same values; the G-code below uses OrcaSlicer placeholders) |
| Slicer setting | Label objects (exclude objects) turned on, so the mesh and the purge line can be placed around the parts |

Not for zMod or Kiln OS: use [Auto Trim for zMod](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod) or the [Kiln OS edition](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/kiln-os-auto-trim) instead.

**Status:** beta, and already in use on printers running Forge-X. Every version is also checked by tests that render every macro with Klipper's template engine against the Forge-X 1.4.2 and 1.4.1 commands, and that play whole prints through the learning (see [Repository files](#repository-files)). The newest changes have only been through those tests so far: the fixes in 1.6.1, the saved mesh by name in 1.7.0 and the saved mesh per material in 1.8.0. Watch the console on your first few prints, and please report anything unexpected (see [Reporting problems](#reporting-problems)).

## Installation

### 1. Upload the file

Download [`auto_trim.cfg`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/blob/forge-x-auto-trim/auto_trim.cfg) from this branch. Not the file from the `main` branch or a zip from Releases: those are the zMod and Kiln OS editions, and the zMod one stops with a message on Forge-X. In Fluidd or Mainsail, open Configuration > `mod_data` and upload it.

### 2. Include it

Open `user.cfg` in the same folder and add this as the very first line, then save:
```
[include auto_trim.cfg]
```

Auto Trim keeps its learned values in its own file, `mod_data/auto_trim_variables.cfg`, which it creates by itself (Forge-X does not have a place for this built in). If you have ever added a `[save_variables]` section to `user.cfg` yourself, delete the one at the top of `auto_trim.cfg`: only one is allowed.

### 3. Set the Forge-X settings

Run in the console:
```
SET_MOD PARAM=disable_priming VALUE=1
SET_MOD PARAM=bed_mesh_validation VALUE=0
```

| Setting | Set to | Why |
|---|---|---|
| `disable_priming` | 1 | Forge-X would otherwise draw its own priming line inside `START_PRINT`, before Auto Trim has set the height. If it is on, Auto Trim stops the print and tells you |
| `bed_mesh_validation` (Forge-X 1.4.2) | 0 | Validation re-probes a loaded mesh inside `START_PRINT`, with its own heat-up. Auto Trim measures the bed itself afterwards, so it only costs time; if it is on, Auto Trim removes any temporary offset it set |

Your other Forge-X settings can stay as they are. The `SKIP_LEVELING=1` in step 5 tells Forge-X not to make its own mesh, whatever "Use KAMP" or "Mesh bed before printing" are set to.

### 4. Restart and check

Type `RESTART` in the console. Then type `AUTO_TRIM_STATUS`: you should see a line starting `AUTO TRIM vforgex-` followed by the version number.

### 5. Set up OrcaSlicer

**Machine start G-code** (Printer settings > Machine G-code > Machine start G-code). Replace everything with:
```
START_PRINT EXTRUDER_TEMP=[nozzle_temperature_initial_layer] BED_TEMP=[bed_temperature_initial_layer_single] SKIP_LEVELING=1
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]}
SET_PRINT_STATS_INFO TOTAL_LAYER=[total_layer_count]
```

| Line | What it does |
|---|---|
| `START_PRINT ... SKIP_LEVELING=1` | Forge-X's own start: homes the printer and heats the bed and nozzle. `SKIP_LEVELING=1` stops it meshing here, because Auto Trim meshes later, after the nozzle has been cleaned and cooled. Write `1`, not `True`: Forge-X reads it as a number |
| `AUTO_TRIM_PREPARE MATERIAL=...` | Auto Trim's preparation: nozzle clean, optional bed soak, mesh, checks, offset and purge line. `MATERIAL` tells it which filament adjustment to use, and `NOZZLE` which nozzle size (see [Nozzle sizes](#nozzle-sizes)). `FIRST_LAYER_MIN` and `FIRST_LAYER_MAX` tell it where the whole first layer is, skirt and brim included, so the purge line stays clear of them (see [Purge line](#purge-line)). Other options go at the end of this line (see [Start options](#start-options)) |
| `SET_PRINT_STATS_INFO TOTAL_LAYER=...` | Tells the printer how many layers the print has |

Options such as `SOAK=` and `MESH=` always go at the end of the `AUTO_TRIM_PREPARE` line, never on `START_PRINT`.

**Keep each command on one line,** with all its options. The box in OrcaSlicer wraps long lines on the screen, which is fine, but a line break inside the `START_PRINT` or `AUTO_TRIM_PREPARE` line cuts off every option after it.

With `SKIP_LEVELING=1` and no mesh loaded, Forge-X 1.4.2 prints a warning that no bed mesh is loaded. That is expected: Auto Trim makes the mesh a moment later.

**Layer change G-code** (same page). Add:
```
SET_PRINT_STATS_INFO CURRENT_LAYER={layer_num + 1}
```
This tells Auto Trim exactly when the first layers are finished, which is when it saves your corrections (see [When the first layers count as done](#when-the-first-layers-count-as-done)).

**Machine end G-code.** Replace everything with:
```
AUTO_TRIM_LEARN
END_PRINT
```
`AUTO_TRIM_LEARN` saves the corrections of prints too short to reach layer 3, and sets the offset back to 0.

Keep the `START_PRINT` and `END_PRINT` lines exactly as they are: Forge-X relies on them to start and finish the print properly. Do not add `Z_OFFSET=` to `START_PRINT`; Forge-X cancels prints that use it.

**Other OrcaSlicer settings:**
- **Label objects:** turn it on (Process > Others > Label objects). Without it the printer cannot tell where your model is, so it cannot map just that area or place the purge line.
- **Filament type:** check that every filament profile has the right type (PLA, PETG, TPU...). That is how Auto Trim picks the adjustment and the saved mesh. Use letters, digits, `-`, `_` and `+` only, and no spaces.
- **Old offset lines:** if the Filament start G-code of any filament profile contains `SET_GCODE_OFFSET`, delete those lines. They would override Auto Trim.

### 6. Re-slice

Files sliced before the change contain the old start code. Slice them again.

## Your first print

The first print sets the base offset of your printer. Use PLA and something with a large flat first layer, for example a 100 x 100 mm square one layer thick.

**1. Start the print.** After the mesh, the console shows the offset it starts with:
```
AUTO TRIM: PLA offset = calibration 0.05 (default) + trim 0.0 + drift 0.0 = 0.05
```
`0.05` is a conservative starting value (`default_calibration`), the same on every printer. Auto Trim does not take Forge-X's saved Z offset as a starting point: that value can come from earlier setups and changes with every babystep, so it says nothing reliable about the first layer.

**2. Watch the first layer** and adjust the nozzle height with babysteps of 0.01 to 0.02 mm until it looks right:

| What you see | It means | Do this |
|---|---|---|
| Round lines with gaps between them, or lines not sticking | Too high | Babystep down |
| Thin, see-through lines, rough ridges, nozzle scraping, extruder clicking | Too low | Babystep up |
| Flat lines that just touch each other, smooth surface | Right | Leave it |

**3. Keep printing.** When layer 3 starts, the correction is saved:
```
AUTO TRIM: first 2 layers printed (now on layer 3), learning the first-layer offset
AUTO TRIM: calibration 0.05 -> 0.03 (babysteps -0.02)
```
At the end of the print the offset is reset to 0. Your next print starts at `0.03`.

If you already know the right offset, set it before the first print:
```
AUTO_TRIM_SET CALIBRATION=0.03
```

**Cancelled prints:** a print cancelled during the first two layers teaches nothing, so a failed first layer cannot store a bad value. If it was the very first print, the next one is the first print again: its corrections still go to the calibration. A print cancelled later keeps its first-layer correction, because it was already saved. If you found the right height on the first layer and then cancelled, read the current offset in Fluidd and save it with `AUTO_TRIM_SET CALIBRATION=<value>`.

## What happens when a print starts

No input is needed during these steps. They take a few minutes, longer with the bed soak on. The screen shows each stage (`AUTO TRIM CLEANING`, `AUTO TRIM MESHING`, `AUTO TRIM CHECKING`, `HEATING`, `PRIMING`, then `PRINTING`).

| Step | What the printer does | Why |
|---|---|---|
| 1 | Homes, heats the bed and nozzle | Forge-X's `START_PRINT` |
| 2 | Wipes the hot nozzle on the cleaning area at the back | Forge-X's nozzle clean. A clean nozzle measures accurately |
| 3 | Cools the nozzle to Forge-X's cleaning cooldown temperature (`clear_cooldown_temp`: 150 C by default on Forge-X 1.4.2, 120 C on 1.4.1) | A cool nozzle does not ooze or mark the bed |
| 4 | Optional: waits for the bed to settle (bed heat soak, off by default) | A freshly heated plate keeps moving for minutes. See [Bed heat soak](#bed-heat-soak) |
| 5 | Measures the bed: a KAMP mesh of your print area by default, probing at 1 mm/s | See [Bed mesh](#bed-mesh) and [Probe speed](#probe-speed) |
| 6 | Checks the mesh | It must cover the print and vary by no more than 0.6 mm |
| 7 | Sets the Z offset | Calibration + filament trim (+ the shift found by the optional bed check or the saved-mesh check) |
| 8 | Heats the nozzle back up, hovering above the start of the purge line, and re-zeroes the load cell | Any ooze lands outside the print area, and Forge-X's bed collision protection (`weight_check`) starts from a fresh zero |
| 9 | Draws a purge line outside the print area | Primes the nozzle where it cannot touch parts, supports, brims or skirts |
| 10 | Prints | You can babystep during the first layer |
| 11 | Saves the first-layer corrections when layer 3 starts, and resets the offset to 0 at the end | Improves the start of the next print |

The nozzle is heated, cooled and reheated once each. That is the minimum: wiping needs a hot nozzle, probing needs a cool one and printing needs a hot one.

## How the offset is built and learned

### The calibration and the trims

The offset of every print is:

**offset = calibration + trim of the filament** (+ drift, only with the optional bed check or a saved mesh)

| Word | Meaning | Example |
|---|---|---|
| Calibration | The base offset of your printer, learned from PLA prints | `0.03` |
| Trim | How much a filament differs from PLA | PETG `+0.025` |
| Drift | How much the bed moved between the mesh and an optional re-check (`CHECK=AREA`), or since a saved mesh was made (`MESH=SAVED`). 0 otherwise | `0.004` |
| Babystep | A small change of the nozzle height while printing, from Fluidd, Mainsail or the screen | "lower by 0.01" |

Example: calibration `0.03` + PETG trim `0.025` = `0.055`.

On Forge-X the nozzle zero position is already close to first-layer height, so offsets are small numbers near 0, and can be slightly negative.

### Where a correction goes

| You babystep while printing... | It changes... | Effect |
|---|---|---|
| PLA | the calibration | Every filament moves with it |
| Any other filament | only the trim of that filament | Only that filament changes |
| The first print after installation, or with a new nozzle size (any filament), until its first layers have been learned | the calibration | The starting value was only an estimate |

Example:
- Your calibration is `0.03` and PETG starts at its default trim of `+0.025`, so PETG prints at `0.055`.
- PETG looks a bit low, so you babystep up `+0.01`. Its trim becomes `+0.035`.
- Next PETG print: `0.03 + 0.035 = 0.065`. Your PLA is unaffected.
- Later you fit a new nozzle, and a PLA print needs `-0.04`. The calibration becomes `-0.01`. Now PLA prints at `-0.01` and PETG at `-0.01 + 0.035 = 0.025`: both moved together.

Corrections can be any size, up or down. Negative values are normal on Forge-X.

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
- **Without it:** when the nozzle stays above Z 1.0 mm (about layer 5 at 0.2 mm layers) for two checks in a row, after it has been on the first layer, while printing. A short Z-hop or a pause does not count, but a long lift on the first layer can still end the first layers early. The console says when layer numbers are missing.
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

**Purge amounts follow the nozzle:** the purge line (30 mm of filament from 0.8 mm high for a 0.4 nozzle) scales with the nozzle size divided by 0.4: a 0.6 nozzle purges 1.5 times as much, a 0.2 half as much. The purge line height is kept between 0.4 and 1.2 mm.

`AUTO_TRIM_STATUS` lists the values of every nozzle size. `AUTO_TRIM_SET ... NOZZLE=0.6` sets them by hand. They are saved as `trim_calibration`, `trim_petg` and so on for the 0.4 nozzle, and with the size in hundredths of a millimetre added for others (`trim_calibration_n060`, `trim_petg_n060`).

## Bed mesh

The `MESH=` option on the `AUTO_TRIM_PREPARE` line decides how the bed is measured for each print. Auto Trim runs Forge-X's KAMP or a full-bed mesh at the right moment (after the nozzle clean and the bed soak, at probing temperature and at the `probe_speed`), and then checks the result.

| Option | What happens |
|---|---|
| none, or `MESH=KAMP` (default) | A fresh adaptive mesh of your print area, for every print (Forge-X KAMP) |
| `MESH=FULL` | A fresh full-bed mesh, for every print |
| `MESH=SAVED` | A saved full-bed mesh, checked at 5 points instead of probed |
| `MESH=AUTO` | The saved mesh of the print's material. Without one: KAMP for small prints, the usual saved mesh for large ones, KAMP when nothing is saved |
| `MESH=<name>` | The saved mesh with that name, checked at 5 points, for example `MESH=pei` |

`AUTO` and `SAVED` use the saved mesh named after the filament type of the print when there is one (see [One mesh per material](#one-mesh-per-material)). `SAVED_MESH=<name>` next to `MESH=` picks another for that print.

### KAMP

KAMP (adaptive meshing) measures only the part of the bed you are printing on, plus a few millimetres. A small part gets a small mesh with few points; a large part gets more. The mesh is always fresh, so it shows the bed exactly as it is for this print.

### SAVED

Probing a fresh mesh takes time, more so at the 1 mm/s `probe_speed`. `MESH=SAVED` skips it: Auto Trim loads a saved full-bed mesh and probes only 5 points, at the corners and centre of your print area, to measure how far the whole bed has moved since the mesh was saved. That shift is added to the offset.
```
AUTO TRIM: loaded saved mesh 'auto' instead of probing
AUTO TRIM: checking 5 points at the print area corners and centre (5x5 mesh)
AUTO TRIM: bed check: 5 points, drift (average) 0.03, spread 0.02
AUTO TRIM: saved mesh matches the bed under this print (spread 0.02 mm), offset corrected by 0.03 mm
```

The saved mesh is never used blindly. A fresh KAMP mesh is probed instead, still before reheating, when:
- the 5 points disagree with each other by more than `saved_max_spread` (0.15 mm): the bed has changed shape since the mesh was saved, or
- the whole bed has moved by more than `max_drift` (0.3 mm): usually a different plate, or
- the saved mesh was replaced in this session (for example by a Forge-X full bed leveling, which saves as `auto` too).

To make a saved mesh, see [Saving a mesh and choosing which one](#saving-a-mesh-and-choosing-which-one).

### AUTO

`MESH=AUTO` takes the first of these that applies:
1. **The material has its own saved mesh** ([One mesh per material](#one-mesh-per-material)): that mesh, for every print size. In a print with several materials it is the mesh made for the bed temperature ([Prints with several materials](#prints-with-several-materials)).
2. **The print is small:** a KAMP mesh would need 16 points or fewer (`auto_kamp_points`), at the point spacing of the `probe_count` in your printer config: KAMP.
3. **There is a usual saved mesh:** the one chosen with `AUTO_TRIM_SAVED_MESH`, else `saved_profile` (`auto`), else `default`.
4. **Nothing is saved:** KAMP.

A saved mesh is always checked at 5 points first, as with `MESH=SAVED`, and a fresh KAMP mesh is probed when it no longer matches the bed. `SAVED_MESH=<name>` on the line replaces the meshes in steps 1 and 3 for that print.

For example, with the default 5 x 5 `probe_count` and saved meshes named `auto` and `ASA`:

| Print | A KAMP mesh would need | `MESH=AUTO` uses |
|---|---|---|
| ASA, any size | | `ASA` (5-point check) |
| PLA, a 60 x 40 mm part | 3 x 3 = 9 points | KAMP |
| PLA, a 180 x 180 mm part | 5 x 5 = 25 points | `auto` (5-point check) |

The console shows the choice:
```
AUTO TRIM: preparing (0.4 mm nozzle, SAVED mesh (AUTO: ASA has its own saved mesh), print 250/100 C)
AUTO TRIM: preparing (0.4 mm nozzle, SAVED mesh (AUTO: saved mesh for a bed at 100 C), print 240/100 C)
AUTO TRIM: preparing (0.4 mm nozzle, KAMP mesh (AUTO: KAMP would need 9 points), print 220/60 C)
AUTO TRIM: preparing (0.4 mm nozzle, KAMP mesh (AUTO: no saved mesh, so a new one is probed), print 220/60 C)
```

### Which mesh to choose

- **`KAMP`** is the most accurate for each print, because the mesh is always fresh. Large prints take longer to probe.
- **`AUTO`** is about as accurate for small prints and faster for large ones, as long as the saved mesh was made in the same conditions: the same bed temperature, on a settled bed (`AUTO_TRIM_MESH_CALIBRATE` does both). If you print several materials, save [one mesh for each](#one-mesh-per-material). If the bed has changed, the 5-point check notices and a fresh KAMP mesh is probed anyway.
- **`SAVED`** always uses the saved mesh, whatever the print size.
- **`FULL`** measures the whole bed every print. Slower than KAMP and rarely needed: the first layer only touches the area KAMP measures.

Running a full mesh and KAMP together does not help: KAMP does not refine a full mesh, it builds its own. Choose one with `MESH=`.

### Saving a mesh and choosing which one

`MESH=SAVED` and `MESH=AUTO` use a saved full-bed mesh. The easiest way to make one, from a cold bed:
```
AUTO_TRIM_MESH_CALIBRATE BED=60
```
Use the bed temperature you print at. This runs Forge-X's nozzle clean, measures how long your bed takes to settle (see [Bed heat soak](#bed-heat-soak)), then probes a full mesh once the bed has settled, saves it and keeps it with `SAVE_CONFIG` (Klipper restarts). `NAME=` saves it under another name. `EXTRUDER=` is the nozzle temperature for the clean, 220 C unless you give one: raise it when a filament that prints hotter is loaded. If the bed never settles, no mesh is saved and your existing one is kept.

Or by hand: heat the bed to your printing temperature and let it settle for several minutes, run `AUTO_FULL_BED_LEVEL` (saved as `auto`), then `SAVE_CONFIG`.

Save a new mesh after changing plates or re-levelling the bed screws.

**Which saved mesh is used:** the one named after the material of the print when there is one ([One mesh per material](#one-mesh-per-material)), else `auto`. To use another one instead of `auto`, for example one per build plate:
```
AUTO_TRIM_SAVED_MESH NAME=pei
```
The choice is kept across restarts and is the mesh `AUTO_TRIM_MESH_CALIBRATE` saves to. `AUTO_TRIM_SAVED_MESH` on its own shows which one is in use and lists the saved meshes; `AUTO_TRIM_SAVED_MESH RESET=1` goes back to `saved_profile` (set in `auto_trim.cfg`, `auto` by default). To use another mesh for one print only, name it on the start line with `SAVED_MESH=`.

### One mesh per material

A bed heated to 100 C does not have the same shape as one at 60 C, so each material can have its own saved mesh. Name the mesh after the filament type in OrcaSlicer and Auto Trim picks it for every print with that material:
```
AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=ASA EXTRUDER=250
AUTO_TRIM_MESH_CALIBRATE BED=60 NAME=PLA
```
Run each one from a cold bed (below 40 C). `BED=` is the first-layer bed temperature you print that material at. `EXTRUDER=` is the print temperature of the filament that is loaded, for the nozzle clean (220 C without it).

`MESH=AUTO` is then the only mesh setting the start G-code needs, for every material:
```
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=AUTO
```
Remove `SAVED_MESH=` from the line if it is there.

- **The name has to match the filament type**, the value `MATERIAL=` gets from OrcaSlicer (`PLA`, `PETG`, `ASA`, `PLA-CF`), not the name of the filament profile. Capitals do not matter, and `-` and `_` count as the same. A mesh called `asa_100` or `PLA_profile` is not matched (for those, see [One mesh per bed temperature](#one-mesh-per-bed-temperature)).
- It applies to prints that use a saved mesh: `MESH=SAVED` and `MESH=AUTO`. `KAMP` and `FULL` probe a new mesh every time.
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

This is for prints where you change the filament by hand on the way. The start line stays the same. OrcaSlicer heats the bed for the hottest material on the first layer, and Auto Trim uses the saved mesh made for that temperature, whichever material the print starts with.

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

- **Save the meshes with `AUTO_TRIM_MESH_CALIBRATE`, at the bed temperature you print at.** From 1.8.0 it remembers the bed temperature of each mesh. For meshes saved before 1.8.0, or with Forge-X's own commands, Auto Trim goes by the usual bed temperature of the material (`material_beds` in `auto_trim.cfg`), and the bed has to be more than 10 C above it.
- **The usual bed temperatures** are 50 C for TPU, 60 C for PLA and SILK, 80 C for PETG and PCTG, 100 C for ABS, ASA and HIPS, and 110 C for PC. Change them in `material_beds` if you print at others. PA and PET are set to 0, which means only a remembered temperature counts.
- **Auto Trim goes by the bed temperature alone.** It cannot see which filaments you will load, so a print with one material on a bed that much hotter than usual counts as one with a hotter material too. A mesh saved at the temperature you print at prevents that.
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

**2. Add this to the end of the `AUTO_TRIM_PREPARE` line** in the OrcaSlicer start G-code:
```
MESH=AUTO SAVED_MESH=[bed_temperature_initial_layer_single]
```
OrcaSlicer fills in the bed temperature of the print, so a large print at 60 C uses the mesh named `60`, and one at 80 C the mesh named `80`. The 5-point check still runs.

- **Meshes named as in Forge-X's own guide** (`PLA_profile`, `PETG_profile`) work too: `MESH=AUTO SAVED_MESH={filament_type[initial_extruder]}_profile`.
- `SAVED_MESH=` works with `MESH=AUTO` and `MESH=SAVED`, for that print only. On its own it does nothing. `MESH=<name>` is short for `MESH=SAVED SAVED_MESH=<name>`: that mesh for every print size.
- **No mesh with that name yet:** the print uses a KAMP mesh, and the console shows the command that saves one. A mesh counts as saved once it is in `printer.cfg`: after `AUTO_FULL_BED_LEVEL`, run `SAVE_CONFIG`.
- **Use it in the slicer only.** OrcaSlicer replaces `[bed_temperature_initial_layer_single]` when it slices. In `auto_trim.cfg` it is just text, and no mesh has that name.
- **`MESH=` on the `START_PRINT` line does not do this.** There it is Forge-X's own option, and Auto Trim clears that mesh before it measures the bed. Leave it off.

### Mesh checks

Right after the mesh, Auto Trim checks it before setting the offset:
```
AUTO TRIM: KAMP area X-33.0-33.0 Y-23.0-23.0 (print X-30-30 Y-20-20)
AUTO TRIM: mesh range 0.087 mm over 9 points
AUTO TRIM: bed check off, using the mesh only (drift 0)
AUTO TRIM: PLA offset = calibration 0.03 (saved) + trim 0.0 + drift 0.0 = 0.03
```

- **KAMP area:** the region that was measured, your parts plus a few millimetres. Forge-X measures from the centre of the bed, so X0 Y0 is the middle and the edges are at about -110 and 110.
- **Mesh range:** the difference between the highest and lowest point. Above `max_mesh_range` (0.6 mm) the print stops, because that usually means a lifted plate or something under it.
- **Coverage:** the mesh must reach under your parts. A part that is wider higher up than on its first layer gives an information line and the print continues, because only the first layer needs the mesh. A saved mesh that does not cover the print stops it. `mesh_coverage: STOP` makes every mesh strict.

### Optional bed check

`CHECK=AREA` on the `AUTO_TRIM_PREPARE` line re-probes 5 points of the measured area (the four corners and the middle) after the mesh, compares each with the mesh, and adds the average difference to the offset as drift. `CHECK=ALL` re-probes every mesh point.

It is off by default for a reason: the check runs seconds after the mesh, at the same temperature, so what it measures is mostly how repeatable the probe is, not movement of the plate.
```
AUTO TRIM:   X-33.0 Y-23.0: probe -0.0498 mesh -0.0538 difference 0.004
...
AUTO TRIM: bed check: 5 points, drift (average) 0.004, spread 0.0
AUTO TRIM: PLA drift this print 0.004 (5 points, spread 0.0), learned 0.002, difference 0.002
```

With the check on, each filament keeps a learned drift, used for comparison only: it never changes the saved offset, only babystep corrections do.

### Denser mesh

The AD5M measures at most 5 x 5 = 25 points by default. For a denser mesh, add `probe_count` to the `[bed_mesh]` section of `user.cfg` (add the section if it is not there), then `RESTART`:
```
[bed_mesh]
probe_count: 7, 7
```

| `probe_count` | Full-bed points | Points at most this far apart |
|---|---|---|
| 5, 5 (default) | 25 | about 52 mm |
| 7, 7 | 49 | about 35 mm |
| 9, 9 | 81 | about 26 mm |

More points take longer: 49 points take about twice as long as 25. KAMP uses the closer spacing too, so large models get more points while small models still need only a few.

For a dense saved mesh only (not for every print), `AUTO_TRIM_MESH_CALIBRATE BED=60 PROBE_COUNT=9,9` measures that grid once and saves it; `PROBE_COUNT` takes 3 to 41 points per axis. For 9 points per axis or more it keeps Klipper's interpolation at most 41 points per axis (saved with the profile).

### Following the mesh more closely

Klipper's mesh compensation is already at full strength on Forge-X: its AD5M configuration has no fading (`fade_end` is not set), so every layer follows the mesh, not only the first ones. There is no setting that makes it correct more than the bed measured, and that would only trade one error for the opposite one. What can be changed is how closely the nozzle tracks the mesh along moves, and how detailed the mesh is.

Forge-X runs Flashforge's own Klipper (with Forge-X's patches), not a current Klipper, so not every Klipper setting may be there. The settings below are long-standing Klipper `[bed_mesh]` options, and Forge-X's own configuration sets two of them (`move_check_distance` and `bicubic_tension`).

**Detail of the mesh.** Compensation can only follow what was measured. A denser mesh ([Denser mesh](#denser-mesh)) gives it more to follow. This usually matters most.

**Corrections along each move.** Klipper does not change Z continuously along a move: it checks the mesh every `move_check_distance` mm and splits the move when the height has changed by `split_delta_z` mm or more. Forge-X's AD5M configuration raises `move_check_distance` from Klipper's default of 5 mm to 8 mm, so a long first-layer line can cut across a dip or a rise. Lowering it to 5 mm, and `split_delta_z` to 0.01 mm, makes the nozzle follow the mesh more closely along each line.

**Curvier interpolation.** Between probe points Klipper interpolates the mesh with bicubic curves. `bicubic_tension` (0.2 on Forge-X) sets how sharply the curves bend between points: higher values follow the measured points' changes more closely, and can overshoot a little, mostly at the edges of the mesh. 0.3 to 0.4 is a reasonable range to try.

Add them to the `[bed_mesh]` section of `user.cfg` (add the section if it is not there), then `RESTART`:
```
[bed_mesh]
move_check_distance: 5
split_delta_z: 0.01
bicubic_tension: 0.3
```

| Setting | Forge-X AD5M | Klipper's limits | What it does |
|---|---|---|---|
| `move_check_distance` | 8 mm | 3 mm or more | How often along a move the mesh height is checked. Smaller follows the mesh more closely |
| `split_delta_z` | 0.025 mm (Klipper's default) | 0.01 mm or more | The height change that splits a move. Smaller splits more often |
| `bicubic_tension` | 0.2 | 0 to 2 | How sharply the interpolated mesh bends between points |

Things to know:
- **Check that Klipper accepted them.** After the `RESTART`, look at the console: if Flashforge's Klipper does not know an option, it stops with an error naming it (for example `Option 'split_delta_z' is not valid in section 'bed_mesh'`). Remove that line and `RESTART` again.
- **More work for the printer.** Smaller `move_check_distance` and `split_delta_z` mean more, shorter moves on the first layers. A printer that is short of time for them stops with `MCU 'mcu' shutdown: Timer too close`. Go to 5 mm first, and only lower it further after a few clean prints.
- **`bicubic_tension` only applies where Klipper interpolates.** It needs `algorithm: bicubic` (Forge-X's default) and `mesh_pps` above 0 (Forge-X uses 3). A saved mesh with interpolation off is used as measured.
- **Saved meshes keep their own tension.** It is stored with each profile, so a saved mesh (`MESH=SAVED`, `MESH=AUTO`) uses the tension it was saved with until you save it again with `AUTO_TRIM_MESH_CALIBRATE`. KAMP meshes use the current setting.
- **Check the first layer afterwards.** These change how the nozzle follows the bed, not the offset. If the first layer looks different, babystep; Auto Trim learns the correction as usual.

## Probe speed

Every bed mesh is probed at 1 mm/s (`probe_speed`): Auto Trim's KAMP and full meshes, meshes Forge-X starts itself, the saved-mesh and bed checks, and the soak calibration. On a load cell probe, a slower touch gives a more repeatable measurement. Only the probing move down is slower; travel, lifts, homing and Forge-X's other probing keep their speeds.

Every mesh goes through `BED_MESH_CALIBRATE` (Forge-X's KAMP and full bed leveling call it without a speed of their own). Auto Trim adds its probe speed to that command whenever no speed is given; a `PROBE_SPEED=` written on a mesh command is kept. `probe_speed: 0` uses Klipper's own probe speed.

**After changing the probe speed:** a load cell probe triggers at a slightly different height at another speed. Check the first layer of the next print and babystep if needed; Auto Trim learns it.

## Bed heat soak

When the bed heater reaches its target, the plate is not done moving: it keeps warming through and changing shape for several more minutes. A mesh taken during that time measures a bed that is still moving. The soak waits for it to settle before the mesh is probed.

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

Time the bed already spent hot counts (during the nozzle clean, or before the print when it was preheated), so the printer only waits for what is left. The console shows the decision and counts down:
```
AUTO TRIM: bed heat soak 900 s (calibrated at 60 C, slowest point, bed started at 20 C), 180 s covered by the nozzle clean, waiting 720 s
```

### Measuring your bed

From a cold bed (below 40 C):
```
AUTO_TRIM_SOAK_CALIBRATE BED=60
```
Use the bed temperature you print at. The nozzle is held at Forge-X's cleaning cooldown temperature (`clear_cooldown_temp`, the temperature it probes at during a print) for 5 minutes, then the bed is heated, and the centre and four points near the corners are probed every minute until they all stay within 0.02 mm for 4 minutes (at most 25 minutes). The settling time is saved for that bed temperature and the heaters are switched off. `AUTO_TRIM_SOAK_ABORT` stops it, and a print cannot start while it runs. If a calibration stops with an error, the heaters are turned off.

`AUTO_TRIM_MESH_CALIBRATE BED=60` does the same and then saves a full mesh (see [Saving a mesh](#saving-a-mesh-and-choosing-which-one)). Calibrate each bed temperature you use often.

More options, for special cases:

| Option | Default | What it does |
|---|---|---|
| `POINTS=1` | 5 | Probes only the centre, every 30 seconds |
| `NOZZLE=` | `clear_cooldown_temp` | Nozzle temperature while probing |
| `NOZZLE_SOAK=` | 300 s | How long the nozzle is held at that temperature before the bed is heated |
| `INTERVAL=` | 60 s | Time between two rounds of probing (30 s with `POINTS=1`) |
| `STABLE=` / `WINDOW=` | 0.02 mm / 240 s | The bed counts as settled when every point stays within `STABLE` for `WINDOW` seconds |
| `MAX=` | 1500 s | Stops measuring after this long |
| `FORCE=1` | | Starts with a bed above 40 C. The result is then not measured from cold |

## Purge line

Before printing, Auto Trim draws a short purge line to prime the nozzle. It is placed outside the whole print area, so it cannot run into parts, supports, brims or skirts:

- The area to keep clear is every labelled part plus 10 mm (`purge_clearance`), and everything else printed on the first layer (skirt, brim, supports, wipe tower) plus 5 mm (`footprint_clearance`).
- The line goes in the side strip between that area and the edge of the bed with the most room (the front when it ties), halfway across the strip, so it is as far from the print as the bed allows.
- If no side has room, the purge is skipped with a notice and the print continues.
- With neither labelled objects nor the first-layer box, the print area is unknown and a line could run under the print, so the purge is skipped with a notice.

**Skirts and brims:** Klipper only knows the outlines of the parts; a skirt or brim is not a part. The slicer knows where they are: OrcaSlicer's `first_layer_print_min` and `first_layer_print_max` are the corners of the box around everything printed on the first layer, skirt, brim, supports and wipe tower included. The start line in [Installation step 5](#5-set-up-orcaslicer) passes them as `FIRST_LAYER_MIN` and `FIRST_LAYER_MAX`. Without them, only the parts plus `purge_clearance` are kept clear, so a skirt or brim wider than 10 mm can meet the line: add them to your start line, or raise `purge_clearance`. Values the macro cannot read are ignored with an information line.

The nozzle is reheated while hovering above the start of the line, so any ooze lands where the line begins. The console shows where the line goes:
```
AUTO TRIM: purge line planned on the front side, outside the print area (parts X-30 to 30 Y-20 to 20 plus 10.0 mm, first layer with skirt and brim X-37.0 to 37.0 Y-27.0 to 27.0 plus 5.0 mm), from X-15.0 Y-68.5 to X15.0 Y-68.5
```

**Your own purge macro:** `PURGE_MACRO=<macro>` on the `AUTO_TRIM_PREPARE` line runs your macro instead of the built-in line. It runs at the same point (after the reheat, at print temperature, with the offset set) and receives the planned position outside the print area as `X0`, `Y0`, `X1` and `Y1`, which it can use or ignore. If the macro does not exist, the print stops before the nozzle clean.

**No purge:** `PURGE=0` skips the purge line.

## Safety stops and messages

### Stops before the print

Auto Trim stops the print before anything is printed, and the console says why. Most of these are checked at the start of `AUTO_TRIM_PREPARE`: `START_PRINT` has heated the bed and nozzle by then, but nothing has been cleaned or probed yet.

| Message contains | What it means | What to do |
|---|---|---|
| `disable_priming` | The Forge-X priming line is still on | Run `SET_MOD PARAM=disable_priming VALUE=1` ([Installation step 3](#3-set-the-forge-x-settings)) |
| `no print temperatures` | `AUTO_TRIM_PREPARE` could not find the print temperatures | Put it right after the `START_PRINT` line, as in [Installation step 5](#5-set-up-orcaslicer) |
| `is not a filament type Auto Trim can use` | The filament type has other characters than letters, digits, `-`, `_` and `+`, or is one of Auto Trim's own names (`CALIBRATION`, `SAVED_MESH`, or a name ending like `_N060`) | Give the filament profile a normal type in OrcaSlicer (PLA, PETG, TPU...) |
| `MESH=SHAPE is only in the zMod edition`, `CHECK must be` or `MATERIAL_MESH must be` | A start option has a value this edition does not know | Fix the option on the `AUTO_TRIM_PREPARE` line (see [Start options](#start-options)) |
| `is not a nozzle diameter` | `NOZZLE=` is not a size between 0.1 and 1.5 mm, or the slicer did not fill it in | Use `NOZZLE={nozzle_diameter[0]}` in OrcaSlicer, or a size such as `NOZZLE=0.6` |
| `MESH=SAVED needs a saved bed mesh named` | The saved mesh in use (`auto`, or the one picked with `AUTO_TRIM_SAVED_MESH`) does not exist | Save one ([Saving a mesh](#saving-a-mesh-and-choosing-which-one)) or use `MESH=KAMP` |
| `no saved bed mesh named ... and material_mesh is REQUIRED` | The material has no mesh of its own (see [One mesh per material](#one-mesh-per-material)) | Save one with the command in the message, or set `material_mesh` to `AUTO` |
| `no saved bed mesh fits a bed at ... C, and material_mesh is REQUIRED` | A print with several materials, and none of the saved meshes was made within 15 C of its bed temperature | Save one for the hottest material with the command in the message, or set `material_mesh` to `AUTO` |
| `purge macro ... not found` or `wipe macro ... not found` | `PURGE_MACRO=` or `WIPE=` names a macro that does not exist | Check the name, or remove the option |
| `a bed soak calibration is running` | A soak or mesh calibration is still measuring | Wait for it, or stop it with `AUTO_TRIM_SOAK_ABORT` |
| `the mesh varies by` | The mesh range is above `max_mesh_range` (0.6 mm) | Make sure the plate is seated flat with nothing under it, then print again |
| `does not cover this print` | A saved mesh, or any mesh with `mesh_coverage: STOP`, does not reach under the whole print | Make sure Label objects is on and re-slice, or save a new full-bed mesh |
| `no bed mesh` | Mapping failed | Look further up the console for a probing error |
| `differs from the fresh mesh by` (with `CHECK=AREA`) | One spot measured very differently seconds after mapping | Make sure the plate is clean and seated flat, then print again |
| `the bed check produced no readings` | The check probes failed | Look further up the console for a probing error |
| `check points disagree by` (with `CHECK=AREA`) | The checked spots disagree by more than 0.4 mm | Look for something under the plate, or a bent or lifted plate |
| `outside safe range` | The final offset would be beyond -0.8 or +0.8 mm | Check your values with `AUTO_TRIM_STATUS` and fix them with `AUTO_TRIM_SET` |
| `not found. Is this Forge-X 1.4 or newer?` | A Forge-X command is missing | Update Forge-X, or check you are not on zMod |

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
- `no labelled objects, so KAMP cannot size the mesh to the print`: Label objects is off in Orca, so the whole bed is mapped. Turn it on.
- `no room for a purge line outside the print area`: the parts, skirt and brim plus clearance fill the bed. The purge is skipped and the print continues. Lower `purge_clearance` if your prints have no supports, brims or skirts.
- `saved mesh is now '...', but printer.cfg has no mesh with that name yet`: after `AUTO_TRIM_SAVED_MESH NAME=`. Save a mesh under that name.
- `the bed did not settle within the soak calibration, so no mesh was saved`: from `AUTO_TRIM_MESH_CALIBRATE`. The saved mesh is unchanged; check the plate and try again.
- `stopped with an error (see above) and saved nothing. Heaters off`: a soak or mesh calibration failed, for example on a probing error, and Auto Trim turned the heaters off. The error itself is further up the console. If a print is running, the heaters are left as they are.
- `bed soak calibration stopped because a print is running`: a print was started during a soak calibration. Nothing was saved; run the calibration again from a cold bed.

### Information lines

- `the mesh ... is smaller than the part outlines`: the parts overhang their first layer (see [Mesh checks](#mesh-checks)). The print continues.
- `saved mesh 'ASA' picked for ASA`, `picked for the bed temperature of this print` or `no saved mesh is named PETG`: which saved mesh the print uses, and why (see [One mesh per material](#one-mesh-per-material) and [Prints with several materials](#prints-with-several-materials)).
- `printer.cfg has no saved mesh named '80'`: the start line asks for a saved mesh that does not exist, so the print uses a KAMP mesh. Save one with the command shown, or check the spelling of `MESH=` or `SAVED_MESH=` (see [One mesh per bed temperature](#one-mesh-per-bed-temperature)).
- `no bed heat soak`: `SOAK=AUTO` found that the bed needs no more time, and the line says why (see [How SOAK=AUTO decides](#how-soakauto-decides)).
- `FIRST_LAYER_MIN=... not understood`: the slicer did not fill in the first-layer box, so the purge line only keeps clear of the labelled parts (see [Purge line](#purge-line)).
- `print ended (cancelled), Z offset reset to 0, nothing learned`: the print stopped before its first layers were learned. Without `nothing learned`, they had been learned already.
- `no learned drift yet` (with `CHECK=AREA`): the first print of this filament with the bed check on.
- `the slicer does not report layer numbers`: add the Layer change G-code (see [Installation step 5](#5-set-up-orcaslicer)).
- `no labelled objects (print area unknown), purge skipped`: turn Label objects on for a purge line.

## Build plate

The measurements are only as good as the plate under the nozzle:

- **One plate, seated flat, with nothing under it:** no filament bits, dust or a lifted corner. Anything under the plate is measured as if it were the bed.
- **A clean surface:** fingerprints, glue or blobs change where the nozzle "feels" the bed.
- **A firm, undamaged surface:** very soft coatings, gouges or peeled spots give uneven readings.
- **A reasonably level bed:** the mesh corrects tilt, but if one corner is several tenths of a millimetre off, level it first with the Forge-X `BED_LEVEL_SCREWS_TUNE`.

**Heat-sensitive plates** (PC, some G10 and coated plates) can get small marks from probing with a hot nozzle. Lower the cool-down temperature (a Forge-X setting, also used for nozzle cleaning):
```
SET_MOD PARAM=clear_cooldown_temp VALUE=120
```

**Nozzle cleaning disabled:** if the Forge-X "Nozzle cleaning before calibration" (`disable_cleaning`) is on, the nozzle is not wiped; it just cools to the cool-down temperature before measuring. A dirty nozzle measures less accurately, so keep cleaning on if you can.

**Swapping plates:** the mesh accounts for the thickness of a different plate automatically. A different surface may still want a different first-layer height (textured plates often print best slightly lower). A babystep correction on a PLA print with the new plate applies to every filament. If you alternate between plates, note the calibration for each and set it before printing, for example `AUTO_TRIM_SET CALIBRATION=0.01`, and keep a saved mesh per plate: save it with `AUTO_TRIM_MESH_CALIBRATE BED=60 NAME=pei` and switch with `AUTO_TRIM_SAVED_MESH NAME=pei`.

## Commands

Run these in the Fluidd or Mainsail console.

| Command | What it does | Example |
|---|---|---|
| `AUTO_TRIM_STATUS` | Shows the version, and for each nozzle size the calibration, and the trim and learned drift of every filament | `AUTO_TRIM_STATUS` |
| `AUTO_TRIM_SET CALIBRATION=<value>` | Sets your base offset by hand | `AUTO_TRIM_SET CALIBRATION=0.03` |
| `AUTO_TRIM_SET MATERIAL=<type> TRIM=<value>` | Sets the adjustment of one filament by hand (not PLA: use `CALIBRATION=` for that) | `AUTO_TRIM_SET MATERIAL=PETG TRIM=0.03` |
| `AUTO_TRIM_SET ... NOZZLE=<mm>` | The same, for another nozzle size (without `NOZZLE=`: the printer config's `nozzle_diameter`) | `AUTO_TRIM_SET CALIBRATION=0.02 NOZZLE=0.6` |
| `AUTO_TRIM_SOAK_CALIBRATE BED=<C> [POINTS=5]` | Measures how long your bed takes to settle, from a cold bed. More options: [Measuring your bed](#measuring-your-bed) | `AUTO_TRIM_SOAK_CALIBRATE BED=60` |
| `AUTO_TRIM_SOAK_ABORT` | Stops a running soak calibration, also the one in `AUTO_TRIM_MESH_CALIBRATE`. Nothing is saved, and the heaters are turned off | `AUTO_TRIM_SOAK_ABORT` |
| `AUTO_TRIM_MESH_CALIBRATE BED=<C> [EXTRUDER=220] [POINTS=5] [SAVE=1] [PROBE_COUNT=X,Y] [NAME=<profile>] [FORCE=1]` | From a cold bed: nozzle clean, soak calibration, then a full mesh saved for `MESH=SAVED` and `AUTO`, as the saved mesh in use or under `NAME=` | `AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=ASA` |
| `AUTO_TRIM_SAVED_MESH [NAME=<profile>] [RESET=1]` | Shows or picks the saved mesh (see [Saving a mesh](#saving-a-mesh-and-choosing-which-one)) | `AUTO_TRIM_SAVED_MESH NAME=pei` |

`AUTO_TRIM_PREPARE` and `AUTO_TRIM_LEARN` run from the start and end G-code; you do not type them.

## Start options

Add these at the end of the `AUTO_TRIM_PREPARE` line in the OrcaSlicer start G-code. Most have a setting in `auto_trim.cfg` that applies to every print without the option (see [Advanced settings](#advanced-settings)); the option wins for the files sliced with it. An option this edition does not know (`WIPE_COUNT=` and others of the zMod edition) does nothing, without a message (see [What is different from the zMod edition](#what-is-different-from-the-zmod-edition)).

| Add | What it does |
|---|---|
| `MESH=KAMP` | A fresh adaptive mesh of the print area (the default) |
| `MESH=FULL` | A fresh full-bed mesh. Slower |
| `MESH=SAVED` | The saved mesh, checked at 5 points |
| `MESH=AUTO` | The saved mesh of the print's material. Without one: KAMP for small prints, the usual saved mesh for large ones (see [AUTO](#auto)) |
| `MESH=<name>` | The saved mesh with that name, checked at 5 points. Short for `MESH=SAVED SAVED_MESH=<name>` |
| `MATERIAL_MESH=OFF`, `AUTO` or `REQUIRED` | Whether the saved mesh named after the material is used (default `material_mesh`, see [One mesh per material](#one-mesh-per-material)). 1.8.0 or newer |
| `SAVED_MESH=<name>` | Which saved mesh `MESH=AUTO` and `MESH=SAVED` use for this print, instead of the one named after the material. For one mesh per bed temperature, in OrcaSlicer: `[bed_temperature_initial_layer_single]` (see [One mesh per bed temperature](#one-mesh-per-bed-temperature)) |
| `SOAK=AUTO`, `SOAK=300`, `SOAK=OFF` | Bed heat soak: as long as the bed needs, a fixed time, or none |
| `CHECK=AREA` | Re-probes 5 points after the mesh and applies the drift |
| `CHECK=ALL` | Re-probes every mesh point. Slower |
| `NOZZLE=<mm>` | The nozzle size of this print, for its own calibration and trims and the purge amounts. In OrcaSlicer: `{nozzle_diameter[0]}` (see [Nozzle sizes](#nozzle-sizes)) |
| `FIRST_LAYER_MIN=x,y`, `FIRST_LAYER_MAX=x,y` | The box around the whole first layer (skirt, brim, supports, wipe tower), kept clear by the purge line. In OrcaSlicer: `{first_layer_print_min[0]},{first_layer_print_min[1]}` and `{first_layer_print_max[0]},{first_layer_print_max[1]}` |
| `PURGE=0` | No purge line |
| `PURGE_MACRO=<macro>` | Your own purge macro instead of the built-in line |
| `WIPE=<macro>` | Your own wipe macro, run after the purge |

Example: soak as long as the bed needs, then use the saved mesh of the material:
```
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=AUTO
```

The same, with a saved mesh for each bed temperature (see [One mesh per bed temperature](#one-mesh-per-bed-temperature)):
```
AUTO_TRIM_PREPARE MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} FIRST_LAYER_MIN={first_layer_print_min[0]},{first_layer_print_min[1]} FIRST_LAYER_MAX={first_layer_print_max[0]},{first_layer_print_max[1]} SOAK=AUTO MESH=AUTO SAVED_MESH=[bed_temperature_initial_layer_single]
```

## Advanced settings

These rarely need changing. They are at the top of each macro in `auto_trim.cfg`, with comments that explain them. In the file every name starts with `variable_`: `max_mesh_range` in the `AUTO_TRIM_PREPARE` table below is the line `variable_max_mesh_range: 0.6` under `[gcode_macro AUTO_TRIM_PREPARE]`. To change one, change the value on that line, save and run `RESTART`. If a line is missing, do not add it: your file is older than this page (see [What an older version is missing](#what-an-older-version-is-missing)), or the setting belongs to the zMod edition.

In `AUTO_TRIM`:

| Setting | Default | What it does |
|---|---|---|
| `baseline` | `pla` | The filament whose corrections change the calibration |
| `default_calibration` | 0.05 | Starting offset for the first print, if nothing is saved |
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
| `mesh` | `KAMP` | `KAMP`, `FULL`, `SAVED`, `AUTO` or the name of a saved mesh |
| `saved_profile` | `auto` | The saved mesh used by `SAVED` and `AUTO` for materials without a mesh of their own, unless `AUTO_TRIM_SAVED_MESH NAME=` picked another, or `SAVED_MESH=` does for one print |
| `material_mesh` | `AUTO` | Use the saved mesh named after the material. `REQUIRED` stops a print that would use a saved mesh when its material has none, `OFF` never picks by material (see [One mesh per material](#one-mesh-per-material)) |
| `material_beds` | see [Prints with several materials](#prints-with-several-materials) | The usual bed temperature of each material, for meshes without a remembered one |
| `saved_max_spread` | 0.15 mm | Saved mesh: probe a fresh KAMP mesh if the 5 points disagree by more than this |
| `auto_kamp_points` | 16 | `AUTO`: the largest KAMP mesh, in points, before the saved mesh is used |
| `check` | `OFF` | `OFF` (mesh only), `AREA` (re-probe 5 points) or `ALL` (every point) |
| `max_mesh_range` | 0.6 mm | Stop if the mesh varies by more than this |
| `mesh_coverage` | `WARN` | A mesh probed for this print that is smaller than the part outlines: `WARN` and print on, or `STOP` |
| `settle_ms` | 1000 | Pause in milliseconds after the mesh, before the checks |
| `probe_speed` | 1 mm/s | Probe speed for every bed mesh and Auto Trim's probes. 0 = Klipper's own speed |
| `soak` | `OFF` | Bed heat soak: `OFF`, `AUTO` or a number of seconds |
| `soak_per_degree` / `soak_max` | 3 s / 600 s | `SOAK=AUTO` without a calibration: seconds per degree risen, and the most |
| `soak_cal_max` | 2700 s | `SOAK=AUTO` with a calibration: the longest soak taken from it |
| `purge` | on | Draw the purge line |
| `purge_macro` | none | Your own purge macro |
| `wipe_macro` | none | Your own wipe macro, run after the purge |
| `purge_clearance` | 10 mm | Space kept clear around your parts. Covers skirts and brims up to that width when the start line does not pass the first-layer box |
| `footprint_clearance` | 5 mm | Space kept clear around the first-layer box (skirt, brim, supports, wipe tower) from `FIRST_LAYER_MIN` / `FIRST_LAYER_MAX` |
| `purge_length` | 30 mm | Length of the purge line |
| `purge_amount` | 30 mm | Filament extruded for it, for a 0.4 nozzle (scaled with the nozzle size) |
| `purge_height` | 0.8 mm | Nozzle height for it, for a 0.4 nozzle (scaled with the nozzle size, kept 0.4 to 1.2 mm) |
| `purge_flow` | 12 | Line speed in mm/s is this divided by 5 (about 6 mm3/s with the default line) |
| `max_drift` | 0.3 mm | Bed check and saved mesh: the largest shift accepted |
| `max_spread` | 0.4 mm | Bed check: stop if the checked spots disagree by more than this |
| `kamp_slack` | 10 mm | How much bigger than your parts a mesh may be before it counts as a full-bed mesh |

Notes:
- Values are stored in `mod_data/auto_trim_variables.cfg`, set by the `[save_variables]` section at the top of `auto_trim.cfg`.
- The Forge-X "Load Z-OFFSET" (`load_zoffset`) can be on or off. Auto Trim sets the offset itself on every print.
- Forge-X saves every offset change into its `z_offset` setting, so after each print that setting reads 0. If you use the Forge-X "Load Z-Offset during cleaning", cleaning will use 0; it adds its own safety margin above that.
- Filament names come from the OrcaSlicer filament type, lowercased, with `-` turned into `_` (`PLA-CF` is stored as `pla_cf`). With a space in the type, Klipper cannot read the start line and stops with `Malformed command`.

## What is different from the zMod edition

The [zMod README](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod) describes some settings and start options that do not exist here. The AD5M has no trash chute or rubber wiper, and Forge-X does some steps itself:

| Only in the zMod edition | Here |
|---|---|
| `trash_purge` / `TRASH_PURGE=`, `wipe_count` / `WIPE_COUNT=`, `cool_wipe_step` / `COOL_WIPE_STEP=`, `clean` / `CLEAN=`, `restore_tip` / `RESTORE_TIP=` | Forge-X's own nozzle clean, with Forge-X's settings (see [Build plate](#build-plate)) |
| `purge_fallback`, `edge_clearance` | There are no stock edge lines on the AD5M. Without room for the purge line, the purge is skipped |
| `zmod_preclean`, `keep_saved_mesh` | Not needed: they are about zMod's `START_PRINT` |
| `MESH=SHAPE` and the shape mesh addon | Not available for Forge-X. `MESH=AUTO` picks the saved mesh of the material in the same way |
| `probe_zero_every` | Not available. Forge-X's command for zeroing the load cell (`LOAD_CELL_TARE`) can move the nozzle, which Klipper does not allow in the middle of a mesh |
| The materials set for the IFS slots, when a print has several | The AD5M has no IFS. The mesh goes by the bed temperature alone (see [Prints with several materials](#prints-with-several-materials)) |

The offset and its learning, the meshes and their checks, the soak and the purge line work the same way. One default differs: the first print starts from `0.05` here (`default_calibration`), and from `0.0` on zMod.

## Forge-X versions

| Forge-X | What Auto Trim uses |
|---|---|
| 1.4.2 (and its later betas from 1.4.2-beta-4) | The print stage is shown through Forge-X's operation context (`_CONTEXT_STATE`), because `_PRINT_STATUS` was removed. A temporary offset from bed mesh validation is removed before Auto Trim sets its own. The default `clear_cooldown_temp` is 150 C |
| 1.4.1 | The print stage is shown with `_PRINT_STATUS`. The default `clear_cooldown_temp` is 120 C |

Auto Trim checks at the start of every print that the Forge-X commands it needs are there, and stops with `not found. Is this Forge-X 1.4 or newer?` if one is missing. Forge-X's development branch was checked too, on 2026-12-25: nothing Auto Trim uses has changed there since 1.4.2.

## Updating Auto Trim

1. Download [`auto_trim.cfg`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/blob/forge-x-auto-trim/auto_trim.cfg) from this branch.
2. Upload it to `mod_data`, replacing the old one. The name must be exactly `auto_trim.cfg`: a browser can save a second download as `auto_trim (1).cfg`, and the printer would then keep using the old file.
3. `RESTART`, then check the version with `AUTO_TRIM_STATUS`.

Your calibration, trims, soak calibrations, saved-mesh choice and the bed temperatures of your saved meshes are kept: they live in `auto_trim_variables.cfg`, not in `auto_trim.cfg`. If you changed settings at the top of the old file, set them again in the new one. Compare your `AUTO_TRIM_PREPARE` line with [Installation step 5](#5-set-up-orcaslicer), and read the [CHANGELOG](CHANGELOG.md) entry for anything to do after updating.

### What an older version is missing

`AUTO_TRIM_STATUS` shows the version the printer runs, after `forgex-`. Added in the last versions:

| Added in | Settings, options and commands |
|---|---|
| 1.8.0 | `material_mesh`, `material_beds`, and `MATERIAL_MESH=` on the start line |
| 1.7.0 | `SAVED_MESH=<name>` and `MESH=<name>` on the start line, `NAME=` for `AUTO_TRIM_MESH_CALIBRATE` |
| 1.6.0 | `NOZZLE=` on the start line and for `AUTO_TRIM_SET` |
| 1.5.1 | `FIRST_LAYER_MIN=` and `FIRST_LAYER_MAX=` on the start line, `footprint_clearance` |
| 1.5.0 | `MESH=SAVED` and `MESH=AUTO`, `AUTO_TRIM_MESH_CALIBRATE`, `AUTO_TRIM_SAVED_MESH`, `PURGE_MACRO=` / `purge_macro`, `mesh_coverage`, `settle_ms` |

An older version ignores these start options without a message, except a mesh name in `MESH=`, which stops the print there. Adding a missing setting to an old file does nothing either, because the macros that use it are not in that file: update instead. 1.6.1 added no settings, only fixes.

### From 1.4.0

Auto Trim for Forge-X 1.4.0 does not work on Forge-X 1.4.2: every print stops at the start with an unknown `_PRINT_STATUS` command. 1.5.0 fixed that. On Forge-X 1.4.2, also set `bed_mesh_validation` to 0 ([Installation step 3](#3-set-the-forge-x-settings)).

## Reporting problems

Please include:
- the output of `AUTO_TRIM_STATUS`,
- your Forge-X version,
- the console lines from the print start, from `START_PRINT` to `AUTO TRIM: ready to print` (all lines starting with `AUTO TRIM` are the most useful),
- your OrcaSlicer start, layer change and end G-code.

## Repository files

| Path | What it is |
|---|---|
| `auto_trim.cfg` | The Auto Trim macros for Forge-X. Its header lists the sections of the file |
| `README.md` | This document |
| `CHANGELOG.md` | Release history of the Forge-X edition |
| `tests/test_forgex_macros.py` | Tests that render the macros with Klipper's template engine against Forge-X 1.4.2 and 1.4.1. Run all tests with `pip install -r tests/requirements.txt`, then `python3 -m pytest tests` |
| `tests/test_audit_fixes.py` | The fixes of 1.6.1, with whole prints played through the learning (first prints, cancelled ones, new nozzle sizes) |
| `tests/test_saved_mesh_choice.py` | A saved mesh chosen by name on the start line, and saving one under a name |
| `tests/test_material_mesh.py` | The saved mesh picked by material and by bed temperature, and the heaters after a calibration that fails |
| `tests/test_readme.py` | This page against `auto_trim.cfg`: every setting, default, option, command and stop message |
| `tests/forgex_1_4_2_commands.txt`, `tests/forgex_1_4_1_commands.txt` | The commands each Forge-X version defines, taken from its tag, so the tests can check that every command Auto Trim sends exists |

## Credits

- [Forge-X](https://github.com/DrA1ex/ff5m) by DrA1ex: the firmware whose nozzle cleaning, KAMP integration and probing Auto Trim builds on.
- [KAMP (Klipper Adaptive Meshing & Purging)](https://github.com/kyleisah/Klipper-Adaptive-Meshing-Purging) by kyleisah: adaptive meshing.
- [Klipper](https://www.klipper3d.org/): the underlying firmware.
