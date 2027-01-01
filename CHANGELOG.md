# Changelog (Forge-X edition)

Auto Trim for Forge-X is a separate edition of Auto Trim for zMod, adapted to the Forge-X commands. It has its own version numbers. Versions follow `MAJOR.MINOR.PATCH`:

- MAJOR: a change that needs users to redo setup (new required settings, start/end G-code changes, saved values that no longer carry over).
- MINOR: new features or changed behaviour that work with an existing setup.
- PATCH: fixes and documentation corrections.

The version is in the header of `auto_trim.cfg`, in the README, and shown by `AUTO_TRIM_STATUS` (as `forgex-` followed by the version).

## 1.8.0 (2027-01-01)

One saved mesh per material, picked by itself, as in Auto Trim for zMod 3.9.28. To update: replace `auto_trim.cfg` and `RESTART`. Nothing learned so far changes, and the start line works as it is.

### Added
- One saved mesh per material. A mesh in `printer.cfg` named after the filament type (`ASA`, `PETG`) is used for prints with that material in `MESH=SAVED` and `AUTO`. To save one: `AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=ASA EXTRUDER=250`. `material_mesh` (or `MATERIAL_MESH=` on the `AUTO_TRIM_PREPARE` line) set to `REQUIRED` stops a print that would use a saved mesh when its material has none, and `OFF` turns this off. `SAVED_MESH=` and `MESH=<name>` still win.
- Prints with several materials use the saved mesh made for their bed temperature. **Set "Bed temperature type" to "By Highest Temp" in OrcaSlicer, so that the bed is heated for the hottest material, and save a mesh for each material.** Nothing has to be added to the start line.
- `AUTO_TRIM_MESH_CALIBRATE` remembers the bed temperature of the mesh it saves (`mesh_bed_<name>` in `auto_trim_variables.cfg`). New setting `material_beds`: the usual bed temperature of each material, for meshes without a remembered one.

### Changed
- If you already have a saved mesh named after a material, it is now used for that material instead of the one chosen with `AUTO_TRIM_SAVED_MESH` or `saved_profile`. Set `material_mesh` to `OFF` to keep the old choice.
- `MESH=AUTO` uses the material's own saved mesh for prints of every size. Before, prints that need 16 points or fewer always got a KAMP mesh. Materials without their own mesh still go by size.
- `MESH=AUTO` uses a saved `default` mesh when there is no saved `auto` mesh, instead of probing a new one.

### Fixed
- A soak or mesh calibration that stopped with an error (a probing error, for example) left the bed and nozzle heating. The heaters are now turned off and the console says so. During a print they are left as they are.

### Not in this edition
- `probe_zero_every` of zMod 3.9.28, which zeroes the load cell again while probing. Forge-X's `LOAD_CELL_TARE` can move the nozzle, which Klipper does not allow in the middle of a mesh.

### Documentation
- README: one mesh per material, prints with several materials, how `MESH=AUTO` chooses now, the options of `AUTO_TRIM_SOAK_CALIBRATE`, and more of the information lines in the console.
- Tests: `tests/test_material_mesh.py`.

## 1.7.0 (2026-12-25)

A saved mesh can be chosen by name in the start G-code, as in Auto Trim for zMod 3.9.26. To update: replace `auto_trim.cfg` and `RESTART`. Nothing learned so far changes, and the start line works as it is.

### Added
- `SAVED_MESH=<name>` on `AUTO_TRIM_PREPARE` picks the saved mesh for that print, for `MESH=AUTO` and `SAVED`. With one mesh per bed temperature: `MESH=AUTO SAVED_MESH=[bed_temperature_initial_layer_single]` in OrcaSlicer. Meshes saved per filament for Forge-X's own `MESH=PLA_profile` work too. Before, the saved mesh was always the one set with `AUTO_TRIM_SAVED_MESH` (`auto` by default).
- `MESH=<name of a saved mesh>` on `AUTO_TRIM_PREPARE`, short for `MESH=SAVED SAVED_MESH=<name>`. Before, a mesh name there stopped the print.
- When `printer.cfg` has no mesh with that name, the print uses a KAMP mesh and the console shows the command that saves one. `MESH=SAVED` without a name still stops when there is no saved mesh.
- `AUTO_TRIM_MESH_CALIBRATE NAME=<name>` saves its mesh under that name instead of the saved mesh in use, for example `BED=80 NAME=80`.

### Changed
- Upper and lower case in the name of a saved mesh do not matter: `pla_profile` finds `PLA_profile`, and saving under `pla_profile` replaces it instead of adding a second one. Before, `MESH=SAVED` stopped the print when the name set with `AUTO_TRIM_SAVED_MESH` differed only in case.
- `MESH=SHAPE`, which only the zMod edition has, says so when it stops the print. An empty `MESH=` counts as not given.

