"""Auto Trim for Forge-X 1.7.0: a saved mesh chosen by name in the start G-code (as in Auto Trim for zMod 3.9.26).

Forge-X's own START_PRINT takes MESH=<name of a saved mesh>, for example one per filament (PLA_profile). Auto Trim
measures the bed after START_PRINT, so its mesh is chosen on the AUTO_TRIM_PREPARE line:

- SAVED_MESH=<name> picks the saved mesh for that print, for MESH=AUTO and SAVED
- MESH=<name> is short for MESH=SAVED SAVED_MESH=<name>
- a name printer.cfg has no mesh for gives a KAMP mesh and a line saying how to save one, not a stop
- AUTO_TRIM_MESH_CALIBRATE NAME=<name> saves its mesh under that name

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import unittest

from test_forgex_macros import BIG_PART, FX141, FX142, KLIPPER, MACROS, OWN, SMALL_PART, Raised, commands_in, info, render, state_for

AUTO = [[0.0, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]
SIXTY = [[0.01, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]
OTHER = [[0.05, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]


def state(saved=('auto', '60'), memory=None, small=False, chosen=None, start=None, overrides=None, version='1.4.2'):
    """saved: meshes in printer.cfg (and loaded from it); memory: meshes that exist or differ in this session only."""
    st = state_for(version, objects=SMALL_PART if small else BIG_PART, start=start, overrides=overrides,
                   variables={'trim_saved_mesh': chosen} if chosen else {})
    points = {'auto': AUTO, '60': SIXTY}
    for name in saved:
        st['bed_mesh']['profiles'][name] = {'points': [list(r) for r in points.get(name, AUTO)]}
        # Klipper lowers the section names in configfile.settings, and keeps them in the profiles
        st['configfile']['settings']['bed_mesh ' + name.lower()] = {'points': tuple(tuple(r) for r in points.get(name, AUTO))}
    for name, pts in (memory or {}).items():
        st['bed_mesh']['profiles'][name] = {'points': pts}
    return st


def prepare(params, **kw):
    return render('AUTO_TRIM_PREPARE', state(**kw), dict(params, MATERIAL='PLA'))


def meshed(out):
    """The command that gave this print its mesh."""
    names = ('_KAMP_BED_MESH_CALIBRATE', 'BED_MESH_PROFILE LOAD', 'BED_MESH_CALIBRATE')
    return [l.strip() for l in out.splitlines() if l.strip().startswith(names)]


def missing(out):
    return [l for l in info(out) if 'no saved mesh named' in l]


def preparing(out):
    return next(l for l in info(out) if 'preparing' in l)


class NameOnTheStartLineTests(unittest.TestCase):

    def test_auto_uses_the_named_mesh_for_a_large_print(self):
        for version in ('1.4.2', '1.4.1'):
            with self.subTest(version=version):
                out = prepare({'MESH': 'AUTO', 'SAVED_MESH': '60'}, version=version)
                self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=60'])
                self.assertIn('_AUTO_TRIM_SAVED_VERIFY', out)       # still checked at 5 points
                self.assertEqual(missing(out), [])
                self.assertEqual(commands_in(out) - (FX142 if version == '1.4.2' else FX141) - OWN - KLIPPER, set())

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

    def test_forgex_filament_profiles(self):
        # Forge-X's guide: AUTO_FULL_BED_LEVEL ... PROFILE=PLA_profile, then MESH={filament_type[0]}_profile
        for name in ('PLA_profile', 'pla_profile'):
            with self.subTest(name=name):
                out = prepare({'MESH': 'AUTO', 'SAVED_MESH': name}, saved=('auto', 'PLA_profile'))
                self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=PLA_profile'])
                self.assertEqual(missing(out), [])

    def test_upper_and_lower_case_do_not_matter(self):
        # also for the mesh AUTO_TRIM_SAVED_MESH picked: before, MESH=SAVED stopped the print for PEI
        self.assertEqual(meshed(prepare({'MESH': 'SAVED'}, saved=('pei',), chosen='PEI')), ['BED_MESH_PROFILE LOAD=pei'])

    def test_the_exact_name_wins(self):
        out = prepare({'MESH': 'pei'}, saved=('PEI', 'pei'))
        self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=pei'])

    def test_wins_over_the_chosen_mesh_for_this_print_only(self):
        out = prepare({'MESH': 'SAVED', 'SAVED_MESH': '60'}, chosen='auto')
        self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=60'])
        self.assertNotIn('SAVE_VARIABLE', out)

    def test_without_a_name_nothing_changes(self):
        self.assertEqual(meshed(prepare({'MESH': 'AUTO'})), ['BED_MESH_PROFILE LOAD=auto'])
        self.assertEqual(meshed(prepare({'MESH': 'AUTO'}, chosen='60')), ['BED_MESH_PROFILE LOAD=60'])
        self.assertEqual(meshed(prepare({})), ['_KAMP_BED_MESH_CALIBRATE'])
        self.assertEqual(meshed(prepare({'MESH': '', 'SAVED_MESH': ''})), ['_KAMP_BED_MESH_CALIBRATE'])
        # Forge-X's own MESH= on START_PRINT stays Forge-X's
        self.assertEqual(meshed(prepare({'MESH': 'AUTO'}, start={'zmesh': '60'})), ['BED_MESH_PROFILE LOAD=auto'])

    def test_mode_names_stay_modes(self):
        # a mesh called 'auto' exists: MESH=auto is still the AUTO mode
        self.assertEqual(meshed(prepare({'MESH': 'auto'}, small=True)), ['_KAMP_BED_MESH_CALIBRATE'])
        self.assertEqual(meshed(prepare({'MESH': 'full'})), ['BED_MESH_CALIBRATE PROFILE=default'])

    def test_the_mesh_setting_can_be_a_name(self):
        template, own = MACROS['AUTO_TRIM_PREPARE']
        out = template.render(dict(own, mesh='60', printer=state(), params={'MATERIAL': 'PLA'}, action_raise_error=None))
        self.assertEqual(meshed(out), ['BED_MESH_PROFILE LOAD=60'])

    def test_shape_is_for_zmod(self):
        with self.assertRaises(Raised) as e:
            prepare({'MESH': 'shape'})
        self.assertIn('only in the zMod edition', str(e.exception))


class NoSuchMeshTests(unittest.TestCase):

    def test_kamp_instead_and_how_to_save_one(self):
        for params in ({'MESH': 'AUTO', 'SAVED_MESH': '80'}, {'MESH': 'SAVED', 'SAVED_MESH': '80'}, {'MESH': '80'}):
            with self.subTest(params=params):
                out = prepare(params)
                self.assertEqual(meshed(out), ['_KAMP_BED_MESH_CALIBRATE'])
                self.assertIn('KAMP mesh', preparing(out))
                self.assertNotIn('replaced', preparing(out))
                self.assertEqual(len(missing(out)), 1)
                self.assertIn("no saved mesh named '80'", missing(out)[0])
                self.assertIn('AUTO_TRIM_MESH_CALIBRATE BED=60 NAME=80', missing(out)[0])

    def test_a_mesh_not_kept_with_save_config_is_not_a_saved_one(self):
        # START_PRINT MESH=80 without SKIP_LEVELING: Forge-X probes one and keeps it for the session only
        out = prepare({'MESH': 'AUTO', 'SAVED_MESH': '80'}, memory={'80': OTHER}, start={'zmesh': '80'})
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
        with self.assertRaises(Raised) as e:
            prepare({'MESH': 'SAVED'}, saved=())
        self.assertIn('MESH=SAVED needs a saved bed mesh named', str(e.exception))


class SaveUnderANameTests(unittest.TestCase):

    def calibrate(self, chosen=None, saved=('auto', '60'), **params):
        st = state(chosen=chosen, saved=saved)
        st['heater_bed'] = {'temperature': 25.0, 'target': 0.0}
        st['print_stats']['state'] = 'standby'
        return render('AUTO_TRIM_MESH_CALIBRATE', st, dict({'BED': '80'}, **params))

    def run_mesh(self, profile, chosen=None):
        st = state(chosen=chosen, overrides={'AUTO_TRIM_MESH_CALIBRATE': {'profile': profile, 'active': True}})
        out = render('_AUTO_TRIM_MESH_CALIBRATE_RUN', st)
        return next(l.strip() for l in out.splitlines() if l.strip().startswith('BED_MESH_CALIBRATE')), out

    def test_name_is_kept_for_the_mesh(self):
        for name in ('80', 'PLA_profile'):
            with self.subTest(name=name):
                out = self.calibrate(NAME=name)
                self.assertIn("VARIABLE=profile VALUE='\"%s\"'" % name, out)
                self.assertIn("saved as '%s'" % name, out)
                line, out = self.run_mesh(name)
                self.assertEqual(line, 'BED_MESH_CALIBRATE PROFILE=' + name)
                self.assertIn("saved as '%s'" % name, out)

    def test_without_a_name_the_mesh_in_use(self):
        for chosen, name in ((None, 'auto'), ('pei', 'pei')):
            with self.subTest(chosen=chosen):
                out = self.calibrate(chosen=chosen)
                self.assertIn("VARIABLE=profile VALUE='\"%s\"'" % name, out)     # not the name of an earlier run
                self.assertIn("saved as '%s'" % name, out)
                self.assertEqual(self.run_mesh('', chosen=chosen)[0], 'BED_MESH_CALIBRATE PROFILE=' + name)

    def test_no_second_mesh_that_differs_only_in_case(self):
        for params in ({'NAME': 'pla_profile'}, {'chosen': 'PLA_PROFILE'}):
            with self.subTest(params=params):
                out = self.calibrate(saved=('auto', 'PLA_profile'), **params)
                self.assertIn("VARIABLE=profile VALUE='\"PLA_profile\"'", out)
                self.assertIn("saved as 'PLA_profile'", out)

    def test_names_that_are_not_profile_names(self):
        for bad in ('[bed]', 'a b', 'x"y'):
            with self.subTest(bad=bad), self.assertRaises(Raised) as e:
                self.calibrate(NAME=bad)
            self.assertIn('NAME is a bed mesh profile name', str(e.exception))


if __name__ == '__main__':
    unittest.main()
