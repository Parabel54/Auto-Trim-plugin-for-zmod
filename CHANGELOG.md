# 0.1.0-beta.10.4.0 — contact map (2026-12-29)

- `DEEP_CALIBRATION_CONTACT_CALIBRATE`: how far the probe presses the bed down before it triggers, measured at 9 points in two rounds from the load cells' raw counts. Saved in `variables.cfg` only when the rounds agree and the points form a smooth surface.
- `DEEP_CALIBRATION_CONTACT_CORRECT ENABLE=1`: corrects every mesh (probed, shape or loaded) for the difference to the middle of the bed. Off by default. The probed points are not changed, so saved meshes stay as measured and learned offsets stay valid.
- New module `deep_calibration_contact.py` and `deep_calibration_contact.cfg`; the installer links the module. Idea and finding: azkodi4u's kiln-zero-gram-mesh.
- Not yet run on a printer.
- 492 software tests +64 subtests pass.

# 0.1.0-beta.10.3.16 — zMod 1.7.7 and Klipper 14 (2026-12-01)

- Contact estimate from `last_probe_position` (Klipper 13/14); `last_z_result` only on native Klipper 12.
- The approach module names what is missing and leaves probing native instead of stopping Klipper at startup.
- `reference/klipper14/` and `tests/test_klipper14_contract.py`: every Klipper name used, checked against Klipper 13 and 14.
- `tools/patch_zmod_tenz_poll.py` and its README in the package; tested against zMod 1.7.7's driver.
- The mesh module's version string follows the release (it said 10.3.14 in 10.3.15).
- 470 software tests +37 subtests pass.

# 0.1.0-beta.10.3.15 — large G-code, babystep report, per-printer settings (2026-11-30)

- G-code over 512 MiB: first layer, then the settings tail (`partial_scan`).
- `babystep_step` events: force change across each babystep with block-based uncertainty; listed in `session_end`.
- Per-printer `counts_per_gram` and `printer_name` via `DEEP_CALIBRATION_COUNTS_PER_GRAM` and `DEEP_CALIBRATION_PRINTER_NAME` with `SAVE_CONFIG`; none shipped. Creep correction off by default.
- Warnings (and events) for an uncalibrated printer and a missing poll patch.
- 454 software tests +37 subtests pass.

# 0.1.0-beta.10.3.14 — the load cell in Fluidd, in real grams; shape mesh 1.2.0 (2026-11-27)

- Sensor types `deep_calibration_grams` and `deep_calibration_nozzle`; `deep_calibration.cfg` declares `[temperature_sensor load_cell_grams]` and `[temperature_sensor nozzle_force]` (raw-count grams since the last tare, signed; nozzle force during recordings).
- Shape mesh 1.2.0 (dense base mesh, interpolation capped at 41 points per axis).
- 434 software tests +37 subtests pass.

# 0.1.0-beta.10.3.13 — the plastic's weight is subtracted (2026-11-27)

- `plastic_weight_g` from the filament fed since the zero (extruder position recorded with every zero) × cross-section × material density; `filtered_grams_nozzle` = force − creep − plastic; `plastic_density` override.
- 429 software tests +37 subtests pass.

# 0.1.0-beta.10.3.12 — the zero from the tare itself; contact-band vibration (2026-11-26)

- Zero from the load cell's tare reply (board raw reading at the tare; `board_tare`), else the settling window; manual zero still first.
- Creep: settling counted from the tare, warm-up drift from the bed's warm-up.
- `contact_vibration.py`: removes stepper tones (from line direction and speed) and frame resonances (shaper frequencies) and reports 2-40 Hz vibration per reading and offset.
- 423 software tests +37 subtests pass.

# 0.1.0-beta.10.3.11 — the warm-up time from Auto Trim's soak (2026-11-25)

- When the bed's warm-up was not seen, its time comes from Auto Trim's soak message (covered, already covered, or no soak because hot for N s); own observation takes precedence. `bed_warm_source` per reading.
- 415 software tests +37 subtests pass.

