"""Auto Trim for Kiln OS: whole prints, played through the plugin's macros.

A small stand-in for the printer runs the G-code each macro produces: nested macros, saved variables, macro
variables, delayed G-code and the live Z offset. Kiln's own part follows Kiln OS v1.3.1 (klipper/ad5x/ad5x.cfg):
PRINT_START applies the saved zoffset (plus the centre drift of Z mode auto), a babystep during a print moves
the live and the saved offset by the step, and PRINT_END and CANCEL_PRINT put the live offset back to the saved
one. With KILN_OS=<a clone of the kiln-os repository> in the environment, Kiln's own offset macros are run
instead of that copy.

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import ast
import configparser
import os
import re
import shlex
import unittest

from test_kiln_macros import CP, ENV, MACROS, Raised, state_for

DELAYED = {sec.split(None, 1)[1]: CP.get(sec, 'gcode') for sec in CP.sections() if sec.startswith('delayed_gcode ')}
KILN_MACROS = {}
if os.environ.get('KILN_OS'):
    with open(os.path.join(os.environ['KILN_OS'], 'klipper/ad5x/ad5x.cfg')) as f:
        text = '\n'.join(line.split('#')[0] for line in f.read().split('\n'))    # as Klipper reads a config
    kiln = configparser.RawConfigParser(strict=False, interpolation=None)
    kiln.optionxform = str
    kiln.read_string(text)
    for name in ('SET_GCODE_OFFSET', '_APPLY_Z_OFFSET', '_RESTORE_Z_OFFSET', '_CHECK_Z_APPLY'):
        sec = 'gcode_macro ' + name
        KILN_MACROS[name] = (ENV.from_string(kiln.get(sec, 'gcode')),
                             {k[9:]: ast.literal_eval(v) for k, v in kiln.items(sec) if k.startswith('variable_')})


class Printer:
    """One printer: what it has saved, its live Z offset, and the state of the print."""

    def __init__(self, saved=None, drift=0.0, mode='mesh'):
        self.saved, self.drift, self.mode, self.loaded = dict(saved or {}), drift, mode, ''
        self.live, self.state, self.layer, self.z = 0.0, 'standby', None, 0.2
        self.own = {n: dict(v) for n, (_, v) in list(MACROS.items()) + list(KILN_MACROS.items())}
        self.timers, self.console, self.mesh, self.meshed = {}, [], [[0.0, 0.1], [0.1, 0.2]], -1.0
        self.bed, self.meshes = 60.0, {}

    def status(self):
        s = state_for(self.saved, printing=self.state, mesh_done=self.meshed, mode=self.mode)
        s.update({'gcode_macro ' + n: v for n, v in self.own.items()})
        s['gcode_move'] = {'homing_origin': {'z': self.live}, 'gcode_position': {'z': self.z}}
        s['print_stats']['info'] = {'current_layer': self.layer}
        s['bed_mesh']['probed_matrix'] = self.mesh
        s['bed_mesh']['profiles'].update(self.meshes)
        s['heater_bed'] = {'temperature': self.bed, 'target': self.bed}
        s.pop('ad5x_weight')
        return s

    def run(self, script):
        for line in script.splitlines():
            if line.strip():
                self.command(line.strip())

    def command(self, line):
        name, *rest = shlex.split(line)
        p = dict(x.split('=', 1) for x in rest if '=' in x)
        if name in MACROS or name in KILN_MACROS:
            template, _ = MACROS.get(name) or KILN_MACROS[name]

            def fail(msg):
                raise Raised(msg)
            self.run(template.render(dict(self.own[name], printer=self.status(), params=p,
                                          rawparams=' '.join(rest), action_raise_error=fail)))
        elif name == 'SAVE_VARIABLE':
            assert p['VARIABLE'] == p['VARIABLE'].lower(), line
            self.saved[p['VARIABLE']] = ast.literal_eval(p['VALUE'])
        elif name == 'SET_GCODE_VARIABLE':
            assert p['VARIABLE'] in self.own[p['MACRO']], line
            self.own[p['MACRO']][p['VARIABLE']] = ast.literal_eval(p['VALUE'])
        elif name == 'UPDATE_DELAYED_GCODE':
            self.timers[p['ID']] = float(p['DURATION'])
        elif name == '_SET_GCODE_OFFSET':
            self.live = round(float(p['Z']) if 'Z' in p else self.live + float(p['Z_ADJUST']), 6)
        elif name == 'SET_GCODE_OFFSET':
            if 'Z' in p:        # while idle: set and saved
                assert self.state not in ('printing', 'paused'), line
                self.live, self.saved['zoffset'] = float(p['Z']), {'z': round(float(p['Z']), 4)}
                return
            # a babystep during a print: the saved offset moves by the step too
            step = float(p['Z_ADJUST'])
            self.live = round(self.live + step, 6)
            self.saved['zoffset'] = {'z': round(self.saved['zoffset']['z'] + step, 4)}
        elif name == 'BED_MESH_PROFILE':
            self.loaded = p['LOAD']
        elif name == 'RESPOND':
            self.console.append(p.get('MSG', ''))

    # -- Kiln's part ------------------------------------------------------------------------------------------
    def apply_saved_offset(self):
        if KILN_MACROS:
            return self.command('_APPLY_Z_OFFSET DRIFT=%s' % self.drift)
        self.live = round(self.saved['zoffset']['z'] + self.drift, 6)

    def restore_saved_offset(self):
        if KILN_MACROS:
            return self.command('_RESTORE_Z_OFFSET')
        self.live = self.saved['zoffset']['z']

    # -- the print --------------------------------------------------------------------------------------------
    def wait(self):
        """The time for one check of the watcher."""
        if self.timers.get('_AUTO_TRIM_WATCH', 0) > 0:
            self.timers['_AUTO_TRIM_WATCH'] = 0
            self.run(ENV.from_string(DELAYED['_AUTO_TRIM_WATCH']).render())

    def start(self, material, nozzle=0.4, cancel_in_start=False, mesh=''):
        self.state, self.layer = 'printing', None
        self.command('AUTO_TRIM MATERIAL=%s NOZZLE=%s%s' % (material, nozzle, ' MESH=' + mesh if mesh else ''))
        self.wait()
        if cancel_in_start:
            return self.cancel()
        self.loaded = 'default'         # PRINT_START
        self.apply_saved_offset()
        self.wait()                     # it may run before the next line of the file
        self.command('AUTO_TRIM_FIRST_LAYER')
        self.layer = 1
        self.wait()

    def babystep(self, step):
        self.command('SET_GCODE_OFFSET Z_ADJUST=%s MOVE=1' % step)
        self.wait()

    def reach_layer(self, layer):
        self.layer = layer
        self.wait()

    def finish(self):
        self.command('AUTO_TRIM_LEARN')
        self.restore_saved_offset()     # PRINT_END
        self.state = 'complete'
        self.wait()

    def cancel(self, state='cancelled'):
        self.state = state
        self.restore_saved_offset()     # CANCEL_PRINT
        self.wait()

    @property
    def kiln(self):
        return self.saved['zoffset']['z']


class FirstPrint(unittest.TestCase):
    """The babysteps of the first print go to the calibration, whatever the filament."""

    def test_petg_first_print(self):
        p = Printer({'zoffset': {'z': -0.05}})
        p.start('PETG')
        self.assertAlmostEqual(p.live, -0.025)              # Kiln's offset + PETG's starting trim
        p.babystep(-0.02)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.07)
        self.assertNotIn('auto_trim_petg', p.saved)
        self.assertEqual(p.saved['auto_trim_calibration_first'], 0)
        self.assertAlmostEqual(p.kiln, -0.07)               # back to the calibration
        self.assertAlmostEqual(p.live, -0.07)

    def test_cancelled_on_the_first_layer_then_printed_again(self):
        p = Printer({'zoffset': {'z': -0.05}})
        p.start('PETG')
        p.babystep(-0.02)
        p.cancel()
        self.assertAlmostEqual(p.kiln, -0.05)
        self.assertAlmostEqual(p.live, -0.05)
        self.assertEqual(p.saved['auto_trim_calibration_first'], 1)
        # the second try is still the first print
        p.start('PETG')
        self.assertIn('not learned yet', '\n'.join(p.console))
        self.assertAlmostEqual(p.live, -0.025)
        p.babystep(-0.02)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.07)
        self.assertNotIn('auto_trim_petg', p.saved)
        # from now on PETG's babysteps are PETG's
        p.start('PETG')
        p.babystep(0.01)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.07)
        self.assertAlmostEqual(p.saved['auto_trim_petg'], 0.035)

    def test_interrupted_then_printed_again(self):
        # a power cut: nothing ran after it, so the Kiln offset is still that print's
        p = Printer({'zoffset': {'z': -0.05}})
        p.start('PETG')
        p.babystep(-0.02)
        self.assertAlmostEqual(p.kiln, -0.045)
        p = Printer(p.saved)
        p.start('PETG')
        self.assertAlmostEqual(p.live, -0.025)
        self.assertIn('starting value, not learned yet', '\n'.join(p.console))
        p.babystep(-0.02)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.07)

    def test_kiln_offset_set_anew_after_a_failed_first_print(self):
        for ending in ('cancelled in PRINT_START', 'cancelled on the first layer'):
            with self.subTest(ending=ending):
                p = Printer({'zoffset': {'z': -0.05}})
                p.start('PETG', cancel_in_start='PRINT_START' in ending)
                if p.state == 'printing':
                    p.cancel()
                p.saved['zoffset'] = {'z': -0.15}           # the screen's Z offset calibration
                p.start('PETG')
                self.assertAlmostEqual(p.live, -0.125)
                p.reach_layer(3)
                p.finish()
                self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.15)
                self.assertEqual(p.saved['auto_trim_calibration_first'], 0)

    def test_learned_without_babysteps(self):
        p = Printer({'zoffset': {'z': 0.03}})
        p.start('PLA')
        p.reach_layer(3)
        p.finish()
        self.assertEqual((p.saved['auto_trim_calibration'], p.saved['auto_trim_calibration_first']), (0.03, 0))
        p.start('PETG')
        p.babystep(0.01)
        p.reach_layer(3)
        self.assertAlmostEqual(p.saved['auto_trim_petg'], 0.035)

    def test_new_nozzle_size(self):
        p = Printer({'auto_trim_calibration': 0.02, 'auto_trim_petg': 0.03, 'zoffset': {'z': 0.02}})
        p.start('PETG', nozzle=0.6)
        self.assertAlmostEqual(p.live, 0.05)
        p.cancel()
        self.assertEqual(p.saved['auto_trim_calibration_first_n060'], 1)
        # the 0.4 nozzle is corrected in between: the 0.6 one starts from its new value
        p.start('PLA')
        p.babystep(-0.01)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], 0.01)
        p.start('PETG', nozzle=0.6)
        self.assertAlmostEqual(p.live, 0.04)
        p.babystep(-0.02)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration_n060'], -0.01)
        self.assertEqual(p.saved['auto_trim_calibration_first_n060'], 0)
        self.assertNotIn('auto_trim_petg_n060', p.saved)
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], 0.01)


class KilnOffsetSetByTheUser(unittest.TestCase):
    """A Kiln Z offset set since the last print is the new calibration; what a print left behind is not."""

    def printed(self, material='PLA', saved=None, **kw):
        p = Printer(saved or {'auto_trim_calibration': -0.005, 'auto_trim_calibration_first': 0, 'zoffset': {'z': -0.005}})
        self.whole(p, material, **kw)
        return p

    @staticmethod
    def whole(p, material, step=0, **kw):
        p.start(material, **kw)
        if step:
            p.babystep(step)
        p.reach_layer(3)
        p.finish()

    def test_calibrated_in_kiln_between_two_prints(self):
        # a user's console: learned -0.005, Kiln's calibration saved -0.010 and then -0.015, PETG printed at 0.020
        p = self.printed()
        p.command('SET_GCODE_OFFSET Z=-0.01')
        p.command('SET_GCODE_OFFSET Z=-0.015')
        self.assertAlmostEqual(p.kiln, -0.015)
        p.start('PETG')
        self.assertAlmostEqual(p.live, 0.01)
        self.assertIn('calibration -0.015 (the Kiln Z offset you set since the last print) + trim 0.025 = 0.01', '\n'.join(p.console))
        p.babystep(0.01)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.015)
        self.assertAlmostEqual(p.saved['auto_trim_petg'], 0.035)        # PETG's babysteps are still PETG's
        self.assertAlmostEqual(p.kiln, -0.015)
        # and nothing moves when nothing is set
        p.console.clear()
        p.start('PETG')
        self.assertIn('calibration -0.015 (saved)', '\n'.join(p.console))
        self.assertAlmostEqual(p.live, 0.02)

    def test_a_cancelled_print_leaves_nothing_to_adopt(self):
        for in_start in (True, False):
            with self.subTest(in_start=in_start):
                p = self.printed()
                p.start('PETG', cancel_in_start=in_start)
                if not in_start:
                    p.babystep(-0.05)
                    p.cancel()
                p.console.clear()
                p.start('PLA')
                self.assertAlmostEqual(p.live, -0.005)
                self.assertIn('calibration -0.005 (saved)', '\n'.join(p.console))

    def test_an_interrupted_print_leaves_nothing_to_adopt(self):
        p = self.printed()
        p.start('PETG')
        p.babystep(-0.05)
        p = Printer(p.saved)            # a power cut: Kiln's offset is still that print's
        self.assertAlmostEqual(p.kiln, -0.03)
        p.start('PETG')
        self.assertAlmostEqual(p.live, 0.02)
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.005)
        p.reach_layer(3)
        p.finish()
        p.saved['zoffset'] = {'z': 0.03}            # and from then on it follows again
        p.start('PLA')
        self.assertAlmostEqual(p.live, 0.03)

    def test_the_first_print_after_the_update_says_so(self):
        p = Printer({'auto_trim_calibration': -0.005, 'zoffset': {'z': -0.015}})
        p.start('PETG')
        self.assertAlmostEqual(p.live, 0.02)
        self.assertIn('AUTO_TRIM_SET CALIBRATION=-0.015', '\n'.join(p.console))
        p.reach_layer(3)
        p.finish()
        p.console.clear()
        p.start('PETG')
        self.assertNotIn('AUTO_TRIM_SET', '\n'.join(p.console))

    def test_a_new_nozzle_size_calibrated_in_kiln(self):
        p = self.printed()
        p.saved['zoffset'] = {'z': 0.06}            # the 0.6 fitted, then Kiln's calibration
        self.whole(p, 'PLA', step=-0.01, nozzle=0.6)
        self.assertAlmostEqual(p.saved['auto_trim_calibration_n060'], 0.05)
        self.assertEqual(p.saved['auto_trim_calibration_first_n060'], 0)
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], -0.005)        # the 0.4's stays
        # swapping back without setting anything uses the 0.4's own
        p.start('PLA')
        self.assertAlmostEqual(p.live, -0.005)

    def test_set_by_hand_wins(self):
        p = self.printed()
        p.state, p.saved['zoffset'] = 'complete', {'z': -0.015}
        p.command('AUTO_TRIM_SET CALIBRATION=-0.03')
        self.assertAlmostEqual(p.kiln, -0.03)       # Kiln's offset follows it
        self.assertAlmostEqual(p.live, -0.03)
        p.start('PLA')
        self.assertAlmostEqual(p.live, -0.03)
        # for a nozzle that is not fitted, Kiln's offset is left alone
        p.reach_layer(3)
        p.finish()
        p.command('AUTO_TRIM_SET CALIBRATION=0.07 NOZZLE=0.6')
        self.assertAlmostEqual(p.kiln, -0.03)
        p.start('PLA', nozzle=0.6)
        self.assertAlmostEqual(p.live, 0.07)

    def test_set_by_hand_during_a_print(self):
        p = self.printed()
        p.start('PETG')
        p.command('AUTO_TRIM_SET CALIBRATION=-0.03')
        self.assertAlmostEqual(p.live, 0.02)
        self.assertAlmostEqual(p.kiln, 0.02)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.kiln, -0.03)
        p.start('PLA')
        self.assertAlmostEqual(p.live, -0.03)

    def test_not_with_restore_off(self):
        # Kiln's offset then holds the last print's, trim included: never a calibration
        p = Printer({'auto_trim_calibration': -0.005, 'auto_trim_calibration_first': 0, 'zoffset': {'z': -0.005}})
        p.own['AUTO_TRIM']['restore_kiln_offset'] = False
        self.whole(p, 'PETG')
        self.assertAlmostEqual(p.kiln, 0.02)
        p.saved['zoffset'] = {'z': 0.1}
        p.start('PETG')
        self.assertAlmostEqual(p.live, 0.02)
        p.reach_layer(3)
        p.finish()
        # turned on again: what is there is not taken for a calibration either
        p.own['AUTO_TRIM']['restore_kiln_offset'] = True
        p.start('PETG')
        self.assertAlmostEqual(p.live, 0.02)

    def test_status_says_what_the_next_print_does(self):
        p = self.printed()
        p.command('AUTO_TRIM_STATUS')
        self.assertNotIn('takes it as the calibration', '\n'.join(p.console))
        p.saved['zoffset'] = {'z': -0.015}
        p.command('AUTO_TRIM_STATUS')
        self.assertIn('Kiln Z offset now -0.015 (set since the last print, the next print takes it as the calibration)',
                      '\n'.join(p.console))
        self.assertNotIn('KILN:', '\n'.join(p.console))        # not listed as a filament


class SavedMesh(unittest.TestCase):

    def test_a_named_mesh_is_loaded_after_print_start(self):
        p = Printer({'auto_trim_calibration': 0.02, 'auto_trim_calibration_first': 0, 'zoffset': {'z': 0.02}}, mode='none')
        p.start('PETG', mesh='petg_70')
        self.assertEqual(p.loaded, 'PETG_70')
        p.reach_layer(3)
        p.finish()
        p.start('PETG')
        self.assertEqual(p.loaded, 'default')
        self.assertEqual(p.own['AUTO_TRIM']['mesh'], '')

    def test_each_print_on_the_mesh_of_its_material(self):
        p = Printer({'auto_trim_calibration': 0.02, 'auto_trim_calibration_first': 0, 'zoffset': {'z': 0.02}}, mode='none')
        p.meshes = {n: {'points': [[-2.0, -2.1], [-2.1, -2.2]]} for n in ('PLA', 'ASA')}
        # the same start line each time; the last two start with PLA and heat the bed for ASA and for PETG
        for material, bed, mesh in (('PLA', 60, 'PLA'), ('ASA', 100, 'ASA'), ('PLA', 60, 'PLA'), ('PETG', 70, 'default'),
                                    ('PLA', 100, 'ASA'), ('PLA', 80, 'default')):
            p.bed = float(bed)
            p.start(material)
            self.assertEqual(p.loaded, mesh, (material, bed))
            p.reach_layer(3)
            p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], 0.02)

    def test_a_new_mesh_is_kept(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}}, mode='mesh')
        p.meshes, p.meshed = {'PLA': {'points': [[-2.0, -2.1], [-2.1, -2.2]]}}, 12.0
        p.start('PLA')
        self.assertEqual(p.loaded, 'default')


class EndedEarly(unittest.TestCase):

    def test_cancelled_during_print_start(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}})
        p.start('PETG', cancel_in_start=True)
        self.assertAlmostEqual(p.kiln, 0.02)
        self.assertAlmostEqual(p.live, 0.02)
        self.assertEqual(p.own['AUTO_TRIM']['material'], '')
        self.assertIn('did not get past its start (cancelled), nothing learned', p.console[-1])

    def test_nothing_is_learned_while_print_start_runs(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}})
        p.state, p.layer = 'printing', 5        # a layer number left from the last print
        p.command('AUTO_TRIM MATERIAL=PLA')
        p.live = 0.5
        for _ in range(3):
            p.wait()
        self.assertEqual(p.saved['auto_trim_calibration'], 0.02)
        self.assertEqual(p.timers['_AUTO_TRIM_WATCH'], 2.0)

    def test_stopped_by_the_mesh_check(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}})
        p.meshed, p.mesh = 12.0, [[0.0, 0.7], [0.1, 0.2]]
        with self.assertRaises(Raised):
            p.start('PETG')
        p.cancel('error')
        self.assertAlmostEqual(p.kiln, 0.02)
        self.assertEqual(p.own['AUTO_TRIM']['material'], '')

    def test_typed_by_hand(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}})
        p.command('AUTO_TRIM MATERIAL=PETG')
        self.assertAlmostEqual(p.kiln, 0.045)
        p.wait()
        self.assertAlmostEqual(p.kiln, 0.02)


class LaterPrints(unittest.TestCase):

    def test_later_babysteps_are_not_learned(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}})
        p.start('PLA')
        p.babystep(-0.01)
        p.reach_layer(3)
        p.babystep(0.05)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], 0.01)
        self.assertAlmostEqual(p.kiln, 0.01)
        self.assertAlmostEqual(p.live, 0.01)

    def test_the_centre_drift_is_not_learned(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}}, drift=-0.03)
        p.start('PLA')
        self.assertAlmostEqual(p.live, -0.01)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], 0.02)
        p.start('PLA')
        p.babystep(0.01)
        p.reach_layer(3)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], 0.03)

    def test_a_short_print_is_learned_at_the_end(self):
        p = Printer({'auto_trim_calibration': 0.02, 'zoffset': {'z': 0.02}})
        p.start('PLA')
        p.babystep(-0.01)
        p.reach_layer(2)
        p.finish()
        self.assertAlmostEqual(p.saved['auto_trim_calibration'], 0.01)
        self.assertAlmostEqual(p.live, 0.01)


if __name__ == '__main__':
    unittest.main()
