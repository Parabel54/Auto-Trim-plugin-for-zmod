"""Auto Trim: nozzle sizes.

Each nozzle size keeps its own calibration, trims and learned drifts (the 0.4 mm nozzle under the plain names,
others with _n<hundredths> added, e.g. trim_calibration_n060). A size without its own values starts from the
0.4 nozzle's. Purge amounts scale with nozzle / 0.4.

Run: python3 -m pytest tests     (needs jinja2, pytest)
"""
import re
import unittest

from test_klipper_detection import MACROS, Raised
from test_start_print_mesh import NEW_START, prepare, state_for


def auto_trim(variables, nozzle=0.4, material='PLA', overrides=None):
    state = state_for(overrides=dict({'AUTO_TRIM': {'nozzle': nozzle}}, **(overrides or {})))
    state['save_variables'] = {'variables': dict(variables)}
    template, own = MACROS['AUTO_TRIM']
    own = dict(own, nozzle=nozzle)
    def fail(msg):
        raise Raised(msg)
    return template.render(dict(own, printer=state, params={'MATERIAL': material}, action_raise_error=fail))


def learn(variables, nozzle, key, material='PLA', applied=0.05, now=0.03, first_run=False):
    state = state_for(overrides={'AUTO_TRIM': dict(nozzle=nozzle, nozzle_key=key, material=material.lower(),
                                                    applied=applied, first_run=first_run, learned=False)})
    state['save_variables'] = {'variables': dict(variables)}
    state['gcode_move'] = {'homing_origin': {'z': now}}
    template, own = MACROS['_AUTO_TRIM_LEARN_NOW']
    return template.render(dict(own, printer=state, params={}, action_raise_error=None))


def offset(out):
    return float(re.search(r'SET_GCODE_OFFSET Z=([-\d.]+)', out).group(1))


class OffsetTests(unittest.TestCase):

    def test_04_uses_the_plain_names(self):
        out = auto_trim({'trim_calibration': 0.05, 'trim_petg': 0.03}, material='PETG')
        self.assertEqual(offset(out), 0.08)
        self.assertIn("nozzle_key VALUE='\"\"'", out)
        self.assertNotIn('mm nozzle', out)

    def test_new_size_starts_from_the_04_values(self):
        out = auto_trim({'trim_calibration': 0.05, 'trim_petg': 0.03}, nozzle=0.6, material='PETG')
        self.assertEqual(offset(out), 0.08)
        self.assertIn('from the 0.4 nozzle', out)
        # 3.9.26: nothing saved before learning, so an interrupted first print stays a first print
        self.assertNotIn('SAVE_VARIABLE', out)
        self.assertIn('VARIABLE=first_run VALUE=True', out)
        self.assertIn('PETG (0.6 mm nozzle) offset', out)

    def test_size_with_its_own_values(self):
        v = {'trim_calibration': 0.05, 'trim_calibration_n060': -0.02, 'trim_petg': 0.03, 'trim_petg_n060': 0.04}
        self.assertEqual(offset(auto_trim(v, nozzle=0.6, material='PETG')), 0.02)
        self.assertEqual(offset(auto_trim(v, nozzle=0.4, material='PETG')), 0.08)

    def test_odd_sizes_get_their_own_key(self):
        self.assertIn('VALUE=\'"_n025"\'', auto_trim({'trim_calibration': 0.0}, nozzle=0.25))
        self.assertIn('VALUE=\'"_n080"\'', auto_trim({'trim_calibration': 0.0}, nozzle=0.8))


class LearnTests(unittest.TestCase):

    def test_pla_on_06_goes_to_its_calibration(self):
        out = learn({'trim_calibration': 0.05, 'trim_calibration_n060': 0.05}, 0.6, '_n060')
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_calibration_n060 VALUE=0.03', out)
        self.assertNotIn('VARIABLE=trim_calibration VALUE', out)

    def test_petg_on_06_starts_from_the_04_trim(self):
        out = learn({'trim_calibration': 0.0, 'trim_petg': 0.03}, 0.6, '_n060', material='PETG', applied=0.03, now=0.05)
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_petg_n060 VALUE=0.05', out)

    def test_04_unchanged(self):
        out = learn({'trim_calibration': 0.05}, 0.4, '')
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_calibration VALUE=0.03', out)


