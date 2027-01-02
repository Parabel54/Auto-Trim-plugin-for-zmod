# Changelog

All notable changes to Auto Trim for zMod are listed here.
Versions follow [Semantic Versioning](https://semver.org/).

## [3.9.29] - 2027-01-01

The purge at the AD5X's trash chute can be set. To update: replace `auto_trim.cfg` and `RESTART`. Nothing learned so far changes, and without the new setting everything works as before.

### Added
- `trash_purge` (10 mm, as before): how much filament is purged into the trash chute before the first wipe, 0 to 200 mm for a 0.4 nozzle, scaled for other sizes. `TRASH_PURGE=` on the `AUTO_TRIM_PREPARE` line sets it for the files sliced with it. Asked for by a user whose 10 mm bits of PETG were too light to drop, so the wipe flicked them past the chute. With 40 mm they fall down it.
- The console shows the amount: `nozzle clean at the trash chute: purge 40.0 mm and wipe at 240 C`.

### Documentation
- README: how much it purges. Also new since 3.9.28: the load cell zeroing (`probe_zero_every`), the options of `AUTO_TRIM_SOAK_CALIBRATE`, and more of the information lines in the console.
- Tests: `tests/test_trash_purge.py`.

## [3.9.28] - 2026-12-31

One saved mesh per material, picked by itself, also in prints with several materials. To update: replace `auto_trim.cfg` and `RESTART`. Nothing learned so far changes, and the start line works as it is. 3.9.27 was not published; its changes are in this version.

### Added
- One saved mesh per material. A mesh in `printer.cfg` named after the filament type (`ASA`, `PETG`) is used for prints with that material in `MESH=SHAPE`, `SAVED` and `AUTO`. To save one: `AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=ASA EXTRUDER=250`. `material_mesh` (or `MATERIAL_MESH=` on the `AUTO_TRIM_PREPARE` line) set to `REQUIRED` stops a print that would use a saved mesh when its material has none, and `OFF` turns this off. `SAVED_MESH=` and `MESH=<name>` still win.
- Prints with several materials use the saved mesh made for their bed temperature. **Set "Bed temperature type" to "By Highest Temp" in OrcaSlicer, so that the bed is heated for the hottest material, and save a mesh for each material.** Nothing has to be added to the start line, and no addon is needed.
- `AUTO_TRIM_MESH_CALIBRATE` remembers the bed temperature of the mesh it saves (`mesh_bed_<name>` in `variables.cfg`). New setting `material_beds`: the usual bed temperature of each material, for meshes without a remembered one.
- `probe_zero_every` (120 seconds): the load cell is zeroed again while probing. Its reading creeps while the bed is hot, so the later points of a long mesh read too high, and at 100 C the probe could end up triggering in the air. 0 turns it off. Not used with zMod's older Klipper on the AD5M.

### Changed
- If you already have a saved mesh named after a material, it is now used for that material instead of the one chosen with `AUTO_TRIM_SAVED_MESH` or `saved_profile`. Set `material_mesh` to `OFF` to keep the old choice.
- `MESH=AUTO` uses the material's own saved mesh for prints of every size. Before, prints that need 16 points or fewer always got a KAMP mesh. Materials without their own mesh still go by size.
- `MESH=AUTO` uses a saved `default` mesh when there is no saved `auto` mesh, instead of probing a new one.

### Fixed
- A soak or mesh calibration that stopped with an error (a probing error, for example) left the bed and nozzle heating. The heaters are now turned off and the console says so. During a print they are left as they are.

### Documentation
- README: one mesh per material, prints with several materials, and how `MESH=AUTO` chooses now.
- README: how each setting is written in `auto_trim.cfg` (`wipe_count` is the line `variable_wipe_count: 1` under `[gcode_macro AUTO_TRIM_PREPARE]`), which version added the newer settings and options, and that an older file has to be updated to get them. `RESTORE_TIP=` was missing from the start options, and two `AUTO_TRIM_SET` messages from the message tables. Corrected: a filament type cannot have a space in it (Klipper stops with `Malformed command`).
- The notes at the top of `auto_trim.cfg` list every option of the `AUTO_TRIM_PREPARE` line. `WIPE_COUNT=`, `COOL_WIPE_STEP=`, `CLEAN=`, `WIPE=`, `RESTORE_TIP=`, `PURGE=` and `PURGE_MACRO=` were not in that list.
- Tests: `tests/test_readme.py` checks every setting, default, option, command and stop message in the README against `auto_trim.cfg`, both ways.

## [3.9.26] - 2026-12-25

A saved mesh can be chosen by name in the start G-code, and fixes from an outside audit of 3.9.25. To update: replace `auto_trim.cfg` and `RESTART`. Nothing learned so far changes, and the start line works as it is.

### Added
- `SAVED_MESH=<name>` on `AUTO_TRIM_PREPARE` picks the saved mesh for that print, for `MESH=AUTO`, `SAVED` and `SHAPE`. With one mesh per bed temperature, as zMod users name them: `MESH=AUTO SAVED_MESH=[bed_temperature_initial_layer_single]` in OrcaSlicer. Before, the saved mesh was always the one set with `AUTO_TRIM_SAVED_MESH` (`auto` by default), whatever the bed temperature.
- `MESH=<name of a saved mesh>` on `AUTO_TRIM_PREPARE`, short for `MESH=SAVED SAVED_MESH=<name>`. Before, a mesh name there stopped the print.
- When `printer.cfg` has no mesh with that name, the print uses a KAMP mesh and the console shows the command that saves one. `MESH=SAVED` without a name still stops when there is no saved mesh.
- `AUTO_TRIM_MESH_CALIBRATE NAME=<name>` saves its mesh under that name instead of the saved mesh in use, for example `BED=80 NAME=80`.

### Fixed
- A first print with a new nozzle size (or on a fresh install) that was cancelled or interrupted before its first layers were learned lost its "first print" status: the borrowed calibration was saved when the print started, so on the retry the babysteps went to the filament's trim instead of the calibration. For example, a PETG first print on a new 0.6 nozzle with a -0.02 correction then left PLA on that nozzle 0.02 mm too high. The calibration is now saved only when the first layers are learned (also when they needed no correction).
- Material names that would write Auto Trim's own values are refused with a clear message: `CALIBRATION`, `SAVED_MESH`, names ending in a nozzle-size suffix (`PLA_N060`), and names with characters other than letters, digits, `-`, `_`, `+` and spaces. Before, a filament type of `CALIBRATION` would have been learned into the calibration.
- `AUTO_TRIM_SET` refuses values that are not numbers (they were saved as 0) or are outside the safety range, and `NOZZLE=nan` no longer passes the nozzle size check on `AUTO_TRIM_PREPARE` and `AUTO_TRIM_SET`.
- An `AUTO_TRIM_MESH_CALIBRATE` that stopped with an error before its soak calibration left itself marked as running: it then refused to start again until Klipper restarted, and a later `AUTO_TRIM_SOAK_CALIBRATE` on its own went on to probe a full mesh and `SAVE_CONFIG` after the soak. A soak calibration run on its own now never continues into a mesh calibration.
- The 5-point check of the saved mesh (`MESH=SAVED`, and `MESH=AUTO` when it uses the saved mesh) picked the nearest mesh point to each print corner and the centre, so a small print on a coarse saved mesh could be checked at a single point, where the spread is always 0. It now checks 5 different mesh points, the nearest ones not already picked.

### Documentation
- README: how long each part of the print start takes and what shortens it, one mesh per bed temperature, the Kiln OS edition, and every message a stop can show. Corrected: Auto Trim's checks run after `START_PRINT` has heated the printer, not before, and `CHECK=AREA` takes longer than the 35 to 40 seconds given before, which were measured at the stock probe speed.

## [3.9.25] - 2026-12-18

### Added
- Nozzle sizes. Each nozzle size keeps its own calibration, filament trims and learned drifts, so swapping between nozzles no longer means re-learning each time. `NOZZLE=` on `AUTO_TRIM_PREPARE` gives the size (OrcaSlicer: `NOZZLE={nozzle_diameter[0]}`, now in the README's start G-code); without it the printer config's `nozzle_diameter` is used (0.4 unless changed). A size used for the first time starts from the 0.4 nozzle's values, and the babysteps of its first print go into its calibration. The 0.4 nozzle keeps the existing names, so nothing learned so far changes; other sizes are saved with `_n<size in hundredths>` added (`trim_calibration_n060`). `AUTO_TRIM_STATUS` lists every size, and `AUTO_TRIM_SET` takes `NOZZLE=`.
- Purge amounts scale with the nozzle size divided by 0.4: the purge line (amount, and height kept 0.4 to 1.2 mm) and the trash-chute purge. Unchanged for a 0.4 nozzle. A `PURGE_MACRO` also receives `NOZZLE=`.

### Fixed
- `AUTO_TRIM_STATUS` listed the saved mesh choice (`AUTO_TRIM_SAVED_MESH NAME=`) as if it were a filament.

## [3.9.24] - 2026-12-17

### Fixed
- Shape mesh addon 1.2.1: the `MESH=SHAPE` mesh is now also saved as a bed mesh profile for the session (`shape`), as Klipper's own `BED_MESH_CALIBRATE` and KAMP do. It was applied before, but was in no profile, so screens, Fluidd, Mainsail and macros that look the loaded mesh up by name saw no mesh loaded. `save_profile: False` in `auto_trim_shape_mesh.cfg` turns it off. To update: upload the new `auto_trim_shape_mesh` folder, rerun its installer and reboot. `auto_trim.cfg` itself is unchanged apart from the version.

## [3.9.23] - 2026-12-17

### Changed
- The purge line goes in the side strip with the most room (the front when it ties), as far from the print as the bed allows. Before, the front was used whenever it had a few millimetres of room, so a skirt running close to the front could end up under the line.

### Added
- Skirts and brims are kept clear of the purge line. `FIRST_LAYER_MIN=x,y FIRST_LAYER_MAX=x,y` on `AUTO_TRIM_PREPARE` (OrcaSlicer: `{first_layer_print_min[0]},{first_layer_print_min[1]}` and `{first_layer_print_max[0]},{first_layer_print_max[1]}`) give the box around everything printed on the first layer: parts, skirt, brim, supports and wipe tower. The line keeps `footprint_clearance` (5 mm) from it, and the stock edge lines must stay clear of it too. Without labelled objects the box is enough to plan the line. The start G-code in the README now includes it; without it nothing changes except the side choice above.

## [3.9.22] - 2026-12-16

### Changed
- No more notices about zMod's `START_PRINT` line (`SKIP_LEVELING`, `MESH=`, `FORCE_KAMP`/`FORCE_LEVELING`, zMod probing its own mesh). Auto Trim meshes after `START_PRINT` either way, and from 3.9.20 it keeps the saved mesh loaded so zMod 1.7.8 skips its own. A mesh zMod built is still not used as the saved mesh.
- Every rubber wipe is zMod's full wipe (three knocks at the chute, then the fast and slow passes over the rubber). The gentle `SOFT` wipe and the `rubber_wipe` setting are removed; `RUBBER_WIPE=` on `AUTO_TRIM_PREPARE` is ignored.

### Added
- `wipe_count` (default `1`, 1 to 10): how many full passes over the rubber each wipe makes, for every wipe (after the purge, while cooling, at probing temperature, after the reheat). `WIPE_COUNT=` on `AUTO_TRIM_PREPARE` sets it for one print. The 2 mm retraction is made once per wipe, so the filament pushed back at the reheat does not change.

## [3.9.21] - 2026-12-09

### Added
- `AUTO_TRIM_SAVED_MESH`: on its own, shows which saved mesh Auto Trim uses, whether it is loaded, and the saved meshes in `printer.cfg`. `NAME=<profile>` picks another without editing `auto_trim.cfg` (kept in `variables.cfg` as `trim_saved_mesh`, so it survives restarts); `RESET=1` goes back to `saved_profile`. The choice is used by `MESH=SAVED`, `AUTO` and `SHAPE`, by `AUTO_TRIM_MESH_CALIBRATE` (which saves to it) and by `keep_saved_mesh`, which swaps the loaded mesh to the new one straight away.

## [3.9.20] - 2026-12-09

### Changed
- Auto Trim keeps the saved mesh (`saved_profile`, any name) loaded while the printer is idle: about 5 s after Klipper starts and after each print ends. zMod 1.7.8's `START_PRINT` (no `SKIP_LEVELING`) then finds a mesh loaded and skips its own, with the usual start line; `MESH=auto` on `START_PRINT` is no longer needed. Only a mesh that matches `printer.cfg` is loaded, and only when none is loaded. New setting `keep_saved_mesh` (default `True`).
- The `START_PRINT` notices are info lines, not `!!` errors, so they no longer pop up, and each is shown once until Klipper restarts. They report only what happened: zMod probed its own mesh, there is no saved mesh, or `FORCE_KAMP`/`FORCE_LEVELING` is set. The zMod settings checks (`MESH_TEST`, `PRINT_LEVELING`, `DISABLE_PRIMING`) are unchanged.

## [3.9.19] - 2026-12-08

### Fixed
- zMod 1.7.8 (and later 1.7.7 development builds) removed `SKIP_LEVELING` from `START_PRINT`. With the recommended start line, zMod then probed a full mesh at print temperature on every print before Auto Trim started (about 5 minutes on a 5 x 5 grid), and Auto Trim's warning wrongly said the line lacked `SKIP_LEVELING=True`. The mesh zMod stored as `auto` also replaced the saved `auto` mesh for the session, so `MESH=AUTO` and `MESH=SAVED` loaded zMod's hot mesh as if it were the saved one.
- The start line is now `START_PRINT ... SKIP_LEVELING=True MESH=auto`: `MESH=auto` (zMod's option) makes zMod load the saved mesh instead of probing; `SKIP_LEVELING=True` still covers zMod 1.7.7 and older.
- `AUTO_TRIM_PREPARE` checks whether this zMod's `START_PRINT` still has `SKIP_LEVELING` and says what to change: add `MESH=auto`, or save a mesh with `AUTO_TRIM_MESH_CALIBRATE` when there is none to load.
- A saved mesh that differs from the one in `printer.cfg` (replaced in this session) is no longer used by `MESH=AUTO` or `MESH=SAVED`: the print uses a KAMP mesh, with a notice. `MESH=SHAPE` continues and says which base it filled from.

### Added
- `tests/test_start_print_mesh.py`: the notices and mesh choice on old and new zMod, with a saved, missing or replaced mesh.

## [3.9.18] - 2026-12-01

### Changed
- zMod 1.7.7 (Klipper 14) renames its `klipper13` setting to `klippernew` and removes the old one. Auto Trim now reads `klippernew` when it exists and `klipper13` when it does not, so the probe result comes from `last_probe_position` on the new Klipper and from `last_z_result` plus the probe's offset on native Klipper, on every zMod version from 1.7.5. Before, a 1.7.7 printer was treated as native Klipper: the bed check was not affected (the offset cancels), but the probe values it printed and the soak calibration recorded were shifted by the probe's `z_offset`, and it would have stopped working when Klipper removes `last_z_result`.

### Added
- `tests/`: how Auto Trim picks the probe field under each zMod variable layout.

### Documentation
- `auto_trim.cfg` header said version 3.9.13; it now says 3.9.18.
- `auto_trim.cfg` header: the start G-code now shows all three lines and where `SOAK=` and `MESH=` go, and the step list includes the bed heat soak and every mesh mode (KAMP, FULL, SAVED, AUTO, SHAPE).
- `auto_trim.cfg`: the `soak` comment still described the behaviour before 3.9.16 (no soak when the bed started within 5 C of its target); it now describes the hot-time credit.
- `AUTO_TRIM_PREPARE` description now mentions the soak and purge, and that the check is optional.
- README: broken link to the bed mesh section from the print start steps.
- README: `mesh` and `saved_profile` rows in Advanced settings now include `SHAPE`.
- README: the OrcaSlicer setup now says options go on the `AUTO_TRIM_PREPARE` line, never on `START_PRINT`, with a full example using `SOAK=AUTO MESH=SHAPE`.

## [3.9.17] - 2026-11-27

### Added
- `AUTO_TRIM_MESH_CALIBRATE PROBE_COUNT=X,Y` (or one number), 3 to 41 points per axis, for a dense saved mesh. For 9 points per axis or more it passes `MESH_PPS` so the interpolated mesh stays at most 41 points per axis (saved with the profile).
- Shape mesh addon 1.2.0: with a saved mesh denser than the probe grid, the final mesh is built on that mesh's grid over the print area (its measured hills and valleys, plus today's offset and tilt from the probes, plus a local correction fading out away from them), with Klipper's interpolation capped at 41 points per axis.

## [3.9.16] - 2026-11-25

### Changed
- `SOAK=AUTO` with the bed already hot or its history unknown: the bed watcher records when the bed reached its target (only if it saw it below the target first). Hot for at least the full calibrated soak: no soak; hot for less: the rest of the full soak; not known (already hot when Klipper started, or Klipper restarted): the full soak. Before, a bed within 5 C of its target meant no soak however briefly it had been hot, and a Klipper restart meant no soak. A cold start is unchanged. The console says which case applied and what was credited.

## [3.9.15] - 2026-11-19

### Fixed
- Shape mesh addon 1.0.1: with 1.0.0, the printer shut down with `MCU 'mcu' shutdown: Timer too close` right after a `MESH=SHAPE` mesh. The addon built the mesh inside Klipper's probing finalize step, just after Klipper had timed the next move (the lift after the last touch); building took 0.4 s on an AD5X, so that move's steps were sent too late. The mesh is now built after probing has ended and all moves have finished. **If you installed addon 1.0.0, replace the `auto_trim_shape_mesh` folder with 1.0.1 and reboot** (rerunning the installer is not needed: the link stays the same). `auto_trim.cfg` is unchanged apart from its version.

## [3.9.14] - 2026-11-19

### Added
- `MESH=SHAPE`, with the new optional shape mesh addon (`addons/auto_trim_shape_mesh`): probes only the grid points near the printed objects (Orca's object outlines) and fills the rest of the grid from the saved full-bed mesh, aligned to the fresh points by a plane fit. For a part running diagonally across an AD5X bed, 48 of 81 points, with the same accuracy under the part as a full KAMP mesh. Without the addon, or without object outlines in the print file, `MESH=SHAPE` uses a KAMP mesh and warns. Everything else is unchanged from 3.9.13.

## [3.9.13] - 2026-11-12

### Fixed
- `AUTO_TRIM_MESH_CALIBRATE` never got past the nozzle clean: it heated the nozzle and then waited forever, with the nozzle hot and nothing moving (Klipper's idle timeout does not switch the heater off while a command is waiting). The clean runs with the bed off, and still waited for the bed to reach that temperature within -3/+4 C, so for a bed at room temperature, to fall below 4 C. The clean now only waits for the bed when one is set.
- `AUTO_TRIM_MESH_CALIBRATE` refuses an `EXTRUDER` below 170 C before heating: it is the print temperature for the nozzle clean, not the probing temperature.

## [3.9.12] - 2026-11-11

### Fixed
- The starting calibration (`default_calibration`) was 0.25 mm, so a first print, or one after a reset, started about a quarter of a millimetre too high and the first layer did not stick. Measured AD5X calibrations are close to 0 (0.005 at the stock probe speed, -0.013 at 1 mm/s). The default is now 0.0. Printers with a saved calibration are not affected.

## [3.9.11] - 2026-11-11

### Fixed
- Without a saved calibration (a first print, or after a reset), Auto Trim took zMod's global Z offset as the starting calibration (`from existing zMod offset`). That value often comes from the stock firmware or the screen, and zMod saves every offset change into it (babysteps, and Auto Trim's own offset when a print is cancelled), so prints could start far from the right height. The first print now always starts from `default_calibration` (0.25) and learns from your babysteps. The `unset_below` setting is removed.

## [3.9.10] - 2026-11-11

### Fixed
- `SOAK=AUTO` did not count the time the bed had already been hot during the nozzle clean (the console said `0 s covered by the nozzle clean`), so prints waited the full soak on top of the clean. The time from the start of `AUTO_TRIM_PREPARE`, when `START_PRINT` has finished heating the bed, now counts. Prints wait less; never less than the soak needs.

## [3.9.9] - 2026-11-11

### Fixed
- `SOAK=AUTO` waited only for the centre of the bed, although the soak calibration also measures points near the corners, which can settle later. It now waits for the slowest measured point.
- A measured soak was cut to `soak_max` (600 s), the limit meant for the per-degree estimate, so a bed that takes longer to settle was probed too early even after calibrating. A measured soak now has its own limit, `soak_cal_max` (2700 s).

## [3.9.8] - 2026-11-10

### Added
- Bed heat soak before probing (from the 4.0 beta), off by default: `soak` setting or `SOAK=` on the start line (`AUTO`, `OFF` or seconds). `AUTO_TRIM_SOAK_CALIBRATE BED=` measures it from a cold bed; `AUTO_TRIM_SOAK_ABORT` stops it. A print is refused while a soak calibration runs, and a soak round finding a print running stops the calibration without touching the heaters.
- `AUTO_TRIM_MESH_CALIBRATE BED=`: from a cold bed, nozzle clean, soak calibration, then (only if the bed settled) a full mesh at probing temperature saved as the profile used by `MESH=SAVED`, and `SAVE_CONFIG`.
- Soak probes use `probe_speed` (1 mm/s), like the meshes.

## [3.9.7] - 2026-11-09

### Changed
- Probe speed 1 mm/s for every bed mesh (Auto Trim, zMod and KAMP) and Auto Trim's bed-check probes, through a new `probe_speed` setting (0 = Klipper's own speed). Travel, lifts, homing and zMod's other probing keep their stock speeds.

### Fixed
- 3.9.6 set `[probe]` and `[stepper_z]` from inside `auto_trim.cfg`: all probing at 1 mm/s, and Z homing at 1 mm/s. On the AD5X, Z homes to an endstop at the bottom (stock 20 mm/s), so each homing could take minutes. Both overrides are removed.
- AD5X trash chute: the nozzle went to the chute right after homing, at its lowest height, before rising to Z 20. It now rises first, as zMod's own pre-clean does, also before the reheat.
- Every rubber wipe retracts the filament 2 mm, but only the 3 mm retracted after the purge was pushed back at the reheat, so the purge line started with the filament several millimetres back. All of it is now pushed back.
- `zmod_preclean: KEEP` runs zMod's own pre-clean sequence again (3.9.6 replaced its wipes).
- Auto Trim for zMod installed on Forge-X stopped with `'...GetStatusWrapper object' has no attribute 'save_variables'`. It now says that Forge-X needs Auto Trim for Forge-X.

## [3.9.6] - 2026-11-08

Config-only update based on the GitHub 3.9.4 package. No new Python modules or installer scripts.

### Changed
- Default native bed probing to 1 mm/s and both Z homing touches to 1 mm/s. Keep 5 mm/s lift; preserve retract distance, samples, tolerances and offsets. Explicitly request 1 mm/s for Auto Trim full meshes and bed-check probes; KAMP inherits the global probe default because its wrapper drops command parameters.
- Default AD5X cooling-wipe interval to 70 C. Keep hot post-purge and final cool wipes. Add optional `COOL_WIPE_STEP` on `AUTO_TRIM_PREPARE`.
- Default AD5X rubber wipe to four gentle alternating X65/X81 sweeps from the slower zMod 1.7.5 pass, retaining the stock three Y in/out chute-knocking cycles and omitting the aggressive fast X shaking. Keep the entry/exit corridor and 2 mm retraction. Restore caller coordinate/extrusion modes without returning to the saved position.
- Add optional `RUBBER_WIPE=SOFT|STOCK`; use `COOL_WIPE_STEP=25 RUBBER_WIPE=STOCK` to select the older interval and installed stock wipe for Auto Trim's trash-clean/reheat path. The earlier optional pre-clean follows the configured default.

### Scope and validation
- A true guarded 5-to-1 approach requires native helper code and is not represented as a config setting. This config-only version uses 1 mm/s throughout, as selected.
- Keep calibration, learned trims, offset math, mesh selection and print heating sequence unchanged. No Deep Calibration/startup experiments are imported.
- Macro compilation and offline route/motion/option checks pass; physical 3.9.6 validation remains pending.

## [3.9.4] - 2026-11-05

### Changed
- zMod 1.7.5: without labelled objects, the purge line is planned outside the first-layer area zMod finds in the file (Fast KAMP) instead of using a stock edge line or skipping the purge. The stock edge line fallback uses that area too.
- zMod 1.7.5: without labelled objects, the `!! no labelled objects, so KAMP cannot size the mesh` warning (a touch screen popup) is no longer shown when zMod sized the mesh itself (Fast KAMP); an information line says so instead.
- README: a section on zMod 1.7.5 (print dialog leveling option, Fast KAMP, labelled objects, 3MF files, screen).

## [3.9.3] - 2026-11-04

### Fixed
- Without layer numbers from the slicer, a Z-hop, pause or lift above 1 mm during the first layer could end the first layers early, so later first-layer babysteps were not learned. The nozzle height now only counts while printing (not paused) and when it stays above 1 mm for two checks in a row, and the console says when layer numbers are missing.
- An error during `AUTO_TRIM_PREPARE` after the offset was set (a heater fault, a failing purge or wipe macro) left the offset applied. The watcher now starts right after the offset is set, so the offset is reset when the print stops.
- `AUTO_TRIM_SET MATERIAL=PLA TRIM=...` saved a trim that is never used, and the status listed it as learned. The baseline filament is now refused, with a pointer to `CALIBRATION=`.
- State left over from an earlier print that stopped early (filament, the saved-mesh flag) is cleared at the start of `AUTO_TRIM_PREPARE`.
- AD5M with the parts filling the bed: the console said an edge line would be used, then that there was none. It now gives one message.
- Purge and wipe macro names are no longer case-sensitive, and a wipe macro that does not exist stops the print before heating.
- A start line without `MATERIAL=` now uses the `baseline` filament instead of PLA.
- Without labelled objects, the purge line was drawn across the front of the bed, where the print could be. A stock edge line is used instead (AD5X), or the purge is skipped with a notice (AD5M).

### Changed
- The purge line wipe move stays within the printer travel limits.
- The stock edge line runs inside save and restore of the G-code state, as the zMod purge does.
- README: the layer change G-code is needed for reliable learning, `CHECK=AREA` mostly measures probe repeatability, the edge line clearance is small on purpose, and `zmod_preclean: KEEP` copies the zMod 1.7 sequence.

## [3.9.2] - 2026-11-04

### Fixed
- First-layer learning could happen before the first layer. Until layer 1 starts, the layer number is 0, so Auto Trim used the nozzle height instead, and the nozzle is above 1 mm after the purge line. If the start took more than a few seconds (an IFS filament load, for example), Auto Trim learned "no babysteps", and corrections made on the first layer were then reported as not learned. The nozzle height is now only used once the nozzle has been on the first layer.
- `MESH=AUTO` misjudged the mesh size when `probe_count` has a single value (`probe_count: 7`), and always chose KAMP. A single value now counts for both directions.
- With `MESH=SAVED`, the shift of the saved mesh was learned as drift, mixing it with the drift measured by the bed check, and could give false "drift is ... away from its learned value" notices. The shift is still applied, but no longer learned.
- A print that was cancelled or stopped kept its Z offset and filament. Both are now cleared and the offset is set back to 0.

### Changed
- The load cells are zeroed after a short pause (1 s, 2 s after the part fan turns off), so the toolhead and the fan have settled.
- The `settle_ms` description and the README mesh size notes: the pause does not prevent `Timer too close` on dense meshes, and the 7 x 7 limit applies to saved meshes too.
- The `purge_flow` description gives the real flow of the default line (about 6 mm3/s).

## [3.9.1] - 2026-11-03

### Fixed
- With a purge macro set and parts filling the bed, Auto Trim showed `!! no room for a purge line ... Purge skipped.` (a Printer Error popup on the touch screen), although the purge macro still ran. The zMod stock line-clears (`_CLEAR1` to `_CLEAR4`) are now recognised as drawing outside the build area, so no line is planned and no message is shown. For your own macro, the message is an information line.
- With no purge macro and no room for the built-in line, the purge is no longer skipped: a stock Flashforge edge line that stays clear of the parts is used instead (`purge_fallback`, `edge_clearance`).

## [3.9.0] - 2026-11-02

### Fixed
- Parts that are wider above their first layer (a flared base, a bowl, an overhang) stopped every print with `the mesh ... does not cover this print`. KAMP meshes the first layer, while the check compared the mesh with the outline of the whole part from the slicer. For a mesh probed for this print, the difference is now reported and the print continues (`mesh_coverage`, default `WARN`). A saved mesh, or `mesh_coverage: STOP`, still stops the print.
- The coverage message shows the mesh area rounded to 0.1 mm.

## [3.8.0] - 2026-10-24

### Changed
- AD5X trash-chute clean: the nozzle is wiped on the rubber pad every 25 C while it cools (`cool_wipe_step`), returning to the chute in between, so ooze is removed in stages.
- The zMod nozzle pre-clean inside `START_PRINT` is skipped on the AD5X (`zmod_preclean: SKIP`), since Auto Trim cleans the nozzle itself. `KEEP` restores it.

## [3.7.0] - 2026-10-24

### Added
- `MESH=SAVED`: uses the saved full-bed mesh instead of probing, probes 5 points at the print area corners and centre, and applies the measured shift. Falls back to a fresh KAMP mesh if the bed has changed shape or shifted too far.
- `MESH=AUTO`: KAMP for small prints, the saved mesh for large ones (`auto_kamp_points`).
- `PURGE_MACRO=<macro>`: run your own purge routine instead of the built-in line. It receives the planned position outside the print area.

### Changed
- AD5X trash-chute clean: the nozzle is wiped on the rubber pad right after the purge, while still hot, so the purged strand no longer cools on the nozzle and falls into the print area. It is wiped again after cooling.

## [3.6.0] - 2026-10-24

### Changed
- The bed check is off by default (`check: OFF`). The KAMP mesh is now the only probing, which saves 35 to 40 seconds per print. `CHECK=AREA` and `CHECK=ALL` re-enable it.

### Added
- Mesh range check: the print stops if the mesh varies by more than `max_mesh_range` (0.6 mm), which catches a lifted plate or debris without extra probing.

## [3.5.1] - 2026-10-24

### Fixed
- Short pause between the mesh and the bed check (`settle_ms`, 1000 ms), to avoid `Timer too close` shutdowns after dense meshes.
- The load cell is re-zeroed after the final reheat, so zMod collision protection starts from a fresh zero.

### Documented
- 7 x 7 is the recommended maximum mesh on the AD5X. Notes for 9 x 9 and `move_check_distance`.
- `temp_test_min` / `temp_test_max` with the standard zMod clean need zMod 1.7.4.
- Tested on zMod 1.7.1.

## [3.5.0] - 2026-10-21

First public release.

### Added
- `AUTO_TRIM_PREPARE`: nozzle clean, KAMP mesh, bed check, Z offset and purge line in one command after `START_PRINT`.
- Trash-chute nozzle clean on the AD5X. Standard zMod clean on the AD5M and AD5M Pro.
- Bed check: re-probes the corners and centre of the KAMP area and applies the measured drift.
- Per-filament trims, with starting values for common filament types.
- Learning from babysteps made during the first layers.
- Purge line placed outside the print area.
- Safety stops for wrong zMod settings, failed bed checks and out-of-range offsets.
- `AUTO_TRIM_STATUS` and `AUTO_TRIM_SET` commands.

