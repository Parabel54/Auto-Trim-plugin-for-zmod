"""Auto Trim for Forge-X 1.6.1: the fixes of Auto Trim for zMod 3.9.26 that apply here.

- A first print that is cancelled or interrupted before its first layers are learned stays a first print: the
  borrowed calibration is no longer saved when the print starts, only when it is learned.
- Material names that would write Auto Trim's own variables, or cannot go into a variable name, are refused.
- NaN and malformed numbers are refused instead of passing the range checks or becoming 0.
- A mesh calibration that stopped with an error no longer blocks every print until Klipper restarts, and no longer
  turns a later soak calibration into a mesh calibration with SAVE_CONFIG.
- The 5-point check of a saved mesh probes 5 different mesh points even for a small print on a coarse mesh.

Printer plays whole prints: it runs the G-code each macro produces (nested macros, saved variables, macro
variables, delayed G-code and the live Z offset). The print start is AUTO_TRIM itself, without the heating and
probing around it.

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import ast
import shlex
import unittest

from test_forgex_macros import CP, MACROS, Raised, prepare, render, state_for

WATCH = CP.get('delayed_gcode _AUTO_TRIM_WATCH', 'gcode')


def idle(**kw):
    state = state_for(**kw)
    state['heater_bed'] = {'temperature': 20.0, 'target': 0.0}
    state['print_stats']['state'] = 'standby'
    return state


class Printer:

    def __init__(self, saved=None):
        self.saved = dict(saved or {})
        self.live, self.state, self.layer, self.timer = 0.0, 'standby', None, 0.0
        self.own = {n: dict(v) for n, (_, v) in MACROS.items()}
        self.console = []

    def run(self, script):
        for line in script.splitlines():
            if line.strip():
                self.command(line.strip())

    def command(self, line):
        name, *rest = shlex.split(line)
        p = dict(x.split('=', 1) for x in rest if '=' in x)
        if name in MACROS:
            state = state_for(variables=self.saved)
            state.update({'gcode_macro ' + n: v for n, v in self.own.items()})
            state['gcode_move'] = {'homing_origin': {'z': self.live}, 'gcode_position': {'z': 0.2}}
            state['print_stats'] = {'state': self.state, 'info': {'current_layer': self.layer}}

            def fail(msg):
                raise Raised(msg)
            self.run(MACROS[name][0].render(dict(self.own[name], printer=state, params=p, action_raise_error=fail)))
        elif name == 'SAVE_VARIABLE':
            self.saved[p['VARIABLE']] = ast.literal_eval(p['VALUE'])
        elif name == 'SET_GCODE_VARIABLE':
            assert p['VARIABLE'] in self.own[p['MACRO']], line
            self.own[p['MACRO']][p['VARIABLE']] = ast.literal_eval(p['VALUE'])
        elif name == 'UPDATE_DELAYED_GCODE':
            self.timer = float(p['DURATION'])
        elif name == 'SET_GCODE_OFFSET':
            self.live = round(float(p['Z']) if 'Z' in p else self.live + float(p['Z_ADJUST']), 6)
        elif name == 'RESPOND':
            self.console.append(p.get('MSG', ''))

    def wait(self):
        if self.timer > 0:
            self.timer = 0.0
            self.run(WATCH)

    def start(self, material, nozzle=0.4):
        self.state, self.layer = 'printing', None
        self.own['AUTO_TRIM']['nozzle'] = nozzle        # as AUTO_TRIM_PREPARE does
        self.command('AUTO_TRIM MATERIAL=' + material)
        self.own['AUTO_TRIM']['prepared'] = True
        self.timer, self.layer = 5.0, 1
        self.wait()

    def babystep(self, step):
        self.command('SET_GCODE_OFFSET Z_ADJUST=%s MOVE=1' % step)
        self.wait()

    def reach_layer(self, layer):
        self.layer = layer
        self.wait()

    def finish(self):
        self.command('AUTO_TRIM_LEARN')
        self.state = 'complete'
        self.wait()

    def cancel(self):
        self.state = 'cancelled'
        self.wait()


class FirstPrintTests(unittest.TestCase):

    def test_cancelled_first_print_stays_the_first_print(self):
        p = Printer({'trim_calibration': 0.05, 'trim_petg': 0.03})
        p.start('PETG', nozzle=0.6)
        self.assertAlmostEqual(p.live, 0.08)
        p.babystep(-0.02)
        p.cancel()
        self.assertEqual(p.saved, {'trim_calibration': 0.05, 'trim_petg': 0.03})
        self.assertEqual(p.live, 0)
        p.start('PETG', nozzle=0.6)
        p.babystep(-0.02)
        p.reach_layer(3)
        p.finish()
        # into the 0.6 nozzle's calibration, not PETG's trim
        self.assertAlmostEqual(p.saved['trim_calibration_n060'], 0.03)
        self.assertNotIn('trim_petg_n060', p.saved)
        self.assertEqual(p.saved['trim_petg'], 0.03)
        # from now on PETG's babysteps are PETG's
        p.start('PETG', nozzle=0.6)
        p.babystep(0.01)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['trim_petg_n060'], 0.04)
        self.assertAlmostEqual(p.saved['trim_calibration_n060'], 0.03)

    def test_fresh_install(self):
        p = Printer()
        p.start('PETG')
        self.assertAlmostEqual(p.live, 0.075)       # default_calibration 0.05 + PETG's starting trim
        p.cancel()
        self.assertEqual(p.saved, {})
        p.start('PETG')
        p.reach_layer(3)                            # no babysteps: the starting value was right
        p.finish()
        self.assertEqual(p.saved, {'trim_calibration': 0.05})
        self.assertEqual(p.live, 0)

    def test_later_babysteps_are_not_learned(self):
        p = Printer({'trim_calibration': 0.05})
        p.start('PLA')
        p.babystep(-0.01)
        p.reach_layer(3)
        p.babystep(0.05)
        p.finish()
        self.assertAlmostEqual(p.saved['trim_calibration'], 0.04)
        self.assertIn('not learned', p.console[-2])


class MaterialNameTests(unittest.TestCase):

    def test_reserved_and_bad_names_stop(self):
        for bad in ('CALIBRATION', 'calibration_n060', 'SAVED_MESH', 'PLA_N060', 'PLA=1', 'PLA]', 'PLA:X', '',
                    '{filament_type[initial_extruder]}'):
            with self.subTest(bad=bad), self.assertRaises(Raised) as e:
                render('AUTO_TRIM', state_for(), {'MATERIAL': bad})
            self.assertIn('is not a filament type Auto Trim can use', str(e.exception))

    def test_ordinary_names_work(self):
        for good in ('PLA', 'PETG', 'PLA-CF', 'PA6-CF', 'PLA+', 'TPU_95A'):
            with self.subTest(good=good):
                self.assertIn('SET_GCODE_OFFSET', render('AUTO_TRIM', state_for(), {'MATERIAL': good}))

    def test_set_refuses_them_too(self):
        for bad in ('calibration', 'calibration_n060', 'SAVED_MESH', 'PLA_N060', 'PLA=1', '', 'PLA'):
            with self.subTest(bad=bad), self.assertRaises(Raised):
                render('AUTO_TRIM_SET', state_for(), {'MATERIAL': bad, 'TRIM': '0.01'})


class NumberTests(unittest.TestCase):

    def test_set_refuses_what_is_not_a_number(self):
        for params in ({'CALIBRATION': 'nan'}, {'CALIBRATION': 'inf'}, {'CALIBRATION': 'abc'}, {'CALIBRATION': '0,05'},
                       {'CALIBRATION': ''}, {'CALIBRATION': '5'}, {'MATERIAL': 'PETG', 'TRIM': 'nan'},
                       {'MATERIAL': 'PETG', 'TRIM': 'x'}, {'MATERIAL': 'PETG', 'TRIM': '1.7'},
                       {'CALIBRATION': '0.01', 'NOZZLE': 'nan'}):
            with self.subTest(params=params), self.assertRaises(Raised):
                render('AUTO_TRIM_SET', state_for(), params)

    def test_set_still_works(self):
        self.assertIn('VARIABLE=trim_calibration VALUE=-0.02', render('AUTO_TRIM_SET', state_for(), {'CALIBRATION': '-0.02'}))
        self.assertIn('VARIABLE=trim_petg VALUE=0.03',
                      render('AUTO_TRIM_SET', state_for(), {'MATERIAL': 'PETG', 'TRIM': '0.03'}))

    def test_prepare_refuses_a_nan_nozzle(self):
        for bad in ('nan', 'inf', '-inf'):
            with self.subTest(bad=bad), self.assertRaises(Raised):
                prepare({'NOZZLE': bad})


class FailedMeshCalibrationTests(unittest.TestCase):
    """AUTO_TRIM_MESH_CALIBRATE stopped with an error in the nozzle clean: its mark is still set."""
    LEFT = {'AUTO_TRIM_MESH_CALIBRATE': {'active': True}}

    def test_prints_are_not_blocked(self):
        self.assertIn('ready to print', prepare(overrides=self.LEFT))

    def test_it_can_be_started_again(self):
        state = idle(overrides=self.LEFT)
        template, own = MACROS['AUTO_TRIM_MESH_CALIBRATE']

        def fail(msg):
            raise Raised(msg)
        out = template.render(dict(own, active=True, printer=state, params={'BED': '60'}, action_raise_error=fail))
        self.assertIn('AUTO_TRIM_SOAK_CALIBRATE BED=60 POINTS=5 COMBO=1', out)

    def test_a_soak_calibration_alone_stays_one(self):
        out = render('AUTO_TRIM_SOAK_CALIBRATE', idle(overrides=self.LEFT), {'BED': '60'})
        self.assertIn('MACRO=AUTO_TRIM_MESH_CALIBRATE VARIABLE=active VALUE=False', out)
        out = render('AUTO_TRIM_SOAK_CALIBRATE', idle(overrides=self.LEFT), {'BED': '60', 'COMBO': '1'})
        self.assertNotIn('MESH_CALIBRATE VARIABLE=active', out)

    def test_a_running_calibration_still_blocks_both(self):
        running = {'AUTO_TRIM_SOAK_CALIBRATE': {'running': True}}
        with self.assertRaises(Raised):
            prepare(overrides=running)
        with self.assertRaises(Raised):
            render('AUTO_TRIM_MESH_CALIBRATE', idle(overrides=running), {'BED': '60'})


class SavedMeshCheckTests(unittest.TestCase):

    def probes(self, part, points):
        state = state_for(objects=[{'name': 'c', 'polygon': part}])
        state['bed_mesh'] = {'profile_name': 'auto', 'mesh_min': [-105.0, -105.0], 'mesh_max': [105.0, 105.0],
                             'probed_matrix': [[0.0] * points for _ in range(points)]}
        out = render('_AUTO_TRIM_CHECK', state, {'MODE': 'PRINT'})
        return [l.strip() for l in out.splitlines() if l.strip().startswith('_AUTO_TRIM_CHECK_POINT')]

    def test_five_different_points(self):
        for part in ([[-5, -5], [5, -5], [5, 5], [-5, 5]], [[90, 90], [100, 90], [100, 100], [90, 100]],
                     [[-90, -90], [90, -90], [90, 90], [-90, 90]]):
            for points in (3, 5, 9):
                with self.subTest(part=part, points=points):
                    self.assertEqual(len(set(self.probes(part, points))), 5)


if __name__ == '__main__':
    unittest.main()
