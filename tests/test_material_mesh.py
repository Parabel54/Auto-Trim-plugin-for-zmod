"""Auto Trim 3.9.28: the saved mesh named after the material (material_mesh, MATERIAL_MESH=).

Run: python3 -m unittest test_material_mesh     (from tests/, needs jinja2)
"""
import unittest

from test_klipper_detection import MACROS, Raised
from test_start_print_mesh import SAVED, lines, preparing, state_for

OTHER = [[0.3, 0.1, 0.0], [0.2, 0.2, 0.1], [0.1, 0.0, 0.4]]
SMALL_PART = [{'name': 'part', 'polygon': [[100.0, 100.0], [110.0, 100.0], [110.0, 110.0], [100.0, 110.0]]}]


def prepare(params, saved=('auto', 'ASA'), session=(), chosen=None, setting=None, objects=None, replaced=(),
            addon_installed=True, beds=None, ifs=None,
            types=('PLA', 'PLA-CF', 'SILK', 'TPU', 'ABS', 'PETG', 'PETG-CF', 'PA', 'ASA', '?')):
    """saved: meshes in printer.cfg; session: only in memory; chosen: AUTO_TRIM_SAVED_MESH's choice;
    beds: temperatures AUTO_TRIM_MESH_CALIBRATE remembered; ifs: materials loaded in the IFS."""
    state = state_for()
    settings = state['configfile']['settings']
    for name in saved:
        settings['bed_mesh ' + name.lower()] = {'points': tuple(tuple(r) for r in SAVED)}
    state['bed_mesh']['profiles'] = {n: {'points': OTHER if n in replaced else [list(r) for r in SAVED]}
                                     for n in tuple(saved) + tuple(session)}
    if chosen:
        state['save_variables'] = {'variables': dict(state['save_variables']['variables'], trim_saved_mesh=chosen)}
    if beds:
        sums = {n.lower().replace('-', '_'): sum(map(sum, SAVED)) for n in saved}      # as in printer.cfg
        state['save_variables'] = {'variables': dict(state['save_variables']['variables'], **{
            'mesh_bed_' + k: v if isinstance(v, list) else [v, round(sums.get(k, 0), 3)] for k, v in beds.items()})}
    if ifs is not None:
        state['zmod_color'] = {'ifs': True, 'valid_types': list(types), 'slots': [{'ID': str(i + 1), 'Material': m, 'hasFilament': True}
                               for i, m in enumerate(ifs)] + [{'ID': '4', 'Material': 'ASA', 'hasFilament': False}]}
    if not addon_installed:
        state['gcode'] = {'commands': [c for c in state['gcode']['commands'] if c != 'AUTO_TRIM_SHAPE_MESH']}
    if objects:
        state['exclude_object'] = {'objects': objects}

    def fail(msg):
        raise Raised(msg)
    template, own = MACROS['AUTO_TRIM_PREPARE']
    own = dict(own, **({'material_mesh': setting} if setting else {}))   # as if edited in auto_trim.cfg
    return template.render(dict(own, printer=state, params=params, action_raise_error=fail))


def used(out):
    """The saved mesh the print uses, or None when it probes its own."""
    for l in out.splitlines():
        l = l.strip()
        if l.startswith('AUTO_TRIM_SHAPE_MESH PROFILE=') or l.startswith('BED_MESH_PROFILE LOAD='):
            return l.split('=', 1)[1].split()[0]
    return None


