# NoPoop Chute Guard CFG — 0.3.3-dev

> Branch `testing` of the Auto Trim repository: NoPoop Chute Guard, a separate zMod AD5X plugin (prime-tower blob fix at the chute, with QuickSwap support), in testing. It is not part of Auto Trim; Auto Trim is on `main`, Deep Calibration on `beta`. Tests: `pip install -r tests/requirements.txt`, then `python3 -m pytest tests`.

CFG-only alternative to the earlier Python NoPoop Chute Guard, for the supplied zMod 1.7.5 AD5X native-screen-off workflow. Only `nopoop_chute.cfg` is installed on the printer. No SSH installer, additional Python module or slicer G-code change is required.

## Install through Fluidd

1. Upload `nopoop_chute.cfg` into `/usr/data/config/mod_data/` using Fluidd's configuration file browser.
2. If the earlier Python guard is enabled, remove its `[nopoop_chute]` section and its options from `user.cfg`. Keep the old files as a backup; do not run both implementations.
3. Add this line at the bottom of `mod_data/user.cfg`, after the other plugin includes:

   ```ini
   [include nopoop_chute.cfg]
   ```

   It must be loaded after zMod's AD5X macro definitions. Klipper merges cfg sections in include order; this file deliberately replaces four macro bodies. A later include redefining them would supersede it. Do not use `rename_existing` for these already-defined macros.

4. Save and restart Klipper while idle. Run:

   ```gcode
   NOPOOP_CHUTE_STATUS
   ```

   Check version `CFG 0.3.3-dev`, `pending=False`, `phase=idle`, and a sensible head value (present is at least 0.72; valid empty is greater than 0.3 and below 0.72). Status does not independently verify sensor freshness or the printer's include order.

Keep your existing NoPoop profile and prime tower. It handles normal in-print changes with `USE_TRASH_ON_PRINT=0`, `NEED_STOP=0`, `TRASH=0`. It does not change the saved mode or choose tower coordinates/purge volumes. To uninstall, remove this include and restart; the stock macro definitions apply again.

## Working with QuickSwap

The QuickSwap plugin (`quickswap-5x`) makes filament changes faster: calibrated distances and speeds, and steps run in parallel. On its own, in NoPoop mode after the first layer, it returns to the print straight after cutting and loads the new filament there: the new filament is pushed into the nozzle over the prime tower, which leaves blobs.

With both installed, they work together. QuickSwap installs a routing macro (`_QS_A_CHANGE_FILAMENT`) as zMod's change command on start-up; this file defines that macro again, so its version is the one QuickSwap installs, and it decides how each change during a print is made. `variable_quickswap` chooses:

| `quickswap` | Changes during a print |
|---|---|
| `BOTH` (default) | QuickSwap makes the swap at the chute (cut, unload, load, with its calibrations and parallel steps). Then this file finishes at the chute: print temperature (with the cooling wipes), head sensor check, the final knock and gentle wipe, and zMod's return to the print around the bed edges, with no extrusion after the wipe |
| `NOPOOP` | This file's whole chute sequence, through zMod's change. QuickSwap's calibrated `filament.json` values still apply |
| `QUICKSWAP` | QuickSwap alone, at the chute as it does on the first layer, with its own wipe. The layer is reported as 1 while it plans the change and restored straight after |

Everything QuickSwap leaves to zMod (changes outside a print, without position restore, or with trash on print) still goes to zMod. With `variable_enabled: False`, QuickSwap behaves exactly as without this file.

**How `BOTH` stops QuickSwap at the chute.** In NoPoop mode QuickSwap drives back to the print by itself; with "trash on print" it stops at the chute with the new filament loaded. So for each change, `use_trash_on_print` is set to 1 while QuickSwap plans and makes the swap, and set back to 0 straight after, whether or not the swap succeeded. A marker is saved with it: if the printer loses power during a change, the setting is put back at the next start-up, and `NOPOOP_CHUTE_RESET` puts it back too.

