"""Auto Trim: where the purge line goes.

The line must stay clear of the labelled parts (plus purge_clearance) and, when the start line passes the
slicer's first-layer box (FIRST_LAYER_MIN / FIRST_LAYER_MAX: skirt, brim, supports, wipe tower), of that box
(plus footprint_clearance). It goes in the side strip with the most room, the front when it ties.

Run: python3 -m pytest tests     (needs jinja2, pytest)
"""
import re
import unittest

from test_klipper_detection import MACROS, Raised
from test_start_print_mesh import NEW_START, prepare

BED = {'mesh_min': [0.0, 0.0], 'mesh_max': [215.0, 215.0], 'probe_count': [7, 7]}


def box_part(x0, y0, x1, y1):
    return [{'name': 'part', 'polygon': [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}]


def plan(objects, footprint=(), commands=('_CLEAR_REZINA', '_CLEAR1', '_CLEAR2', '_CLEAR3', '_CLEAR4'), params=None):
    state = {'gcode_macro ' + n: dict(v) for n, (_, v) in MACROS.items()}
    state['gcode_macro _AUTO_TRIM_PURGE']['footprint'] = list(footprint)
    state.update(configfile={'settings': {'bed_mesh': BED}}, exclude_object={'objects': objects},
                 gcode={'commands': list(commands)}, save_variables={'variables': {}})
    def fail(msg):
        raise Raised(msg)
    template, own = MACROS['_AUTO_TRIM_PURGE_PLAN']
    out = template.render(dict(own, printer=state, params=params or {}, action_raise_error=fail))
    m = re.search(r'planned on the (\w+) side.*from X([-\d.]+) Y([-\d.]+) to X([-\d.]+) Y([-\d.]+)', out)
    if not m:
        return None, out
    return (m.group(1), [float(v) for v in m.groups()[1:]]), out


def edge(objects, footprint=()):
    state = {'gcode_macro ' + n: dict(v) for n, (_, v) in MACROS.items()}
    state['gcode_macro _AUTO_TRIM_PURGE']['footprint'] = list(footprint)
    state.update(exclude_object={'objects': objects}, save_variables={'variables': {}},
                 gcode={'commands': ['_CLEAR_REZINA', '_CLEAR1', '_CLEAR2', '_CLEAR3', '_CLEAR4']})
    template, own = MACROS['_AUTO_TRIM_EDGE_CLEAR']
    out = template.render(dict(own, printer=state, params={}, action_raise_error=lambda m: None))
    m = re.search(r'stock edge line (_CLEAR\d)', out)
    return m.group(1) if m else None


def outside(line, box, margin):
    x0, y0, x1, y1 = line
    bx0, by0, bx1, by1 = box
    return (max(x0, x1) < bx0 - margin or min(x0, x1) > bx1 + margin
            or max(y0, y1) < by0 - margin or min(y0, y1) > by1 + margin)


class SideTests(unittest.TestCase):

    def test_long_part_front_to_back_goes_to_a_side(self):
        # the reported case: a tall part with its skirt near the front and back, lots of room left and right
        got, out = plan(box_part(90, 20, 125, 195))
        self.assertIn(got[0], ('left', 'right'), out)

    def test_front_when_it_has_the_most_room(self):
        got, _ = plan(box_part(60, 120, 155, 200))
        self.assertEqual(got[0], 'front')

    def test_front_wins_a_tie(self):
        got, _ = plan(box_part(60, 60, 155, 155))
        self.assertEqual(got[0], 'front')


class SkirtTests(unittest.TestCase):

    def test_line_stays_clear_of_the_skirt(self):
        part = (70, 70, 145, 145)
        skirt = (40, 55, 175, 160)   # a skirt far out to the sides
        got, out = plan(box_part(*part), footprint=skirt)
        self.assertTrue(outside(got[1], skirt, 5.0), out)
        self.assertIn('first layer with skirt and brim', out)

    def test_without_the_box_only_the_parts_are_avoided(self):
        got, out = plan(box_part(70, 70, 145, 145))
        self.assertNotIn('skirt', out)
        self.assertTrue(outside(got[1], (70, 70, 145, 145), 10.0))

    def test_first_layer_box_alone_is_enough_without_labels(self):
        got, out = plan([], footprint=(60, 60, 150, 150))
        self.assertIsNotNone(got, out)
        self.assertTrue(outside(got[1], (60, 60, 150, 150), 5.0))

    def test_no_room_falls_back(self):
        got, out = plan(box_part(20, 20, 195, 195), footprint=(2, 2, 213, 213))
        self.assertIsNone(got)
        self.assertIn('stock edge line', out)

    def test_edge_line_avoids_the_skirt(self):
        part = box_part(60, 20, 160, 195)
        self.assertEqual(edge(part), '_CLEAR1')
        # a brim or skirt reaching the rear edge rules out the rear line
        self.assertNotEqual(edge(part, footprint=(55, 15, 165, 219)), '_CLEAR1')


class StartLineTests(unittest.TestCase):

    def test_first_layer_box_reaches_the_planner(self):
        out = prepare(NEW_START, params={'FIRST_LAYER_MIN': '40.5,55', 'FIRST_LAYER_MAX': '175,160.25'})
        self.assertIn('VARIABLE=footprint VALUE="[40.5, 55.0, 175.0, 160.25]"', out)

    def test_not_given_clears_it(self):
        out = prepare(NEW_START)
        self.assertIn('VARIABLE=footprint VALUE="[]"', out)

    def test_not_understood_is_ignored_with_a_line(self):
        for bad in (('{first_layer_print_min[0]}', '1,2'), ('5', '1,2'), ('10,10', '5,5')):
            with self.subTest(bad=bad):
                out = prepare(NEW_START, params={'FIRST_LAYER_MIN': bad[0], 'FIRST_LAYER_MAX': bad[1]})
                self.assertIn('VALUE="[]"', out)
                self.assertIn('not understood', out)


if __name__ == '__main__':
    unittest.main()