class PickedByMaterial(unittest.TestCase):
    def test_the_mesh_named_after_the_material_is_used(self):
        for mode in ('SHAPE', 'SAVED', 'AUTO'):
            out = prepare({'MATERIAL': 'ASA', 'MESH': mode})
            self.assertEqual(used(out), 'ASA', mode)
            self.assertTrue(any("saved mesh 'ASA' picked for ASA" in l for l in lines(out, 'info')), mode)

    def test_capitals_and_dashes(self):
        for mesh, material in (('asa', 'ASA'), ('ASA', 'asa'), ('PLA_CF', 'PLA-CF'), ('pla-cf', 'PLA_CF')):
            self.assertEqual(used(prepare({'MATERIAL': material, 'MESH': 'SHAPE'}, saved=('auto', mesh))), mesh)

    def test_similar_names_do_not_match(self):
        for mesh, material in (('asa_100', 'ASA'), ('PLA', 'PLA-CF'), ('PLA-CF', 'PLA')):
            self.assertEqual(used(prepare({'MATERIAL': material, 'MESH': 'SHAPE'}, saved=('auto', mesh))), 'auto')

    def test_the_same_spelling_wins(self):
        for order in (('auto', 'PLA_CF', 'PLA-CF'), ('auto', 'PLA-CF', 'PLA_CF')):
            self.assertEqual(used(prepare({'MATERIAL': 'PLA-CF', 'MESH': 'SHAPE'}, saved=order)), 'PLA-CF')

    def test_no_mesh_for_the_material_uses_the_usual_one(self):
        out = prepare({'MATERIAL': 'PETG', 'MESH': 'SHAPE'})
        self.assertEqual(used(out), 'auto')
        self.assertTrue(any("saved mesh 'auto' (no saved mesh is named PETG)" in l for l in lines(out, 'info')))

    def test_material_wins_over_the_chosen_mesh(self):
        kw = dict(saved=('auto', 'pei', 'ASA'), chosen='pei')
        self.assertEqual(used(prepare({'MATERIAL': 'ASA', 'MESH': 'SHAPE'}, **kw)), 'ASA')
        self.assertEqual(used(prepare({'MATERIAL': 'PETG', 'MESH': 'SHAPE'}, **kw)), 'pei')

    def test_a_name_on_the_line_wins(self):
        kw = dict(saved=('auto', 'pei', 'ASA'))
        self.assertEqual(used(prepare({'MATERIAL': 'ASA', 'MESH': 'SHAPE', 'SAVED_MESH': 'auto'}, **kw)), 'auto')
        self.assertEqual(used(prepare({'MATERIAL': 'ASA', 'MESH': 'pei'}, **kw)), 'pei')

    def test_a_mesh_not_saved_in_printer_cfg_is_not_picked(self):
        self.assertEqual(used(prepare({'MATERIAL': 'ASA', 'MESH': 'SHAPE'}, saved=('auto',), session=('ASA',))), 'auto')

    def test_a_replaced_material_mesh_is_not_loaded(self):
        out = prepare({'MATERIAL': 'ASA', 'MESH': 'SAVED'}, replaced=('ASA',))
        self.assertIsNone(used(out))
        self.assertIn('KAMP mesh', preparing(out))

    def test_no_material_given(self):
        out = prepare({'MESH': 'SHAPE'})
        self.assertEqual(used(out), 'auto')
        self.assertNotIn('picked for', out)


