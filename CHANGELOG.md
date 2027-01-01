# Changelog

All notable changes to Auto Trim for Kiln OS are listed here.
Versions follow [Semantic Versioning](https://semver.org/).

## [2.2.0] - 2027-01-01

One saved mesh per material, picked by itself, in line with Auto Trim for zMod 3.9.28. Checked against Kiln OS 1.3.1 (plugin API 1.31). To update: `UPDATE_PLUGIN NAME=auto_trim`, or replace the plugin folder and `RESTART`. The G-code in the slicer and everything learned stay as they are.

### Added
- One saved mesh per material, in Kiln's Z modes `none` and `stock`. A saved mesh named after the filament type (`ASA`, `PETG`) is used for prints with that material instead of `default`. To save one: `KILN_BED_MESH PROFILE=ASA BED_TEMP=100` (Kiln OS 1.3.1), or `BED_MESH_CALIBRATE PROFILE=ASA` on a hot bed and `SAVE_CONFIG`. `MESH=<name>` still wins. A mesh more than 0.3 mm away from the `default` one is not used, and the console says so.
- Prints with several materials use the saved mesh that fits their bed temperature. **Set "Bed temperature type" to "By Highest Temp" in OrcaSlicer, so that the bed is heated for the hottest material, and save a mesh for each material.** Nothing has to be added to the start line.
- New settings `material_mesh` (`AUTO`, `REQUIRED` or `OFF`, also as `MATERIAL_MESH=` on the `AUTO_TRIM` line) and `material_beds` (the usual bed temperature of each material).

### Changed
- If you print in Z mode `none` or `stock` and already have a saved mesh named after a material, it is now used for that material. Check the first layer of the first print on it, or set `material_mesh` to `OFF` to stay on `default`.

### Not in this edition
- The other changes of zMod 3.9.28, zeroing the load cell while probing and turning the heaters off when a calibration fails, belong to parts that this edition leaves to Kiln OS.

### Documentation
- README: one mesh per material and prints with several materials. The comparison with Kiln OS was checked again for 1.3.1.

### Tests
- `tests/test_material_mesh.py`, and whole prints that change material from one to the next. The whole prints were also run with the Z offset macros of Kiln OS 1.3.1.

## [2.1.0] - 2026-12-29

Auto Trim now follows a Z offset you set in Kiln, and can print on a saved mesh you name. Both come from a user's report. To update: `UPDATE_PLUGIN NAME=auto_trim`, or replace the plugin folder and `RESTART`. The G-code in the slicer and everything learned stay as they are.

### Changed
- A Kiln Z offset you set between two prints becomes the calibration of the next print's nozzle size: the screen's Z offset calibration, the setup wizard, `SET_GCODE_OFFSET Z=` in the console, or babysteps in a print without the Auto Trim lines. The filament trims stay and are added on top. Before, a learned calibration ignored it, and the next `AUTO_TRIM` overwrote it. What an interrupted print left behind is not taken for yours. Not followed with `restore_kiln_offset: False`.
- `AUTO_TRIM_SET CALIBRATION=` while no print is running also sets Kiln's Z offset (for the nozzle size Kiln knows is fitted), so the two stay the same.
- `AUTO_TRIM_STATUS` says when Kiln's Z offset was set since the last print.

### Added
- `MESH=<name>` on the `AUTO_TRIM` line: print on that saved mesh in Kiln's Z modes `none` and `stock`. Kiln itself always uses the one called `default`. For example `MESH=[bed_temperature_initial_layer_single]` with one mesh per bed temperature. The name is checked before anything heats, and a mesh more than 0.5 mm away from the `default` one stops the print.

### After the update
- The first print does not know yet whether you changed Kiln's Z offset. If it differs from the learned calibration, the console says so and gives the command to use it.

### Documentation
- README: Kiln's Z offset, a saved mesh by name, and what to do when the zero-gram mesh plugin is installed as well.

### Tests
- Whole prints with a Kiln Z offset set in between, also after cancelled and interrupted prints, with another nozzle size and with `restore_kiln_offset: False`; a saved mesh by name in every Z mode.

## [2.0.1] - 2026-12-25

Fixes found in the audit of the zMod edition that also apply here, and one of this edition's own. In line with Auto Trim for zMod 3.9.26, checked against Kiln OS 1.3.0 (plugin API 1.28). To update: `UPDATE_PLUGIN NAME=auto_trim`, or replace the plugin folder and `RESTART`. The G-code in the slicer and everything learned stay as they are.

### Fixed
- A first print (on a fresh install, or with a new nozzle size) that was cancelled or stopped before its first layers were learned lost its "first print" status: its starting value was saved as if it had been learned, so on the retry the babysteps went to the filament's trim instead of the calibration. The starting value is now marked until the first layers have been learned, with or without babysteps. `AUTO_TRIM_STATUS` and the console show `starting value, not learned yet`. If you set a new Kiln Z offset before the retry (the screen's Z offset calibration, for example), the retry starts from that.
- A print cancelled during `PRINT_START`, or stopped by the mesh check after it, left Kiln's Z offset at that print's value (calibration + trim), so the next print without Auto Trim, or a babystep while idle, started from it. The print is now watched from `AUTO_TRIM` on, and Kiln's Z offset goes back to the calibration. Learning still starts only after `PRINT_START`.
- Filament types that would write Auto Trim's own values are refused with a clear message: `CALIBRATION`, `FORCE_...`, names ending in a nozzle-size suffix (`PLA_N060`), empty ones, and names with characters other than letters, digits, `-`, `_` and `+`.
- `AUTO_TRIM_SET` refuses values that are not numbers (they were saved as 0) or are outside the safety range, and `NOZZLE=nan` no longer passes the nozzle size check. A saved Kiln Z offset that is not a number is not used as the starting value.

