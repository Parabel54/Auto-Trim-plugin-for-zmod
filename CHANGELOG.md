# Changelog

All notable changes to Auto Trim for Kiln OS are listed here.
Versions follow [Semantic Versioning](https://semver.org/).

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
