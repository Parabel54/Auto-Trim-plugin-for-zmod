# Tools

## `patch_zmod_tenz_poll.py`: faster load cell readings (about 6 per second instead of 3)

zMod's load cell driver reads about 3.3 times a second. Deep Calibration's recordings are much more detailed at
about 6 per second, which this patch allows (`poll_pause: 0.05` in `deep_calibration.cfg`). Without it, Deep
Calibration works but says so at the start of every recording ("the load cell poll patch is not installed").

Checked against zMod 1.7.7's `zmod_tenz.py` (identical to the 1.7.5 and 1.7.6 driver; `tests/test_poll_patch.py`).

Install (once per printer, again after every zMod update, which restores the original driver):

1. Copy `patch_zmod_tenz_poll.py` to `mod_data`.
2. Over SSH, run it with Klipper's own Python (the AD5X has no `python3` on the path), on one line:
   ```sh
   LD_LIBRARY_PATH=/usr/prog/libffi-3.4.4/lib:/usr/prog/openssl-1.0.2d/lib:/usr/prog/Python-3.8.2/lib /usr/prog/Python-3.8.2/bin/python3 /usr/data/config/mod_data/patch_zmod_tenz_poll.py
   ```
3. **Reboot the printer** (`RESTART` does not reload Python files).

It changes nothing if the driver is not the zMod code it expects. `--restore` puts the original back (it keeps
a backup next to the driver). Before updating zMod, run it with `--restore`; after the update, apply it again.
