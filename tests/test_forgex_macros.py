"""Auto Trim for Forge-X: the macros rendered with Klipper's template environment.

Each test renders one macro the way Klipper does (Jinja with { } and {% %}), against a printer state
like Forge-X 1.4.2 (or 1.4.1) reports it, and checks the G-code it produces. Nested macros are not run:
their command lines are checked instead, including that every command the macros send exists in
Forge-X (tests/forgex_1_4_2_commands.txt and forgex_1_4_1_commands.txt, taken from the Forge-X tags),
in Klipper itself, or in auto_trim.cfg.

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
Set AUTO_TRIM_CFG to test another copy of auto_trim.cfg.
"""
import ast
import configparser
import os
import re
import unittest

import jinja2

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.environ.get('AUTO_TRIM_CFG', os.path.join(HERE, '..', 'auto_trim.cfg'))
ENV = jinja2.Environment('{%', '%}', '{', '}')
Z_OFFSET = -0.25

# Klipper's own commands that the macros use (the Flashforge Klipper under Forge-X has all of them)
KLIPPER = {'G1', 'G4', 'G28', 'G90', 'G91', 'G92', 'M83', 'M104', 'M109', 'M140', 'M190', 'M400',
           'BED_MESH_CLEAR', 'BED_MESH_PROFILE', 'BED_MESH_CALIBRATE', 'PROBE', 'SAVE_GCODE_STATE',
           'RESTORE_GCODE_STATE', 'SET_GCODE_VARIABLE', 'SET_GCODE_OFFSET', 'RESPOND', 'SAVE_VARIABLE',
           'UPDATE_DELAYED_GCODE', 'TEMPERATURE_WAIT', 'SAVE_CONFIG'}


def load_commands(name):
    with open(os.path.join(HERE, name)) as f:
        return {l.strip() for l in f if l.strip() and not l.startswith('#')}


FX142 = load_commands('forgex_1_4_2_commands.txt')
FX141 = load_commands('forgex_1_4_1_commands.txt')


def parse():
    cp = configparser.RawConfigParser(strict=False, inline_comment_prefixes=('#', ';'), interpolation=None)
    cp.optionxform = str
    cp.read(CFG)
    macros = {}
    for s in cp.sections():
        if s.startswith('gcode_macro '):
            macros[s.split(None, 1)[1]] = (ENV.from_string(cp.get(s, 'gcode', fallback='')),
                                           {k[9:]: ast.literal_eval(v) for k, v in cp.items(s) if k.startswith('variable_')})
    return cp, macros