**If QuickSwap cannot finish a change** (it pauses the print), nothing more is moved: NoPoop mode is set back and the change stays blocked. Cancel the print, then run `NOPOOP_CHUTE_RESET`.

**Include order.** zMod includes plugins (`plugins.cfg`) before `user.cfg`, so this file, included at the end of `user.cfg`, comes after QuickSwap. `NOPOOP_CHUTE_STATUS` says how changes are made, and warns if QuickSwap's own routing is active instead. Restart after changing `variable_quickswap`.

**zMod 1.7.6 and the nopoop plugin.** From zMod 1.7.6, zMod's own `nopoop` plugin is marked incompatible with QuickSwap, so QuickSwap cannot be enabled while it is (`'quickswap' cannot be enabled. Incompatible plugin found: nopoop`). That plugin is no longer needed: NoPoop mode is part of zMod. Disabling it switches NoPoop mode off, so switch it back on before enabling QuickSwap:

```gcode
DISABLE_PLUGIN NAME=nopoop
SAVE_ZMOD_DATA USE_TRASH_ON_PRINT=0
ENABLE_PLUGIN NAME=quickswap
```

Then reboot.

## Change sequence

1. Use the existing change-position save and clearance, then park at the chute. No new homing is added.
2. Preserve the old material's unloading-temperature decision. Wait there when required, cut using the stock cutter route, then finish unloading at the chute (`NEED_TRASH=1`).
3. Confirm empty at the head using cfg-exposed `query_adc.value`.
4. Reach the new material's configured loading temperature at the chute. Keep stock IFS slot mapping, clamp and `IFS_F10 CHECK=1` loading.
5. Confirm the head sensor is triggered. Perform the original minimal sensor-to-nozzle feed (`12 + filament_unload_before_cutting`) at the chute, without the normal full trash purge or tower flattening.
6. Complete any requested final print-temperature restoration at the chute. Recheck that the head sensor is still triggered.
7. **Perform the final knocking and gentle wipe, then allow the original completion and prime-tower return. There is no further extrusion between this wipe and the return.** If `RESTORE_POSITION=0`, the slicer owns the subsequent travel instead.

Each temperature wait uses a +/-2 C band held for at least 0.5 s. Cooling waits wipe after about each 70 C drop, checked at 0.5 s intervals; heating waits have no periodic wipe. The final knock/wipe happens regardless of whether an intermediate cooling wipe was needed. Large temperature jumps cannot be assigned an exact crossing time by cfg polling.

If the nozzle drifts outside the band after the wipe, the return guard waits at the chute using the existing temperature timeout and the same stability band. This last wait adds no extrusion or wiping and leaves the heater target alone. Before returning, the guard checks the target, actual temperature and head sensor again. A changed target, missing filament or timeout still blocks return.

The dedicated wipe retains three stock in/out knocking cycles for the final wipe, then four gentle horizontal strokes (X81/X65/X81/X65, F6000). Intermediate cooling wipes omit the knocking. Stock AD5X entry/exit moves and client park-Y are retained. Aggressive fast horizontal scrubbing and extrusion-only wipe retractions are omitted. G-code mode and original velocity/acceleration limits are restored. This path is pinned to the supplied AD5X geometry; it does not dynamically render future/custom `_CLEAR_REZINA` edits as the Python version did.

At the end of a change, the motion limits zMod 1.7.6 saves at its start are restored, as zMod 1.7.6 does (zMod 1.7.5 has no such step on the AD5X).

Other purge modes, standby/manual/stop-after-load operations, disabled handling, and unchanged physical spool selections use preserved stock 1.7.5 delegates. The fallback retains stock behaviour, including its wipe/flattening routines where applicable. No bed mesh, probing, Auto Trim, Z-offset or Deep Calibration setting is changed.

## Settings

Edit the variables at the top of `nopoop_chute.cfg`, then restart:

```ini
variable_enabled: True
variable_cool_wipe_step: 70.0
variable_temperature_timeout: 900.0
variable_stable_time: 2.0        # seconds within 2 C before the wait at the chute ends
variable_return_tolerance: 4.0   # C allowed by the final check before returning
variable_sensor_timeout: 5.0
variable_sensor_threshold: 0.72
variable_quickswap: "BOTH"
```