class PrepareTests(unittest.TestCase):

    def test_nozzle_from_the_start_line(self):
        out = prepare(NEW_START, params={'NOZZLE': '0.6'})
        self.assertIn('SET_GCODE_VARIABLE MACRO=AUTO_TRIM VARIABLE=nozzle VALUE=0.6', out)
        self.assertIn('preparing (0.6 mm nozzle', out)

    def test_nozzle_from_the_printer_config(self):
        state = state_for(start=NEW_START)
        state['configfile']['settings']['extruder'] = {'nozzle_diameter': 0.8}
        template, own = MACROS['AUTO_TRIM_PREPARE']
        out = template.render(dict(own, printer=state, params={'MATERIAL': 'PLA'}, action_raise_error=None))
        self.assertIn('VARIABLE=nozzle VALUE=0.8', out)

    def test_default_04(self):
        self.assertIn('VARIABLE=nozzle VALUE=0.4', prepare(NEW_START))

    def test_bad_nozzle_stops(self):
        for bad in ('{nozzle_diameter[0]}', '4', '0'):
            with self.subTest(bad=bad), self.assertRaises(Raised):
                prepare(NEW_START, params={'NOZZLE': bad})


class PurgeTests(unittest.TestCase):

    def purge(self, nozzle):
        state = state_for(overrides={'AUTO_TRIM': {'nozzle': nozzle},
                                     '_AUTO_TRIM_PURGE': dict(ok=True, sx=90.0, sy=40.0, ex=120.0, ey=40.0)})
        state['toolhead'] = {'axis_minimum': {'x': 0, 'y': 0}, 'axis_maximum': {'x': 220, 'y': 220}}
        template, own = MACROS['_AUTO_TRIM_PURGE']
        own = dict(own, ok=True, sx=90.0, sy=40.0, ex=120.0, ey=40.0)
        return template.render(dict(own, printer=state, params={}, action_raise_error=None))

    def test_line_scales(self):
        self.assertIn('G1 X120.0 Y40.0 E30.0 ', self.purge(0.4))
        self.assertIn('G1 X120.0 Y40.0 E45.0 ', self.purge(0.6))
        self.assertIn('G1 X120.0 Y40.0 E15.0 ', self.purge(0.2))
        self.assertIn('G1 Z1.2 F600', self.purge(0.6))
        self.assertIn('G1 Z0.4 F600', self.purge(0.2))

    def test_chute_purge_scales(self):
        for nozzle, e in ((0.4, 'E10.0 '), (0.6, 'E15.0 '), (0.25, 'E6.25 ')):
            state = state_for(overrides={'AUTO_TRIM': {'nozzle': nozzle}})
            template, own = MACROS['_AUTO_TRIM_TRASH_CLEAN']
            out = template.render(dict(own, printer=state, params={'EXTRUDER_TEMP': '220', 'BED_TEMP': '60'},
                                       action_raise_error=None))
            self.assertIn('G1 ' + e + 'F400', out)


class CommandTests(unittest.TestCase):

    def run_macro(self, name, variables, params=None):
        state = state_for()
        state['save_variables'] = {'variables': dict(variables)}
        template, own = MACROS[name]
        def fail(msg):
            raise Raised(msg)
        return template.render(dict(own, printer=state, params=params or {}, action_raise_error=fail))

    def test_set_for_a_nozzle(self):
        out = self.run_macro('AUTO_TRIM_SET', {}, {'CALIBRATION': '0.02', 'NOZZLE': '0.6'})
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_calibration_n060 VALUE=0.02', out)
        out = self.run_macro('AUTO_TRIM_SET', {}, {'MATERIAL': 'PETG', 'TRIM': '0.03'})
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_petg VALUE=0.03', out)

    def test_status_per_nozzle(self):
        v = {'trim_calibration': 0.05, 'trim_petg': 0.03, 'trim_calibration_n060': -0.02, 'trim_petg_n060': 0.04,
             'drift_petg_n060': 0.01, 'trim_saved_mesh': 'pei'}
        out = self.run_macro('AUTO_TRIM_STATUS', v)
        self.assertIn('0.4 mm nozzle: calibration=0.05', out)
        self.assertIn('0.6 mm nozzle: calibration=-0.02', out)
        self.assertIn('PETG: 0.04 (learned)', out)
        self.assertIn('learned drift PETG: 0.01', out)
        self.assertNotIn('N060', out)
        self.assertNotIn('SAVED_MESH', out)


if __name__ == '__main__':
    unittest.main()
