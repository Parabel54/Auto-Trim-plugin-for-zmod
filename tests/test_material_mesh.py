"""Auto Trim for Forge-X 1.8.0: the saved mesh named after the material (as in Auto Trim for zMod 3.9.28).

- a saved mesh named after the filament type (MATERIAL=) is used for that material, with MESH=SAVED and MESH=AUTO
- a print with several materials uses the mesh of the one the bed is heated for (material_beds)
- material_mesh, MATERIAL_MESH=: AUTO, REQUIRED or OFF
- MESH=AUTO without the usual saved mesh: 'default', else a KAMP mesh
- a calibration that stops with an error turns the heaters off

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import unittest

from test_forgex_macros import BIG_PART, CP, FX141, FX142, KLIPPER, MACROS, OWN, SMALL_PART, Raised, commands_in, info, render, state_for

POINTS = [[0.0, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]
OTHER = [[0.05, 0.1, 0.2], [0.1, 0.2, 0.3], [0.2, 0.3, 0.4]]


def prepare(material, mode='SAVED', bed=None, saved=('auto', 'PLA', 'PETG', 'ASA'), session=(), chosen=None, small=False,
            setting=None, replaced=(), beds=None, version='1.4.2', **params):
    """saved: meshes in printer.cfg; session: only in memory; chosen: AUTO_TRIM_SAVED_MESH's choice;
    beds: temperatures AUTO_TRIM_MESH_CALIBRATE remembered."""
    variables = {'trim_saved_mesh': chosen} if chosen else {}
    for k, v in (beds or {}).items():
        variables['mesh_bed_' + k] = v if isinstance(v, list) else [v, round(sum(map(sum, POINTS)), 3)]
    st = state_for(version, objects=SMALL_PART if small else BIG_PART, variables=variables)
    for name in saved:
        st['configfile']['settings']['bed_mesh ' + name.lower()] = {'points': tuple(tuple(r) for r in POINTS)}
    for name in tuple(saved) + tuple(session):
        st['bed_mesh']['profiles'][name] = {'points': [list(r) for r in (OTHER if name in replaced else POINTS)]}
    params = dict(params, MESH=mode, **({'MATERIAL': material} if material else {}))
    if bed is not None:
        params['BED_TEMP'] = str(bed)

    def fail(msg):
        raise Raised(msg)
    template, own = MACROS['AUTO_TRIM_PREPARE']
    own = dict(own, **({'material_mesh': setting} if setting else {}))       # as if edited in auto_trim.cfg
    return template.render(dict(own, printer=st, params=params, action_raise_error=fail))


def used(out):
    """The saved mesh the print uses, or None when it probes its own."""
    loads = [l.strip().split('=', 1)[1] for l in out.splitlines() if l.strip().startswith('BED_MESH_PROFILE LOAD=')]
    kamp = '_KAMP_BED_MESH_CALIBRATE' in [l.strip() for l in out.splitlines()]
    assert bool(loads) != kamp, out
    return loads[0] if loads else None


def mesh(*args, **kw):
    return used(prepare(*args, **kw))


def preparing(out):
    return next(l for l in info(out) if 'preparing' in l)


class PickedByMaterial(unittest.TestCase):

    def test_the_mesh_named_after_the_material_is_used(self):
        for version, known in (('1.4.2', FX142), ('1.4.1', FX141)):
            for mode in ('SAVED', 'AUTO'):
                out = prepare('ASA', mode, version=version)
                self.assertEqual(used(out), 'ASA')
                self.assertTrue(any("saved mesh 'ASA' picked for ASA" in l for l in info(out)))
                self.assertIn('_AUTO_TRIM_SAVED_VERIFY', out)               # checked at 5 points like any saved mesh
                self.assertEqual(commands_in(out) - known - OWN - KLIPPER, set())

    def test_capitals_and_dashes(self):
        for name, material in (('asa', 'ASA'), ('ASA', 'asa'), ('PLA_CF', 'PLA-CF'), ('pla-cf', 'PLA_CF')):
            self.assertEqual(mesh(material, saved=('auto', name)), name)
        for order in (('auto', 'PLA_CF', 'PLA-CF'), ('auto', 'PLA-CF', 'PLA_CF')):
            self.assertEqual(mesh('PLA-CF', saved=order), 'PLA-CF')

    def test_similar_names_do_not_match(self):
        for name, material in (('asa_100', 'ASA'), ('PLA', 'PLA-CF'), ('PLA-CF', 'PLA'), ('PLA_profile', 'PLA')):
            self.assertEqual(mesh(material, saved=('auto', name)), 'auto')

    def test_no_mesh_for_the_material_uses_the_usual_one(self):
        out = prepare('PETG', saved=('auto', 'ASA'))
        self.assertEqual(used(out), 'auto')
        self.assertTrue(any("saved mesh 'auto' (no saved mesh is named PETG)" in l for l in info(out)))

    def test_what_wins(self):
        kw = dict(saved=('auto', 'pei', 'ASA'))
        self.assertEqual(mesh('ASA', chosen='pei', **kw), 'ASA')
        self.assertEqual(mesh('PETG', chosen='PEI', **kw), 'pei')
        self.assertEqual(mesh('ASA', SAVED_MESH='auto', **kw), 'auto')
        self.assertEqual(mesh('ASA', 'pei', **kw), 'pei')

    def test_only_saved_meshes(self):
        self.assertEqual(mesh('ASA', saved=('auto',), session=('ASA',)), 'auto')
        out = prepare('ASA', replaced=('ASA',))
        self.assertIsNone(used(out))
        self.assertIn('KAMP mesh', preparing(out))

    def test_no_material_given(self):
        out = prepare('')
        self.assertEqual(used(out), 'auto')
        self.assertNotIn('picked for', out)

    def test_kamp_and_full_stay(self):
        self.assertIsNone(mesh('ASA', 'KAMP'))
        self.assertNotIn('BED_MESH_PROFILE LOAD', prepare('ASA', 'FULL'))


class SeveralMaterials(unittest.TestCase):
    """OrcaSlicer heats the bed for the hottest material of the first layer: the mesh follows the bed temperature."""

    def test_the_hottest_material_decides_whatever_the_print_starts_with(self):
        for mode in ('SAVED', 'AUTO'):
            for beds in (None, {'pla': 60, 'petg': 80, 'asa': 100}):
                for first, bed, want in (('PLA', 100, 'ASA'), ('PETG', 100, 'ASA'), ('ASA', 100, 'ASA'), ('PLA', 80, 'PETG'), ('PETG', 80, 'PETG'),
                                         ('PLA', 60, 'PLA'), ('TPU', 100, 'ASA'), ('PLA-CF', 100, 'ASA'), ('PLA+', 80, 'PETG')):
                    self.assertEqual(mesh(first, mode, bed, beds=beds), want, (mode, beds, first, bed))

    def test_the_console_says_why(self):
        out = prepare('PLA', bed=100)
        self.assertTrue(any("saved mesh 'ASA' picked for the bed temperature of this print, 100 C (it starts with PLA" in l for l in info(out)))
        self.assertIn('AUTO: saved mesh for a bed at 100 C', preparing(prepare('PLA', 'AUTO', 100)))

    def test_prints_with_one_material_keep_their_own_mesh(self):
        for material, temps in (('PLA', (45, 55, 60, 65, 70)), ('PETG', (65, 70, 75, 80, 85, 90)), ('ASA', (80, 90, 100, 110)), ('TPU', (35, 50, 60))):
            for bed in temps:
                for mode in ('SAVED', 'AUTO'):
                    self.assertEqual(mesh(material, mode, bed, saved=('auto', 'PLA', 'PETG', 'ASA', 'TPU')), material, (material, bed, mode))

    def test_close_temperatures_when_they_are_known(self):
        known = {'pla': 60, 'petg': 70, 'asa': 100}
        for first, bed, want in (('PLA', 70, 'PETG'), ('PLA', 65, 'PLA'), ('PETG', 75, 'PETG')):
            self.assertEqual(mesh(first, bed=bed, beds=known), want)
        self.assertEqual(mesh('PLA', bed=90, beds={'pla': 60, 'petg': 90, 'asa': 105}), 'PETG')
        for order in (('auto', 'PLA', 'ABS', 'ASA'), ('auto', 'ASA', 'ABS', 'PLA')):
            self.assertEqual(mesh('PLA', bed=100, saved=order, beds={'pla': 60, 'asa': 100}), 'ASA')

    def test_a_remembered_temperature_counts_only_for_its_own_mesh(self):
        for odd in ([80, 12.5], [80], [80, 1, 2], [None, None], ['a', 'b']):
            self.assertEqual(mesh('PLA', bed=100, beds={'asa': odd}), 'ASA', odd)

    def test_no_mesh_for_the_hottest_material(self):
        out = prepare('PLA', bed=100, saved=('auto', 'PLA'))
        self.assertEqual(used(out), 'auto')
        self.assertTrue(any('more than PLA needs' in l and 'AUTO_TRIM_MESH_CALIBRATE BED=100' in l for l in info(out)))
        self.assertIsNone(mesh('PLA', 'AUTO', 100, saved=('PLA',)))
        self.assertEqual(mesh('PLA', 'SAVED', 100, saved=('PLA',)), 'PLA')             # no usual mesh to use instead
        self.assertEqual(mesh('PLA', bed=100, saved=('auto', 'PLA'), session=('ASA',)), 'auto')

    def test_only_meshes_of_materials_are_picked(self):
        for name in ('textured', 'pei_100', 'asa_100', 'default', '100', 'PETG CF'):
            self.assertEqual(mesh('PLA', bed=100, saved=('auto', 'PLA', name)), 'auto', name)
        self.assertEqual(mesh('PLA', bed=100, saved=('auto', 'PLA', 'ASA-CF')), 'ASA-CF')
        self.assertEqual(mesh('PLA', bed=90, saved=('auto', 'PLA', 'PA-CF')), 'auto')               # no usual temperature
        self.assertEqual(mesh('PLA', bed=90, saved=('auto', 'PLA', 'PA-CF'), beds={'pa_cf': 90}), 'PA-CF')

    def test_the_offset_still_goes_by_the_first_filament(self):
        self.assertIn('AUTO_TRIM MATERIAL=PLA', [l.strip() for l in prepare('PLA', bed=100).splitlines()])


class Auto(unittest.TestCase):
    """MESH=AUTO: the material's mesh, else the usual saved mesh or KAMP by size, else KAMP."""

    def test_the_materials_own_mesh_for_every_print_size(self):
        for small in (False, True):
            out = prepare('PLA', 'AUTO', small=small)
            self.assertEqual(used(out), 'PLA')
            self.assertIn('SAVED mesh (AUTO: PLA has its own saved mesh)', preparing(out))

    def test_no_mesh_for_the_material_goes_by_size_as_before(self):
        self.assertEqual(mesh('PETG', 'AUTO', saved=('auto', 'ASA')), 'auto')
        out = prepare('PETG', 'AUTO', saved=('auto', 'ASA'), small=True)
        self.assertIsNone(used(out))
        self.assertIn('KAMP would need', preparing(out))

    def test_the_default_mesh_when_there_is_no_auto(self):
        # Forge-X's START_PRINT probes an 'auto' mesh when none is loaded: that one is not saved
        self.assertEqual(mesh('PLA', 'AUTO', saved=('default', 'ASA')), 'default')
        self.assertEqual(mesh('PLA', 'AUTO', saved=('default',), session=('auto',)), 'default')
        self.assertEqual(mesh('PLA', 'AUTO', saved=('auto', 'default'), chosen='gone'), 'auto')
        self.assertIsNone(mesh('PLA', 'AUTO', saved=('auto', 'default'), replaced=('auto',)))

    def test_no_mesh_at_all_probes_a_new_one(self):
        for kw in (dict(saved=()), dict(saved=('ASA',)), dict(saved=(), session=('default', 'auto', 'PLA'))):
            self.assertIsNone(mesh('PLA', 'AUTO', **kw), kw)
        self.assertIn('no saved mesh, so a new one is probed', preparing(prepare('PLA', 'AUTO', saved=())))


