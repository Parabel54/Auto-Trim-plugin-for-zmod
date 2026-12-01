# 10.3.16: every name Deep Calibration, its approach module and the shape mesh
# take from Klipper's code, checked against the Klipper 13 files they were first
# reviewed against and zMod's Klipper 14 (reference/ and reference/klipper14/).
# A Klipper change that removes one of them fails here, not on a printer.
import ast
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SETS = {'klipper13': os.path.join(HERE, '..', 'reference'),
        'klipper14': os.path.join(HERE, '..', 'reference', 'klipper14')}


def parse(directory, name):
    path = os.path.join(directory, name)
    return (ast.parse(open(path).read()), open(path).read()) if os.path.exists(path) else (None, None)


def classes(tree):
    return {n.name: n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}


def methods(cls):
    return {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}


def init_attributes(cls):
    """Attributes assigned as self.X inside __init__."""
    out = set()
    for n in cls.body:
        if isinstance(n, ast.FunctionDef) and n.name == '__init__':
            for sub in ast.walk(n):
                if isinstance(sub, (ast.Assign, ast.AugAssign)):
                    for t in (sub.targets if isinstance(sub, ast.Assign) else [sub.target]):
                        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == 'self':
                            out.add(t.attr)
    return out


class ContractTests(unittest.TestCase):
    def each(self, filename, required=True):
        for label, directory in SETS.items():
            tree, text = parse(directory, filename)
            if tree is None:
                if required and label == 'klipper14':
                    self.fail('%s missing from %s' % (filename, directory))
                continue
            yield label, tree, text

    def test_approach_module_hooks_in_probe(self):
        # deep_calibration_approach replaces homing_helper.descend_until_trigger and sets param_helper.speed
        for label, tree, text in self.each('probe.py'):
            c = classes(tree)
            self.assertIn('homing_helper', init_attributes(c['ProbeEndstopWrapper']), label)
            self.assertIn('descend_until_trigger', methods(c['DescendToEndstopHelper']), label)
            self.assertIn('mcu_probe', init_attributes(c['DescendToEndstopHelper']), label)
            self.assertIn('speed', init_attributes(c['ProbeParameterHelper']), label)
            self.assertTrue({'mcu_probe', 'param_helper'} <= init_attributes(c['PrinterProbe']), label)

    def test_probe_status_fields(self):
        # Auto Trim and Deep Calibration read these from printer.probe
        for label, tree, text in self.each('probe.py'):
            self.assertIn("'last_probe_position'", text, label)
            self.assertIn("'last_z_result'", text, label)             # still provided (deprecated in 14)

    def test_homing_interface_and_events(self):
        for label, tree, text in self.each('homing.py', required=True):
            self.assertTrue(any('manual_home' in methods(c) for c in classes(tree).values()), label)
            self.assertTrue(any('probing_move' in methods(c) for c in classes(tree).values()), label)
            self.assertIn('"homing:home_rails_begin"', text, label)    # the approach module clears its references on these
            self.assertIn('"homing:home_rails_end"', text, label)

    def test_toolhead_interface(self):
        for label, tree, text in self.each('toolhead.py', required=True):
            m = methods(classes(tree)['ToolHead'])
            self.assertTrue({'get_extra_axes', 'get_last_move_time', 'get_position'} <= m, label)

    def test_motion_report_trapq(self):
        # live position, velocity and extruder position at a print time
        for label, tree, text in self.each('motion_report.py'):
            c = classes(tree)
            self.assertIn('get_trapq_position', methods(c['DumpTrapQ']), label)
            self.assertIn('dtrapqs', init_attributes(c['PrinterMotionReport']), label)

    def test_gcode_move_state(self):
        # the extruder is at index 3 of last_position; homing_origin is reported with its z at index 2
        for label, tree, text in self.each('gcode_move.py'):
            self.assertIn('last_position', init_attributes(classes(tree)['GCodeMove']), label)
            self.assertIn("'homing_origin'", text, label)
            self.assertIn("'gcode_position'", text, label)
            self.assertIn('self.last_position = [0.0, 0.0, 0.0, 0.0]', text, label)

    def test_bed_mesh_objects_the_shape_mesh_uses(self):
        for label, tree, text in self.each('bed_mesh.py'):
            c = classes(tree)
            self.assertTrue({'build_mesh', 'get_probed_matrix', 'get_mesh_params'} <= methods(c['ZMesh']), label)
            self.assertIn('set_mesh', methods(c['BedMesh']), label)
            self.assertIn('get_mesh', methods(c['BedMesh']), label)
            self.assertIn('get_profiles', methods(c['ProfileManager']), label)

    def test_mcu_time_conversions(self):
        for label, tree, text in self.each('mcu.py'):
            m = methods(classes(tree)['MCU'])
            self.assertTrue({'estimated_print_time', 'clock_to_print_time', 'print_time_to_clock'} <= m, label)

    def test_reference_directory_documents_the_klipper14_copy(self):
        readme = open(os.path.join(SETS['klipper14'], 'README.md')).read()
        self.assertIn('7869136', readme)


if __name__ == '__main__':
    unittest.main()