CP, MACROS = parse()
OWN = set(MACROS) | {'_AUTO_TRIM_BED_MESH_NATIVE'}
SMALL_PART = [{'name': 'part', 'polygon': [[-20.0, -15.0], [20.0, -15.0], [20.0, 15.0], [-20.0, 15.0]]}]
BIG_PART = [{'name': 'part', 'polygon': [[-90.0, -90.0], [90.0, -90.0], [90.0, 90.0], [-90.0, 90.0]]}]
SAVED = [[0.0, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]
OTHER = [[0.05, 0.12, 0.2], [0.1, 0.21, 0.33], [0.2, 0.3, 0.41]]
START = dict(zextruder_temp=220.0, zbed_temp=60.0, zforce_kamp=False, zforce_leveling=False,
             zskip_leveling=True, zmesh='', zmesh_generated='')


class Raised(Exception):
    pass


def state_for(version='1.4.2', objects=SMALL_PART, memory=None, config=None, loaded='', variables=None,
              mod=None, start=None, context=True, overrides=None):
    """memory: the 'auto' mesh in this session; config: the one in printer.cfg."""
    state = {'gcode_macro ' + n: dict(v) for n, (_, v) in MACROS.items()}
    for name, values in (overrides or {}).items():
        state['gcode_macro ' + name].update(values)
    state['gcode_macro _START_PRINT'] = dict(START, **(start or {}))
    settings = {'bed_mesh': {'probe_count': [5, 5], 'mesh_min': [-105.0, -105.0], 'mesh_max': [105.0, 105.0]},
                'probe': {'z_offset': Z_OFFSET}}
    if config is not None:
        settings['bed_mesh auto'] = {'points': tuple(tuple(r) for r in config)}   # Klipper's getlists: tuples
    commands = (FX142 if version == '1.4.2' else FX141) | OWN | KLIPPER
    state.update(
        save_variables={'variables': dict(variables or {})},
        configfile={'settings': settings},
        bed_mesh={'profiles': {'auto': {'points': memory}} if memory is not None else {}, 'profile_name': loaded,
                  'mesh_min': [-23.0, -18.0], 'mesh_max': [23.0, 18.0], 'probed_matrix': SAVED},
        gcode={'commands': {c: {} for c in commands}},
        exclude_object={'objects': objects},
        mod_params={'variables': dict({'disable_priming': 1, 'clear_cooldown_temp': 150, 'safe_z': 10,
                                       'bed_mesh_validation': 0, 'weight_check': 0}, **(mod or {}))},
        toolhead={'estimated_print_time': 100.0, 'axis_minimum': {'x': -110, 'y': -110}, 'axis_maximum': {'x': 110, 'y': 110}},
        print_stats={'state': 'printing', 'info': {}},
        heater_bed={'temperature': 60.0, 'target': 60.0},
        probe={'last_z_result': 0.1 + Z_OFFSET},
        gcode_move={'homing_origin': {'z': 0.0}, 'gcode_position': {'z': 0.2}})
    if version == '1.4.2':
        state['operation_context'] = {'contexts': ({'type': 'print', 'current_state': 'PRINTING'},) if context else ()}
    return state


def render(name, state, params=None):
    def fail(msg):
        raise Raised(msg)
    template, own = MACROS[name]
    return template.render(dict(own, printer=state, params=params or {}, action_raise_error=fail))


def commands_in(out):
    """The command of every G-code line a macro sends."""
    found = set()
    for line in out.splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            found.add(line.split()[0].upper())
    return found


def info(out):
    return [l.split('MSG="', 1)[1] for l in out.splitlines() if 'MSG="' in l]


def prepare(params=None, **kw):
    return render('AUTO_TRIM_PREPARE', state_for(**kw), dict({'MATERIAL': 'PLA'}, **(params or {})))


class CommandsExistTests(unittest.TestCase):
    """Every command the macros send exists in Forge-X 1.4.2 (and 1.4.1), Klipper or auto_trim.cfg."""

    def check(self, out, version):
        known = (FX142 if version == '1.4.2' else FX141) | OWN | KLIPPER
        missing = commands_in(out) - known
        self.assertEqual(missing, set(), 'commands not in Forge-X %s: %s' % (version, sorted(missing)))

    def test_print_start_in_every_mode(self):
        for version in ('1.4.2', '1.4.1'):
            for params in ({}, {'MESH': 'FULL'}, {'MESH': 'SAVED'}, {'MESH': 'AUTO'}, {'CHECK': 'AREA'},
                           {'SOAK': 'AUTO'}, {'PURGE': '0'}):
                with self.subTest(version=version, params=params):
                    self.check(prepare(params, version=version, memory=SAVED, config=SAVED, objects=BIG_PART), version)

    def test_helpers_and_commands(self):
        state = state_for(loaded='default')
        state['gcode_macro _AUTO_TRIM_PURGE'].update(ok=True, sx=-15.0, sy=-60.0, ex=15.0, ey=-60.0)
        state['gcode_macro AUTO_TRIM_MESH_CALIBRATE'].update(probe_count='21,21', save=1)
        state['heater_bed']['temperature'] = 20.0
        state['print_stats']['state'] = 'standby'
        for name, params in (('_AUTO_TRIM_CHECK', {'MODE': 'AREA'}), ('_AUTO_TRIM_PURGE', {}),
                             ('_AUTO_TRIM_PURGE_PLAN', {}), ('_AUTO_TRIM_SOAK', {'SOAK': '300'}),
                             ('AUTO_TRIM_SOAK_CALIBRATE', {'BED': '60'}), ('AUTO_TRIM_MESH_CALIBRATE', {'BED': '60'}),
                             ('_AUTO_TRIM_MESH_CALIBRATE_RUN', {}), ('AUTO_TRIM_LEARN', {}), ('AUTO_TRIM_STATUS', {}),
                             ('AUTO_TRIM_SAVED_MESH', {}), ('_AUTO_TRIM_TARE', {}), ('AUTO_TRIM', {'MATERIAL': 'PETG'})):
            with self.subTest(macro=name):
                self.check(render(name, state, params), '1.4.2')

    def test_no_direct_print_status(self):
        # _PRINT_STATUS is gone from Forge-X 1.4.2: only the state helper may send it, and only when it exists
        with open(CFG) as f:
            text = f.read()
        users = [s for s in CP.sections() if '_PRINT_STATUS' in CP.get(s, 'gcode', fallback='')]
        self.assertEqual(users, ['gcode_macro _AUTO_TRIM_STATE'])
        self.assertNotIn('klipper13', text)


class PrintStatusTests(unittest.TestCase):
    """The print stage shown on the screen: _CONTEXT_STATE (1.4.2) or _PRINT_STATUS (1.4.1)."""

    def test_forgex_142_uses_the_operation_context(self):
        out = render('_AUTO_TRIM_STATE', state_for('1.4.2'), {'NAME': 'AUTO TRIM MESHING'})
        self.assertEqual(out.strip(), '_CONTEXT_STATE NAME="AUTO TRIM MESHING"')

    def test_forgex_141_uses_print_status(self):
        out = render('_AUTO_TRIM_STATE', state_for('1.4.1'), {'NAME': 'HEATING'})
        self.assertEqual(out.strip(), '_PRINT_STATUS S="HEATING..."')

    def test_no_context_open_sends_nothing(self):
        # outside a print (no START_PRINT context) _CONTEXT_STATE would only warn
        out = render('_AUTO_TRIM_STATE', state_for('1.4.2', context=False), {'NAME': 'HEATING'})
        self.assertEqual(out.strip(), '')

    def test_print_start_ends_on_printing(self):
        out = prepare()
        states = re.findall(r'_AUTO_TRIM_STATE NAME="?([A-Z ]+)"?', out)
        self.assertEqual(states[0], 'AUTO TRIM CLEANING')
        self.assertEqual(states[-1], 'PRINTING')


class PrintStartTests(unittest.TestCase):

    def test_no_start_print_notices(self):
        for start in ({}, {'zskip_leveling': False}, {'zforce_kamp': True}, {'zforce_leveling': True}):
            with self.subTest(start=start):
                out = prepare(start=start)
                self.assertFalse([l for l in out.splitlines() if 'PREFIX="!!"' in l and 'SKIP_LEVELING' in l])
                self.assertNotIn('SKIP_LEVELING', out)

    def test_priming_must_be_off(self):
        with self.assertRaises(Raised) as e:
            prepare(mod={'disable_priming': 0})
        self.assertIn('disable_priming', str(e.exception))

    def test_mesh_validation_offset_is_removed_on_142(self):
        self.assertIn('_RESET_BED_MESH_OFFSET', prepare(version='1.4.2'))
        self.assertNotIn('_RESET_BED_MESH_OFFSET', prepare(version='1.4.1'))

    def test_missing_forgex_command_stops(self):
        state = state_for()
        del state['gcode']['commands']['SMART_PARK']
        with self.assertRaises(Raised) as e:
            render('AUTO_TRIM_PREPARE', state, {'MATERIAL': 'PLA'})
        self.assertIn('SMART_PARK', str(e.exception))

    def test_order_clean_soak_mesh_check_trim_heat_purge(self):
        out = prepare({'SOAK': 'AUTO'})
        order = [out.index(k) for k in ('_PREPARE_LEVELING', '_AUTO_TRIM_SOAK', '_KAMP_BED_MESH_CALIBRATE',
                                        '_AUTO_TRIM_CHECK', 'AUTO_TRIM MATERIAL', '_WAIT_TEMPERATURE CMD=M104',
                                        '_AUTO_TRIM_TARE', '_AUTO_TRIM_PURGE\n')]
        self.assertEqual(order, sorted(order))

    def test_141_without_wait_temperature_uses_m109(self):
        state = state_for('1.4.1')
        del state['gcode']['commands']['_WAIT_TEMPERATURE']
        out = render('AUTO_TRIM_PREPARE', state, {'MATERIAL': 'PLA'})
        self.assertIn('M109 S220.0', out)

    def test_purge_macro_and_wipe_macro(self):
        state = state_for()
        state['gcode']['commands'].update({'MY_PURGE': {}, 'MY_WIPE': {}})
        out = render('AUTO_TRIM_PREPARE', state, {'MATERIAL': 'PLA', 'PURGE_MACRO': 'MY_PURGE', 'WIPE': 'MY_WIPE'})
        self.assertIn('_AUTO_TRIM_CUSTOM_PURGE MACRO=MY_PURGE', out)
        self.assertIn('MY_WIPE', out)
        with self.assertRaises(Raised):
            render('AUTO_TRIM_PREPARE', state_for(), {'MATERIAL': 'PLA', 'PURGE_MACRO': 'NOPE'})


class SavedMeshTests(unittest.TestCase):

    def test_saved_loads_and_checks_five_points(self):
        out = prepare({'MESH': 'SAVED'}, memory=SAVED, config=SAVED)
        self.assertIn('BED_MESH_PROFILE LOAD=auto', out)
        self.assertIn('_AUTO_TRIM_CHECK MODE=PRINT', out)
        self.assertIn('_AUTO_TRIM_SAVED_VERIFY', out)

    def test_saved_without_a_mesh_stops(self):
        with self.assertRaises(Raised):
            prepare({'MESH': 'SAVED'})

    def test_replaced_saved_mesh_is_not_used(self):
        out = prepare({'MESH': 'SAVED'}, memory=OTHER, config=SAVED)
        self.assertNotIn('BED_MESH_PROFILE LOAD', out)
        self.assertIn('_KAMP_BED_MESH_CALIBRATE', out)

    def test_auto_small_print_kamp_large_print_saved(self):
        self.assertIn('_KAMP_BED_MESH_CALIBRATE', prepare({'MESH': 'AUTO'}, memory=SAVED, config=SAVED, objects=SMALL_PART))
        self.assertIn('BED_MESH_PROFILE LOAD=auto', prepare({'MESH': 'AUTO'}, memory=SAVED, config=SAVED, objects=BIG_PART))

    def test_chosen_saved_mesh_name(self):
        state = state_for(variables={'trim_saved_mesh': 'pei'})
        state['bed_mesh']['profiles'] = {'pei': {'points': SAVED}}
        state['configfile']['settings']['bed_mesh pei'] = {'points': tuple(tuple(r) for r in SAVED)}
        out = render('AUTO_TRIM_PREPARE', state, {'MATERIAL': 'PLA', 'MESH': 'SAVED'})
        self.assertIn('BED_MESH_PROFILE LOAD=pei', out)

    def test_saved_mesh_command(self):
        state = state_for()
        state['print_stats']['state'] = 'standby'
        out = render('AUTO_TRIM_SAVED_MESH', state, {'NAME': 'pei'})
        self.assertIn("SAVE_VARIABLE VARIABLE=trim_saved_mesh VALUE='\"pei\"'", out)
        with self.assertRaises(Raised):
            render('AUTO_TRIM_SAVED_MESH', state, {'NAME': 'bad name!'})

    def test_status_does_not_list_the_saved_mesh_as_a_filament(self):
        out = render('AUTO_TRIM_STATUS', state_for(variables={'trim_saved_mesh': 'pei', 'trim_petg': 0.03}))
        self.assertIn('PETG: 0.03 (learned)', out)
        self.assertNotIn('SAVED_MESH', out)


class CheckAndSoakTests(unittest.TestCase):

    def test_check_point_uses_last_z_result_plus_probe_offset(self):
        out = render('_AUTO_TRIM_CHECK_POINT', state_for(), {'X': '0', 'Y': '0', 'Z': '0.1'})
        self.assertIn('difference 0.0', out)

    def test_check_point_without_last_z_result(self):
        state = state_for()
        state['probe'] = {'last_probe_position': {'x': 0, 'y': 0, 'z': 0.1}}
        out = render('_AUTO_TRIM_CHECK_POINT', state, {'X': '0', 'Y': '0', 'Z': '0.1'})
        self.assertIn('difference 0.0', out)

    def test_soak_calibration_nozzle_at_cleaning_cooldown(self):
        state = state_for()
        state['heater_bed']['temperature'] = 20.0
        state['print_stats']['state'] = 'standby'
        self.assertIn('M104 S150.0', render('AUTO_TRIM_SOAK_CALIBRATE', state, {'BED': '60'}))
        state['mod_params']['variables']['clear_cooldown_temp'] = 120
        self.assertIn('M104 S120.0', render('AUTO_TRIM_SOAK_CALIBRATE', state, {'BED': '60'}))

    def test_soak_finish_message(self):
        state = state_for()
        state['gcode_macro AUTO_TRIM_SOAK_CALIBRATE'].update(bed=60, rows=[[0, 0.1], [60, 0.1], [120, 0.1], [180, 0.1], [240, 0.1]], stable=0.02)
        out = render('_AUTO_TRIM_SOAK_FINISH', state)
        self.assertIn('after the bed is hot. Heaters off.', out)

    def test_soak_full_after_restart(self):
        state = state_for(variables={'soak_t60': 600, 'soak_t60_from': 20})
        out = render('_AUTO_TRIM_SOAK', state, {'SOAK': 'AUTO'})
        self.assertIn('bed heat soak 600 s', out)
        self.assertIn('Klipper restarted', out)

    def test_soak_credits_time_already_hot(self):
        state = state_for(variables={'soak_t60': 600, 'soak_t60_from': 20},
                          overrides={'_AUTO_TRIM_BED_WATCH_STEP': {'idle_temp': 59.0, 'hot_since': 1.0, 'hot_target': 60.0}})
        out = render('_AUTO_TRIM_SOAK', state, {'SOAK': 'AUTO'})
        self.assertIn('99 s covered by the time the bed was already hot, waiting 501 s', out)


class MeshCalibrateTests(unittest.TestCase):

    def test_dense_mesh_with_limited_interpolation_and_save(self):
        state = state_for()
        state['gcode_macro AUTO_TRIM_MESH_CALIBRATE'].update(probe_count='21,21', save=1)
        out = render('_AUTO_TRIM_MESH_CALIBRATE_RUN', state)
        self.assertIn('BED_MESH_CALIBRATE PROFILE=auto PROBE_COUNT=21,21 MESH_PPS=1,1', out)
        self.assertIn('SAVE_CONFIG', out)

    def test_starts_with_the_forgex_clean_bed_off(self):
        state = state_for()
        state['heater_bed']['temperature'] = 20.0
        state['print_stats']['state'] = 'standby'
        out = render('AUTO_TRIM_MESH_CALIBRATE', state, {'BED': '60'})
        self.assertIn('_PREPARE_LEVELING EXTRUDER_TEMP=220.0 BED_TEMP=0', out)
        self.assertIn('AUTO_TRIM_SOAK_CALIBRATE BED=60 POINTS=5', out)

    def test_probe_count_limits(self):
        state = state_for()
        state['heater_bed']['temperature'] = 20.0
        state['print_stats']['state'] = 'standby'
        for bad in ('2', '42', '9,9,9', 'x'):
            with self.subTest(bad=bad), self.assertRaises(Raised):
                render('AUTO_TRIM_MESH_CALIBRATE', state, {'BED': '60', 'PROBE_COUNT': bad})

    def test_no_print_during_calibration(self):
        # a mesh calibration has the soak calibration running as well
        with self.assertRaises(Raised):
            prepare(overrides={'AUTO_TRIM_SOAK_CALIBRATE': {'running': True}, 'AUTO_TRIM_MESH_CALIBRATE': {'active': True}})


class ProbeSpeedTests(unittest.TestCase):

    def test_probe_speed_added_to_every_mesh(self):
        out = render('BED_MESH_CALIBRATE', state_for(), {}) if 'BED_MESH_CALIBRATE' in MACROS else ''
        self.assertIn('PROBE_SPEED=1.0', out)

    def test_given_probe_speed_kept(self):
        template, own = MACROS['BED_MESH_CALIBRATE']
        out = template.render(dict(own, printer=state_for(), params={'PROBE_SPEED': '3'}, rawparams='PROBE_SPEED=3'))
        self.assertEqual(out.strip(), '_AUTO_TRIM_BED_MESH_NATIVE PROBE_SPEED=3')


class PurgePlanTests(unittest.TestCase):
    """The purge line keeps clear of the parts and the slicer's first-layer box, on the side with the most room."""

    def plan(self, objects, footprint=()):
        state = state_for(objects=objects)
        state['gcode_macro _AUTO_TRIM_PURGE']['footprint'] = list(footprint)
        out = render('_AUTO_TRIM_PURGE_PLAN', state)
        m = re.search(r'planned on the (\w+) side.*from X([-\d.]+) Y([-\d.]+) to X([-\d.]+) Y([-\d.]+)', out)
        return (m.group(1), [float(v) for v in m.groups()[1:]]) if m else None, out

    @staticmethod
    def part(x0, y0, x1, y1):
        return [{'name': 'part', 'polygon': [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}]

    def test_long_part_front_to_back_goes_to_a_side(self):
        got, out = self.plan(self.part(-15, -90, 15, 90))
        self.assertIn(got[0], ('left', 'right'), out)

    def test_front_wins_a_tie(self):
        got, _ = self.plan(self.part(-40, -40, 40, 40))
        self.assertEqual(got[0], 'front')

    def test_line_stays_clear_of_the_skirt(self):
        skirt = (-70, -50, 70, 50)
        got, out = self.plan(self.part(-30, -30, 30, 30), footprint=skirt)
        x0, y0, x1, y1 = got[1]
        clear = (max(x0, x1) < skirt[0] - 5 or min(x0, x1) > skirt[2] + 5
                 or max(y0, y1) < skirt[1] - 5 or min(y0, y1) > skirt[3] + 5)
        self.assertTrue(clear, out)
        self.assertIn('first layer with skirt and brim', out)

    def test_first_layer_box_alone_plans_a_line(self):
        got, out = self.plan([], footprint=(-40, -40, 40, 40))
        self.assertIsNotNone(got, out)

    def test_no_area_known_skips(self):
        got, out = self.plan([])
        self.assertIsNone(got)
        self.assertIn('purge skipped', out)

    def test_start_line_passes_the_box(self):
        out = prepare({'FIRST_LAYER_MIN': '-50,-40.5', 'FIRST_LAYER_MAX': '50,40'})
        self.assertIn('VARIABLE=footprint VALUE="[-50.0, -40.5, 50.0, 40.0]"', out)
        out = prepare({'FIRST_LAYER_MIN': '{first_layer_print_min[0]}', 'FIRST_LAYER_MAX': '1,2'})
        self.assertIn('VALUE="[]"', out)
        self.assertIn('not understood', out)


class NozzleTests(unittest.TestCase):
    """Each nozzle size keeps its own calibration and trims; purges scale with nozzle / 0.4."""

    def auto_trim(self, variables, nozzle, material='PLA'):
        state = state_for(variables=variables, overrides={'AUTO_TRIM': {'nozzle': nozzle}})
        template, own = MACROS['AUTO_TRIM']
        return template.render(dict(own, nozzle=nozzle, printer=state, params={'MATERIAL': material},
                                    action_raise_error=lambda m: None))

    def test_new_size_starts_from_04_and_learns_into_its_own_keys(self):
        out = self.auto_trim({'trim_calibration': 0.05, 'trim_petg': 0.03}, 0.6, 'PETG')
        self.assertIn('SET_GCODE_OFFSET Z=0.08', out)
        self.assertNotIn('SAVE_VARIABLE', out)          # 1.6.1: saved when it is learned
        self.assertIn('first_run VALUE=True', out)
        state = state_for(variables={'trim_calibration': 0.05, 'trim_calibration_n060': 0.05},
                          overrides={'AUTO_TRIM': dict(nozzle=0.6, nozzle_key='_n060', material='pla', applied=0.05,
                                                       first_run=False, learned=False)})
        state['gcode_move'] = {'homing_origin': {'z': 0.03}, 'gcode_position': {'z': 0.2}}
        out = render('_AUTO_TRIM_LEARN_NOW', state)
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_calibration_n060 VALUE=0.03', out)

    def test_04_unchanged(self):
        out = self.auto_trim({'trim_calibration': 0.05}, 0.4)
        self.assertIn('SET_GCODE_OFFSET Z=0.05', out)
        self.assertIn("nozzle_key VALUE='\"\"'", out)
        self.assertNotIn('mm nozzle', out)

    def test_prepare_takes_the_nozzle(self):
        self.assertIn('VARIABLE=nozzle VALUE=0.6', prepare({'NOZZLE': '0.6'}))
        self.assertIn('VARIABLE=nozzle VALUE=0.4', prepare())
        with self.assertRaises(Raised):
            prepare({'NOZZLE': '{nozzle_diameter[0]}'})

    def test_purge_line_scales(self):
        state = state_for(overrides={'AUTO_TRIM': {'nozzle': 0.6}})
        template, own = MACROS['_AUTO_TRIM_PURGE']
        out = template.render(dict(own, ok=True, sx=-15.0, sy=-60.0, ex=15.0, ey=-60.0, printer=state, params={},
                                   action_raise_error=None))
        self.assertIn('E45.0 ', out)
        self.assertIn('G1 Z1.2 F600', out)

    def test_status_and_set(self):
        state = state_for(variables={'trim_calibration': 0.05, 'trim_calibration_n060': -0.02, 'trim_petg_n060': 0.04})
        out = render('AUTO_TRIM_STATUS', state)
        self.assertIn('0.6 mm nozzle: calibration=-0.02', out)
        self.assertIn('PETG: 0.04 (learned)', out)
        out = render('AUTO_TRIM_SET', state_for(), {'MATERIAL': 'PETG', 'TRIM': '0.03', 'NOZZLE': '0.8'})
        self.assertIn('SAVE_VARIABLE VARIABLE=trim_petg_n080 VALUE=0.03', out)


if __name__ == '__main__':
    unittest.main()