## 1.6.1 (2026-12-25)

The fixes of Auto Trim for zMod 3.9.26 that apply here. To update: replace `auto_trim.cfg` and `RESTART`. The G-code in the slicer and everything learned stay as they are.

### Fixed
- A first print (on a fresh install, or with a new nozzle size) that was cancelled or interrupted before its first layers were learned lost its "first print" status: the borrowed calibration was saved when the print started, so on the retry the babysteps went to the filament's trim instead of the calibration. The calibration is now saved only when the first layers have been learned (also when they needed no correction).
- An `AUTO_TRIM_MESH_CALIBRATE` that stopped with an error before its soak calibration left itself marked as running. Every print then stopped with `a bed soak calibration is running`, which `AUTO_TRIM_SOAK_ABORT` could not clear, until Klipper restarted, and a later `AUTO_TRIM_SOAK_CALIBRATE` on its own went on to probe a full mesh and `SAVE_CONFIG`.
- The 5-point check of the saved mesh (`MESH=SAVED`, and `MESH=AUTO` when it uses the saved mesh) could check a small print on a coarse mesh at a single point, where the spread is always 0. It now checks 5 different mesh points, the nearest ones not already picked.
- Material names that would write Auto Trim's own values are refused with a clear message: `CALIBRATION`, `SAVED_MESH`, names ending in a nozzle-size suffix (`PLA_N060`), empty ones, and names with characters other than letters, digits, `-`, `_` and `+`.
- `AUTO_TRIM_SET` refuses values that are not numbers (they were saved as 0) or are outside the safety range, and `NOZZLE=nan` no longer passes the nozzle size check on `AUTO_TRIM_PREPARE` and `AUTO_TRIM_SET`.

### Documentation
- README: how each setting is written in the file and which version added it, which settings and options of the zMod edition do not exist here (`wipe_count` and others), every stop message, and that each command has to stay on one line. Corrected: most checks run after `START_PRINT` has heated the printer, not before.
- The notes at the top of `auto_trim.cfg` list every option of the `AUTO_TRIM_PREPARE` line.
- Checked against Forge-X's development branch of 2026-12-25: nothing Auto Trim uses has changed since 1.4.2.
- Tests: whole prints played through the learning, and the README against `auto_trim.cfg`.

## 1.6.0 (2026-12-18)

Same nozzle-size changes as Auto Trim for zMod 3.9.25.

### Added
- Each nozzle size keeps its own calibration, filament trims and learned drifts. `NOZZLE=` on `AUTO_TRIM_PREPARE` gives the size (OrcaSlicer: `NOZZLE={nozzle_diameter[0]}`); without it the printer config's `nozzle_diameter` is used. A size used for the first time starts from the 0.4 nozzle's values. The 0.4 nozzle keeps the existing names; other sizes are saved with `_n<size in hundredths>` added. `AUTO_TRIM_STATUS` lists every size, and `AUTO_TRIM_SET` takes `NOZZLE=`.
- The purge line scales with the nozzle size divided by 0.4 (amount, and height kept 0.4 to 1.2 mm); unchanged for a 0.4 nozzle. A `PURGE_MACRO` also receives `NOZZLE=`.

## 1.5.1 (2026-12-17)

Same purge line change as Auto Trim for zMod 3.9.23.

### Changed
- The purge line goes in the side strip with the most room (the front when it ties). Before, the front was used whenever it had a few millimetres of room, so a skirt running close to the front could end up under the line.

### Added
- Skirts and brims are kept clear of the purge line: `FIRST_LAYER_MIN=x,y FIRST_LAYER_MAX=x,y` on `AUTO_TRIM_PREPARE` (OrcaSlicer `first_layer_print_min` / `first_layer_print_max`: parts, skirt, brim, supports and wipe tower) are kept `footprint_clearance` (5 mm) away. Without labelled objects the box is enough to plan the line.

## 1.5.0 (2026-12-17)

Brings the Forge-X edition up to Auto Trim for zMod 3.9.22, where it applies to the AD5M, and makes it work on Forge-X 1.4.2.

### Fixed
- Forge-X 1.4.2 (from 1.4.2-beta-4) removed `_PRINT_STATUS`, which 1.4.0 called at every stage of the print start, so every print stopped with an unknown command. The print stage now goes through Forge-X's operation context (`_CONTEXT_STATE`) on 1.4.2, and `_PRINT_STATUS` on 1.4.1.
- A Forge-X 1.4.2 bed mesh validation (`bed_mesh_validation`) could leave a temporary Z offset from `START_PRINT`, which `END_PRINT` would then bring back. Auto Trim removes it before setting its own offset.
- The soak calibration message read "hot.Heaters off."; the probe reading no longer depends on a zMod setting (`klipper13`), and falls back to `last_probe_position` on a Klipper without `last_z_result`.
- The soak calibration holds the nozzle at Forge-X's `clear_cooldown_temp` (150 C by default on 1.4.2, 120 C on 1.4.1), not a fixed 120 C fallback.