### Documentation
- README: every message Auto Trim can show, how to change a setting, which settings of the zMod edition do not exist here (`wipe_count` and others), why no drift is added in `KILN_Z_MODE` `mesh`, updating from 2.0.0. The comparison with Kiln OS was checked again for 1.3.0.

### Tests
- `tests/test_whole_print.py` plays whole prints through the macros, also with Kiln OS's own Z offset macros. `tests/test_readme.py` checks the README against `plugin.cfg`.

## [2.0.0] - 2026-12-18

Brings the Kiln OS edition in line with Auto Trim for zMod 3.9.25, and onto Kiln OS 1.2 (plugin API 1.13 to 1.19). Cross-checked against Kiln's own features: what Kiln already does is left to it (README, "What Kiln OS already does").

### Changed
- Uses Kiln's `PRINT_START`. `AUTO_TRIM_PRINT_START` is removed: Kiln's start now waits for the nozzle to settle at its standby temperature, brushes it, soaks, meshes or checks Z as `KILN_Z_MODE` says, handles a cancel during the start and loads the first IFS colour, which is what Auto Trim's own start was for.
- `AUTO_TRIM` writes Kiln's saved Z offset directly. Since plugin API 1.14 a `SET_GCODE_OFFSET Z=` during a print is not saved, so 1.x set the offset for nothing and Kiln's start applied the old one.
- After the print (or a cancel), Kiln's Z offset goes back to the calibration of that nozzle (`restore_kiln_offset`), so prints without Auto Trim start from it.
- Corrections of the first 2 layers are learned, when layer 3 starts (was 3 layers), as in Auto Trim for zMod.
- Values are saved with the plugin's prefix, as the plugin API asks: `auto_trim_calibration`, `auto_trim_<filament>`. 1.x values (`trim_*`) are read as the starting point.
- The first-layer force reads Kiln's weight monitor (`WEIGHT_MONITOR`, plugin API 1.10) instead of the weighing board driver's internals, from the raw count and Kiln's counts per gram. The plugin's Python module is removed, with `AUTO_TRIM_FORCE_READ`, `AUTO_TRIM_FORCE_CALIBRATE`, `AUTO_TRIM_FORCE_START` and `AUTO_TRIM_FORCE_STOP`. The monitor is started only when off and stopped only when Auto Trim started it (the nozzle-guard plugin uses it too). `AUTO` nudges are set for the print only, not saved into Kiln's Z offset.

