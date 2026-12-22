"""Auto Trim 3.9.26: fixes from the 3.9.25 audit.

- An interrupted first print (cancelled, Klipper restarted) before the first layers were learned stays a first
  print: the borrowed calibration is no longer saved when the print starts, only when it is learned.
- Material names that would write Auto Trim's own variables (calibration, saved mesh, a nozzle-size suffix) or
  characters that cannot go into a variable name are refused.
- NaN and malformed numbers are refused instead of passing the range checks or becoming 0.
- A mesh calibration that stopped with an error before its soak no longer turns a later standalone soak
  calibration into a mesh calibration with SAVE_CONFIG.
- The 5-point check of a saved mesh probes 5 different mesh points even for a small print on a coarse mesh.

Run: python3 -m pytest tests     (needs jinja2, pytest)
"""
import unittest

from test_klipper_detection import MACROS, Raised
from test_nozzle import auto_trim, learn, offset
from test_start_print_mesh import state_for


def run(name, variables=None, params=None, overrides=None, state=None):
    state = state or state_for(overrides=overrides)
    state['save_variables'] = {'variables': dict(variables or {})}
    template, own = MACROS[name]
    own = dict(own, **(overrides or {}).get(name, {}))
    def fail(msg):
        raise Raised(msg)
    return template.render(dict(own, printer=state, params=params or {}, action_raise_error=fail))


class InterruptedFirstPrintTests(unittest.TestCase):
    """The audit's case: new 0.6 nozzle, 0.4 calibration 0.05, PETG trim 0.03, babystep -0.02."""
    V = {'trim_calibration': 0.05, 'trim_petg': 0.03}

    def test_start_saves_nothing(self):
        out = auto_trim(self.V, nozzle=0.6, material='PETG')
        self.assertEqual(offset(out), 0.08)
        self.assertNotIn('SAVE_VARIABLE', out)

    def test_retry_after_an_interruption_is_still_a_first_print(self):
        # the interrupted print saved nothing, so the retry starts exactly like the first attempt
        self.assertIn('first_run VALUE=True', auto_trim(self.V, nozzle=0.6, material='PETG'))

    def test_first_print_correction_goes_to_the_calibration(self):
        out = learn(self.V, 0.6, '_n060', material='PETG', applied=0.08, now=0.06, first_run=True)
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_calibration_n060 VALUE=0.03', out)
        self.assertNotIn('trim_petg', out)

    def test_first_print_without_babysteps_saves_the_calibration(self):
        out = learn(self.V, 0.6, '_n060', material='PETG', applied=0.08, now=0.08, first_run=True)
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_calibration_n060 VALUE=0.05', out)
        out = learn({'trim_calibration_n060': 0.02}, 0.6, '_n060', applied=0.02, now=0.02)
        self.assertNotIn('SAVE_VARIABLE', out)


class MaterialNameTests(unittest.TestCase):

    def test_reserved_and_bad_names_stop(self):
        for bad in ('CALIBRATION', 'calibration_n060', 'SAVED_MESH', 'PLA_N060', 'PLA=1', 'PLA]', 'PLA:X', ''):
            with self.subTest(bad=bad), self.assertRaises(Raised):
                auto_trim({'trim_calibration': 0.0}, material=bad)

    def test_ordinary_names_work(self):
        for good in ('PLA', 'PETG', 'PLA-CF', 'PA6-CF', 'PLA+', 'Silk PLA', 'TPU 95A'):
            with self.subTest(good=good):
                auto_trim({'trim_calibration': 0.0}, material=good)

    def test_set_refuses_them_too(self):
        for bad in ('calibration_n060', 'PLA_N060', 'PLA=1'):
            with self.subTest(bad=bad), self.assertRaises(Raised):
                run('AUTO_TRIM_SET', params={'MATERIAL': bad, 'TRIM': '0.01'})


class NumberTests(unittest.TestCase):

    def test_set_refuses_nan_and_text(self):
        for params in ({'CALIBRATION': 'nan'}, {'CALIBRATION': 'abc'}, {'CALIBRATION': '5'},
                       {'MATERIAL': 'PETG', 'TRIM': 'nan'}, {'MATERIAL': 'PETG', 'TRIM': 'x'},
                       {'CALIBRATION': '0.01', 'NOZZLE': 'nan'}):
            with self.subTest(params=params), self.assertRaises(Raised):
                run('AUTO_TRIM_SET', params=params)

    def test_set_still_works(self):
        self.assertIn('VALUE=-0.02', run('AUTO_TRIM_SET', params={'CALIBRATION': '-0.02'}))

    def test_prepare_refuses_a_nan_nozzle(self):
        from test_start_print_mesh import NEW_START, prepare
        with self.assertRaises(Raised):
            prepare(NEW_START, params={'NOZZLE': 'nan'})


class SoakAfterFailedMeshCalibrationTests(unittest.TestCase):

    def test_standalone_soak_clears_the_mesh_calibration(self):
        state = state_for()
        state['heater_bed'] = {'temperature': 25.0}
        out = run('AUTO_TRIM_SOAK_CALIBRATE', params={'BED': '60'}, state=state)
        self.assertIn('MACRO=AUTO_TRIM_MESH_CALIBRATE VARIABLE=active VALUE=False', out)
        out = run('AUTO_TRIM_SOAK_CALIBRATE', params={'BED': '60', 'COMBO': '1'}, state=state)
        self.assertNotIn('MESH_CALIBRATE VARIABLE=active', out)

    def test_mesh_calibration_starts_its_soak_as_combo(self):
        state = state_for()
        state['heater_bed'] = {'temperature': 25.0}
        state['gcode_macro AUTO_TRIM_MESH_CALIBRATE'] = dict(MACROS['AUTO_TRIM_MESH_CALIBRATE'][1], active=True)
        out = run('AUTO_TRIM_MESH_CALIBRATE', params={'BED': '60'}, state=state)
        self.assertIn('COMBO=1', out)


class SavedMeshCheckTests(unittest.TestCase):

    def test_small_print_on_a_coarse_mesh_gets_five_points(self):
        state = state_for()
        state['bed_mesh'] = {'profile_name': 'auto', 'mesh_min': [5.0, 5.0], 'mesh_max': [210.0, 210.0],
                             'probed_matrix': [[0.0] * 5 for _ in range(5)]}
        state['exclude_object'] = {'objects': [{'name': 'c', 'polygon': [[100, 100], [110, 100], [110, 110], [100, 110]]}]}
        out = run('_AUTO_TRIM_CHECK', params={'MODE': 'PRINT'}, state=state)
        self.assertIn('checking 5 points', out)
        probes = [l for l in out.splitlines() if l.strip().startswith('_AUTO_TRIM_CHECK_POINT')]
        self.assertEqual(len(set(probes)), 5)


if __name__ == '__main__':
    unittest.main()
