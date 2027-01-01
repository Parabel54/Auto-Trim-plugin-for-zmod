"""Auto Trim for Kiln OS 2.2.0: the saved mesh named after the material (as in Auto Trim for zMod 3.9.28).

Where Kiln prints on its saved "default" mesh (Z modes none and stock), AUTO_TRIM_FIRST_LAYER loads the saved
mesh named after the filament type instead, without anything on the start line. A print with several materials
gets the mesh of the one the bed is heated for.

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import unittest

from test_kiln_macros import Raised, render, state_for

FLAT = [[-2.0, -2.1], [-2.1, -2.2]]
HIGH = [[-1.4, -1.5], [-1.5, -1.6]]


def state(material, bed=60, saved=('PLA', 'PETG', 'ASA'), ifs=None, rule='AUTO', high=(), newer_kiln=True):
    """saved: meshes besides default; high: those 0.6 mm above it; ifs: the type of each loaded slot."""
    st = state_for(mode='none', overrides={'AUTO_TRIM': {
        'material': material.lower().replace('-', '_').replace(' ', '_'), 'filament': material, 'mesh_rule': rule}})
    st['bed_mesh']['profiles'] = dict({'default': {'points': FLAT}}, **{n: {'points': HIGH if n in high else FLAT} for n in saved})
    st['heater_bed'] = {'temperature': float(bed), 'target': float(bed)}
    if ifs is not None:
        st['ifs_materials'] = {'slots': dict({str(i + 1): {'type': t} for i, t in enumerate(ifs)}, **{'4': {'type': 'ASA'}})}
        st['ifs'] = {'inserted': [True] * len(ifs) + [False] * (4 - len(ifs))}          # slot 4 is empty
    st['gcode']['commands'].pop('KILN_BED_MESH', None)
    if newer_kiln:
        st['gcode']['commands']['KILN_BED_MESH'] = {}
    return st


def run(material, bed=60, **kw):
    return render('_AUTO_TRIM_MATERIAL_MESH', state(material, bed, **kw))


def mesh(material, bed=60, **kw):
    """The saved mesh the print uses."""
    for line in run(material, bed, **kw).splitlines():
        if line.strip().startswith('BED_MESH_PROFILE LOAD='):
            return line.split('"')[1]
    return 'default'


class PickedByMaterial(unittest.TestCase):

    def test_the_mesh_named_after_the_material(self):
        for material, bed in (('PLA', 60), ('PETG', 70), ('ASA', 100)):
            self.assertEqual(mesh(material, bed), material)
        self.assertIn('printing on the saved mesh ASA instead of default, picked for ASA', run('ASA', 100))

    def test_capitals_and_dashes(self):
        for name, material in (('asa', 'ASA'), ('ASA', 'asa'), ('PLA_CF', 'PLA-CF'), ('pla-cf', 'PLA_CF'), ('PETG-CF', 'PETG CF')):
            self.assertEqual(mesh(material, saved=(name,)), name)
        for order in (('PLA_CF', 'PLA-CF'), ('PLA-CF', 'PLA_CF')):
            self.assertEqual(mesh('PLA-CF', saved=order), 'PLA-CF')

    def test_similar_names_do_not_match(self):
        for name, material in (('asa_100', 'ASA'), ('PLA', 'PLA-CF'), ('PLA-CF', 'PLA'), ('textured', 'PLA')):
            self.assertEqual(mesh(material, saved=(name,)), 'default')

    def test_no_mesh_for_the_material(self):
        out = run('PETG', 70, saved=('PLA',))
        self.assertNotIn('BED_MESH_PROFILE', out)
        self.assertIn('printing on the default mesh (no saved mesh is named PETG). To save one: KILN_BED_MESH PROFILE=PETG BED_TEMP=70.', out)
        out = run('PETG CF', 70, saved=('PLA',), newer_kiln=False)
        self.assertIn('heat the bed to 70 C, then BED_MESH_CALIBRATE PROFILE=PETG-CF and SAVE_CONFIG.', out)

    def test_a_mesh_far_from_the_default_one_is_not_used(self):
        out = run('ASA', 100, high=('ASA',))
        self.assertNotIn('BED_MESH_PROFILE', out)
        self.assertIn('PREFIX="!!"', out)
        self.assertIn('the saved mesh ASA is 0.6 mm above the default mesh on average', out)
        for shift, want in ((0.25, 'ASA'), (-0.25, 'ASA'), (0.35, 'default'), (-0.35, 'default')):
            st = state('ASA', 100)
            st['bed_mesh']['profiles']['ASA'] = {'points': [[z + shift for z in row] for row in FLAT]}
            out = render('_AUTO_TRIM_MATERIAL_MESH', st)
            self.assertEqual('BED_MESH_PROFILE LOAD="ASA"' in out, want == 'ASA', shift)


class SeveralMaterials(unittest.TestCase):
    """OrcaSlicer heats the bed for the hottest material of the first layer: the mesh follows the bed temperature."""

    def test_the_hottest_material_decides_whatever_the_print_starts_with(self):
        for first, bed, want in (('PLA', 100, 'ASA'), ('PETG', 100, 'ASA'), ('ASA', 100, 'ASA'), ('PLA', 80, 'PETG'), ('PETG', 80, 'PETG'),
                                 ('PLA', 60, 'PLA'), ('TPU', 100, 'ASA'), ('PLA-CF', 100, 'ASA'), ('PLA+', 80, 'PETG')):
            for ifs in (None, ('PLA', 'PETG', 'ASA')):
                self.assertEqual(mesh(first, bed, ifs=ifs), want, (first, bed, ifs))
        self.assertIn('picked for the bed temperature of this print, 100 C (it starts with PLA, which needs less)', run('PLA', 100))

    def test_prints_with_one_material_keep_their_own_mesh(self):
        for material, temps in (('PLA', (45, 55, 60, 65, 70)), ('PETG', (65, 70, 75, 80, 85, 90)), ('ASA', (80, 90, 100, 110)), ('TPU', (35, 50, 60))):
            for bed in temps:
                self.assertEqual(mesh(material, bed, saved=('PLA', 'PETG', 'ASA', 'TPU')), material, (material, bed))

    def test_what_is_loaded_in_the_ifs_comes_first(self):
        self.assertEqual(mesh('PLA', 100, saved=('PLA', 'ASA', 'ABS'), ifs=('PLA', 'ABS')), 'ABS')
        self.assertEqual(mesh('PLA', 100, saved=('PLA', 'ASA', 'ABS'), ifs=('PLA', 'ASA')), 'ASA')
        self.assertEqual(mesh('PLA', 90, ifs=('PLA', 'PETG')), 'PETG')
        self.assertEqual(mesh('PLA', 90), 'ASA')                                       # as close: the hotter one
        self.assertEqual(mesh('PLA', 75, ifs=('PLA', 'PETG')), 'PETG')
        self.assertEqual(mesh('PLA', 75, ifs=('PLA', 'PLA')), 'PLA')                   # PLA printed hotter than usual
        for ifs in (('PLA', ''), ('PLA', None), ()):                                   # not known what is loaded
            self.assertEqual(mesh('PLA', 75, ifs=ifs), 'PETG', ifs)

    def test_no_mesh_for_the_hottest_material(self):
        out = run('PLA', 100, saved=('PLA',))
        self.assertNotIn('BED_MESH_PROFILE', out)
        self.assertIn('the bed is at 100 C, more than PLA needs, and no saved mesh fits that). To save one for the hottest material: '
                      'KILN_BED_MESH PROFILE=<material> BED_TEMP=100', out)
        self.assertEqual(mesh('PLA', 100, saved=('PLA',), ifs=('PLA', 'PLA')), 'PLA')   # nothing hotter is loaded

    def test_only_meshes_of_materials_are_picked(self):
        for name in ('textured', 'pei_100', 'asa_100', '100', 'PC ABS'):
            self.assertEqual(mesh('PLA', 100, saved=('PLA', name)), 'default', name)
        self.assertEqual(mesh('PLA', 100, saved=('PLA', 'ASA-CF')), 'ASA-CF')
        self.assertEqual(mesh('PLA', 90, saved=('PLA', 'PA-CF')), 'default')            # no usual temperature

    def test_a_material_that_is_not_in_the_list(self):
        self.assertEqual(mesh('PVA', 100, saved=('PVA', 'ASA')), 'PVA')
        self.assertEqual(mesh('PVA', 100, saved=('ASA',)), 'default')


class Setting(unittest.TestCase):

    def test_required_stops(self):
        for args, kw, text in ((('PETG', 70), {'saved': ('PLA',)}, 'material_mesh is REQUIRED, but no saved mesh is named PETG. To save one: KILN_BED_MESH PROFILE=PETG BED_TEMP=70.'),
                               (('PLA', 100), {'saved': ('PLA',)}, 'and no saved mesh fits that. To save one for the hottest material'),
                               (('ASA', 100), {'high': ('ASA',)}, 'one of them is out of date. Make both again.')):
            with self.assertRaises(Raised) as e:
                run(*args, rule='REQUIRED', **kw)
            self.assertIn(text, str(e.exception))
        self.assertEqual(mesh('ASA', 100, rule='REQUIRED'), 'ASA')

    def test_the_rule_is_kept_for_the_first_layer(self):
        for params, rule in (({}, 'AUTO'), ({'MATERIAL_MESH': 'off'}, 'OFF'), ({'MATERIAL_MESH': 'Required'}, 'REQUIRED')):
            out = render('AUTO_TRIM', state_for(), dict(params, MATERIAL='PLA-CF'))
            self.assertIn('VARIABLE=mesh_rule VALUE=\'"%s"\'' % rule, out)
            self.assertIn('VARIABLE=filament VALUE=\'"PLA-CF"\'', out)
        self.assertIn('VARIABLE=mesh_rule VALUE=\'"OFF"\'',
                      render('AUTO_TRIM', state_for(overrides={'AUTO_TRIM': {'material_mesh': 'OFF'}}), {'MATERIAL': 'PLA'}))
        with self.assertRaises(Raised) as e:
            render('AUTO_TRIM', state_for(), {'MATERIAL': 'PLA', 'MATERIAL_MESH': 'MAYBE'})
        self.assertIn('MATERIAL_MESH must be AUTO, REQUIRED or OFF', str(e.exception))


class FirstLayer(unittest.TestCase):
    """Where the pick runs: only on Kiln's saved default mesh, and never over MESH=."""

    def first_layer(self, mode='none', done=-1.0, drift=0, named='', rule='AUTO'):
        st = state_for(mesh_done=done, mode=mode, overrides={'AUTO_TRIM': {'material': 'asa', 'filament': 'ASA', 'mesh': named, 'mesh_rule': rule}})
        st['gcode_macro _CHECK_Z_APPLY']['drift'] = drift
        return render('AUTO_TRIM_FIRST_LAYER', st)

    def test_modes(self):
        for mode in ('none', 'stock'):
            self.assertIn('_AUTO_TRIM_MATERIAL_MESH', self.first_layer(mode))
        for kw in (dict(mode='mesh', done=12.0), dict(mode='none', done=12.0), dict(mode='auto'), dict(mode='auto', drift=0.04),
                   dict(mode='stock', drift=0.04), dict(mode=''), dict(rule='OFF')):
            self.assertNotIn('_AUTO_TRIM_MATERIAL_MESH', self.first_layer(**kw), kw)

    def test_a_name_on_the_line_wins(self):
        out = self.first_layer(named='PETG_70')
        self.assertIn('BED_MESH_PROFILE LOAD="PETG_70"', out)
        self.assertNotIn('_AUTO_TRIM_MATERIAL_MESH', out)
        out = self.first_layer(named='default')
        self.assertNotIn('_AUTO_TRIM_MATERIAL_MESH', out)
        self.assertIn('printing on the saved mesh default"', out)


if __name__ == '__main__':
    unittest.main()
