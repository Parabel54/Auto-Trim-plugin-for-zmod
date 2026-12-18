"""Auto Trim for Kiln OS: the plugin's macros rendered with Klipper's template environment.

Each test renders one macro the way Klipper does (Jinja with { } and {% %}) against a printer state like
Kiln OS reports it, and checks the G-code it produces. Nested macros are not run: their command lines are
checked, including that every command the plugin sends is Kiln's (tests/kiln_commands.txt, taken from the
Kiln OS repository), Klipper's, or the plugin's own, and that it uses only Kiln names the plugin API lists
as public.

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import ast
import configparser
import json
import os
import re
import unittest

import jinja2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
ENV = jinja2.Environment('{%', '%}', '{', '}')
KLIPPER = {'G1', 'G4', 'G90', 'G91', 'M400', 'SAVE_GCODE_STATE', 'RESTORE_GCODE_STATE', 'SET_GCODE_VARIABLE',
           'RESPOND', 'SAVE_VARIABLE', 'UPDATE_DELAYED_GCODE'}
# Kiln names starting with "_" that the plugin API lists as public (docs/plugin-api.md, "Public and
# internal names"); the plugin may call or read only these
KILN_PUBLIC_UNDERSCORE = {'_SET_GCODE_OFFSET', '_APPLY_Z_OFFSET', '_KILN_START_DONE', '_AD5X_UNIT',
                          '_PRINT_STATUS', '_CHECK_Z_APPLY'}

with open(os.path.join(HERE, 'kiln_commands.txt')) as f:
    KILN = {l.strip() for l in f if l.strip() and not l.startswith('#')}

CP = configparser.RawConfigParser(strict=False, inline_comment_prefixes=('#', ';'), interpolation=None)
CP.optionxform = str
CP.read(os.path.join(ROOT, 'plugin.cfg'))
MACROS = {}
for sec in CP.sections():
    if sec.startswith('gcode_macro '):
        MACROS[sec.split(None, 1)[1]] = (ENV.from_string(CP.get(sec, 'gcode', fallback='')),
                                         {k[9:]: ast.literal_eval(v) for k, v in CP.items(sec) if k.startswith('variable_')})
OWN = set(MACROS) | {sec.split(None, 1)[1] for sec in CP.sections() if sec.startswith('delayed_gcode ')}


class Raised(Exception):
    pass


def state_for(variables=None, nozzle=0.4, overrides=None, mesh_done=-1.0, weight=None, printing='printing'):
    state = {'gcode_macro ' + n: dict(v) for n, (_, v) in MACROS.items()}
    for name, values in (overrides or {}).items():
        state['gcode_macro ' + name].update(values)
    state['gcode_macro _APPLY_Z_OFFSET'] = {}
    state['gcode_macro SET_GCODE_OFFSET'] = {'min_z': -1.0, 'max_z': 1.0}
    state['gcode_macro _AD5X_UNIT'] = {'z_offset': 0.1}
    state['gcode_macro _KILN_START_DONE'] = {'mesh': mesh_done, 'line': -1}
    state.update(
        save_variables={'variables': dict(variables or {})},
        gcode={'commands': {c: {} for c in KILN | OWN | KLIPPER}},
        ad5x_nozzle={'size': nozzle},
        configfile={'settings': {'extruder': {'nozzle_diameter': 0.4}}},
        print_stats={'state': printing, 'info': {}},
        gcode_move={'homing_origin': {'z': 0.05}, 'gcode_position': {'z': 0.2}},
        bed_mesh={'profile_name': 'adaptive', 'probed_matrix': [[0.0, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]],
                  'mesh_min': [80.0, 80.0], 'mesh_max': [140.0, 140.0]},
        exclude_object={'objects': [{'name': 'p', 'polygon': [[85, 85], [135, 85], [135, 135], [85, 135]]}]},
        ad5x_weight=weight if weight is not None else {'monitor': False, 'raw': 1000.0, 'counts_per_gram': 56})
    return state


def render(name, state, params=None):
    def fail(msg):
        raise Raised(msg)
    template, own = MACROS[name]
    own = dict(own, **{k: v for k, v in state['gcode_macro ' + name].items()})
    return template.render(dict(own, printer=state, params=params or {}, action_raise_error=fail))


def commands_in(out):
    return {l.strip().split()[0] for l in out.splitlines() if l.strip() and not l.strip().startswith('#')}


class PluginTests(unittest.TestCase):

    def test_plugin_json(self):
        with open(os.path.join(ROOT, 'plugin.json')) as f:
            meta = json.load(f)
        self.assertEqual(meta['name'], 'auto_trim')
        self.assertEqual(meta['requires_os'], '1.13')

    def test_names_follow_the_plugin_api(self):
        # no kiln_/ad5x_ names of our own, every macro prefixed with the plugin's name
        for name in MACROS:
            self.assertTrue(name.lstrip('_').startswith('AUTO_TRIM'), name)
        with open(os.path.join(ROOT, 'plugin.cfg')) as f:
            text = f.read()
        saved = set(re.findall(r'SAVE_VARIABLE VARIABLE=([a-z_{}]+)', text))
        for v in saved:
            self.assertTrue(v.startswith('auto_trim_') or v.startswith('{') or v == 'zoffset', v)

    def test_only_public_kiln_names(self):
        with open(os.path.join(ROOT, 'plugin.cfg')) as f:
            text = f.read()
        used = set(re.findall(r'\b(_[A-Z][A-Z0-9_]+)\b', text)) - OWN
        self.assertEqual(used - KILN_PUBLIC_UNDERSCORE, set())


class CommandsExistTests(unittest.TestCase):

    def check(self, out):
        missing = commands_in(out) - KILN - OWN - KLIPPER
        self.assertEqual(missing, set(), sorted(missing))

    def test_every_macro(self):
        state = state_for({'auto_trim_calibration': 0.02}, mesh_done=10.0,
                          overrides={'AUTO_TRIM': {'material': 'pla', 'expected': 0.02}})
        for name, params in (('AUTO_TRIM', {'MATERIAL': 'PETG'}), ('AUTO_TRIM_FIRST_LAYER', {}),
                             ('_AUTO_TRIM_MESH_CHECK', {}), ('_AUTO_TRIM_WATCH_STEP', {}), ('AUTO_TRIM_LEARN', {}),
                             ('_AUTO_TRIM_LEARN_NOW', {}), ('_AUTO_TRIM_RESTORE_KILN', {'IDLE': '1'}),
                             ('_AUTO_TRIM_FORCE_BEGIN', {}), ('_AUTO_TRIM_FORCE_END', {}), ('AUTO_TRIM_STATUS', {}),
                             ('AUTO_TRIM_SET', {'CALIBRATION': '0.01'})):
            with self.subTest(macro=name):
                self.check(render(name, state, params))


class OffsetTests(unittest.TestCase):

    def test_saved_as_the_kiln_offset(self):
        out = render('AUTO_TRIM', state_for({'auto_trim_calibration': 0.02, 'auto_trim_petg': 0.03}), {'MATERIAL': 'PETG'})
        self.assertIn('SAVE_VARIABLE VARIABLE=zoffset VALUE="{\'z\': 0.05}"', out)
        self.assertNotIn('SET_GCODE_OFFSET', out)

    def test_first_print_starts_from_the_kiln_offset(self):
        out = render('AUTO_TRIM', state_for({'zoffset': {'z': -0.07}}), {'MATERIAL': 'PLA'})
        self.assertIn('from the Kiln Z offset', out)
        self.assertIn('SAVE_VARIABLE VARIABLE=auto_trim_calibration VALUE=-0.07', out)
        self.assertIn('VARIABLE=first_run VALUE=True', out)

    def test_values_of_version_1(self):
        out = render('AUTO_TRIM', state_for({'trim_calibration': 0.01, 'trim_petg': 0.02}), {'MATERIAL': 'PETG'})
        self.assertIn("{'z': 0.03}", out)
        self.assertIn('from Auto Trim 1.x', out)

    def test_nozzle_from_kiln_and_from_the_slicer(self):
        v = {'auto_trim_calibration': 0.02, 'auto_trim_calibration_n060': -0.01}
        self.assertIn("{'z': -0.01}", render('AUTO_TRIM', state_for(v, nozzle=0.6), {'MATERIAL': 'PLA'}))
        self.assertIn("{'z': -0.01}", render('AUTO_TRIM', state_for(v), {'MATERIAL': 'PLA', 'NOZZLE': '0.6'}))
        out = render('AUTO_TRIM', state_for(v, nozzle=0.8), {'MATERIAL': 'PLA'})
        self.assertIn('from the 0.4 nozzle', out)
        self.assertIn('auto_trim_calibration_n080', out)

    def test_safe_range(self):
        with self.assertRaises(Raised):
            render('AUTO_TRIM', state_for({'auto_trim_calibration': 0.9}), {'MATERIAL': 'PLA'})
        with self.assertRaises(Raised):
            render('AUTO_TRIM', state_for(), {'MATERIAL': 'PLA', 'NOZZLE': '{nozzle_diameter[0]}'})

    def test_needs_kiln(self):
        state = state_for()
        del state['gcode_macro _APPLY_Z_OFFSET']
        with self.assertRaises(Raised):
            render('AUTO_TRIM', state, {'MATERIAL': 'PLA'})


class FirstLayerTests(unittest.TestCase):

    def test_notes_the_applied_offset_and_checks_a_new_mesh(self):
        state = state_for(mesh_done=12.0, overrides={'AUTO_TRIM': {'material': 'pla', 'expected': 0.02}})
        out = render('AUTO_TRIM_FIRST_LAYER', state)
        self.assertIn('VARIABLE=applied VALUE=0.05', out)
        self.assertIn('centre drift', out)
        self.assertIn('_AUTO_TRIM_MESH_CHECK', out)

    def test_saved_mesh_not_checked(self):
        state = state_for(mesh_done=-1, overrides={'AUTO_TRIM': {'material': 'pla', 'expected': 0.05}})
        self.assertNotIn('_AUTO_TRIM_MESH_CHECK', render('AUTO_TRIM_FIRST_LAYER', state))

    def test_mesh_range_stops(self):
        state = state_for()
        state['bed_mesh']['probed_matrix'] = [[0.0, 0.7], [0.1, 0.2]]
        with self.assertRaises(Raised):
            render('_AUTO_TRIM_MESH_CHECK', state)

    def test_without_auto_trim_line(self):
        self.assertIn('was not run before PRINT_START', render('AUTO_TRIM_FIRST_LAYER', state_for()))


class LearnTests(unittest.TestCase):

    def learn(self, variables, material='pla', key='', nozzle=0.4, applied=0.05, now=0.03, first_run=False):
        state = state_for(variables, overrides={'AUTO_TRIM': dict(material=material, nozzle_key=key, nozzle=nozzle,
                                                                  applied=applied, expected=applied,
                                                                  first_run=first_run, learned=False)})
        state['gcode_move']['homing_origin']['z'] = now
        return render('_AUTO_TRIM_LEARN_NOW', state)

    def test_pla_into_the_calibration(self):
        out = self.learn({'auto_trim_calibration': 0.05})
        self.assertIn('SAVE_VARIABLE VARIABLE=auto_trim_calibration VALUE=0.03', out)

    def test_petg_on_06_into_its_own_trim(self):
        out = self.learn({'auto_trim_calibration': 0.0, 'auto_trim_petg': 0.03}, 'petg', '_n060', 0.6, 0.03, 0.05)
        self.assertIn('SAVE_VARIABLE VARIABLE=auto_trim_petg_n060 VALUE=0.05', out)

    def test_learn_after_two_layers(self):
        state = state_for(overrides={'AUTO_TRIM': {'material': 'pla'}})
        state['print_stats']['info'] = {'current_layer': 3}
        self.assertIn('_AUTO_TRIM_LEARN_NOW', render('_AUTO_TRIM_WATCH_STEP', state))
        state['print_stats']['info'] = {'current_layer': 2}
        self.assertNotIn('_AUTO_TRIM_LEARN_NOW', render('_AUTO_TRIM_WATCH_STEP', state))

    def test_kiln_offset_back_to_the_calibration(self):
        state = state_for({'auto_trim_calibration_n060': -0.02}, overrides={'AUTO_TRIM': {'nozzle_key': '_n060'}})
        out = render('_AUTO_TRIM_RESTORE_KILN', state)
        self.assertIn("VARIABLE=zoffset VALUE=\"{'z': -0.02}\"", out)
        self.assertNotIn('_SET_GCODE_OFFSET', out)
        self.assertIn('_SET_GCODE_OFFSET Z=-0.02', render('_AUTO_TRIM_RESTORE_KILN', state, {'IDLE': '1'}))
        state['gcode_macro AUTO_TRIM']['restore_kiln_offset'] = False
        self.assertNotIn('zoffset', render('_AUTO_TRIM_RESTORE_KILN', state))

    def test_cancel_cleans_up(self):
        state = state_for(overrides={'AUTO_TRIM': {'material': 'pla'}}, printing='cancelled')
        out = render('_AUTO_TRIM_WATCH_STEP', state)
        self.assertIn('_AUTO_TRIM_FORCE_END', out)
        self.assertIn('_AUTO_TRIM_RESTORE_KILN IDLE=1', out)


class ForceTests(unittest.TestCase):

    def test_starts_the_monitor_only_when_off(self):
        out = render('_AUTO_TRIM_FORCE_BEGIN', state_for(overrides={'AUTO_TRIM': {'material': 'pla'}}))
        self.assertIn('WEIGHT_MONITOR START=1', out)
        self.assertIn('VARIABLE=started VALUE=True', out)
        on = state_for(weight={'monitor': True, 'raw': 1000.0, 'counts_per_gram': 56})
        out = render('_AUTO_TRIM_FORCE_BEGIN', on)
        self.assertNotIn('WEIGHT_MONITOR', out)
        self.assertIn('VARIABLE=started VALUE=False', out)

    def test_stops_only_what_it_started(self):
        self.assertNotIn('WEIGHT_MONITOR', render('_AUTO_TRIM_FORCE_END', state_for()))
        state = state_for(overrides={'_AUTO_TRIM_FORCE': {'started': True}})
        self.assertIn('WEIGHT_MONITOR START=0', render('_AUTO_TRIM_FORCE_END', state))

    def test_force_from_the_raw_count(self):
        state = state_for(weight={'monitor': True, 'raw': 1000.0 + 8 * 56, 'counts_per_gram': 56},
                          overrides={'AUTO_TRIM': {'material': 'pla'}, '_AUTO_TRIM_FORCE': {'zero': 1000.0}})
        out = render('_AUTO_TRIM_FORCE_STEP', state)
        self.assertIn('VARIABLE=nz VALUE=1', out)
        self.assertIn('VARIABLE=total VALUE=8.0', out)

    def test_auto_nudge_is_not_saved(self):
        state = state_for({'auto_trim_force_pla': 8.0, 'auto_trim_force_n_pla': 3},
                          weight={'monitor': True, 'raw': 1000.0 + 30 * 56, 'counts_per_gram': 56},
                          overrides={'AUTO_TRIM': {'material': 'pla', 'force_mode': 'AUTO'},
                                     '_AUTO_TRIM_FORCE': {'zero': 1000.0, 'nz': 25, 'total': 750.0, 'n': 25, 'zmin': 0.2}})
        out = render('_AUTO_TRIM_FORCE_STEP', state)
        self.assertIn('SET_GCODE_OFFSET Z=0.075 MOVE=1', out)
        self.assertNotIn('Z_ADJUST', out)

    def test_off(self):
        state = state_for(overrides={'AUTO_TRIM': {'force_mode': 'OFF'}})
        self.assertNotIn('WEIGHT_MONITOR', render('_AUTO_TRIM_FORCE_BEGIN', state))


class CommandTests(unittest.TestCase):

    def test_set_and_status(self):
        out = render('AUTO_TRIM_SET', state_for(nozzle=0.6), {'MATERIAL': 'PETG', 'TRIM': '0.03'})
        self.assertIn('SAVE_VARIABLE VARIABLE=auto_trim_petg_n060 VALUE=0.03', out)
        v = {'auto_trim_calibration': 0.02, 'auto_trim_petg': 0.03, 'auto_trim_calibration_n060': -0.01,
             'auto_trim_petg_n060': 0.04, 'auto_trim_force_pla': 8.0, 'auto_trim_force_n_pla': 2,
             'zoffset': {'z': 0.02}}
        out = render('AUTO_TRIM_STATUS', state_for(v))
        self.assertIn('0.4 mm nozzle: calibration=0.02', out)
        self.assertIn('0.6 mm nozzle: calibration=-0.01', out)
        self.assertIn('PETG: 0.04 (learned)', out)
        self.assertIn('first-layer force PLA: 8.0 g (2 prints)', out)
        self.assertNotIn('FORCE_N', out)
        self.assertNotIn('N060', out)


if __name__ == '__main__':
    unittest.main()