class SeveralMaterials(unittest.TestCase):
    """OrcaSlicer heats the bed for the hottest material of the first layer: the mesh follows the bed temperature."""
    SAVED = ('auto', 'PLA', 'PETG', 'ASA')
    KNOWN = {'pla': 60, 'petg': 70, 'asa': 100}

    def mesh(self, material, bed, mode='SHAPE', **kw):
        kw.setdefault('saved', self.SAVED)
        return used(prepare({'MATERIAL': material, 'MESH': mode, 'BED_TEMP': str(bed)}, **kw))

    def test_the_hottest_material_decides_whatever_the_print_starts_with(self):
        for installed, modes in ((True, ('SHAPE', 'SAVED', 'AUTO')), (False, ('SAVED', 'AUTO'))):
            for mode in modes:
                for beds in (None, {'pla': 60, 'petg': 80, 'asa': 100}):
                    for first, bed, want in (('PLA', 100, 'ASA'), ('PETG', 100, 'ASA'), ('ASA', 100, 'ASA'), ('PLA', 80, 'PETG'),
                                             ('PETG', 80, 'PETG'), ('PLA', 60, 'PLA'), ('TPU', 100, 'ASA'), ('PLA-CF', 100, 'ASA'), ('PLA+', 80, 'PETG')):
                        self.assertEqual(self.mesh(first, bed, mode, addon_installed=installed, beds=beds), want, (mode, beds, first, bed))

    def test_small_prints_with_auto(self):
        self.assertEqual(self.mesh('PLA', 100, 'AUTO', objects=SMALL_PART, addon_installed=False), 'ASA')

    def test_the_console_says_why(self):
        out = prepare({'MATERIAL': 'PLA', 'MESH': 'SHAPE', 'BED_TEMP': '100'}, saved=self.SAVED)
        self.assertTrue(any("saved mesh 'ASA' picked for the bed temperature of this print, 100 C (it starts with PLA" in l for l in lines(out, 'info')))
        out = prepare({'MATERIAL': 'PLA', 'MESH': 'AUTO', 'BED_TEMP': '100'}, saved=self.SAVED)
        self.assertIn('AUTO: saved mesh for a bed at 100 C', preparing(out))

    def test_prints_with_one_material_keep_their_own_mesh(self):
        for material, temps in (('PLA', (45, 55, 60, 65, 70)), ('PETG', (65, 70, 75, 80, 85, 90)), ('ASA', (80, 90, 100, 110)), ('TPU', (35, 50, 60))):
            for bed in temps:
                for mode in ('SHAPE', 'SAVED', 'AUTO'):
                    self.assertEqual(self.mesh(material, bed, mode, saved=self.SAVED + ('TPU',)), material, (material, bed, mode))

    def test_close_temperatures_when_they_are_known(self):
        self.assertEqual(self.mesh('PLA', 70, beds=self.KNOWN), 'PETG')
        self.assertEqual(self.mesh('PLA', 65, beds=self.KNOWN), 'PLA')
        self.assertEqual(self.mesh('PETG', 75, beds=self.KNOWN), 'PETG')

    def test_known_temperatures_win_over_the_list(self):
        self.assertEqual(self.mesh('PLA', 90, saved=('auto', 'PLA', 'PETG', 'ASA'), beds={'pla': 60, 'petg': 90, 'asa': 105}), 'PETG')

    def test_two_meshes_as_close(self):
        kw = dict(saved=('auto', 'PLA', 'ASA', 'ABS'))
        self.assertEqual(self.mesh('PLA', 100, ifs=('PLA', 'ABS'), **kw), 'ABS')
        self.assertEqual(self.mesh('PLA', 100, ifs=('PLA', 'ASA'), **kw), 'ASA')
        for ifs in (None, (), ('PLA',)):
            self.assertIn(self.mesh('PLA', 100, ifs=ifs, **kw), ('ASA', 'ABS'))
            for order in (('auto', 'PLA', 'PETG', 'ASA'), ('auto', 'ASA', 'PETG', 'PLA')):      # 90 is as far from PETG as from ASA
                self.assertEqual(self.mesh('PLA', 90, ifs=ifs, saved=order), 'ASA')
        self.assertEqual(self.mesh('PLA', 90, ifs=('PLA', 'PETG')), 'PETG')

    def test_the_offset_still_goes_by_the_first_filament(self):
        out = prepare({'MATERIAL': 'PLA', 'MESH': 'SHAPE', 'BED_TEMP': '100'}, saved=self.SAVED)
        self.assertIn('AUTO_TRIM MATERIAL=PLA', [l.strip() for l in out.splitlines()])

    def test_no_mesh_for_the_hottest_material(self):
        params = {'MATERIAL': 'PLA', 'MESH': 'SHAPE', 'BED_TEMP': '100'}
        out = prepare(params, saved=('auto', 'PLA'))
        self.assertEqual(used(out), 'auto')
        self.assertTrue(any('more than PLA needs' in l and 'AUTO_TRIM_MESH_CALIBRATE BED=100' in l for l in lines(out, 'info')))
        self.assertIsNone(self.mesh('PLA', 100, 'AUTO', saved=('PLA',), addon_installed=False))
        with self.assertRaises(Raised) as e:
            prepare(params, saved=('auto', 'PLA'), setting='REQUIRED')
        self.assertIn('AUTO_TRIM_MESH_CALIBRATE BED=100 NAME=<material>', str(e.exception))

    def test_a_mesh_only_in_memory_is_not_picked(self):
        self.assertEqual(self.mesh('PLA', 100, saved=('auto', 'PLA'), session=('ASA',)), 'auto')

    def test_the_line_and_off_still_decide(self):
        params = {'MATERIAL': 'PLA', 'MESH': 'SHAPE', 'BED_TEMP': '100'}
        self.assertEqual(used(prepare(dict(params, SAVED_MESH='PETG'), saved=self.SAVED)), 'PETG')
        self.assertEqual(used(prepare(dict(params, MATERIAL_MESH='OFF'), saved=self.SAVED)), 'auto')

    def test_a_material_that_is_not_in_the_list(self):
        self.assertEqual(self.mesh('PVA', 100, saved=('auto', 'PVA', 'ASA')), 'PVA')
        self.assertEqual(self.mesh('PVA', 100, saved=('auto', 'PVA', 'ASA'), beds={'pva': 55}), 'ASA')
        self.assertEqual(self.mesh('PVA', 80, saved=('auto', 'PETG'), beds={'petg': 80}, ifs=('PLA', 'PETG')), 'PETG')
        self.assertEqual(self.mesh('PVA', 80, saved=('auto', 'PETG'), ifs=('PLA', 'PETG')), 'auto')

    def test_one_material_printed_hotter_than_its_mesh_keeps_it(self):
        """The IFS shows that no hotter material is loaded, or not the one whose mesh would fit."""
        for first, bed, beds, other in (('PETG', 80, {'petg': 70}, 'PCTG'), ('ASA', 100, {'asa': 90}, 'ABS'), ('PLA', 70, {'pla': 60, 'petg': 70}, 'PETG')):
            for ifs in ((first,), (first, 'TPU'), (first, 'PLA')):
                self.assertEqual(self.mesh(first, bed, saved=('auto', first, other), beds=beds, ifs=ifs), first, (first, ifs))
        self.assertEqual(self.mesh('ASA', 110, saved=('auto', 'ASA'), beds={'asa': 90, 'auto': 60}), 'ASA')          # auto is further off
        self.assertEqual(self.mesh('ASA', 110, saved=('auto', 'ASA'), beds={'asa': 90}, ifs=('ASA', 'PLA')), 'ASA')

    def test_a_remembered_temperature_counts_only_for_its_own_mesh(self):
        """The ASA mesh was made again by zMod at 100 C after it had been calibrated at 80 C."""
        kw = dict(saved=('auto', 'ASA', 'ABS'), ifs=('ASA', 'ABS'))
        self.assertEqual(self.mesh('ASA', 100, beds={'asa': [80, 12.5]}, **kw), 'ASA')
        for odd in (80, None, 'x', [80], [80, 1, 2], {'a': 1, 'b': 2}, [None, None], ['a', 'b'], True):
            self.assertEqual(self.mesh('ASA', 100, beds={'asa': odd if isinstance(odd, list) else [odd, 99.0]}, **kw), 'ASA', odd)

    def test_only_meshes_of_materials_are_picked(self):
        for name in ('textured', 'pei_100', 'asa_100', 'auto', 'default', '100'):
            self.assertEqual(self.mesh('PLA', 100, saved=(name, 'PLA', 'ASA'), beds={name: 100, 'pla': 60}), 'ASA', name)
        self.assertEqual(self.mesh('PLA', 100, saved=('auto', 'pei', 'textured', 'PLA'), chosen='pei', beds={'textured': 100, 'pla': 60}), 'pei')
        self.assertEqual(self.mesh('PLA', 80, saved=('auto', 'PLA', 'PETG CF')), 'auto')                               # a name with a space
        self.assertEqual(self.mesh('PETG-CF', 80, saved=('auto', 'PETG CF')), 'auto')

    def test_meshes_of_filled_materials(self):
        self.assertEqual(self.mesh('PLA', 100, saved=('auto', 'PLA', 'ASA-CF')), 'ASA-CF')
        self.assertEqual(self.mesh('PLA', 90, saved=('auto', 'PLA', 'PA-CF'), beds={'pa_cf': 90}), 'PA-CF')
        self.assertEqual(self.mesh('PLA', 80, saved=('auto', 'PLA', 'PETG-HF'), ifs=('PLA', 'PETG-HF')), 'PETG-HF')    # loaded, so a material
        self.assertEqual(self.mesh('PLA', 80, saved=('auto', 'PLA', 'PETG-HF')), 'auto')
        self.assertEqual(self.mesh('PLA', 90, saved=('auto', 'PLA', 'PA-CF')), 'auto')                                 # no usual temperature

    def test_what_is_loaded_in_the_ifs_comes_first(self):
        self.assertEqual(self.mesh('PLA', 100, saved=('auto', 'PLA', 'ASA', 'PC'), ifs=('PLA', 'PC')), 'PC')
        self.assertEqual(self.mesh('PLA', 90, beds={'pla': 60, 'petg': 85}, ifs=('PLA', 'ASA')), 'ASA')
        self.assertEqual(self.mesh('PLA', 100, ifs=('PLA', 'PLA')), 'ASA')                                            # the ASA spool is set as PLA
        self.assertEqual(self.mesh('PLA', 100, ifs=('PLA', '?')), 'ASA')
        old = ('PLA', 'ABS', 'PETG', 'TPU', 'PLA-CF', 'PETG-CF', 'SILK', '?')                                          # zMod without ASA: set as ABS
        self.assertEqual(self.mesh('PLA', 90, ifs=('PLA', 'ABS', 'PETG'), types=old), 'ASA')

    def test_a_remembered_temperature_wins_a_tie(self):
        for order in (('auto', 'PLA', 'ABS', 'ASA'), ('auto', 'ASA', 'ABS', 'PLA')):
            self.assertEqual(self.mesh('PLA', 100, saved=order, beds={'pla': 60, 'asa': 100}), 'ASA')

    def test_the_first_material_has_no_mesh(self):
        for first, bed, hottest in (('PLA', 70, 'PETG'), ('TPU', 60, 'PLA'), ('PETG', 90, 'ASA')):
            kw = dict(saved=('auto', hottest), beds={hottest.lower(): bed})
            self.assertEqual(self.mesh(first, bed, ifs=(first, hottest), **kw), hottest)
            self.assertEqual(self.mesh(first, bed, ifs=(first,), **kw), 'auto')                                        # printed on its own
        self.assertEqual(self.mesh('PETG', 80, saved=('auto', 'PLA', 'ASA'), beds={'pla': 60, 'asa': 100}, ifs=('PLA', 'PETG', 'ASA')), 'auto')

    def test_saved_does_not_stop_when_there_is_no_usual_mesh(self):
        for mode in ('SAVED', 'SHAPE'):
            self.assertEqual(self.mesh('PLA', 100, mode, saved=('PLA',), beds={'pla': 60}), 'PLA')

    def test_mesh_calibration_remembers_the_temperature(self):
        state = state_for()
        state['gcode_macro AUTO_TRIM_MESH_CALIBRATE'].update(profile='PLA-CF', save=1)
        state['gcode_macro AUTO_TRIM_SOAK_CALIBRATE'].update(bed=65)
        template, own = MACROS['_AUTO_TRIM_MESH_CALIBRATE_RUN']
        out = [l.strip() for l in template.render(dict(own, printer=state, params={})).splitlines() if l.strip()]
        line = out.index('_AUTO_TRIM_MESH_BED NAME=PLA-CF BED=65')
        self.assertLess([i for i, l in enumerate(out) if l.startswith('_BED_MESH_CALIBRATE PROFILE=PLA-CF')][0], line)
        self.assertLess(line, out.index('SAVE_CONFIG'))
        self.assertNotIn('_AUTO_TRIM_MESH_BED', template.render(dict(own, printer=state, params={'SETTLED': 0})))

        points = [[0.1234564, -0.2, 0.3], [0.0000004, 0.1, 0.25]]                                                      # before SAVE_CONFIG rounds them
        state['bed_mesh']['profiles'] = {'PLA-CF': {'points': points}, 'PEI:60': {'points': points}}
        template, own = MACROS['_AUTO_TRIM_MESH_BED']
        out = template.render(dict(own, printer=state, params={'NAME': 'PLA-CF', 'BED': '65'})).split()
        self.assertEqual(' '.join(out), 'SAVE_VARIABLE VARIABLE=mesh_bed_pla_cf VALUE="[65, 0.573]"')
        for name in ('PEI:60', 'gone', ''):                                                                          # would break variables.cfg
            self.assertEqual(template.render(dict(own, printer=state, params={'NAME': name, 'BED': '65'})).strip(), '')