Three matching sensor observations are required, separated by 0.5 s; empty must precede new filament. The cfg API exposes the value without its sample timestamp. **These are repeated observations, not proof of three distinct fresh conversions.** Missing/invalid values fail; a frozen but plausible value cannot be diagnosed as reliably as with the Python guard. Native IFS serial checks remain in use. Temperature timeouts use the exposed MCU print-time estimate, with a bounded number of cfg ticks as a second stop condition.

If loading, temperature or completion checks fail, normal return is blocked and the standard zMod change-error handler pauses/cancels as applicable. A pending latch prevents a new change or early completion. Cancel the failed print; do not simply resume into printing. After cancellation, if needed:

```gcode
NOPOOP_CHUTE_RESET
```

Reset is rejected while printing or paused. Turning `enabled` off does not bypass an unfinished-change latch.

## Changes in 0.3.3-dev

Two fixes from a printer's logs (AD5X, zMod, QuickSwap, PLA at 205 C):

- **A settling nozzle no longer stops the print.** After a swap, the wait at the chute ended once the nozzle had been within 2 C of the target for 0.5 s (203.1 C), and the final check, also 2 C, read 202.8 C a moment later and blocked the return ("Filament change error T0"). The wait now needs `stable_time` (2 s) within 2 C, and the final check allows `return_tolerance` (4 C). A wrong target, a nozzle further off, or a missing filament signal still block.
- **Resume works after a stopped change.** zMod's resume ends with `END_CHANGE_FILAMENT RESUME=1`, while the print is still reported paused, so the guarded return blocked every resume (four attempts in the log). `END_CHANGE_FILAMENT RESUME=1` now clears the pending change and lets zMod finish; without `RESUME=1` it is guarded as before.

0.3.3 was checked by rendering the macros with Klipper's template environment and simulated printer state: both logged failures occur with 0.3.2 and not with 0.3.3; out-of-range temperatures, a changed target, a missing filament signal and a paused print still block; only `NOPOOP_CHUTE_STATUS`, `_NC_TEMP_TICK`, `_NC_VERIFY_RETURN` and `END_CHANGE_FILAMENT` differ from 0.3.2.

## zMod 1.7.7 (Klipper 14)

Checked on 1 December 2026 by comparing zMod's macros, not on a printer. Of the four macros this file replaces, `_IFS_REMOVE_PRUTOK`, `END_CHANGE_FILAMENT` and `_RESTORE_POSITION_AFTER_FILAMENT_CHANGE` are unchanged between zMod 1.7.6 and 1.7.7, and of the 20 other zMod macros it calls only `SAVE_GCODE_STATE` changed (a different pause lift height, which this file does not use). `_INSERT_PRUTOK_IFS` changed in one place: zMod 1.7.7 moved the "flatten the purge" wiggle into a new macro, `_FLATTEN_PURGE`. This file keeps zMod 1.7.5's inline moves, which trace the same path (`tests/test_zmod_177_compat.py` compares them move by move from several start positions), and they also work on 1.7.5 and 1.7.6, which have no `_FLATTEN_PURGE`. No change to this file was needed.

## Verification

The 0.3.2-dev temperature fix was checked with Klipper's cfg parser and macro renderer using simulated printer state. The checks cover the logged 225 C target and 221.1–221.4 C dip, a normal return, a missing filament signal, a changed heater target, a stalled temperature and an unfinished change.

No physical test or printer installation was performed for this cfg release. Start physical validation with a small two-colour tower print and observe the swap sequence. After zMod changes, compare the four overridden macro bodies and their saved delegates with the installed version before treating this pinned fallback as current.

Development/source bundle only:

```sh
python -m pip install -r tests/requirements.txt
python build_cfg.py
python -m unittest discover -s tests -v
```

The generator and tests are development tools. They are not uploaded or installed on the printer.