### Added
- Nozzle sizes: a calibration, trims and force references per nozzle size, from `NOZZLE=` (OrcaSlicer `{nozzle_diameter[0]}`) or Kiln's `SET_NOZZLE_SIZE`. A size used for the first time starts from the 0.4 nozzle's values. `AUTO_TRIM_STATUS` lists every size; `AUTO_TRIM_SET` takes `NOZZLE=`.
- A mesh `PRINT_START` probed for this print is checked by `AUTO_TRIM_FIRST_LAYER`: more than 0.6 mm of range (`max_mesh_range`) stops the print, a mesh smaller than the parts gives an information line. Kiln's saved `default` mesh is not checked.
- The safety range also respects Kiln's `SET_GCODE_OFFSET` `min_z`/`max_z`.
- Tests that render every macro against a Kiln OS printer state, including that every command sent exists in Kiln OS and that only public Kiln names are used.
- `plugin.json` `hosts`: no Python module, so the plugin runs on klippy and kiln-host.

## [1.3.0] - 2026-11-04

### Fixed
- Without layer numbers, learning could happen before or during the first layer whenever the nozzle was above 1 mm (after the prime line, a Z-hop, a lift). The nozzle height now only counts once the nozzle has been on the first layer, while printing, and above 1 mm for two checks in a row; the console says when layer numbers are missing.
- A print that ended without `AUTO_TRIM_LEARN` (cancelled or stopped) kept its offset and filament. Both are now cleared, the offset set back to 0 and the force measurement stopped.
- `AUTO_TRIM_SET MATERIAL=<baseline filament> TRIM=` saved a trim that is never used. It is now refused, with a pointer to `CALIBRATION=`.
- `AUTO_TRIM_PRINT_START` without `MATERIAL=` now uses the `baseline` filament instead of PLA.

### Changed
- `force_mode: AUTO` nudges apply to the current print only and are no longer learned (as in Auto Trim for zMod 4.0 beta).

## [1.2.0] - 2026-11-03

### Added
- `AUTO_TRIM_PRINT_START`: a print start built from the Kiln OS parts, in this order: home, purge 20 mm at the box (scaled by the nozzle size), wipe, cool at the box to 121 C (151 C above 230 C) brushing every 25 C, bed heat soak, load cell zero and adaptive mesh without a margin, mesh checks, Auto Trim offset, reheat at the box with the filament pushed back and a brush, load cell zero, first tool load or prime line. Start G-code: one line instead of three. Kiln OS `PRINT_START` is unchanged and still works with Auto Trim.
- Mesh checks: no mesh, or a mesh varying by more than 0.6 mm, stops the print.
- `AUTO_TRIM MATERIAL= APPLY=0`: works out and checks the offset without saving it.

### Changed
- Corrections made during the first 3 layers are learned (was 2), when layer 4 starts.
- `AUTO` nudges are 0.025 mm, at most 15 per print (were 0.01 mm, at most 3).
- The Z offset goes back to 0 at the end of the print (`AUTO_TRIM_LEARN`). The Kiln Z offset saved in `variables.cfg` is not changed by it.

## [1.1.0] - 2026-10-30

### Added
- First-layer force from the bed load cells (`force_mode`, default `LEARN`): read in the background through the Kiln OS weighing board driver, from the raw sensor count, to a fraction of a gram. Uncorrected first layers become the reference for each filament; `AUTO` nudges the offset when the force differs from it (experimental, opt-in).
- `AUTO_TRIM_FORCE_READ` and `AUTO_TRIM_FORCE_CALIBRATE`.
- A weighing board that does not answer costs one reading at print start (about 5 s) and the print continues; one that stops answering mid-print stops the measuring for that print.

## [1.0.0] - 2026-10-30

First release, as a Kiln OS plugin (plugin API 1.4), based on the core of Auto Trim for zMod 3.12.

### Added
- Per-filament Z offset: calibration + filament trim, saved as the Kiln Z offset before `PRINT_START`.
- Learning from first-layer babysteps when layer 3 starts; later changes are reported, not learned.
- Safety range for the offset, `AUTO_TRIM_STATUS` and `AUTO_TRIM_SET`.

### Not included
- Nozzle cleaning, bed heat soak, meshing, the Z check, the prime line, nozzle size and IFS purge tuning: Kiln OS already does these.
