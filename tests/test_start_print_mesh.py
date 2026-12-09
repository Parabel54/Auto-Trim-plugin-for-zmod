"""Auto Trim: what AUTO_TRIM_PREPARE says and does about zMod's START_PRINT mesh.

zMod 1.7.7 and older have SKIP_LEVELING on START_PRINT (variable zskip_leveling). zMod 1.7.8 removed it:
START_PRINT then probes a full mesh whenever none is loaded and stores it as 'auto', replacing a saved
'auto' for the session. MESH=<profile> on START_PRINT (zMod's option) loads the saved mesh instead.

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


def prepare(start, memory=None, config=None, params=None):
    """Render AUTO_TRIM_PREPARE. memory: the 'auto' mesh in this session; config: the one in printer.cfg."""
    state = {'gcode_macro ' + n: dict(v) for n, (_, v) in MACROS.items()}
    state['gcode_macro _START_PRINT'] = dict(start)
    settings = {'bed_mesh': {'probe_count': [9, 9], 'mesh_min': [0.0, 0.0], 'mesh_max': [215.0, 215.0]}}
    if config is not None:
        settings['bed_mesh auto'] = {'points': tuple(tuple(r) for r in config)}   # Klipper's getlists: tuples
    state.update(save_variables={'variables': OK_VARS}, configfile={'settings': settings},
                 bed_mesh={'profiles': {'auto': {'points': memory}} if memory is not None else {}, 'profile_name': ''},
                 gcode={'commands': COMMANDS}, exclude_object={'objects': WHOLE_BED},
                 toolhead={'estimated_print_time': 100.0})
    def fail(msg):
        raise Raised(msg)
    template, own = MACROS['AUTO_TRIM_PREPARE']
    return template.render(dict(own, printer=state, params=dict(params or {}, MATERIAL='PETG'), action_raise_error=fail))


def notices(out):
    return [l.split('MSG="', 1)[1] for l in out.splitlines() if 'PREFIX="!!"' in l]


def preparing(out):
    return next(l for l in out.splitlines() if 'AUTO TRIM: preparing' in l)


class StartPrintMeshTests(unittest.TestCase):
    def test_old_zmod_with_skip_leveling_says_nothing(self):
        out = prepare(dict(OLD_START, zskip_leveling=True), memory=SAVED, config=SAVED, params={'MESH': 'AUTO'})
        self.assertEqual(notices(out), [])
        self.assertIn('SAVED mesh', preparing(out))

    def test_old_zmod_without_skip_leveling_asks_for_it(self):
        out = prepare(OLD_START, params={'MESH': 'KAMP'})
        self.assertTrue(any('should have SKIP_LEVELING=True' in n for n in notices(out)), notices(out))

    def test_new_zmod_without_mesh_asks_for_mesh_auto(self):
        out = prepare(NEW_START, params={'MESH': 'KAMP'})
        msgs = notices(out)
        self.assertTrue(any('removed in zMod 1.7.8' in n and 'MESH=auto' in n for n in msgs), msgs)
        self.assertFalse(any('should have SKIP_LEVELING' in n for n in msgs), msgs)

    def test_new_zmod_with_mesh_auto_and_a_saved_mesh_is_quiet(self):
        out = prepare(dict(NEW_START, zmesh='auto'), memory=SAVED, config=SAVED, params={'MESH': 'AUTO'})
        self.assertEqual(notices(out), [])
        self.assertIn('SAVED mesh', preparing(out))

    def test_new_zmod_mesh_auto_without_a_saved_mesh_says_to_calibrate(self):
        # zMod built 'auto' itself ("not found"): it is only in memory
        out = prepare(dict(NEW_START, zmesh='auto'), memory=ZMOD_HOT, config=None, params={'MESH': 'KAMP'})
        msgs = notices(out)
        self.assertTrue(any('no saved mesh' in n and 'AUTO_TRIM_MESH_CALIBRATE BED=70' in n for n in msgs), msgs)

    def test_a_replaced_saved_mesh_is_not_used_by_auto(self):
        # the reported case: zMod probed hot and stored it as 'auto' over the saved one
        out = prepare(NEW_START, memory=ZMOD_HOT, config=SAVED, params={'MESH': 'AUTO'})
        self.assertIn('KAMP mesh', preparing(out))
        self.assertTrue(any('replaced in this session' in n for n in notices(out)), notices(out))
        self.assertNotIn('BED_MESH_PROFILE LOAD=auto', out)

    def test_a_replaced_saved_mesh_turns_saved_into_kamp(self):
        out = prepare(NEW_START, memory=ZMOD_HOT, config=SAVED, params={'MESH': 'SAVED'})
        self.assertIn('KAMP mesh (SAVED: the saved mesh was replaced in this session)', preparing(out))
        self.assertIn('_KAMP_BED_MESH_CALIBRATE', out)

    def test_shape_keeps_going_and_says_which_base_it_has(self):
        out = prepare(NEW_START, memory=ZMOD_HOT, config=SAVED, params={'MESH': 'SHAPE'})
        self.assertIn('AUTO_TRIM_SHAPE_MESH PROFILE=auto', out)
        self.assertTrue(any('shape mesh base' in n for n in notices(out)), notices(out))

    def test_an_unchanged_saved_mesh_is_still_used(self):
        # list (session) against tuple (printer.cfg): the same values are the same mesh
        out = prepare(dict(NEW_START, zmesh='auto'), memory=[list(r) for r in SAVED], config=SAVED, params={'MESH': 'SAVED'})
        self.assertIn('SAVED mesh', preparing(out))
        self.assertIn('BED_MESH_PROFILE LOAD=auto', out)

    def test_force_flags_are_still_reported(self):
        out = prepare(dict(NEW_START, zmesh='auto', zforce_leveling=True), memory=SAVED, config=SAVED, params={'MESH': 'KAMP'})
        self.assertTrue(any('FORCE_KAMP or FORCE_LEVELING' in n for n in notices(out)), notices(out))


if __name__ == '__main__':
    unittest.main()