# 0.1.0-beta.10.3.10 — creep counted from the bed's warm-up (2026-11-25)

- Creep compensation counted from when the bed reached its temperature (seen heating; unknown if already hot when first seen: no correction), with a fading slow part (`creep_slow_tau`, 120 min estimated). A warm printer's first layer stayed flat (+0.41 g/min) where cold-start prints rose +2.4 g/min.
- `bed_warm` event, `time_since_bed_warm_s` per reading.
- 411 software tests +37 subtests pass.

# 0.1.0-beta.10.3.9 — the load cell's own creep is subtracted (2026-11-25)

- Creep compensation from an idle 25-minute measurement (recovery 14.9 g, tau 0.5 min, 0.81 g/min): `filtered_grams_creep_corrected`, `creep_correction_g`, `time_since_tare_s`; tare time from the driver's command counter, tracked for every reading.
- `creep_recovery_g`, `creep_tau`, `creep_rate` in the config (maintainer's values; 0 disables).
- 408 software tests +37 subtests pass.

# 0.1.0-beta.10.3.8 — long lines no longer block their own readings; in-air drift checks removed (2026-11-23)

- In-progress commands (a long line's G1 handler waiting in Klipper's move queue while the line prints) go through the same trust check as finished ones: trusted, they are match candidates; otherwise they block with `in_progress:<check>`. They were reasonless blockers: 2803 of a recording's unmatched readings.
- In-air drift checks removed: in-air readings during printing scattered between -70 and +200 g.
- 403 software tests +37 subtests pass.

# 0.1.0-beta.10.3.7 — steady drift checks, why commands are unverified, shipped settings (2026-11-22)

- Drift checks only for steady in-air moments (readings, height, speed, scatter); large jumps need confirmation; `zero_drift_rejected` events. 10.3.6 checks swung between -81 and +80 g.
- Unverified commands name the failed check; blocked readings carry it; session_end counts them.
- `poll_pause: 0.05` and `counts_per_gram: 52.56` active in the config (one counts_per_gram line; 10.3's active `counts_per_gram: 0` silently overrode values added elsewhere in the section).
- 405 software tests +37 subtests pass.

# 0.1.0-beta.10.3.6 — slicer matching at the right times, miss kinds, zero threshold (2026-11-22)

- The matcher matches motion at each reading's estimated measurement time as well as its arrival (10.3.5's gate looked up times the matcher had not matched).
- `queue_miss` on unmatched readings (no line, ambiguous, blocked by an unverified command, no XY motion, no motion phase); `slicer_matching` counters in session_end.
- Automatic zero: 6 readings over 1 s (`auto_zero_min_readings`, `auto_zero_min_span`); 10 over 2 s missed by one.
- 396 software tests +37 subtests pass.

# 0.1.0-beta.10.3.5 — automatic force zero, drift tracking, measurement times (2026-11-22)

- `auto_zero` (default on): zero from steady non-extruding readings after the last tare, taken at the first extrusion of the recording (`baseline` kind auto_after_tare, or `auto_zero_unavailable`). Recordings since 10.3 never had a zero (only DEEP_CALIBRATION_ZERO, discarded by Auto Trim's re-tare).
- Drift tracking from in-air moments (`zero_drift` events; per-reading drift and drift-corrected force).
- Measurement time per reading: `acquisition_t` and `acquisition_uncertainty_s` from the board period and the previous reply; gate and knee use `motion_at_acquisition`.
- 388 software tests +37 subtests pass.

# 0.1.0-beta.10.3.4 — slicer eligibility fixes, POLL_PAUSE per recording (2026-11-21)

- `model_flushing_not_separated` only when the print uses more than one filament or the list is unknown (a single-filament AD5X print with flush_into_infill = 1 was entirely rejected).
- Print-wide reasons no longer restart the segment settling run (every reading was also segment_settling).
- `POLL_PAUSE=` (0-1 s) on DEEP_CALIBRATION_START for that recording only; cleared at the end.
- 381 software tests +37 subtests pass.

# 0.1.0-beta.10.3.3 — load guard judges the tick's share of its interval (2026-11-21)

- Load guard: overload when lag is high, tick work exceeds half the interval, or queues fill (was a fixed 0.05 s of work); recovery only when the work stays under 35% of the lower level's interval. A 10.3.2 recording climbed to level 6 in 43 s with Klipper never behind, the tick's slicer matching taking 0.05-0.09 s at every interval.
- 375 software tests +37 subtests pass.

# 0.1.0-beta.10.3.2 — slicer data kept out of garbage collection (2026-11-20)

- `gc.freeze()` once the G-code context is loaded: a full garbage collection over the parsed file (about 0.5 s on an AD5X) shut a print down with Timer too close during the shape mesh after a soak-time read of a 5.8 MB file. Status reports `gc_frozen_objects`.
- 370 software tests +37 subtests pass.

# 0.1.0-beta.10.3.1 — load guard records less, never stops (2026-11-20)

- Load guard: six levels that thin the recording (printer state 0.2/0.5/1 s; acceleration every 2nd/4th/8th frame of every batch; load cell at the native pace and ADC every 2nd/4th report from level 5). No stream is detached, the knee search is not stopped and the recording never ends because of load; level 6 holds under sustained load. Recovery one level per 5 s of headroom.
- Acceleration batches store their thinning factor (`<IdIIH`); older files still read. Analysis accounts for thinning, keeps thinned stretches out of the vibration windows, and accepts thinned recordings.
- 368 software tests +37 subtests pass.

# 0.1.0-beta.10.3 — recording load and native motion history

- Buffer compact command observations only while recording with a loaded slicer snapshot. Match native motion phases in batches from Klipper's trap queue and exclude unknown or ambiguous attribution from knee fitting.
- Drop alternate acceleration batches under load, then pause the recorder's accelerometer subscription and slow the context tick. Restore native force polling and suppress ADC output under heavier load. Recover gradually and stop capture if overload persists.
- Reuse the preloaded slicer snapshot and avoid a default-policy read at recording start. Keep the 10.2.7 poll settings, guarded approach and SHAPE lift fix.

# 0.1.0-beta.10.2.7 — lighter first layer, vibration gate removed (2026-11-20)

- G-code observer: no per-command work without slicer context (it ran for every G0/G1 while armed or recording, about 68/s on a first layer); with context, conditions cached for 0.1 s. Two AD5X prints shut down with Timer too close 2.7 and 4.3 s into the first layer with the reactor saturated from the recording start.
- Vibration gate removed: the guarded approach is 10.2.2's again; vibration_* settings and their tests removed.
- `poll_pause` 0.1 s and `poll_wait` 0.05 s while recording (about 5/s), restored afterwards; replaces `poll_rate`.
- 362 software tests +37 subtests pass.

# 0.1.0-beta.10.2.6 — 6 load cell readings per second while recording (2026-11-20)

- `poll_rate` (default 6, 3.3-10): load cell readings per second while recording; driver pause 1/poll_rate - 0.10 s (0.067 s at 6/s). Was 10/s (pause 0). A 10.2.5 recording overloaded an AD5X at the first layer (Timer too close 2.7 s in; reactor stalls with _tick, G-code reader not running).
- Knee search: with fast polling, the minimum step is about 20 readings (3.3 s at 6/s, 2 s at 10/s); was 2 s only at 8/s or more.
- 375 software tests +37 subtests pass.

# 0.1.0-beta.10.2.5 — review fixes and shape mesh timing (2026-11-19)

- Accelerometer errors and overflows are native running totals: only increases count (baseline on joining a running stream); the acceleration file records per-batch increases. One overflow no longer stops a recording after four batches.
- Vibration gate: listener kept for the whole wait and touch; rows from batches with rising error/overflow totals untrusted; full valid coverage required; touch quality quiet/shaken/unknown, unknown marked disturbed.
- vibration_analysis: windows touching driver-marked batches excluded.
- Shape mesh 1.0.1: mesh built after probing and all moves have finished, not in the probing finalize callback (0.4 s there shut an AD5X down with Timer too close).
- 369 software tests +37 subtests pass; the independent review's 4 regression tests pass.

# 0.1.0-beta.10.2.4 — G-code context read during the soak, vibration limit 400, shape mesh (2026-11-19)

- `gcode_context_start: soak` (default): the print file is parsed when Auto Trim announces its bed heat soak wait (console output handler, no Auto Trim change), not when Deep Calibration is armed. Arming reuses the read; the read time is reported. Without a soak wait the file is not read and the recording runs without slicer context (`slicer_context_skipped`). `arm` keeps the 10.2.2 behaviour. Cause: a 10.2.3 print shut down with `Timer too close` three seconds into the first layer; Klipper's reactor stalled (up to 0.46 s) while the background parse of the 4.4 MB file, started at arming, competed through the GIL.
- `vibration_limit` default 400 mm/s2 (was 150): the AD5X reads 150-170 during probing with fans and heaters on; at 150 a KAMP mesh took 63 minutes with 248 waits and 75 redos on ordinary noise.
- The Auto Trim shape mesh is built in (`auto_trim_shape_mesh.py`, linked by the installer; `[auto_trim_shape_mesh]` in `deep_calibration.cfg`): `MESH=SHAPE` on Auto Trim 3.9.14 or later probes only the grid points near the objects and fills the rest from the saved mesh.
- 367 software tests +37 subtests pass. Physical validation pending.

# 0.1.0-beta.10.2.3 — vibration gate and accelerometer overflows (2026-11-18)

- A single accelerometer FIFO overflow no longer stops a recording: it is recorded as an `accel_overflow` event and the batch keeps its overflow mark (the analyser treats it as a gap). More than `accel_overflow_limit` (3) overflows within 60 s, or any data error, still stop it. On the AD5X, 10.2.2 first-layer recordings stopped about a second in on one overflow.
- Vibration gate in the guarded approach: before every probe touch the accelerometer measures external shaking for `vibration_window` (0.3 s); above `vibration_limit` (150 mm/s2) the touch waits up to `vibration_max_wait` (10 s). Shaking during the touch discards that native result and redoes the touch, up to `vibration_retries` (2); homing waits but is never redone. A touch still shaken is kept and marked. Every touch is recorded (status, `probe_touch` events). One accelerometer listener for all touches, released 5 s after the last, re-attached if dropped.
- 343 software tests +37 subtests pass. Physical validation pending.

# 0.1.0-beta.10.2.2 — queue-pause validation and filament scan (2026-11-14)

- Attach timing to native lookahead moves before processing/backpressure pauses, including separate intervals for split moves. Preserve native behavior and fail fit attribution on annotation errors.
- Add the complete pinned 152-option filament preset/UI/developer inventory with all visibility modes and conditional/backend entries.
- Automatically archive filament-profile scan metadata alongside exported settings. Add read-only DEEP_CALIBRATION_FILAMENT SHOW=SUMMARY/HIDDEN/ALL, including automatic background completion and separate live printer conditions.
- Add the offline preset/G-code scanner with supplied-parent resolution, explicit nil preservation, raw variants and missing-value reporting. No catalog defaults are applied.
- Keep Orca startup unchanged. 329 software tests +37 subtests pass, including unmodified native planner/movement methods. Physical validation pending.

# 0.1.0-beta.10.2.1 — independent review fixes (2026-11-14)

- Verify native pre/post coordinate and extrusion modes, positions/delta and feed before attributing an indexed move; preserve original behavior/errors.
- Match native G91/M82 extrusion semantics and handle relative E with an unknown absolute origin after T commands.
- Retain full long-move queue lead; do not truncate to five seconds.
- Mark force-limit relief unaccepted and unavailable for knee-margin learning.
- Support pinned Orca's duplicate plate-coordinate emission and comma-separated numeric vectors while retaining exact raw metadata.
- Preserve still-queued segment attribution after virtual-SD EOF. Treat missing gating flags as unknown. Keep filament profile identity in physics keys.
- Bound growing scans and encoded sidecar output. 314 tests + 37 subtests pass, including supplied native Klipper methods. Physical validation pending.

# 0.1.0-beta.10.2 — automatic slicer context (2026-11-14)

- Preserve the existing Orca ARM line/layer hooks. Read active UTF-8 virtual-SD G-code and its complete exported config in a background worker; retain unknown values and report coverage of all 378 audited process keys.
- Add native lookahead timing for read-only command attribution, emitted role/geometry/flow context, live condition fingerprints and fit eligibility reasons. Source failure blocks automatic fitting while passive recording continues.
- Count only accepted sample time toward knee holds. Reject unsuitable roles and unsettled conditions; do not step down on missing data. Keep descending selection and ascending diagnostics.
- Scope margins, offline GOOD pairing and models by the settings/feature fingerprint; preserve legacy entries without automatic reuse.
- Add an optional offline 3MF settings exporter and exact-G-code-bound sidecar. Preserve scoped settings without claiming inheritance resolution.
- Link the fifth runtime module, correct the installer's stale bundled-Auto-Trim message, and retain 1 mm/s guarded contacts and existing capture/soak behavior.
- See tests/BETA10_2_VALIDATION.txt. Software verification only; physical validation pending.

# 0.1.0-beta.10.1 — current continuation (2026-11-14)

Official continuation of the existing Deep Calibration beta, superseding beta 9. Beta 10 was an intermediate local checkpoint; beta 10.1 is the current working baseline. Published as the continuation on the GitHub `beta` branch.

- Temporarily use zero post-reading pause during captures when the patched native driver supports it; preserve WAIT and restore the previous pause on exit/failure.
- Key learned margins by material, layer height, line width, print speed, filament diameter and nominal volumetric flow. Equal-flow recipes with different dimensions stay separate. Legacy entries remain saved but are not reused automatically.
- Require explicit or learned margins for new recipes by default; withdraw the universal 0.125 mm claim.
- Select the descending knee fit; retain ascending fit and hysteresis as diagnostics with longer upward settling/holds.
- Permit shorter downward holds only with sufficient observed sample rate and precision. Reject invalid margins and recipe/override changes during search.
- Retain recorder, labels, continuous acquisition, relabel analysis, guarded probing and soak tools. No bundled Auto Trim or new tuning pattern.
- 264 software tests plus 28 subtests passed, including the extracted runtime package. Hardware validation remains pending. Publication also updates the mesh status and start-config version labels; probe behavior is unchanged.

# 0.1.0-beta.8

- Knee search, more precise:
  - Fitted knee: a flat-then-rising line is fitted through all the steps, so the knee is found between steps (to 0.0005 mm), not only on the first step over the threshold. On the real 0.2 mm search: -0.136 instead of -0.150, the same whichever step passed the threshold.
  - Threshold from the noise: once four flat steps exist, the rise needed is 4 times their step-to-step noise (`knee_noise_k`), measured from differences between neighbouring steps so drift does not count, and at least 6 g (`knee_rise_min_g`). On the real 0.2 mm search, a 13 g recovery from a dip is no longer a candidate.
  - Adaptive hold: each step lasts at least 6 s (`knee_hold`), then ends when its median is within 2 g (`knee_se_g`), or at 20 s (`knee_hold_max`).
  - Confirmation from both directions (`knee_confirm`, `CONFIRM=`): after the knee going down, the search steps back up until the force is flat again, and reports the difference between the two sides as the repeatability (a warning above two steps).
  - Steps record whether they were a candidate or confirmed it, their precision, the noise and the rise needed.
- Learned margin: after a search, a babystep during the same first layer teaches the margin above the knee for that filament and first-layer height (`knee_margins.json` beside the recordings; `knee_learn_rate`). `DEEP_CALIBRATION_KNEE_MARGIN` shows, sets, adjusts or resets them; `MARGIN=` on the search line is used once and not learned.

# 0.1.0-beta.7

- Knee search, `DEEP_CALIBRATION_KNEE` (`ARM=1` on the start G-code): during the first layer, the nozzle is lowered in 0.01 mm steps from 0.10 mm above Auto Trim's offset until the median load cell force rises steeply (12 g above the recent level, confirmed by the next step), then set 0.025 mm above that point; Auto Trim learns it. Compared step to step, so slow load cell drift does not matter; a single high step is ignored. Stops at once at 80 g above the recent level, never goes more than 0.35 mm down, and puts the offset back when no knee is found, the first layer ends first, or on `DEEP_CALIBRATION_KNEE_ABORT`. Its steps are recorded as `knee_step` and `knee_result` events, not as babystep labels. The rest of Deep Calibration still does not change the print.
- The README is rewritten as one complete guide (installation, slicer setup, recording, labels, knee search, guarded approach, strict soak, analysis, commands and settings). `PATCH_README.md`, `QUICK_START.md` and the outdated `README.html` are removed.

# 0.1.0-beta.6.1

- A gap or an irregular report on a temperature channel (toolhead, filament, cutter, bed, extruder) no longer stops the capture. A single late report of the toolhead sensor (`ADC report gap detected: temperature_sensor head`) ended a first-layer recording after three minutes. Gaps are recorded as `adc_gap` events, irregular reports are skipped and recorded (`adc_report_skipped`), and a channel silent for 2 s is recorded as `adc_channel_lost` (and `adc_channel_resumed` when it reports again). The load cell and the accelerometer stay strict, and a failure to write the log still stops the capture.

# 0.1.0-beta.6

- Works with the official Auto Trim (3.9.9 or later) instead of a bundled copy. The bundled Auto Trim 3.9.6 is removed: it set Z homing and all probing to 1 mm/s from inside its config. Auto Trim 3.9.9 probes meshes, KAMP and its own checks at 1 mm/s without changing endstop homing, uses the strict soak calibration of this package for `SOAK=AUTO` (slowest of the five points), and still accepts `DC_SOAK=` and `DC_MESH=`.
- First print test without console input: `DEEP_CALIBRATION_ARM` on the start G-code takes the recipe from the slicer. Recording starts with the first layer (after Auto Trim has finished preparing), babysteps label the previous offset too high or too close, and when the second layer starts the offset kept is labelled GOOD (inferred, unless labelled by hand) and recording stops. `DEEP_CALIBRATION_DISARM`; `auto_capture` and `auto_stop_layer` in `[deep_calibration]`.
- The analyser uses the automatic GOOD label, and treats the automatic stop as a complete session.
- Physical timing: the first-layer start, the automatic stop and every babystep label are placed when they happen at the nozzle, using the time Klipper's queued moves run ahead of it. Recording no longer stops before the queued end of layer 1 has printed.
- The installer no longer requires the bundled Auto Trim. The beta 5.8 guarded approach is kept unchanged.

# 0.1.0-beta.5.8

- Restore the beta 5.5 guarded approach helper in the full development build: monitored 5 mm/s to 1 mm above a recent reference, 1 mm/s native measuring contacts. Unknown-height probing and Z homing remain entirely 1 mm/s.
- Add approach state/counters to recording contexts and DEEP_CALIBRATION_STATUS; retain DC_APPROACH_STATUS/RESET.
- Installer links the fourth module; no change to the standalone config-only GitHub Auto Trim release.
- Preserve all beta 5.7 recorder/labels and beta 5.6 Auto Trim integration. No pattern generator. Hardware validation pending.

# 0.1.0-beta.5.7

- Observe first-layer relative Z babysteps during recording. Infer TOO_HIGH/TOO_LOW for the preceding offset interval; reset the new setting to UNLABELLED. Ignore absolute startup/cleanup offsets, idle/paused adjustments and later layers.
- Preserve native commands/errors; no automatic motion. Add clickable DC_MARK_GOOD for explicit visual confirmation.
- Export retrospective inferred labels with source/flag; preserve explicit labels and all data-validity filters.
- 192 offline tests plus 16 integration check groups pass; hardware validation pending.

# 0.1.0-beta.5.6

- Bundle Auto Trim 3.9.6 with retained knocking and gentle wipes. Disable Deep Calibration startup takeover, preserving recording and calibration tools.
- Default to saved auto mesh; add conservative saved-soak wait before Auto Trim mesh/checks, optional DC_SOAK=OFF/seconds.
- Retain cold soak + 230/60 9x9 auto mesh command, no tuning pattern. Default calibration touches to 1 mm/s.
- 184 software tests and 16 integration check groups pass. Physical combined-build validation pending.

# 0.1.0-beta.5.4

- Add TEMP_GRACE=300, BED_BAND_START=3 and BED_BAND_FINAL=1: linearly narrowing cold-start collection band. Warm-up-only measurements retained separately, never certified as final-band stability.
- Normal thermal excursions wait/recheck instead of aborting, including after grace; MAX still limits the run. Target changes and genuine faults still abort. Native heater protections unchanged.
- Expose actual temperature/band/phase state and retain raw point rows in RAM. Preserve independent histories and two-speed probing.
- 184 offline checks pass; physical beta 5.4 test pending.

# 0.1.0-beta.5.3

- Keep valid readings independently for every soak location; retain invalid point entries explicitly. Recheck all locations and require all to pass together over bounded recent windows with sufficient observations, current valid points and two confirmations.
- Expose per-location evidence; reject old anchors and excessive valid-observation gaps. Use a common observed baseline for saved drift/warp metadata.
- Handle expected MAX without an error popup and skip remaining measurements after expiry. Preserve previous accepted calibration.
- Retain two-touch 2.5/1 mm/s soak speeds and global probe settings unchanged. 173 offline checks; no physical beta 5.3 test.

# 0.1.0-beta.5.2

- Two-touch soak defaults: first PROBE_SPEED=2.5 mm/s, second SECOND_PROBE_SPEED=1 mm/s. Native single-touch sessions with explicit retract and cleanup. Global homing/mesh configuration unchanged.
- Add speed validation, default/override tests, distinct approach-speed checks and unchanged native retract/lift checks. 166 offline checks; physical validation pending.

# 0.1.0-beta.5.1

- Minimal beta 5 patch: permit two touches and default SAMPLES to 2. Both must agree; no MATCHES parameter. Native median of two is midpoint. Preserve all beta 5 continuation/window/error-handling behavior.
- See PATCH_README.md for installation and command. Offline validation only.

# 0.1.0-beta.5

- Use native probe sessions directly for soak measurements, closing them explicitly in finally. Expected sample-spread rejection stays a normal informational message instead of passing through the G-code error dispatcher and generating a popup. Other faults still abort.
- Keep beta 4 continuation/window rules. 160 offline checks pass; no beta 5 physical test.

# 0.1.0-beta.4

- Correct soak calibration's early termination: native sample-spread failures reject a round and continue measurement instead of ending the entire settling experiment. Keep REPEAT and final STABLE at 0.01 mm.
- Mark failed points invalid rather than reading a stale previous probe result. Retain rejected-round timestamps/point validity and reset confirmations. No rejected round may lie inside an accepted observation window.
- Continue to MAX if repeatability never settles. Preserve previous accepted results on timeout. Other probe, thermal, homing and communication faults remain fatal.
- Add regression simulations for large early drift followed by stability, a rejected point with remaining point measurements, clean-window recovery, persistent rejection timeout and nonrecoverable faults.
- 157 offline checks pass. No beta 4 physical printer test performed.

# 0.1.0-beta.3

- Bundle the reviewed AD5X cooling-wipe, heat-soak calibration and mesh-preparation adapter into the Deep Calibration package; no separate Live Z Mesh installation is required.
- Add an internal namespaced mesh helper and DEEP_CALIBRATION_MESH_* status, trace and explicit travel-test commands while keeping capture commands distinct.
- Enable startup integration through the one project cfg. Preserve native START_PRINT/conditional homing, defer native pre-clean and require saved flags that avoid duplicate native leveling/check/prime paths.
- Retain one custom cooling cycle, one credited soak and one FULL/KAMP mesh build. Restore print temperature and counted hot-wipe/probe retractions; avoid cold extrusion.
- Replace retrospective smoothed soak estimates with strict five-point calibration: 90 s interval, unsmoothed 0.01 mm range, full 600 s window/minimum soak, 0.001 mm/min trend, five-touch native median/repeatability checks and two confirmations; MAX 2700 s. Save actual confirmation time, not an inferred earlier settling time.
- Reject legacy/centre-only calibration for AUTO; retain the full verified wait with eligible cleaning-time credit and no warm-start reduction or clipping. Turn heaters off before saving and commit strict validity last. Native failures/timeouts preserve earlier accepted results.
- Replay the supplied unstable 920 s field sequence and verify rejection. Guard temperature drift, print interruption and failed repeatability.
- Reject duplicate input paths/filenames and inconsistent force scales in analysis. Counterbalance repeat offset trials to expose drift and deposited-material-weight confounding.
- Guard old startup conflicts, duplicate preparation, active calibration/capture and invalid soak parameters. Preserve native probe/global-offset behavior; no force-based controller or automatic offset learning.
- Update fresh-install, single-include and slicer instructions, with a separate quick-start guide. Development macro checks require Jinja2; offline analysis remains standard-library-only.
- 151 software checks pass; no physical printer preparation or timing test performed.

# 0.1.0-beta.2

- Rewrite the README as a numbered plain-language operator/coworker guide, with command locations, examples, parameter/configuration tables, troubleshooting and a self-contained browser/print copy.

- Add continuous LIS2DW acquisition and native ADC report observers for the full recording session; no burst/pause cycle.
- Keep a single native acceleration subscription across bounded background binary file rotation. Preserve other consumers and original ADC temperature/safety callbacks.
- Record exposed mapped/scaled XYZ as timestamped float64 batches with native error/overflow fields; retain normalized aggregated ADC reports without extra hardware polls.
- Add explicit Klipper-13 batch / legacy scalar ADC adapters, source-stale/gap checks, queue/file/disk limits, callback timing and final force/ADC drains.
- Preserve overload raw force replies with quality flags instead of silently discarding them; exclude them from calibration fitting.
- Stream post-print acceleration validation, force-interval RMS/peak/shaper-tone features and optional CSV export. Compare vibration-augmented and baseline fits on the same segments and held-out run.
- Default ACCEL=1 ADC=1; allow explicitly disabled-stream comparison runs. Update installer to link both Python modules.
- Preserve probe reference, native motion/flow, homing, wipes, soak and collision protection. No physical timing/print validation performed.

# 0.1.0-beta.1

- Create separate Deep Calibration Development Beta extra for AD5X/zMod.
- Observe each native signed raw H7 reply without taking over serial polling, collision protection or other load-cell observers.
- Record receipt timestamps, native requested motion at that clock, labelled cache fallback, coherent planned mesh diagnostics and commanded Z counts.
- Capture offset changes, fan commands/RPM, print recipe/layers, temperatures, input-shaper settings and native probe reference.
- Preserve raw readings; add causal median/EMA filtering, measured source-rate/Nyquist reporting, software zero validity and explicit transition labels.
- Add bounded asynchronous JSONL recording, incomplete-file detection, per-install printer identity and metadata-only recipe commands.
- Add offline CSV/segment analysis, paired GOOD-reference targets, experimental per-printer/material ridge fits with whole-run holdout, and observed material-offset tables.
- Include one-factor experiment plan and 205/215 mm square STL coupons, both 2 mm thick.
- Preserve -0.25 probe reference and existing startup/wipe/soak/motion/flow behavior. No automatic corrections or physical printer validation in beta 1.
