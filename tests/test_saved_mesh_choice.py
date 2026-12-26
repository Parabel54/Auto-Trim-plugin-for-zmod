"""Auto Trim 3.9.26: a saved mesh chosen by name in the start G-code, for example one per bed temperature.

zMod's START_PRINT takes MESH=<name of a saved mesh> (its users pass the bed temperature from the slicer).
Auto Trim's MESH= took only its modes, a mesh name stopped the print, and the saved mesh could not be changed
from the start G-code. Now, on the AUTO_TRIM_PREPARE line:

- SAVED_MESH=<name> picks the saved mesh for that print, for MESH=AUTO, SAVED and SHAPE
- MESH=<name> is short for MESH=SAVED SAVED_MESH=<name>
- a name printer.cfg has no mesh for gives a KAMP mesh and a line saying how to save one, not a stop
- AUTO_TRIM_MESH_CALIBRATE NAME=<name> saves its mesh under that name

Run: python3 -m pytest tests     (needs jinja2, pytest)
"""
import unittest

from test_klipper_detection import MACROS, Raised
from test_start_print_mesh import NEW_START, OK_VARS, SAVED, lines, preparing, render, state_for

SIXTY = [[0.01, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]
OTHER = [[0.05, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]
SMALL = [{'name': 'part', 'polygon': [[100.0, 100.0], [110.0, 100.0], [110.0, 110.0], [100.0, 110.0]]}]


def state(saved=('auto', '60'), memory=None, small=False, chosen=None, start=None, overrides=None):
    """saved: meshes in printer.cfg (and loaded from it); memory: meshes that exist or differ in this session only."""
    st = state_for(start=start, overrides=overrides)
    points = {'auto': SAVED, '60': SIXTY}
    st['bed_mesh']['profiles'] = {}
    for name in saved:
        st['bed_mesh']['profiles'][name] = {'points': [list(r) for r in points.get(name, SAVED)]}
        st['configfile']['settings']['bed_mesh ' + name.lower()] = {'points': tuple(tuple(r) for r in points.get(name, SAVED))}
    for name, pts in (memory or {}).items():
        st['bed_mesh']['profiles'][name] = {'points': pts}
    if small:
        st['exclude_object'] = {'objects': SMALL}
    st['save_variables'] = {'variables': dict(OK_VARS, **({'trim_saved_mesh': chosen} if chosen else {}))}
    return st


def prepare(params, **kw):
    return render('AUTO_TRIM_PREPARE', state(**kw), dict(params, MATERIAL='PLA'))


def meshed(out):
    """The command that gave this print its mesh."""
    names = ('_KAMP_BED_MESH_CALIBRATE', 'BED_MESH_PROFILE LOAD', '_BED_MESH_CALIBRATE', 'AUTO_TRIM_SHAPE_MESH')
    return [l.strip() for l in out.splitlines() if l.strip().startswith(names)]


def missing(out):
    return [l for l in lines(out, 'info') if 'no saved mesh named' in l]


class NameOnTheStartLineTests(unittest.TestCase):

    def test_auto_uses_the_named_mesh_for_a_large_print(self):
        out = prepare({'MESH': 'AUTO', 'SAVED_MESH': '60'})
        self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=60'])
        self.assertIn('_AUTO_TRIM_SAVED_VERIFY', out)       # still checked at 5 points
        self.assertEqual(missing(out), [])

    def test_auto_still_uses_kamp_for_a_small_print(self):
        for name in ('60', '80'):
            out = prepare({'MESH': 'AUTO', 'SAVED_MESH': name}, small=True)
            self.assertEqual(meshed(out), ['_KAMP_BED_MESH_CALIBRATE'])
            self.assertEqual(missing(out), [])              # the saved mesh would not have been used anyway

    def test_a_mesh_name_as_mesh(self):
        for small in (False, True):
            self.assertEqual(meshed(prepare({'MESH': '60'}, small=small)), ['BED_MESH_PROFILE LOAD=60'])

    def test_saved_with_a_name(self):
        self.assertEqual(meshed(prepare({'MESH': 'SAVED', 'SAVED_MESH': '60'})), ['BED_MESH_PROFILE LOAD=60'])

    def test_shape_uses_the_named_base(self):
        out = prepare({'MESH': 'SHAPE', 'SAVED_MESH': '60'})
        self.assertIn('AUTO_TRIM_SHAPE_MESH PROFILE=60', meshed(out)[0])
        out = prepare({'MESH': 'SHAPE', 'SAVED_MESH': '80'})
        self.assertIn('the shape mesh is filled in from its own points', missing(out)[0])

    def test_wins_over_the_chosen_mesh_for_this_print_only(self):
        out = prepare({'MESH': 'SAVED', 'SAVED_MESH': '60'}, chosen='auto')
        self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=60'])
        self.assertNotIn('SAVE_VARIABLE', out)

    def test_without_a_name_nothing_changes(self):
        self.assertEqual(meshed(prepare({'MESH': 'AUTO'})), ['BED_MESH_PROFILE LOAD=auto'])
        self.assertEqual(meshed(prepare({'MESH': 'AUTO'}, chosen='60')), ['BED_MESH_PROFILE LOAD=60'])
        self.assertEqual(meshed(prepare({})), ['_KAMP_BED_MESH_CALIBRATE'])
        self.assertEqual(meshed(prepare({'MESH': '', 'SAVED_MESH': ''})), ['_KAMP_BED_MESH_CALIBRATE'])
        # zMod's own MESH= on START_PRINT stays zMod's
        self.assertEqual(meshed(prepare({'MESH': 'AUTO'}, start=dict(NEW_START, zmesh='60'))), ['BED_MESH_PROFILE LOAD=auto'])

    def test_mode_names_stay_modes(self):
        # a mesh called 'auto' exists: MESH=auto is still the AUTO mode
        self.assertEqual(meshed(prepare({'MESH': 'auto'}, small=True)), ['_KAMP_BED_MESH_CALIBRATE'])
        self.assertEqual(meshed(prepare({'MESH': 'full'})), ['_BED_MESH_CALIBRATE PROFILE=default'])

    def test_the_mesh_setting_can_be_a_name(self):
        template, own = MACROS['AUTO_TRIM_PREPARE']
        out = template.render(dict(own, mesh='60', printer=state(), params={'MATERIAL': 'PLA'},
                                   action_raise_error=lambda m: (_ for _ in ()).throw(Raised(m))))
        self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=60'])


class NoSuchMeshTests(unittest.TestCase):

    def test_kamp_instead_and_how_to_save_one(self):
        for params in ({'MESH': 'AUTO', 'SAVED_MESH': '80'}, {'MESH': 'SAVED', 'SAVED_MESH': '80'}, {'MESH': '80'}):
            with self.subTest(params=params):
                out = prepare(params)
                self.assertEqual(meshed(out), ['_KAMP_BED_MESH_CALIBRATE'])
                self.assertIn('KAMP mesh', preparing(out))
                self.assertEqual(len(missing(out)), 1)
                self.assertIn("no saved mesh named '80'", missing(out)[0])
                self.assertIn('AUTO_TRIM_MESH_CALIBRATE BED=70 NAME=80', missing(out)[0])

    def test_a_mesh_zmod_just_built_is_not_a_saved_one(self):
        # START_PRINT MESH=80 without a saved 80: zMod probes one and keeps it for the session only
        out = prepare({'MESH': 'AUTO', 'SAVED_MESH': '80'}, memory={'80': OTHER}, start=dict(NEW_START, zmesh='80'))
        self.assertEqual(meshed(out), ['_KAMP_BED_MESH_CALIBRATE'])
        self.assertEqual(len(missing(out)), 1)

    def test_a_named_mesh_replaced_in_this_session(self):
        out = prepare({'MESH': '60'}, memory={'60': OTHER})
        self.assertEqual(meshed(out), ['_KAMP_BED_MESH_CALIBRATE'])
        self.assertIn('replaced in this session', preparing(out))
        self.assertEqual(missing(out), [])

    def test_a_placeholder_the_slicer_did_not_fill_in(self):
        out = prepare({'MESH': 'SAVED', 'SAVED_MESH': '[bed_temperature_initial_layer_single]'})
        self.assertEqual(meshed(out), ['_KAMP_BED_MESH_CALIBRATE'])
        self.assertNotIn('NAME=', missing(out)[0])

    def test_plain_saved_without_any_mesh_still_stops(self):
        with self.assertRaises(Raised):
            prepare({'MESH': 'SAVED'}, saved=())


class SaveUnderANameTests(unittest.TestCase):

    def calibrate(self, **params):
        st = state()
        st['heater_bed'] = {'temperature': 25.0}
        return render('AUTO_TRIM_MESH_CALIBRATE', st, dict({'BED': '80'}, **params))

    def run_mesh(self, profile, chosen=None):
        st = state(chosen=chosen, overrides={'AUTO_TRIM_MESH_CALIBRATE': {'profile': profile, 'active': True}})
        return next(l.strip() for l in render('_AUTO_TRIM_MESH_CALIBRATE_RUN', st).splitlines()
                    if l.strip().startswith('_BED_MESH_CALIBRATE'))

    def test_name_is_kept_for_the_mesh(self):
        out = self.calibrate(NAME='80')
        self.assertIn("VARIABLE=profile VALUE='\"80\"'", out)
        self.assertIn("saved as '80'", out)
        self.assertEqual(self.run_mesh('80'), '_BED_MESH_CALIBRATE PROFILE=80')

    def test_without_a_name_the_mesh_in_use(self):
        out = self.calibrate()
        self.assertIn("VARIABLE=profile VALUE='\"\"'", out)     # clears the name of an earlier run
        self.assertIn("saved as 'auto'", out)
        self.assertEqual(self.run_mesh(''), '_BED_MESH_CALIBRATE PROFILE=auto')
        self.assertEqual(self.run_mesh('', chosen='pei'), '_BED_MESH_CALIBRATE PROFILE=pei')

    def test_names_that_are_not_profile_names(self):
        for bad in ('[bed]', 'a b', 'x"y'):
            with self.subTest(bad=bad), self.assertRaises(Raised):
                self.calibrate(NAME=bad)


if __name__ == '__main__':
    unittest.main()
