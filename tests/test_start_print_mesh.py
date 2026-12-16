"""Auto Trim: zMod's START_PRINT mesh, and keeping the saved mesh loaded while idle.

zMod 1.7.7 and older have SKIP_LEVELING on START_PRINT (variable zskip_leveling). zMod 1.7.8 removed it:
START_PRINT then probes a full mesh whenever none is loaded and stores it as 'auto' (or as MESH=<profile>),
replacing a saved 'auto' for the session. From 3.9.20 Auto Trim keeps the saved mesh loaded while idle
(_AUTO_TRIM_KEEP_MESH), so zMod skips its mesh; its notice about it is info, once per Klipper start.

Run: python3 -m pytest tests     (needs jinja2, pytest)
"""
import unittest

from test_klipper_detection import MACROS, Raised

SAVED = [[0.0, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]
ZMOD_HOT = [[0.05, 0.12, 0.2], [0.1, 0.21, 0.33], [0.2, 0.3, 0.41]]
OK_VARS = {'mesh_test': 0, 'print_leveling': 0, 'disable_priming': 1}
OLD_START = dict(zextruder_temp=240.0, zbed_temp=70.0, zforce_kamp=False, zforce_leveling=False, zskip_leveling=False, zmesh='')
NEW_START = dict(zextruder_temp=240.0, zbed_temp=70.0, zforce_kamp=False, zforce_leveling=False, zmesh='')
COMMANDS = ['_GOTO_TRASH', '_CLEAR_REZINA', '_G28', '_KAMP_BED_MESH_CALIBRATE', '_BED_MESH_CALIBRATE', 'AUTO_TRIM_SHAPE_MESH',
            'LOAD_CELL_TARE', 'PROBE', '_SMART_PARK']
WHOLE_BED = [{'name': 'part', 'polygon': [[5.0, 5.0], [215.0, 5.0], [215.0, 215.0], [5.0, 215.0]]}]


def state_for(memory=None, config=None, loaded='', start=None, overrides=None):
    """memory: the 'auto' mesh in this session; config: the one in printer.cfg; loaded: bed_mesh.profile_name."""
    state = {'gcode_macro ' + n: dict(v) for n, (_, v) in MACROS.items()}
    for name, values in (overrides or {}).items():
        state['gcode_macro ' + name].update(values)
    state['gcode_macro _START_PRINT'] = dict(start or NEW_START)
    settings = {'bed_mesh': {'probe_count': [9, 9], 'mesh_min': [0.0, 0.0], 'mesh_max': [215.0, 215.0]}}
    if config is not None:
        settings['bed_mesh auto'] = {'points': tuple(tuple(r) for r in config)}   # Klipper's getlists: tuples
    state.update(save_variables={'variables': OK_VARS}, configfile={'settings': settings},
                 bed_mesh={'profiles': {'auto': {'points': memory}} if memory is not None else {}, 'profile_name': loaded},
                 gcode={'commands': COMMANDS}, exclude_object={'objects': WHOLE_BED},
                 toolhead={'estimated_print_time': 100.0}, print_stats={'state': 'standby'})
    return state


def render(name, state, params=None):
    def fail(msg):
        raise Raised(msg)
    template, own = MACROS[name]
    return template.render(dict(own, printer=state, params=params or {}, action_raise_error=fail))


def prepare(start, memory=None, config=None, params=None, overrides=None):
    return render('AUTO_TRIM_PREPARE', state_for(memory, config, start=start, overrides=overrides),
                  dict(params or {}, MATERIAL='PETG'))


def lines(out, prefix):
    return [l.split('MSG="', 1)[1] for l in out.splitlines() if 'PREFIX="%s"' % prefix in l]


def start_notes(out):
    return [l for l in lines(out, 'info') if 'Shown once' in l]


def preparing(out):
    return next(l for l in out.splitlines() if 'AUTO TRIM: preparing' in l)


class StartPrintNoticeTests(unittest.TestCase):
    """3.9.22: no notices at all about zMod's START_PRINT line."""
    CASES = [(OLD_START, ZMOD_HOT, SAVED), (dict(OLD_START, zskip_leveling=True), SAVED, SAVED),
             (NEW_START, ZMOD_HOT, SAVED), (NEW_START, ZMOD_HOT, None), (NEW_START, SAVED, SAVED),
             (dict(NEW_START, zforce_leveling=True), SAVED, SAVED), (dict(NEW_START, zmesh='auto'), SAVED, SAVED)]

    def test_never_a_start_print_notice(self):
        for start, memory, config in self.CASES:
            for mesh in ('KAMP', 'AUTO', 'SAVED', 'SHAPE'):
                out = prepare(start, memory=memory, config=config, params={'MESH': mesh})
                said = lines(out, '!!') + lines(out, 'info')
                for word in ('SKIP_LEVELING', 'START_PRINT', 'FORCE_', 'probed its own mesh'):
                    self.assertFalse(any(word in l for l in said), (start, mesh, said))

    def test_the_kept_saved_mesh_is_used(self):
        out = prepare(NEW_START, memory=[list(r) for r in SAVED], config=SAVED, params={'MESH': 'AUTO'})
        self.assertIn('SAVED mesh', preparing(out))

    def test_a_mesh_zmod_built_is_still_not_used(self):
        out = prepare(NEW_START, memory=ZMOD_HOT, config=SAVED, params={'MESH': 'AUTO'})
        self.assertIn('KAMP mesh', preparing(out))
        self.assertNotIn('BED_MESH_PROFILE LOAD=auto', out)
        out = prepare(NEW_START, memory=ZMOD_HOT, config=SAVED, params={'MESH': 'SAVED'})
        self.assertIn('KAMP mesh (SAVED: the saved mesh was replaced in this session)', preparing(out))


class RubberWipeTests(unittest.TestCase):
    """3.9.22: every wipe is zMod's full wipe, wipe_count passes, 2 mm retraction once."""
    CLIENT = {'custom_park_x': 90.0, 'custom_park_y': 230.0, 'max_y': 220.0, 'max_x': 220.0}

    def wipe(self, count=None, setting=1):
        st = state_for(overrides={'AUTO_TRIM_PREPARE': {'wipe_count': setting}})
        st['gcode_macro _CLIENT_VARIABLE'] = dict(self.CLIENT)
        st['toolhead'] = {'max_velocity': 500.0, 'max_accel': 12000.0}
        return render('_AUTO_TRIM_RUBBER_WIPE', st, {'COUNT': str(count)} if count is not None else {})

    def test_full_wipe_with_knocks_and_fast_passes(self):
        out = self.wipe()
        self.assertEqual(out.count('F5000'), 6)          # three knocks at the chute
        self.assertEqual(out.count('X80 F22000'), 3)     # fast passes
        self.assertEqual(out.count('G1 E-2 F350'), 1)
        self.assertIn('SET_VELOCITY_LIMIT VELOCITY=500.0 ACCEL=12000.0', out)

    def test_wipe_count_setting_repeats_the_passes_and_retracts_once(self):
        out = self.wipe(setting=3)
        self.assertEqual(out.count('X80 F22000'), 9)
        self.assertEqual(out.count('X81 F6000'), 9)
        self.assertEqual(out.count('F5000'), 6)
        self.assertEqual(out.count('G1 E-2 F350'), 1)

    def test_every_wipe_uses_the_one_setting(self):
        cfg = open(__import__('os').path.join(__import__('os').path.dirname(__file__), '..', 'auto_trim.cfg')).read()
        calls = [l.strip() for l in cfg.splitlines() if l.strip().startswith('_AUTO_TRIM_RUBBER_WIPE')]
        self.assertTrue(calls)
        self.assertTrue(all(c == '_AUTO_TRIM_RUBBER_WIPE COUNT={wipe_n}' for c in calls), calls)
        self.assertNotIn('rubber_wipe', cfg)


class KeepSavedMeshTests(unittest.TestCase):
    def keep(self, **kw):
        return render('_AUTO_TRIM_KEEP_MESH', state_for(**kw)).strip()

    def test_loads_the_saved_mesh_when_none_is_loaded(self):
        self.assertIn('BED_MESH_PROFILE LOAD=auto', self.keep(memory=SAVED, config=SAVED))

    def test_leaves_a_loaded_mesh_alone(self):
        self.assertEqual(self.keep(memory=SAVED, config=SAVED, loaded='default'), '')

    def test_never_loads_a_mesh_zmod_built(self):
        self.assertEqual(self.keep(memory=ZMOD_HOT, config=SAVED), '')
        self.assertEqual(self.keep(memory=ZMOD_HOT, config=None), '')

    def test_nothing_saved_nothing_loaded(self):
        self.assertEqual(self.keep(), '')

    def test_can_be_turned_off(self):
        self.assertEqual(self.keep(memory=SAVED, config=SAVED, overrides={'AUTO_TRIM_PREPARE': {'keep_saved_mesh': False}}), '')

    def test_other_profile_name(self):
        st = state_for(overrides={'AUTO_TRIM_PREPARE': {'saved_profile': 'pei'}})
        st['bed_mesh']['profiles'] = {'pei': {'points': SAVED}}
        st['configfile']['settings']['bed_mesh pei'] = {'points': tuple(tuple(r) for r in SAVED)}
        self.assertIn('BED_MESH_PROFILE LOAD=pei', render('_AUTO_TRIM_KEEP_MESH', st))


def with_choice(state, name, saved=('auto', 'pei')):
    """trim_saved_mesh set by AUTO_TRIM_SAVED_MESH; saved: the meshes in printer.cfg."""
    state['save_variables']['variables'] = dict(OK_VARS, trim_saved_mesh=name)
    for n in saved:
        state['configfile']['settings']['bed_mesh ' + n] = {'points': tuple(tuple(r) for r in SAVED)}
        state['bed_mesh']['profiles'][n] = {'points': SAVED}
    return state


class SavedMeshChoiceTests(unittest.TestCase):
    def cmd(self, state, **params):
        return render('AUTO_TRIM_SAVED_MESH', state, {k: str(v) for k, v in params.items()})

    def test_shows_the_current_choice_and_the_saved_meshes(self):
        out = self.cmd(with_choice(state_for(), ''))
        self.assertIn("saved mesh 'auto' (saved_profile in auto_trim.cfg)", out)
        self.assertIn('Saved meshes: auto, pei', out)

    def test_name_is_stored_and_the_old_kept_mesh_swapped(self):
        st = with_choice(state_for(loaded='auto'), '')
        out = self.cmd(st, NAME='pei')
        self.assertIn("""SAVE_VARIABLE VARIABLE=trim_saved_mesh VALUE='"pei"'""", out)
        self.assertIn('BED_MESH_CLEAR', out)
        self.assertIn('_AUTO_TRIM_KEEP_MESH', out)
        self.assertIn("saved mesh is now 'pei'", out)

    def test_a_name_not_saved_yet_warns(self):
        out = self.cmd(with_choice(state_for(), ''), NAME='textured')
        self.assertIn('PREFIX="!!"', out)
        self.assertIn('AUTO_TRIM_MESH_CALIBRATE', out)

    def test_bad_names_and_printing_are_refused(self):
        with self.assertRaises(Raised):
            self.cmd(with_choice(state_for(), ''), NAME='my mesh!')
        st = with_choice(state_for(), '')
        st['print_stats'] = {'state': 'printing'}
        with self.assertRaises(Raised):
            self.cmd(st, NAME='pei')

    def test_reset_goes_back_to_saved_profile(self):
        out = self.cmd(with_choice(state_for(), 'pei'), RESET=1)
        self.assertIn("""SAVE_VARIABLE VARIABLE=trim_saved_mesh VALUE='""'""", out)
        self.assertIn("saved mesh is now 'auto'", out)

    def test_the_choice_is_what_gets_kept_loaded_and_used(self):
        st = with_choice(state_for(), 'pei')
        self.assertIn('BED_MESH_PROFILE LOAD=pei', render('_AUTO_TRIM_KEEP_MESH', st))
        out = render('AUTO_TRIM_PREPARE', st, {'MATERIAL': 'PETG', 'MESH': 'SAVED'})
        self.assertIn('BED_MESH_PROFILE LOAD=pei', out)


if __name__ == '__main__':
    unittest.main()