### Added
- `MESH=SAVED`: load a saved full-bed mesh instead of probing, checked at 5 points at the print area corners and centre; a fresh KAMP mesh is probed instead if they disagree (`saved_max_spread`), the bed has moved too far (`max_drift`), or the saved mesh was replaced in this session.
- `MESH=AUTO`: KAMP for small prints, the saved mesh when KAMP would need more than 16 points (`auto_kamp_points`).
- `AUTO_TRIM_MESH_CALIBRATE BED=`: from a cold bed, the Forge-X nozzle clean, a bed soak calibration and then a full mesh saved with `SAVE_CONFIG`. `PROBE_COUNT=X,Y` (3 to 41) for a denser mesh, with Klipper's interpolation kept to at most 41 points per axis.
- `AUTO_TRIM_SAVED_MESH [NAME=] [RESET=1]`: show or choose the saved mesh, kept across restarts.
- `PURGE_MACRO=` / `purge_macro`: your own purge macro instead of the built-in line, given the planned position as `X0 Y0 X1 Y1`.
- `mesh_coverage` (`WARN` or `STOP`) for parts wider than their first layer, and `settle_ms` (pause after the mesh).
- Tests that render every macro with Klipper's template engine against Forge-X 1.4.2 and 1.4.1, including that every command sent exists there.

### Changed
- `SOAK=AUTO` only credits the time the bed is known to have been hot: a bed already hot (back-to-back prints, a preheat) soaks for what is left of the full soak, and the full soak after a Klipper restart, instead of none.
- No more notices about `START_PRINT` (`SKIP_LEVELING`, `FORCE_KAMP`, `FORCE_LEVELING`): Auto Trim meshes after it either way.
- The load cell is re-zeroed at print temperature before every purge, not only with `weight_check` on.
- `auto_trim.cfg` is organised in eight labelled sections, listed in its header.

## 1.4.0 (2026-11-12)

Brings the Forge-X edition up to Auto Trim for zMod 3.9.12, where it applies to the AD5M.

