"""Auto Trim 3.9.29: how much is purged into the AD5X's trash chute (trash_purge, TRASH_PURGE=).

Run: python3 -m pytest tests     (needs jinja2, pytest)
"""
import re
import unittest

from test_klipper_detection import Raised
from test_start_print_mesh import NEW_START, prepare, render, state_for

TEMPS = {'EXTRUDER_TEMP': '240', 'BED_TEMP': '70'}


def clean_call(params=None, setting=None):
    """The _AUTO_TRIM_TRASH_CLEAN line of AUTO_TRIM_PREPARE, as a dict of its options."""
    overrides = {'AUTO_TRIM_PREPARE': {'trash_purge': setting}} if setting is not None else None
    # AUTO_TRIM_PREPARE reads its own variables directly, not through printer[...]
    from test_klipper_detection import MACROS
    template, own = MACROS['AUTO_TRIM_PREPARE']
    saved = dict(own)
    try:
        if setting is not None:
            own['trash_purge'] = setting
        out = prepare(NEW_START, params=params, overrides=overrides)
    finally:
        own.clear()
        own.update(saved)
    line = next(l for l in out.splitlines() if l.strip().startswith('_AUTO_TRIM_TRASH_CLEAN'))
    return dict(p.split('=') for p in line.split()[1:])


def extruded(nozzle=0.4, setting=10.0, **params):
    """Every extrusion of the nozzle clean, with its speed."""
    st = state_for(overrides={'AUTO_TRIM': {'nozzle': nozzle}, 'AUTO_TRIM_PREPARE': {'trash_purge': setting}})
    return re.findall(r'^\s*G1 E(\S+) F(\d+)', render('_AUTO_TRIM_TRASH_CLEAN', st, dict(TEMPS, **params)), re.M)


class StartLineTests(unittest.TestCase):

    def test_default_is_the_10_mm_of_older_versions(self):
        self.assertEqual(float(clean_call()['PURGE']), 10)

    def test_setting_and_option(self):
        self.assertEqual(float(clean_call(setting=40)['PURGE']), 40)
        self.assertEqual(float(clean_call({'TRASH_PURGE': '40'})['PURGE']), 40)
        self.assertEqual(float(clean_call({'TRASH_PURGE': '25.5'}, setting=40)['PURGE']), 25.5)   # the option wins
        self.assertEqual(float(clean_call({'TRASH_PURGE': '0'}, setting=40)['PURGE']), 0)

    def test_the_purge_line_options_do_not_change_it(self):
        self.assertEqual(float(clean_call({'PURGE': '0'})['PURGE']), 10)

    def test_limits(self):
        for good in ('0', '200'):
            clean_call({'TRASH_PURGE': good})
        for bad in ('-1', '200.1', '40mm', '', 'nan', 'inf', '{purge}'):
            with self.subTest(bad=bad), self.assertRaises(Raised) as stop:
                clean_call({'TRASH_PURGE': bad})
            self.assertIn('trash_purge must be 0 to 200 mm', str(stop.exception))
        with self.assertRaises(Raised):
            clean_call(setting=-5)

    def test_stops_before_anything_moves(self):
        """The check comes before the first command that heats, moves or clears."""
        out = prepare(NEW_START, params={'TRASH_PURGE': '40'})
        self.assertLess(out.index('AUTO TRIM: preparing'), out.index('_AUTO_TRIM_TRASH_CLEAN'))
        with self.assertRaises(Raised):
            prepare(NEW_START, params={'TRASH_PURGE': '500'})


class CleanTests(unittest.TestCase):

    def test_amount_scales_with_the_nozzle(self):
        for nozzle, want in ((0.4, 40), (0.6, 60), (0.25, 25), (0.8, 80)):
            moves = extruded(nozzle, PURGE='40')
            self.assertEqual([float(moves[0][0]), moves[0][1]], [want, '400'])

    def test_only_the_purge_changes(self):
        """The 3 mm retraction after it, and what the reheat pushes back, stay the same."""
        for amount in ('10', '40', '200'):
            self.assertEqual(extruded(PURGE=amount)[1:], [('-3', '1000')])
        st = state_for()
        tail = [re.sub(r'purge \S+ mm|E\d\S*', '', render('_AUTO_TRIM_TRASH_CLEAN', st, dict(TEMPS, PURGE=a))) for a in ('10', '40')]
        self.assertEqual(tail[0], tail[1])

    def test_no_purge(self):
        self.assertEqual(extruded(PURGE='0'), [('-3', '1000')])

    def test_mesh_calibration_uses_the_setting(self):
        """AUTO_TRIM_MESH_CALIBRATE calls the clean without PURGE=: the setting, kept within the limits."""
        self.assertEqual(float(extruded(setting=40)[0][0]), 40)
        self.assertEqual(float(extruded(setting='40')[0][0]), 40)
        self.assertEqual(float(extruded(setting=900)[0][0]), 200)
        self.assertEqual(extruded(setting=-5), [('-3', '1000')])

    def test_the_console_shows_the_amount(self):
        out = render('_AUTO_TRIM_TRASH_CLEAN', state_for(), dict(TEMPS, PURGE='40'))
        self.assertIn('nozzle clean at the trash chute: purge 40.0 mm and wipe at 240 C', out)


if __name__ == '__main__':
    unittest.main()
