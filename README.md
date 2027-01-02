# Auto Trim for Kiln OS

A [Kiln OS](https://github.com/kilnos-labs/kiln-os) plugin that sets the first-layer Z offset for each filament and nozzle size, and learns from the corrections you make on the first layer.

Version 2.2.0 (2027-01-01), in line with Auto Trim for zMod 3.9.29. Needs Kiln OS 1.2 or newer (plugin API 1.13), checked against Kiln OS 1.3.1 (plugin API 1.31). Release history: [CHANGELOG.md](CHANGELOG.md). This is the [`kiln-os-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/kiln-os-auto-trim) branch; for zMod use [Auto Trim for zMod](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod) (`main`), for Forge-X the [`forge-x-auto-trim`](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/tree/forge-x-auto-trim) branch.

This page describes the newest release. `AUTO_TRIM_STATUS` in the console shows the version on your printer; see [Updating](#updating).

## Contents

1. [What it does](#what-it-does)
2. [What Kiln OS already does, and what Auto Trim adds](#what-kiln-os-already-does-and-what-auto-trim-adds)
   - [Left to Kiln OS](#left-to-kiln-os)
   - [What Auto Trim adds](#what-auto-trim-adds)
   - [How the two work together](#how-the-two-work-together)
3. [Requirements](#requirements)
4. [Installation](#installation)
   - [1. Install the plugin](#1-install-the-plugin)
   - [2. Set up OrcaSlicer](#2-set-up-orcaslicer)
   - [3. Re-slice](#3-re-slice)
5. [Your first prints](#your-first-prints)
6. [How the offset is built and learned](#how-the-offset-is-built-and-learned)
   - [The calibration and the trims](#the-calibration-and-the-trims)
   - [Where a correction goes](#where-a-correction-goes)
   - [Starting adjustments per filament](#starting-adjustments-per-filament)
   - [When the first layers count as done](#when-the-first-layers-count-as-done)
   - [Nozzle sizes](#nozzle-sizes)
   - [Kiln's Z offset](#kilns-z-offset)
7. [Kiln's Z modes](#kilns-z-modes)
   - [One mesh per material](#one-mesh-per-material)
   - [Prints with several materials](#prints-with-several-materials)
   - [A saved mesh by name](#a-saved-mesh-by-name)
   - [With the zero-gram mesh plugin](#with-the-zero-gram-mesh-plugin)
8. [Mesh checks](#mesh-checks)
9. [First-layer force](#first-layer-force)
10. [Safety stops and messages](#safety-stops-and-messages)
    - [Stops of a print](#stops-of-a-print)
    - [Stops of a command](#stops-of-a-command)
    - [Information lines](#information-lines)
11. [Commands](#commands)
12. [Settings](#settings)
13. [Updating](#updating)
    - [From 2.1](#from-21)
    - [From 2.0](#from-20)
    - [From 1.x](#from-1x)
14. [Reporting problems](#reporting-problems)
15. [Repository files](#repository-files)
16. [Credits](#credits)

## What it does

Kiln OS keeps one Z offset (`zoffset` in `variables.cfg`) and applies it at every print start. Auto Trim chooses that offset for the filament and nozzle you are printing with, and learns from your first-layer babysteps:

```
offset = calibration + filament trim        (for each nozzle size)
```

- **Calibration:** the base offset of your printer, learned from PLA first layers.
- **Trim:** how much a filament differs from PLA, learned from its own first layers. Until a filament has been corrected it uses a typical starting value (PETG +0.025 mm, for example).
- **Nozzle sizes:** each size keeps its own calibration and trims, so swapping a 0.4 for a 0.6 and back does not undo what was learned on either.
- **Learning:** the babysteps made during the first 2 layers are saved when layer 3 starts. Changes made later, for later layers, are reported but not learned.
- **Saved meshes:** where Kiln prints on a saved mesh (Z modes `none` and `stock`), the one named after the material is used.
- **First-layer force** (optional): the bed load cells measure how hard the nozzle presses during the first layer, through Kiln's weight monitor.

Example: a PLA first layer looks slightly high, and you lower the nozzle by 0.02 mm while it prints. Auto Trim saves the correction, and the next PLA print with that nozzle starts 0.02 mm lower. A PETG print afterwards starts at the new calibration plus the PETG trim.

## What Kiln OS already does, and what Auto Trim adds

Auto Trim for zMod also cleans the nozzle, soaks the bed, makes the mesh and draws the purge line, because zMod's own start does those in an order that does not suit the first layer. Kiln OS's `PRINT_START` already does all of them the way Auto Trim would, with the IFS, the cancel button and Kiln's settings built in. Doing them twice would cost time and could fight Kiln (two soaks, two meshes, two purge lines), so this edition leaves them to Kiln and adds only what Kiln does not have.

### Left to Kiln OS

Checked against Kiln OS 1.3.1 (plugin API 1.31, January 2027):

| Auto Trim for zMod | Kiln OS's own | Verdict |
|---|---|---|
| Nozzle clean before probing: purge, wipe, cool at the trash chute with wipes on the way | `PRINT_START`: first colour loaded at the purge box when needed, nozzle at `standby_temp` (140 C) and settled, brushed (`_NOZZLE_BRUSH`), parked in the box | Kiln's. Equivalent, and it knows the IFS. Probing temperature: `variable_standby_temp` in `local.cfg` (zMod Auto Trim probes at 121 C) |
| Bed heat soak (`SOAK=AUTO`, `AUTO_TRIM_SOAK_CALIBRATE`) | `BED_SOAK_START` / `BED_SOAK_WAIT` with `BED_SOAK_CALIBRATE`, per-degree estimate, time already hot credited, or probing until Z stops moving (`soak_mode: "probe"`) | Kiln's. Same idea, with a probe-until-stable mode Auto Trim does not have. One difference: Kiln skips the soak for a bed that starts within 5 C of its target, where Auto Trim soaks in full when it cannot tell how long the bed has been hot |
| Mesh: `MESH=KAMP`, `FULL`, `SAVED`, `AUTO` | `KILN_Z_MODE`: `mesh` (print area every print), `auto` (bed centre probed against the saved full mesh, a new mesh when it is off by more than 0.3 mm), `stock`, `none` (saved mesh, nothing probed) | Kiln's. `mesh` is `KAMP`, `auto` is close to `SAVED`/`AUTO` (one centre point instead of five), `none` is a saved mesh with no check. Kiln only prints on the saved mesh called `default`; Auto Trim uses the one named after the material ([One mesh per material](#one-mesh-per-material)) or the one you name ([A saved mesh by name](#a-saved-mesh-by-name)). See [Kiln's Z modes](#kilns-z-modes) |
| Probe speed 1 mm/s for every mesh | `[probe] speed: 5` with 3 samples averaged and a tolerance retry | Kiln's. Kiln's `BED_MESH_CALIBRATE` is a macro, which a plugin cannot wrap. If you want slower probing, `[probe] speed: 1` in `local.cfg` slows every probe (meshes, the Z check, the wizard) and makes meshes about three times as long |
| Load cell zeroed again while probing (`probe_zero_every`) | Zeroed once, right before each mesh | Kiln's, for the same reason: probing is Kiln's part |
| Purge line outside the print area, clear of skirt and brim | `_PRIME_LINE` in front of (or beside) the objects, 2.5 x the nozzle wide, kept `gap` (10 mm) plus `BRIM=` away from them; `LINE_PURGE` skipped after it | Kiln's. Pass `BRIM=` on `PRINT_START` (see [Installation](#2-set-up-orcaslicer)). Kiln's line does not know about skirts: a skirt more than 10 mm out can meet it |
| Purge amounts scaled with the nozzle | `SET_NOZZLE_SIZE`: prime line width, IFS purge lengths and extrusion limits follow `nozzle_diameter` | Kiln's |
| Shape mesh addon (`MESH=SHAPE`) | (none) | Not included: it is a module for zMod's Klipper |
| Optional bed check after the mesh (`CHECK=AREA`) | (none) | Not included: it has to run right after the mesh with the nozzle still cool, inside Kiln's start. It is off by default in zMod too, because it mostly measures probe repeatability |
| `AUTO_TRIM_MESH_CALIBRATE`, `AUTO_TRIM_SAVED_MESH` | A full `BED_MESH_CALIBRATE` saves the `default` mesh and its centre; `KILN_BED_MESH` (Kiln OS 1.3.1) heats, meshes and saves in one go, under any name; `BED_SOAK_CALIBRATE` | Kiln's |
| zMod settings checks, `START_PRINT` handling, trash chute and rubber wipes (`trash_purge`, `wipe_count`, `cool_wipe_step`), edge lines | Kiln's own start | Not in this edition: these settings and start options do not exist here |

The 1.x Kiln edition had its own print start, `AUTO_TRIM_PRINT_START`, because Kiln's `PRINT_START` then probed while the nozzle was still cooling. Kiln's start now waits for the nozzle to settle at its standby temperature, brushes it and handles a cancel during the start, so 2.0 uses Kiln's `PRINT_START` and drops its own.

### What Auto Trim adds

| Auto Trim | Kiln OS |
|---|---|
| A Z offset per filament (calibration + trim), learned from first-layer babysteps | One Z offset for everything. A babystep during a print moves it (`Z_ADJUST=` is saved), so a PETG correction also changes the next PLA print |
| A calibration and trims per nozzle size | One Z offset whatever the nozzle |
| Only the first layers' corrections are learned; later ones are reported | Every babystep of the whole print is saved |
| A Z offset set in Kiln between prints becomes the calibration, with the filament trims kept | One Z offset for everything |
| The saved mesh named after the material, picked for each print (Z modes `none` and `stock`) | Always the one called `default` |
| A saved mesh chosen by name for each print (`MESH=`, Z modes `none` and `stock`) | Always the one called `default` |
| A mesh probed for the print is checked: a range above 0.6 mm (a lifted plate, debris) stops the print | No range check |
| First-layer force from the bed load cells, with an optional automatic nudge | The nozzle-guard plugin stops a collision; nothing measures the first layer |

### How the two work together

1. `AUTO_TRIM`, before `PRINT_START`, works out calibration + trim for the filament and nozzle, checks it, and saves it as Kiln's Z offset.
2. `PRINT_START` runs as always. Every Z mode applies the saved offset (`_APPLY_Z_OFFSET`), so the prime line, the first colour and the print use it. In Z mode `auto`, Kiln adds the centre drift on top. From Kiln OS 1.2.1 the console confirms it: `Z offset for this print: 0.015 mm (saved 0.015)`.
3. `AUTO_TRIM_FIRST_LAYER`, after `PRINT_START`, notes the offset Kiln applied, checks a mesh probed for this print, loads the saved mesh of the material or the one you named (Z modes `none` and `stock`), and starts watching the first layers.
4. When layer 3 starts, the babysteps made since are learned for that filament and nozzle.
5. `AUTO_TRIM_LEARN`, in the end G-code, learns for prints too short to get there, and puts Kiln's Z offset back to the calibration (see [Kiln's Z offset](#kilns-z-offset)). `PRINT_END` then applies it.

A print that is cancelled or stopped before step 5, also during `PRINT_START`, is noticed a few seconds later: nothing more is learned, and Kiln's Z offset goes back to the calibration the same way.

Auto Trim changes no Kiln macro, setting or file: it only writes Kiln's saved Z offset (and loads a saved mesh, if there is one for the material or you name one), the way the plugin API describes for a plugin that sets the offset during a print.

## Requirements

| | |
|---|---|
| Printer | Flashforge AD5X running Kiln OS |
| Kiln OS | Plugin API 1.13 or newer (Kiln OS 1.2). The first-layer force needs the weight monitor (1.10), which every 1.13 system has |
| Print start | Kiln's `PRINT_START` (`macros/print_start.cfg`), or zmod-compat's `START_PRINT`, which runs it |
| Slicer | OrcaSlicer (any slicer works if it can fill in the same values; the G-code below uses OrcaSlicer placeholders) |
| Slicer setting | Label objects turned on, for Kiln's adaptive mesh and prime line |

Do not use Auto Trim for zMod (`auto_trim.cfg`) on Kiln OS, also not through the zmod-compat plugin: it brings its own nozzle clean, soak, mesh and purge, which would run on top of Kiln's. Use this plugin instead.

**Status:** beta. 2.0.0 has printed on an AD5X with Kiln OS: the offset, the mesh check, learning at layer 3 and the first-layer force worked as described here. The changes since then (2.0.1, 2.1.0 and 2.2.0) are checked by tests that play whole prints through the macros, also with Kiln OS 1.3.1's own Z offset macros (see [Repository files](#repository-files)), but have not been printed yet: watch the console on your first prints.

## Installation

### 1. Install the plugin

Either way, the plugin ends up in `/data/ad5x/plugins/auto_trim`, owned by the `klipper` user.

**Option A: from git** (recommended, updates with one command). Over SSH:
```sh
cd /data/ad5x/plugins
git clone -b kiln-os-auto-trim https://github.com/Parabel54/Auto-Trim-plugin-for-zmod.git auto_trim
chown -R klipper:klipper auto_trim
```
Later versions: `UPDATE_PLUGIN NAME=auto_trim` in the console.

**Option B: from the release zip** (no git needed). Download `kiln_auto_trim_v<version>.zip` from the [latest Kiln OS release](https://github.com/Parabel54/Auto-Trim-plugin-for-zmod/releases?q=kiln&expanded=true) (tags `kiln-v...`). It holds an `auto_trim` folder. Copy it to the printer (WinSCP, or `scp`) and over SSH:
```sh
cd /data/ad5x/plugins
unzip /path/to/kiln_auto_trim_v<version>.zip
chown -R klipper:klipper auto_trim
```
Later versions: delete the `auto_trim` folder, unzip the new zip the same way, then `RESTART`. Your learned values are kept: they live in Kiln's `variables.cfg`, not in the plugin folder.

Then, with either option, in the console:
```
ENABLE_PLUGIN NAME=auto_trim
```
Klipper restarts. `AUTO_TRIM_STATUS` should now show a line starting `AUTO TRIM vkiln-`, with the version number.

### 2. Set up OrcaSlicer

**Machine start G-code.** Kiln's line, with Auto Trim's around it:
```
AUTO_TRIM MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]}
PRINT_START BED=[bed_temperature_initial_layer_single] EXTRUDER=[nozzle_temperature_initial_layer] TOOL=[initial_tool] BRIM={if brim_type=="no_brim" or brim_type=="inner_only"}0{else}[brim_width]{endif}
SET_PRINT_STATS_INFO TOTAL_LAYER=[total_layer_count]
AUTO_TRIM_FIRST_LAYER
```

| Line | What it does |
|---|---|
| `AUTO_TRIM MATERIAL=... NOZZLE=...` | Works out the offset for the filament and nozzle size of this file, and saves it as Kiln's Z offset. Must come before `PRINT_START`. Optional: `MESH=<name>` ([A saved mesh by name](#a-saved-mesh-by-name)) and `MATERIAL_MESH=` ([One mesh per material](#one-mesh-per-material)) |
| `PRINT_START ...` | Kiln's print start, unchanged. `BRIM=` keeps Kiln's prime line clear of the brim (Kiln's docs/print-start.md) |
| `SET_PRINT_STATS_INFO TOTAL_LAYER=...` | The number of layers, for the screen |
| `AUTO_TRIM_FIRST_LAYER` | Notes the offset Kiln applied, checks the mesh or loads the saved mesh of the material, watches the first layers. Must come after `PRINT_START` |

**Keep each command on one line,** with all its options. The box in OrcaSlicer wraps long lines on the screen, which is fine, but a line break inside the `AUTO_TRIM` or `PRINT_START` line cuts off every option after it.

With zmod-compat's `START_PRINT` instead of `PRINT_START`, put the two Auto Trim lines around that line the same way.

**Layer change G-code:**
```
SET_PRINT_STATS_INFO CURRENT_LAYER={layer_num + 1}
```
It tells Auto Trim exactly when the first layers are done (see [When the first layers count as done](#when-the-first-layers-count-as-done)).

**Machine end G-code:**
```
AUTO_TRIM_LEARN
PRINT_END
```

Check that every filament profile has the right filament type (PLA, PETG, TPU...): that selects the trim and the saved mesh. The type becomes part of a saved name (`PLA-CF` is saved as `pla_cf`), so it can have letters, digits, `-`, `_` and `+` only, and no spaces. If a filament's start G-code contains `SET_GCODE_OFFSET`, delete it: it would override the offset.

### 3. Re-slice

Files sliced before the change do not have the Auto Trim lines. Slice them again.

## Your first prints

The first print starts from your current Kiln Z offset, so nothing changes until you correct something:
```
AUTO TRIM: PLA offset = calibration -0.07 (from the Kiln Z offset) + trim 0.0 = -0.07, saved as the Kiln Z offset for PRINT_START
```
Babystep the first layer as you normally would, from the touch screen, Fluidd or Mainsail. When layer 3 starts, the console shows what was learned:
```
AUTO TRIM: first 2 layers printed (now on layer 3), learning the first-layer offset
AUTO TRIM: calibration -0.07 -> -0.09 (babysteps -0.02)
```
On the very first print, and on the first print with a new nozzle size, the correction goes to the calibration whatever the filament. A first print that is cancelled or stopped before its first layers are learned does not count: the next one is the first print again. It starts from the same value (the console says `starting value, not learned yet`), or from Kiln's Z offset if you have set a new one in the meantime, for example with the screen's Z offset calibration.

A print cancelled during the first two layers teaches nothing, so a failed first layer cannot store a bad value. A print cancelled later keeps its first-layer correction, which was already saved.

## How the offset is built and learned

### The calibration and the trims

| Word | Meaning | Example |
|---|---|---|
| Calibration | The base offset of your printer and nozzle, learned from PLA prints | `-0.09` |
| Trim | How much a filament differs from PLA | PETG `+0.025` |
| Babystep | A small change of the nozzle height while printing, from the screen, Fluidd or Mainsail | "lower by 0.01" |

### Where a correction goes

| You babystep while printing... | It changes... |
|---|---|
| PLA | the calibration of that nozzle size: every filament moves with it |
| Any other filament | only that filament's trim, for that nozzle size |
| The first print with that nozzle size, until its first layers have been learned | the calibration |

### Starting adjustments per filament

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

Approximate community values; your corrections replace them.

### When the first layers count as done

- **With the Layer change G-code** (recommended): when layer 3 starts.
- **Without it:** when the nozzle stays above Z 1.0 mm for two checks in a row, after it has been on the first layer, while printing. A pause or colour change on the first layer can end them early; the console says when layer numbers are missing.
- **Prints too short to get there:** learned at the end, by `AUTO_TRIM_LEARN`.

### Nozzle sizes

The nozzle size of a print comes from `NOZZLE={nozzle_diameter[0]}` on the `AUTO_TRIM` line (the OrcaSlicer printer profile the file was sliced with). Without it, Kiln's own size is used (`SET_NOZZLE_SIZE`, the setup wizard's Nozzle Size step).

A size used for the first time starts from the 0.4 nozzle's calibration and trims, and the babysteps of its first print go into its calibration. From then on it learns like the 0.4 nozzle:
```
AUTO TRIM: PETG (0.6 mm nozzle) offset = calibration -0.09 (from the 0.4 nozzle) + trim 0.025 = -0.065, saved as the Kiln Z offset for PRINT_START
AUTO TRIM: calibration (0.6 mm nozzle) -0.09 -> -0.07 (babysteps 0.02)
```

The difference between sizes is usually small: the nozzle itself is the probe, so a nozzle that sits higher or lower is measured at every print. What a size changes is the squish it wants and how its tip triggers the probe. Kiln's purge amounts, prime line width and extrusion limits follow `SET_NOZZLE_SIZE`; Auto Trim does not change them.

### Kiln's Z offset

Kiln keeps one saved Z offset and applies it in every print start. Auto Trim writes it:

- **Before the print** (`AUTO_TRIM`): this print's offset, calibration + trim.
- **During the print:** Kiln saves every babystep into it (that is how Kiln works); Auto Trim learns the first layers' ones for the filament and nozzle.
- **After the print** (`AUTO_TRIM_LEARN`, or when it is cancelled or stopped, also during `PRINT_START`): back to the calibration of that nozzle (PLA). Prints sliced without the Auto Trim lines, the screen's Z offset and Kiln's Z offset step then start from your PLA calibration. `variable_restore_kiln_offset: False` leaves it at the print's value plus its babysteps instead.

**If you set Kiln's Z offset yourself between two prints,** the next print takes it as the calibration of its nozzle size: the screen's Z offset calibration, the setup wizard, `SET_GCODE_OFFSET Z=` in the console, or babysteps in a print sliced without the Auto Trim lines. The filament trims stay as they are and are added on top:
```
AUTO TRIM: PETG offset = calibration -0.015 (the Kiln Z offset you set since the last print) + trim 0.025 = 0.01, saved as the Kiln Z offset for PRINT_START
```
Auto Trim recognises this because it remembers what it left there after the last print. What an interrupted print left behind (a power cut, a Klipper restart) is never taken for yours. With `restore_kiln_offset: False` Kiln's offset holds the last print's value, trim included, so it is not followed.

The other way round, `AUTO_TRIM_SET CALIBRATION=<mm>` while no print is running also sets Kiln's Z offset, for the nozzle size Kiln knows is fitted.

`AUTO_TRIM MATERIAL=PETG` typed in the console, with no print running, shows the offset a PETG print would get. A few seconds later Kiln's Z offset goes back to the calibration by itself.

## Kiln's Z modes

Auto Trim works with every Kiln Z mode (`KILN_Z_MODE`), because each one applies the saved Z offset:

| `KILN_Z_MODE` | What Kiln does | With Auto Trim |
|---|---|---|
| `mesh` (Kiln's default) | A new mesh of the print area every print | The offset on the fresh mesh; the mesh is checked ([Mesh checks](#mesh-checks)). The closest to Auto Trim for zMod's default (`MESH=KAMP`) |
| `auto` | Probes the bed centre and compares it with the centre saved with the full mesh; within 0.3 mm the saved mesh plus that drift, else a new mesh of the print area | The offset plus Kiln's drift. The drift is measured each print, so it is not learned. Close to Auto Trim for zMod's `MESH=AUTO`, with one point instead of five |
| `stock` | The stock centre check against the saved mesh | The offset on the saved mesh: the one [of the material](#one-mesh-per-material), [one you name](#a-saved-mesh-by-name), or `default` |
| `none` | The saved mesh, nothing probed | The offset on the saved mesh: the one [of the material](#one-mesh-per-material), [one you name](#a-saved-mesh-by-name), or `default`. Fastest; the saved mesh must still match the bed |

**Why the offset does not change from print to print in mode `mesh`:** the mesh is probed just before the print, so the height of the bed at that moment is already in it, and there is no drift left to add. Only mode `auto` adds one, because it prints on a mesh saved earlier. The offset itself changes only when you correct a first layer, so `no first-layer babysteps, calibration stays -0.01` is the normal line once your first layers look right.

### One mesh per material

A bed heated to 100 C does not have the same shape as one at 60 C, so each material can have its own saved mesh. In Z modes `none` and `stock`, Kiln always prints on the one called `default`. Name a mesh after the filament type in OrcaSlicer, and Auto Trim uses it instead for every print with that material. Nothing has to be added to the start line:
```
KILN_BED_MESH PROFILE=ASA BED_TEMP=100
KILN_BED_MESH PROFILE=PLA BED_TEMP=60
```
`BED_TEMP=` is the first-layer bed temperature you print that material at. `KILN_BED_MESH` came with Kiln OS 1.3.1. It heats the bed and nozzle, homes, probes the whole bed and saves the mesh with `SAVE_CONFIG` (Klipper restarts). It probes as soon as the bed is hot, so heat the bed and let it settle for several minutes before you run it. On an older Kiln OS: home (`G28`), heat the bed and let it settle, then `BED_MESH_CALIBRATE PROFILE=ASA` and `SAVE_CONFIG`.

- **The name has to match the filament type**, the value `MATERIAL=` gets from OrcaSlicer (`PLA`, `PETG`, `ASA`, `PLA-CF`), not the name of the filament profile. Capitals do not matter, and `-` and `_` count as the same. A mesh called `asa_100` is not matched.
- **Modes `mesh` and `auto` are not affected.** They probe a new mesh, or measure the bed against `default`. A `default` mesh is still needed in every mode that uses a saved one, because Kiln starts on it.
- `AUTO_TRIM_FIRST_LAYER` loads the mesh after `PRINT_START`, so only Kiln's prime line is still on `default`.
- **A mesh more than 0.3 mm above or below the `default` one** on average is not used, because one of the two is then out of date. The console says so, and the print goes on with `default`.
- **Check the first layer of the first print on a new mesh.** A trim learned on the `default` mesh can be a little off on the material's own. Babystep as usual; Auto Trim learns it.
- `MESH=<name>` on the `AUTO_TRIM` line still decides for that print ([A saved mesh by name](#a-saved-mesh-by-name)).

`material_mesh` ([Settings](#settings)) sets what happens when a material has no mesh of its own. `MATERIAL_MESH=` on the `AUTO_TRIM` line changes it for the files sliced with it:

| `material_mesh` | The material has its own mesh | It has none |
|---|---|---|
| `AUTO` (default) | its mesh is used | `default` is used |
| `REQUIRED` | its mesh is used | the print stops after `PRINT_START`, before the first layer, and the message says how to save one |
| `OFF` | not looked at | `default` is used |

The console shows the choice:
```
AUTO TRIM: printing on the saved mesh ASA instead of default, picked for ASA
AUTO TRIM: printing on the default mesh (no saved mesh is named PETG). To save one: KILN_BED_MESH PROFILE=PETG BED_TEMP=70.
```

### Prints with several materials

The start line stays the same. OrcaSlicer heats the bed for the hottest material on the first layer, and Auto Trim uses the saved mesh of the material that fits this temperature, whichever material the print starts with.

**In OrcaSlicer, set "Bed temperature type" to "By Highest Temp", and save a mesh for each material you print.**

For example, with saved meshes named `PLA`, `PETG` and `ASA`:

| Print | Bed | Mesh |
|---|---|---|
| PLA | 60 C | `PLA` |
| PLA and PETG | 80 C | `PETG` |
| PLA and ASA | 100 C | `ASA` |

The console shows it when the mesh is not the one of the first material:
```
AUTO TRIM: printing on the saved mesh ASA instead of default, picked for the bed temperature of this print, 100 C (it starts with PLA, which needs less)
```

**When another mesh is used:** the bed is more than 10 C above the usual bed temperature of the first material, and the usual temperature of the other material is closer, within 15 C.

- **The usual bed temperatures** are 50 C for TPU, 60 C for PLA and SILK, 80 C for PETG and PCTG, 100 C for ABS, ASA and HIPS, and 110 C for PC. Change them in `material_beds` if you print at others. PA and PET are set to 0, which means their meshes are only used for prints that start with them.
- **Set the material of each IFS slot in Kiln.** Up to 15 C above, another material's mesh is only used when that material is loaded, so a print with one material that is a little hotter than usual keeps its own mesh. When several meshes fit, one of a loaded material comes first, then the closest.
- **Materials with nearly the same bed temperature,** for example PETG and ASA at 90 C, cannot be told apart. The mesh of the material the print starts with is used.
- **Materials that are not in `material_beds`** (PVA, for example) keep their own mesh. Add the material to `material_beds` if your prints start with it.
- **No saved mesh fits:** the print is treated like one whose material has no mesh. `default` is used, and the console says how to save one for the hottest material.
- **A hotter material that only starts on a higher layer does not count,** because OrcaSlicer does not heat the bed for it on the first layer.
- The offset always goes by `MATERIAL=`, the filament the print starts with.

### A saved mesh by name

`MESH=<name>` on the `AUTO_TRIM` line picks the saved mesh for that print, whatever the material, also in modes `none` and `stock` only. `PRINT_START` has no option for that, and zmod-compat's `START_PRINT` accepts `MESH=` but does not use it. With one mesh per material it is not needed:
```
AUTO_TRIM MATERIAL={filament_type[initial_extruder]} NOZZLE={nozzle_diameter[0]} MESH=[bed_temperature_initial_layer_single]
```
This example has one mesh per bed temperature (`60`, `70`), chosen by the filament profile. A fixed name works too (`MESH=PETG_plate`); upper and lower case do not matter, and the name cannot have spaces. `MESH=default` keeps a print on Kiln's own.

To make one: home (`G28`), heat the bed and give it time to settle, then `BED_MESH_CALIBRATE PROFILE=70` and `SAVE_CONFIG` (from Kiln OS 1.3.1 also `KILN_BED_MESH PROFILE=70 BED_TEMP=70`). A `default` mesh is still needed, because Kiln starts on it.

- The name is checked before anything heats. The print stops if there is no such mesh, or if it is more than 0.5 mm above or below the `default` one on average (one of them is then out of date).
- `AUTO_TRIM_FIRST_LAYER` loads it after `PRINT_START`, so only Kiln's prime line is still on `default`.
- In modes `mesh` and `auto` it is not used and the console says so: a mesh just probed is better than a saved one, and `auto` measures its drift against `default`.

### With the zero-gram mesh plugin

[kiln-zero-gram-mesh](https://github.com/azkodi4u/kiln-zero-gram-mesh) by azkodi4u corrects every new mesh for how far the probe presses the bed down before it triggers, which differs between the front and the back. The two work together, with one thing to know: it also lowers the whole mesh, by about 0.05 mm in the middle of the bed on its author's printer. A calibration learned before you installed it is then too low by that much. After its own calibration, make your saved meshes again, the `default` one first (`BED_MESH_CALIBRATE`, then `SAVE_CONFIG`), and then run Kiln's Z offset calibration once before you print: Auto Trim takes the new value over. Do the same when you remove the plugin. Not tested together on a printer yet.

## Mesh checks

After `PRINT_START`, when it probed a mesh for this print (Z mode `mesh`, or `auto` when it meshed), Auto Trim checks it:
```
AUTO TRIM: mesh 5 x 5 points, varies by 0.087 mm
```
- **Range:** above `max_mesh_range` (0.6 mm) the print stops before the first layer: a lifted plate or something under it.
- **Coverage:** a mesh smaller than the part outlines (parts wider higher up than on their first layer) gives an information line and the print continues.

A saved mesh (modes `stock`, `none`, `auto` within its limit) is your own and is not checked this way. One named with `MESH=` is compared with the `default` mesh before the print ([A saved mesh by name](#a-saved-mesh-by-name)), and the one of the material before it is loaded ([One mesh per material](#one-mesh-per-material)).

## First-layer force

The AD5X bed sits on load cells. While the first layer prints, Auto Trim reads them through Kiln's weight monitor (`WEIGHT_MONITOR`, plugin API 1.10) and measures how hard the nozzle presses on the bed. Kiln's monitor reports its own force against a baseline that follows slow changes over about 30 s, which would absorb the steady push of a first layer, so Auto Trim measures from the raw count against a zero taken just before the first layer, with the nozzle lifted 2 mm off the bed:
```
AUTO TRIM: first-layer force zeroed, measuring
AUTO TRIM: first-layer force 8.0 g on average (18 of 30 readings pressing, peak 8.5 g)
AUTO TRIM: PLA first-layer force reference none -> 8.0 g (1 uncorrected first layers)
```
Only readings at first-layer height count, and only those above 5 g (`force_contact`).

| `force_mode` | What happens |
|---|---|
| `LEARN` (default) | Measured and reported. A first layer you did not correct becomes the reference force for that filament and nozzle size (averaged over recent prints) |
| `AUTO` | As `LEARN`, and once a filament has 3 references, the offset is nudged by 0.025 mm whenever the force differs from the reference by more than 10 g (`force_band`): more force, the nozzle goes up. At most 15 nudges per print. The nudges apply to that print only: they are not learned and not saved as Kiln's Z offset. Experimental |
| `OFF` | Not measured |

The weight monitor is started for the first layer only when it is off, and stopped afterwards only if Auto Trim started it: the nozzle-guard plugin keeps using it during the print. Kiln's `counts_per_gram` (56) converts the raw count to grams.

## Safety stops and messages

### Stops of a print

The first seven come from the `AUTO_TRIM` line, before `PRINT_START` heats or moves anything. The last three come from `AUTO_TRIM_FIRST_LAYER`, after `PRINT_START` and before the first layer.

| Message contains | What it means | What to do |
|---|---|---|
| `this is the Kiln OS edition of Auto Trim` | Kiln's Z offset handling was not found | Update Kiln OS to 1.2 or newer |
| `is not a filament type Auto Trim can use` | The filament type is empty, was not filled in by the slicer, has other characters than letters, digits, `-`, `_` and `+`, or is one of Auto Trim's own names (`CALIBRATION`, `FORCE_...`, or a name ending like `_N060`) | Check the filament type in the OrcaSlicer filament profile, and that the line has `MATERIAL={filament_type[initial_extruder]}` |
| `is not a nozzle diameter` | `NOZZLE=` is not a size between 0.1 and 1.5 mm, or the slicer did not fill it in | Use `NOZZLE={nozzle_diameter[0]}` in OrcaSlicer |
| `outside the safe range` | The offset would be beyond -0.8 to 0.8 mm (or Kiln's `SET_GCODE_OFFSET` limits) | Check the values with `AUTO_TRIM_STATUS`, fix them with `AUTO_TRIM_SET` |
| `there is no saved mesh named` | `MESH=` names a mesh that is not saved. The message lists the saved ones | Correct the name, or make the mesh ([A saved mesh by name](#a-saved-mesh-by-name)) |
| `one of them is out of date` | The mesh named with `MESH=` and the `default` mesh are more than 0.5 mm apart on average | Make both meshes again |
| `MATERIAL_MESH must be` | `MATERIAL_MESH=` or `material_mesh` has a value it does not know | Use `AUTO`, `REQUIRED` or `OFF` |
| `no bed mesh after PRINT_START's mesh` | The mesh failed | Look further up the console for a probing error |
| `the mesh varies by` | A mesh probed for this print varies by more than 0.6 mm | Make sure the plate is seated flat with nothing under it, then print again |
| `material_mesh is REQUIRED, but` | There is no saved mesh for the material, or it cannot be used. The message says why ([One mesh per material](#one-mesh-per-material)) | Save one as the message says, or set `material_mesh` to `AUTO` |

Klipper's own message `Malformed command 'AUTO_TRIM MATERIAL=...'` means that the filament type has a space in it. Take the space out in the OrcaSlicer filament profile and slice again.

### Stops of a command

`AUTO_TRIM_SET` saves nothing when it shows one of these:

| Message contains | What it means | What to do |
|---|---|---|
| `NOZZLE is the nozzle diameter in mm` | `NOZZLE=` is not a size between 0.1 and 1.5 mm | For example `NOZZLE=0.6` |
| `is not an offset in mm between` | `CALIBRATION=` is not a number, or is outside the safety range (-0.8 to 0.8 mm) | Use a value such as `0.02` or `-0.05`, with a decimal point |
| `is not a trim in mm` | `TRIM=` is not a number, or is far too large | Use a value such as `0.03` |
| `is the baseline filament` | PLA has no trim: its offset is the calibration | `AUTO_TRIM_SET CALIBRATION=<mm>` |
| `is not a filament type`, `is not a filament` | `MATERIAL=` is empty, has other characters than letters, digits, `-`, `_` and `+`, or is one of Auto Trim's own names | Use the filament type of the slicer profile |
| `Use AUTO_TRIM_SET CALIBRATION=` | The command has neither `CALIBRATION=` nor `MATERIAL=` with `TRIM=` | See [Commands](#commands) |

### Information lines

These only inform. None of them stops a print:

| Message contains | What it means |
|---|---|
| `AUTO_TRIM was not run before PRINT_START` | The start G-code has `AUTO_TRIM_FIRST_LAYER` but not `AUTO_TRIM`, so this print learns nothing. Add the `AUTO_TRIM` line before `PRINT_START` |
| `the Kiln Z offset you set since the last print` | Kiln's Z offset was changed since the last print, and is the calibration from now on (see [Kiln's Z offset](#kilns-z-offset)) |
| `If you set the Kiln one yourself` | Shown once, on the first print after an update from 2.0: Kiln's Z offset and the learned calibration differ, and Auto Trim cannot tell why. The calibration is used |
| `starting value, not learned yet` | No first print with this nozzle size has been learned yet: its corrections go to the calibration (see [Your first prints](#your-first-prints)) |
| `AUTO TRIM: Kiln applied` | The offset in use is not the one Auto Trim saved: Kiln added the centre drift of Z mode `auto`, or something changed it during `PRINT_START`. Corrections are measured from there, so the difference is not learned |
| `printing on the saved mesh` | The mesh of the material, or the one named with `MESH=`, is loaded (see [One mesh per material](#one-mesh-per-material)) |
| `printing on the default mesh` | No saved mesh fits the material or the bed temperature, or it is more than 0.3 mm away from the `default` one. The line says which, and what to do |
| `A saved mesh by name needs KILN_Z_MODE` | `MESH=` was not used, because this print's mesh was probed or compared with the `default` one |
| `is smaller than the part outlines` | The parts are wider higher up than on their first layer. Only the first layer needs the mesh |
| `the slicer does not report layer numbers` | Add the Layer change G-code ([Installation step 2](#2-set-up-orcaslicer)) |
| `no first-layer babysteps` | You corrected nothing, so nothing changes |
| `after the first layers, not learned` | A babystep made from layer 3 on was for this print only |
| `print ended`, `nothing learned` | The print was cancelled or stopped. Without `nothing learned`, its first layers had been learned already |
| `the print did not get past its start` | It was cancelled or stopped during `PRINT_START`, or `AUTO_TRIM` was typed in the console with no print running |
| `Kiln Z offset back to the calibration` | See [Kiln's Z offset](#kilns-z-offset) |
| `first-layer force not measured`, `no pressing readings` | The weight monitor gave nothing to use. Only the force report is missing |
| `automatic force nudges` | With `force_mode` `AUTO`: how far the offset was nudged. It was for this print only |
| `its force is not used` | You corrected this first layer, so its force does not count as the reference for the filament |

## Commands

| Command | What it does |
|---|---|
| `AUTO_TRIM MATERIAL=<type> [NOZZLE=<mm>] [MESH=<name>] [MATERIAL_MESH=AUTO]` | Start G-code, before `PRINT_START`: chooses and saves the offset, and how the saved mesh is chosen |
| `AUTO_TRIM_FIRST_LAYER` | Start G-code, after `PRINT_START`: notes the offset, checks the mesh or loads the saved one of the material, watches the first layers |
| `AUTO_TRIM_LEARN` | End G-code, before `PRINT_END`: learns for short prints, puts Kiln's Z offset back to the calibration |
| `AUTO_TRIM_STATUS` | The version, the calibration, trims and force references of every nozzle size, and Kiln's Z offset now |
| `AUTO_TRIM_SET CALIBRATION=<mm> [NOZZLE=<mm>]` | Sets the calibration by hand (default nozzle: Kiln's size), and Kiln's Z offset with it while no print is running |
| `AUTO_TRIM_SET MATERIAL=<type> TRIM=<mm> [NOZZLE=<mm>]` | Sets one filament's trim by hand |

## Settings

Change them in `local.cfg`, not in `plugin.cfg` (an update replaces that file): the macro's name in a `[gcode_macro ...]` line, and the setting with `variable_` in front of its name. For example:
```
[gcode_macro AUTO_TRIM]
variable_max_offset: 0.6
```
Then `RESTART`.

| Macro | Setting | Default | What it does |
|---|---|---|---|
| `AUTO_TRIM` | `baseline` | `pla` | The filament whose first layers set the calibration |
| `AUTO_TRIM` | `min_offset` / `max_offset` | -0.8 / 0.8 | Safety range; Kiln's `SET_GCODE_OFFSET` `min_z`/`max_z` apply too |
| `AUTO_TRIM` | `seed_trims` | see [Starting adjustments](#starting-adjustments-per-filament) | Starting trim per filament |
| `AUTO_TRIM` | `restore_kiln_offset` | `True` | After a print, Kiln's Z offset back to the calibration. Needed for Auto Trim to follow a Kiln Z offset you set yourself |
| `AUTO_TRIM` | `material_mesh` | `AUTO` | Use the saved mesh named after the material in Z modes `none` and `stock`. `REQUIRED` stops a print whose material has none, `OFF` always uses `default` (see [One mesh per material](#one-mesh-per-material)) |
| `AUTO_TRIM` | `material_beds` | see [Prints with several materials](#prints-with-several-materials) | The usual bed temperature of each material |
| `AUTO_TRIM` | `force_mode` | `LEARN` | First-layer force: `OFF`, `LEARN` or `AUTO` |
| `AUTO_TRIM` | `force_band` / `force_step` / `force_max_steps` | 10 g / 0.025 mm / 15 | `AUTO`: difference before a nudge, its size, the most per print |
| `AUTO_TRIM` | `force_min_prints` / `force_min_samples` | 3 / 20 | `AUTO`: references and pressing readings needed first |
| `AUTO_TRIM` | `force_contact` / `force_max_z` | 5 g / 0.5 mm | A reading counts as pressing above this; readings only below this height |
| `AUTO_TRIM_FIRST_LAYER` | `max_mesh_range` | 0.6 mm | Stop if a mesh probed for the print varies by more |
| `AUTO_TRIM_LEARN` | `learn_after_layers` | 2 | Corrections are learned once this many layers are printed |
| `AUTO_TRIM_LEARN` | `learn_above_z` | 1.0 mm | Without layer numbers: learned once the nozzle stays above this |

Settings of Auto Trim for zMod that are not in this table (`trash_purge`, `wipe_count`, `mesh`, `soak`, `check`, `purge` and others) do not exist in this edition, because Kiln OS does those parts (see [Left to Kiln OS](#left-to-kiln-os)).

Values are saved in Kiln's `variables.cfg` with the plugin's prefix, as the plugin API asks: `auto_trim_calibration`, `auto_trim_<filament>` (0.4 mm nozzle), the same with `_n<size in hundredths>` for other sizes (`auto_trim_petg_n060`), `auto_trim_calibration_first` (1 or 2 until the first print with that nozzle size has been learned, then 0), `auto_trim_calibration_kiln` (what Auto Trim left as Kiln's Z offset after the last print), `auto_trim_force_<filament>` and `auto_trim_force_n_<filament>`.

## Updating

- **Installed from git:** `UPDATE_PLUGIN NAME=auto_trim` in the console.
- **Installed from the zip:** delete the `auto_trim` folder, unzip the new one the same way ([Installation step 1](#1-install-the-plugin)), then `RESTART`.

`AUTO_TRIM_STATUS` shows the new version. Everything learned is kept: it is in Kiln's `variables.cfg`.

### From 2.1

Everything stays as it is, with one exception: if you print in Z mode `none` or `stock` and already have a saved mesh named after a filament type (`PLA`, `ASA`), it is now used for that material instead of `default`. Check the first layer of the first print on it, or set `material_mesh` to `OFF` ([One mesh per material](#one-mesh-per-material)).

### From 2.0

The start, layer change and end G-code stay as they are. If you set Kiln's Z offset yourself since the last print, the first print after the update does not know that yet: it uses the learned calibration and tells you the command to use Kiln's value instead. After that print it follows by itself.

If you update from 2.0.0, one more thing to check: if your very first print on 2.0.0 (or the first with a new nozzle size) was not PLA and was cancelled before layer 3, the correction of the next try went to that filament's trim instead of the calibration. If PLA's first layer is off now, correct it once while printing PLA, or set the calibration with `AUTO_TRIM_SET CALIBRATION=<mm>`.

### From 1.x

1. Update the plugin as above.
2. Your 1.x calibration and trims (`trim_calibration`, `trim_<filament>`) are read as the starting values; from the first print on they are saved under the new names.
3. Change the start G-code: `AUTO_TRIM_PRINT_START` is gone, use Kiln's `PRINT_START` with the Auto Trim lines around it ([Installation step 2](#2-set-up-orcaslicer)). Add `NOZZLE=` to the `AUTO_TRIM` line.
4. The force references of 1.x (`force_<filament>`) are not carried over: 2.0 measures through Kiln's weight monitor, with Kiln's counts per gram. A few uncorrected first layers make new ones. `AUTO_TRIM_FORCE_READ` and `AUTO_TRIM_FORCE_CALIBRATE` are gone with the plugin's Python module; `WEIGHT_MONITOR` is Kiln's.

## Reporting problems

Please include the output of `AUTO_TRIM_STATUS` and `KILN_Z_MODE`, your Kiln OS version (`LIST_PLUGINS` shows the plugin API), the console lines from `AUTO TRIM` at the start to the learning line, and your OrcaSlicer start, layer change and end G-code.

## Repository files

| Path | What it is |
|---|---|
| `plugin.json` | The plugin's name, version and the plugin API it needs |
| `plugin.cfg` | The macros. Its header lists the sections of the file |
| `README.md`, `CHANGELOG.md` | This document and the release history |
| `tests/test_kiln_macros.py` | Tests that render every macro with Klipper's template engine against a Kiln OS printer state. Run all tests with `pip install -r tests/requirements.txt`, then `python3 -m pytest tests` |
| `tests/test_whole_print.py` | Whole prints played through the macros: first prints, cancelled and stopped ones, new nozzle sizes, a Kiln Z offset set in between, a saved mesh by name or by material. With `KILN_OS=<a clone of kiln-os>` set, Kiln's own Z offset macros are used |
| `tests/test_material_mesh.py` | The saved mesh picked by material and by bed temperature |
| `tests/test_readme.py` | This page against `plugin.cfg`: every setting, default, command and message |
| `tests/kiln_commands.txt` | The commands Kiln OS defines, taken from its repository, so the tests can check that every command Auto Trim sends exists |
| `.github/workflows/publish-kiln-release.yml` | Publishes the `kiln-v...` release and its zip when the version in `plugin.json` changes |

The plugin has no Python module, only macros, for both of Kiln's Klipper hosts: klippy, and kiln-host, which the AD5X uses by default from Kiln OS 1.3.0.

## Credits

- [Kiln OS](https://github.com/kilnos-labs/kiln-os) by djvalic and its contributors: the system this plugin runs on, its print start, Z offset handling and weight monitor.
- [Klipper](https://www.klipper3d.org/): the underlying firmware.