### Added
- Bed heat soak before probing, off by default (`soak`, or `SOAK=` on the start line: `AUTO`, `OFF` or seconds), and `AUTO_TRIM_SOAK_CALIBRATE BED=` / `AUTO_TRIM_SOAK_ABORT` to measure it. `SOAK=AUTO` uses the slowest measured point, credits the time already spent hot during the nozzle clean, and a print cannot start during a calibration.
- Probe speed 1 mm/s for every bed mesh (Auto Trim, Forge-X, KAMP) and the bed check (`probe_speed`; 0 = Klipper's own speed).
- Mesh range check: a mesh varying by more than 0.6 mm stops the print (`max_mesh_range`).

### Changed
- The bed check is optional and off by default (`check: OFF`; `CHECK=AREA` or `CHECK=ALL` to use it). It mostly measures the repeatability of the probe.
- Without a saved calibration, the first print starts from `default_calibration` (0.05); Forge-X's saved Z offset is no longer taken as a starting point. `unset_below` is removed.

### Fixed
- Learning could happen before the first layer (the layer number is 0 until layer 1 starts), so first-layer babysteps were then not learned. Without layer numbers, a Z-hop or pause on the first layer could end the first layers early; the nozzle height now only counts once the nozzle has been on the first layer, while printing, for two checks in a row, and the console says when layer numbers are missing.
- A print that was cancelled or stopped, or that failed during `AUTO_TRIM_PREPARE` after the offset was set, kept its offset and filament. Both are now cleared and the offset set back to 0.
- `AUTO_TRIM_SET MATERIAL=PLA TRIM=` saved a trim that is never used; it is now refused (use `CALIBRATION=`).
- Without labelled objects, the purge line was drawn across the front of the bed, where the print could be; the purge is now skipped with a notice.
- A start line without `MATERIAL=` now uses the baseline filament; a wipe macro is checked before heating and its name is not case-sensitive, and it runs inside save and restore of the G-code state; the purge wipe move stays within the travel limits; the load cell is zeroed after a 1 s pause.

## 1.3.0 (2026-10-21)

### Changed
- Babystep corrections are learned once the first layers are printed, instead of at the end of the print. Previously the offset at the end of the print was learned, so a change made later for a later layer (for example raising the nozzle half-way through) was stored as if it were a first-layer correction, and the next print started too high or too low by that amount.
- Learning happens when layer 3 starts if the slicer reports layer numbers (`SET_PRINT_STATS_INFO CURRENT_LAYER` in the layer change G-code), otherwise when the nozzle first rises above Z 1.0 mm. Settings: `learn_after_layers`, `learn_above_z` in `AUTO_TRIM_LEARN`.
- Offset changes made after that point still apply to the current print but are not learned. `AUTO_TRIM_LEARN` reports them at the end.
- A print cancelled after the first layers keeps its first-layer correction and drift, because they are saved before the cancel. A print cancelled during the first layers still teaches nothing. Prints too short to reach the threshold are learned at the end, as before.

No setup changes: replace `auto_trim.cfg` only. The layer change G-code line is optional.

## 1.2.0 (2026-10-21)

### Added
- Purge line placed outside the print area. Auto Trim plans its own line instead of using the KAMP `LINE_PURGE`, which placed the line a fixed distance in front of the parts where it could meet supports, brims or skirts. The print area is every labelled part plus `purge_clearance` (10 mm). The line goes halfway across the free strip between that area and the bed edge: front when there is room, otherwise the side with the most room. It is skipped with a notice when no side has room.
- The filament is pushed back to the nozzle tip before the line, so the line is full from the start. The nozzle is reheated hovering above the start of the line, and the load cell is re-tared before the line when collision protection is on.
- `PURGE=0` and the `purge`, `purge_clearance`, `purge_length`, `purge_amount`, `purge_height` and `purge_flow` settings.

No setup changes: replace `auto_trim.cfg` only.

## 1.1.1 (2026-10-21)

### Fixed
- The drift comparison message (`... drift this print ...`) contained semicolons. Klipper treats `;` as the start of a G-code comment, which cut the `RESPOND` command short and stopped the print with `Malformed command`. The message now uses commas.

No setup changes: replace `auto_trim.cfg` only.

## 1.1.0 (2026-10-21)

### Removed
- The purge line. `AUTO_TRIM_PREPARE` no longer calls `LINE_PURGE`, and the `PURGE` option and `purge` setting are gone. The Forge-X setting `disable_priming` stays required, so Forge-X does not draw its own priming line before the offset is set.

### Notes
- To prime the nozzle, enable a skirt in OrcaSlicer or run a separate purge macro after `AUTO_TRIM_PREPARE`.

No setup changes: replace `auto_trim.cfg` only. A `PURGE=` option left in the start G-code is ignored.

## 1.0.2 (2026-10-21)

### Documented
- Documentation and console messages rewritten in plain technical English, using ASCII characters only.

No behaviour changes.

## 1.0.1 (2026-10-21)

### Documented
- README prepared for public release: features, requirements and compatibility, status, how to report problems, credits.

## 1.0 (2026-10-21)

First Forge-X release, for the Flashforge AD5M and AD5M Pro on Forge-X 1.4 or newer. Same behaviour as Auto Trim for zMod 3.1.5, using the Forge-X building blocks:

| | zMod edition | Forge-X edition |
|---|---|---|
| Clean hot, then cool | `_ORIG_CLEAR_NOZZLE` (121/151 C) | `_PREPARE_LEVELING` to `CLEAR_NOZZLE` (cools to `clear_cooldown_temp`, 120 C by default) |
| `START_PRINT` flag | `SKIP_LEVELING=True` | `SKIP_LEVELING=1` (Forge-X reads it as a number) |
| Required setting | `SAVE_ZMOD_DATA DISABLE_PRIMING=1 MESH_TEST=0 PRINT_LEVELING=0` | `SET_MOD PARAM=disable_priming VALUE=1` |
| Stored values | The zMod `[save_variables]` | its own `[save_variables]`, `mod_data/auto_trim_variables.cfg` |
| Probe vs mesh | as the zMod `_TEST_POINT` | as the Forge-X `_CHECK_BED_MESH_VERIFY` (probe vs mesh + probe `z_offset`) |
| Bed coordinates | 0 to 215 | centred, -110 to 110 |
| Heating / parking | `M190`/`M109`, `_SMART_PARK` | The Forge-X `_WAIT_TEMPERATURE`, `SMART_PARK` |
| First-run default | 0.25 mm | 0.05 mm (the Forge-X zero is close to first-layer height) |

### Forge-X-specific additions
- Re-tares the load cell after the final heat-up when the Forge-X bed collision protection (`weight_check`) is on, as the Forge-X `START_PRINT` does.
- Shows progress on the printer screen (`_PRINT_STATUS`): cleaning, meshing, checking, heating, priming.
- Respects the Forge-X `disable_cleaning` (no wipe, just cool down) and `clear_cooldown_temp` (measuring temperature).