class Setting(unittest.TestCase):

    def test_required_stops_without_a_mesh_for_the_material(self):
        for mode in ('SAVED', 'AUTO'):
            for how in ({'setting': 'REQUIRED'}, {'MATERIAL_MESH': 'required'}):
                with self.assertRaises(Raised) as e:
                    prepare('PETG', mode, 70, saved=('auto', 'ASA'), **how)
                self.assertIn('AUTO_TRIM_MESH_CALIBRATE BED=70 NAME=PETG', str(e.exception))
        with self.assertRaises(Raised) as e:
            prepare('PLA', bed=100, saved=('auto', 'PLA'), setting='REQUIRED')
        self.assertIn('AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=<material>', str(e.exception))

    def test_required_goes_on(self):
        self.assertEqual(mesh('ASA', setting='REQUIRED'), 'ASA')
        self.assertEqual(mesh('PVA', setting='REQUIRED', SAVED_MESH='auto'), 'auto')
        self.assertIsNone(mesh('PVA', 'KAMP', setting='REQUIRED'))
        self.assertIsNone(mesh('PVA', 'AUTO', setting='REQUIRED', small=True))

    def test_off(self):
        for how in ({'setting': 'OFF'}, {'MATERIAL_MESH': 'OFF'}):
            out = prepare('ASA', bed=100, **how)
            self.assertEqual(used(out), 'auto')
            self.assertNotIn('picked for', out)

    def test_wrong_value_stops(self):
        with self.assertRaises(Raised):
            prepare('ASA', MATERIAL_MESH='MAYBE')