class AutoWithoutTheAddon(unittest.TestCase):
    """MESH=AUTO: the material's mesh, else the usual saved mesh or KAMP by size, else KAMP."""

    def auto(self, material='PLA', **kw):
        out = prepare({'MATERIAL': material, 'MESH': 'AUTO'}, addon_installed=False, **kw)
        mesh = used(out)
        self.assertEqual('_KAMP_BED_MESH_CALIBRATE' in [l.strip() for l in out.splitlines()], mesh is None)
        self.assertNotIn('AUTO_TRIM_SHAPE_MESH', out)
        return mesh, preparing(out)

    def test_the_materials_own_mesh_for_every_print_size(self):
        for objects in (None, SMALL_PART):
            for material in ('PLA', 'ASA', 'PLA'):
                mesh, note = self.auto(material, saved=('auto', 'PLA', 'ASA'), objects=objects)
                self.assertEqual(mesh, material)
                self.assertIn('SAVED mesh (AUTO: %s has its own saved mesh)' % material, note)

    def test_it_is_checked_at_five_points_like_any_saved_mesh(self):
        out = prepare({'MATERIAL': 'PLA', 'MESH': 'AUTO'}, saved=('auto', 'PLA'), objects=SMALL_PART, addon_installed=False)
        self.assertIn('_AUTO_TRIM_SAVED_VERIFY', out)

    def test_no_mesh_for_the_material_goes_by_size_as_before(self):
        self.assertEqual(self.auto('PETG', saved=('auto', 'ASA'))[0], 'auto')
        mesh, note = self.auto('PETG', saved=('auto', 'ASA'), objects=SMALL_PART)
        self.assertIsNone(mesh)
        self.assertIn('KAMP would need 9 points', note)

    def test_the_default_mesh_when_there_is_no_auto(self):
        self.assertEqual(self.auto(saved=('default', 'ASA'))[0], 'default')
        self.assertEqual(self.auto(saved=('auto', 'default'))[0], 'auto')
        self.assertEqual(self.auto(saved=('auto', 'default'), chosen='pei')[0], 'auto')      # the chosen one is gone
        self.assertEqual(self.auto(saved=('default',), chosen='pei')[0], 'default')

    def test_the_default_mesh_when_zmod_just_made_an_auto_mesh(self):
        """zMod 1.7.8 probes an 'auto' mesh at START_PRINT when none is loaded: that one is not saved."""
        self.assertEqual(self.auto(saved=('default',), session=('auto',))[0], 'default')
        mesh, note = self.auto(saved=(), session=('auto',))
        self.assertIsNone(mesh)
        self.assertIn('no saved mesh, so a new one is probed', note)

    def test_no_mesh_at_all_probes_a_new_one(self):
        for kw in (dict(saved=()), dict(saved=('ASA',)), dict(saved=(), session=('default', 'auto', 'PLA')),
                   dict(saved=('default',), replaced=('default',))):
            self.assertIsNone(self.auto(**kw)[0], kw)
        self.assertIn('no saved mesh, so a new one is probed', self.auto(saved=())[1])

    def test_an_auto_mesh_replaced_in_this_session_is_not_swapped_for_default(self):
        self.assertIsNone(self.auto(saved=('auto', 'default'), replaced=('auto',))[0])

    def test_a_replaced_material_mesh_probes_a_new_one(self):
        self.assertIsNone(self.auto(saved=('auto', 'PLA'), replaced=('PLA',))[0])

    def test_shape_without_the_addon_probes_a_new_one(self):
        self.assertIsNone(used(prepare({'MATERIAL': 'PLA', 'MESH': 'SHAPE'}, saved=('auto', 'PLA'), addon_installed=False)))


