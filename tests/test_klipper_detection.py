"""Auto Trim: which probe field is read under each zMod variable layout.

zMod 1.7.5/1.7.6 save `klipper13 = 1` for the new Klipper; zMod 1.7.7 (Klipper 14) renames it to
`klippernew` and removes the old key; native Klipper 12 has neither (or klippernew = 0).
The macros are rendered with Klipper's template environment and a probe that behaves like Klipper 13/14:
last_z_result = last_probe_position.z + z_offset.

Run: python3 -m pytest tests     (needs jinja2, pytest)
Set AUTO_TRIM_CFG to test another copy of auto_trim.cfg.
"""
import ast
import configparser
import os
import re
import unittest

import jinja2

CFG = os.environ.get('AUTO_TRIM_CFG', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'auto_trim.cfg'))
ENV = jinja2.Environment('{%', '%}', '{', '}')
Z_OFFSET = -0.25
BED_Z = 1.2345


def macros():
    cp = configparser.RawConfigParser(strict=False, inline_comment_prefixes=('#', ';'), interpolation=None)
    cp.optionxform = str
    cp.read(CFG)
    return {s.split(None, 1)[1]: (ENV.from_string(cp.get(s, 'gcode', fallback='')),
                                  {k[9:]: ast.literal_eval(v) for k, v in cp.items(s) if k.startswith('variable_')})
            for s in cp.sections() if s.startswith('gcode_macro ')}


MACROS = macros()


class Raised(Exception):
    pass


def render(name, variables, probe_status=None, params=None):
    state = {'gcode_macro ' + n: dict(v) for n, (_, v) in MACROS.items()}
    state['gcode_macro AUTO_TRIM_PREPARE']['max_drift'] = 0.10
    probe = {'last_probe_position': {'x': 100., 'y': 100., 'z': BED_Z}, 'last_z_result': BED_Z + Z_OFFSET}
    probe.update(probe_status or {})
    state.update(save_variables={'variables': variables}, probe={k: v for k, v in probe.items() if v is not None},
                 configfile={'settings': {'probe': {'z_offset': Z_OFFSET}}})
    def fail(msg):
        raise Raised(msg)
    template, own = MACROS[name]
    return template.render(dict(own, printer=state, params=params or {}, action_raise_error=fail))


def check_point(variables, **kw):
    # the mesh value at the point is the same plate height the probe sees
    out = render('_AUTO_TRIM_CHECK_POINT', variables, params=dict(X='100', Y='100', Z=str(BED_Z), **kw.pop('params', {})), **kw)
    line = next(l for l in out.splitlines() if 'difference' in l)
    probe, mesh, diff = (float(x) for x in re.search(r'probe ([-0-9.]+) mesh ([-0-9.]+) difference ([-0-9.]+)', line).groups())
    return probe, mesh, diff


def soak_value(variables, **kw):
    state = render('_AUTO_TRIM_SOAK_REC', variables, **kw)
    return float(re.search(r'VALUE="\[([-0-9.]+)\]', state).group(1))


class DetectionTests(unittest.TestCase):
    LAYOUTS = {
        'zMod 1.7.5/1.7.6 (klipper13 = 1)': ({'klipper13': 1}, True),
        'zMod 1.7.7 (klippernew = 1, no klipper13)': ({'klippernew': 1}, True),
        'zMod 1.7.7 on native Klipper (klippernew = 0)': ({'klippernew': 0}, False),
        'native, stale klipper13 beside klippernew = 0': ({'klippernew': 0, 'klipper13': 1}, False),
        'native, neither variable': ({}, False),
    }

    def test_new_klipper_reads_the_contact_estimate_directly(self):
        for label, (variables, new) in self.LAYOUTS.items():
            if not new:
                continue
            probe, mesh, diff = check_point(variables)
            self.assertAlmostEqual(probe, BED_Z, 3, label); self.assertAlmostEqual(mesh, BED_Z, 3, label)

    def test_native_klipper_adds_the_offset_to_both_sides(self):
        for label, (variables, new) in self.LAYOUTS.items():
            if new:
                continue
            probe, mesh, diff = check_point(variables)
            self.assertAlmostEqual(probe, BED_Z + Z_OFFSET, 3, label); self.assertAlmostEqual(mesh, BED_Z + Z_OFFSET, 3, label)

    def test_the_difference_is_the_same_whichever_branch(self):
        # last_z_result = last_probe_position.z + z_offset on Klipper 13/14: a wrong guess does not move the bed check
        diffs = {label: check_point(variables)[2] for label, (variables, _) in self.LAYOUTS.items()}
        self.assertEqual(len(set(diffs.values())), 1, diffs)
        self.assertAlmostEqual(next(iter(diffs.values())), 0., 4)

    def test_klippernew_decides_when_both_exist(self):
        _, _, _ = check_point({'klippernew': 0, 'klipper13': 1}, probe_status={'last_probe_position': None})   # native: needs no last_probe_position

    def test_klippernew_works_when_klipper_removes_last_z_result(self):
        # Klipper 14 deprecates last_z_result ("will be removed in the near future")
        for variables in ({'klippernew': 1}, {'klipper13': 1}):
            probe, mesh, diff = check_point(variables, probe_status={'last_z_result': None})
            self.assertAlmostEqual(diff, 0., 4)
            self.assertAlmostEqual(soak_value(variables, probe_status={'last_z_result': None}), BED_Z, 3)

    def test_a_real_probe_error_still_stops_the_bed_check(self):
        with self.assertRaises(Raised):
            # the plate is 0.5 mm off: a real probe reports it in both fields
            render('_AUTO_TRIM_CHECK_POINT', {'klippernew': 1},
                   probe_status={'last_probe_position': {'x': 1, 'y': 1, 'z': BED_Z + 0.5}, 'last_z_result': BED_Z + 0.5 + Z_OFFSET},
                   params=dict(X='100', Y='100', Z=str(BED_Z)))

    def test_soak_records_the_matching_field(self):
        self.assertAlmostEqual(soak_value({'klipper13': 1}), BED_Z, 3)
        self.assertAlmostEqual(soak_value({'klippernew': 1}), BED_Z, 3)
        self.assertAlmostEqual(soak_value({'klippernew': 0}), BED_Z + Z_OFFSET, 3)


if __name__ == '__main__':
    unittest.main()