class Calibration(unittest.TestCase):

    def test_the_mesh_calibration_remembers_the_temperature(self):
        st = state_for(overrides={'AUTO_TRIM_MESH_CALIBRATE': {'profile': 'PLA-CF', 'save': 1}, 'AUTO_TRIM_SOAK_CALIBRATE': {'bed': 65}})
        out = [l.strip() for l in render('_AUTO_TRIM_MESH_CALIBRATE_RUN', st).splitlines() if l.strip()]
        line = out.index('_AUTO_TRIM_MESH_BED NAME=PLA-CF BED=65')
        self.assertLess(out.index('BED_MESH_CALIBRATE PROFILE=PLA-CF'), line)
        self.assertLess(line, out.index('SAVE_CONFIG'))
        self.assertNotIn('_AUTO_TRIM_MESH_BED', render('_AUTO_TRIM_MESH_CALIBRATE_RUN', st, {'SETTLED': 0}))

        st['bed_mesh']['profiles'] = {'PLA-CF': {'points': [[0.1234564, -0.2, 0.3], [0.0000004, 0.1, 0.25]]}, 'PEI:60': {'points': POINTS}}
        self.assertEqual(' '.join(render('_AUTO_TRIM_MESH_BED', st, {'NAME': 'PLA-CF', 'BED': '65'}).split()),
                         'SAVE_VARIABLE VARIABLE=mesh_bed_pla_cf VALUE="[65, 0.573]"')
        for name in ('PEI:60', 'gone', ''):                                            # would break the variables file
            self.assertEqual(render('_AUTO_TRIM_MESH_BED', st, {'NAME': name, 'BED': '65'}).strip(), '')

    def test_every_step_is_guarded(self):
        """Each step that heats or probes says it has started, and clears that at its end."""
        st = state_for(overrides={'AUTO_TRIM_SOAK_CALIBRATE': {'running': True, 'bed': 60}})
        st['print_stats']['state'] = 'standby'
        st['heater_bed'] = {'temperature': 25.0, 'target': 0.0}
        rounds = render('_AUTO_TRIM_SOAK_ROUND', st)
        st['gcode_macro AUTO_TRIM_SOAK_CALIBRATE']['running'] = False
        for out in (rounds, render('AUTO_TRIM_SOAK_CALIBRATE', st, {'BED': '60'}), render('AUTO_TRIM_MESH_CALIBRATE', st, {'BED': '60'}),
                    render('_AUTO_TRIM_MESH_CALIBRATE_RUN', st)):
            steps = [l.strip() for l in out.splitlines() if l.strip().startswith('_AUTO_TRIM_CAL_STEP')]
            self.assertEqual(len(steps), 2, out)
            self.assertIn('NAME=', steps[0])
            self.assertEqual(steps[1], '_AUTO_TRIM_CAL_STEP')
            self.assertLess(out.index(steps[0]), min(out.index(c) for c in ('PROBE', 'M140', 'AUTO_TRIM_SOAK_CALIBRATE BED', 'BED_MESH_C') if c in out))

    def test_the_guard(self):
        self.assertIn('_AUTO_TRIM_CAL_GUARD', CP.get('delayed_gcode _AUTO_TRIM_CAL_GUARD_TIMER', 'gcode'))
        out = render('_AUTO_TRIM_CAL_STEP', state_for(), {'NAME': 'mesh_calibration'})
        self.assertIn('VARIABLE=step VALUE=\'"mesh_calibration"\'', out)
        self.assertIn('ID=_AUTO_TRIM_CAL_GUARD_TIMER DURATION=2', out)
        self.assertIn('ID=_AUTO_TRIM_CAL_GUARD_TIMER DURATION=0', render('_AUTO_TRIM_CAL_STEP', state_for()))
        template, own = MACROS['_AUTO_TRIM_CAL_GUARD']
        for state, off in (('standby', True), ('printing', False)):
            st = state_for()
            st['print_stats']['state'] = state
            out = template.render(dict(own, step='mesh_calibration', printer=st, params={}))
            self.assertEqual('M140 S0' in out and 'M104 S0' in out, off)
            self.assertIn('the mesh calibration stopped with an error', out)
        self.assertEqual(template.render(dict(own, printer=state_for(), params={})).strip(), '')


if __name__ == '__main__':
    unittest.main()