class Required(unittest.TestCase):
    def test_stops_without_a_mesh_for_the_material(self):
        for mode in ('SHAPE', 'SAVED', 'AUTO'):
            for how in ({'setting': 'REQUIRED'}, {}):
                params = {'MATERIAL': 'PETG', 'MESH': mode}
                if not how:
                    params['MATERIAL_MESH'] = 'required'
                with self.assertRaises(Raised) as e:
                    prepare(params, **how)
                self.assertIn('AUTO_TRIM_MESH_CALIBRATE BED=70 NAME=PETG', str(e.exception))

    def test_goes_on_with_one(self):
        self.assertEqual(used(prepare({'MATERIAL': 'ASA', 'MESH': 'SHAPE'}, setting='REQUIRED')), 'ASA')

    def test_prints_that_use_no_saved_mesh_go_on(self):
        for mode in ('KAMP', 'FULL'):
            self.assertIsNone(used(prepare({'MATERIAL': 'PETG', 'MESH': mode}, setting='REQUIRED')))
        self.assertIsNone(used(prepare({'MATERIAL': 'PETG', 'MESH': 'AUTO'}, setting='REQUIRED', objects=SMALL_PART)))

    def test_a_name_on_the_line_is_enough(self):
        self.assertEqual(used(prepare({'MATERIAL': 'PETG', 'MESH': 'SHAPE', 'SAVED_MESH': 'auto'}, setting='REQUIRED')), 'auto')

    def test_no_material_stops(self):
        with self.assertRaises(Raised):
            prepare({'MESH': 'SHAPE'}, setting='REQUIRED')


class Off(unittest.TestCase):
    def test_never_by_material(self):
        out = prepare({'MATERIAL': 'ASA', 'MESH': 'SHAPE'}, setting='OFF')
        self.assertEqual(used(out), 'auto')
        self.assertNotIn('picked for', out)

    def test_wrong_value_stops(self):
        with self.assertRaises(Raised):
            prepare({'MATERIAL': 'ASA', 'MESH': 'SHAPE', 'MATERIAL_MESH': 'MAYBE'})


if __name__ == '__main__':
    unittest.main()
