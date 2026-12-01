# Klipper 14 reference files

The files Deep Calibration, its approach module and the shape mesh depend on, copied from zMod's Klipper 14
(`ghzserg/zmod_klipper` at commit `7869136`, 30 November 2026, the Klipper zMod 1.7.7 ships), GPL-3.0 like
Klipper. The Klipper 13 versions they were first reviewed against are in `reference/`.

Differences from the Klipper 13 files (lines changed): `probe.py` 13 (a `nozzle_probe` flag for tap probes),
`bed_mesh.py` 4 (`_verify_algorithm` always runs; `_sample_direct` copies its matrix), `gcode_move.py` 6 (its
homing listener moved to `homing:home_axes`), `motion_report.py` 7 (velocity is 0 outside a move), `mcu.py` 40
(restart and error handling, `kconfig`); `input_shaper`, `lis2dw`, `bulk_sensor`, `query_adc`, `fan` and zMod's
`zmod_tenz.py` are identical. Upstream Klipper v0.14.0's `probe.py` differs from this one by 3 lines.
`tests/test_klipper14_contract.py` checks every name Deep Calibration uses against both sets.
