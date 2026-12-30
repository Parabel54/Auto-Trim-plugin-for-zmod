"""deep_calibration_contact.py on a simulated AD5X: a plate on three springs (two in front, one at the back), a probe that
triggers at a set force and stops a little later, and load cells with noise and drift. Meshes are Klipper's own ZMesh
(tests/kextras/bed_mesh.py)."""
import ast
import math
import os
import random
import shlex
import sys
import time
import unittest
from collections import deque
from types import SimpleNamespace as S

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import deep_calibration_contact as dcc                       # noqa: E402
from kextras import bed_mesh                                # noqa: E402

CPG = 52.56


class Cmd:
    def __init__(self, **p):
        self.p, self.out = {k: str(v) for k, v in p.items()}, []

    def get_int(self, name, default=None, minval=None, maxval=None):
        if name not in self.p and default is None:
            raise RuntimeError('missing ' + name)
        v = int(self.p.get(name, default))
        if (minval is not None and v < minval) or (maxval is not None and v > maxval):
            raise RuntimeError('out of range ' + name)
        return v

    def respond_info(self, m):
        self.out.append(m)

    error = staticmethod(lambda m: RuntimeError(m))


class Printer:
    """The bed's true surface, and what the probe and the load cells make of it."""
    AREA = (0., 215.)

    def __init__(self, front=2000., back=2000., noise=1.5, dirt=0., klipper=14, saved=None, seed=1, trigger=190., late=.14, **options):
        self.front, self.back, self.noise, self.dirt, self.klipper = front, back, noise, dirt, klipper
        self.trigger_g, self.late = trigger, late
        self.random, self.t, self.pos = random.Random(seed), 100., [0., 0., 50.]
        self.lowest, self.max_g, self.moves, self.scripts, self.messages = {}, 0., [], [], []
        self.state, self.homed, self.stale, self.status, self.saved = 'standby', 'xyz', False, {}, dict(saved or {})
        self.next_reading, self.commands, self.handlers, self.settings = 100., {}, {}, dict(options)
        self.dc = S(raw_history=deque(maxlen=600), cpg=CPG, active=False, reader=S(zcontrol=0))
        self.active_mesh = None
        self.bed = S(set_mesh=self._native_set_mesh)
        objects = {
            'gcode': S(register_command=lambda n, f, desc=None: self.commands.__setitem__(n, f), respond_info=self.messages.append,
                       run_script_from_command=self.run),
            'toolhead': S(manual_move=self.move, wait_moves=lambda: None, get_status=lambda t: dict(homed_axes=self.homed)),
            'probe': S(get_status=lambda t: self.status), 'deep_calibration': self.dc, 'bed_mesh': self.bed,
            'print_stats': S(get_status=self.print_stats), 'save_variables': S(allVariables=self.saved),
            'configfile': S(get_status=lambda t: dict(settings=dict(
                probe=dict(z_offset=-.25), bed_mesh=dict(mesh_min=(0., 0.), mesh_max=(215., 215.)))))}
        reactor = S(monotonic=lambda: self.t, pause=self.pause)
        printer = S(lookup_object=lambda n, *d: objects[n] if n in objects or not d else d[0], get_reactor=lambda: reactor,
                    register_event_handler=lambda e, f: self.handlers.__setitem__(e, f), command_error=RuntimeError)
        number = lambda n, d, **k: self.settings.get(n, d)
        self.module = dcc.load_config(S(get_printer=lambda: printer, getfloat=number, getint=number))
        self.handlers['klippy:connect']()

    def print_stats(self, eventtime):
        eventtime + 0.              # Klipper's fails during a print when it gets no time
        return dict(state=self.state)

    # the bed: rigid plate, springs at (30, 20), (185, 20) and (107, 200)
    def softness(self, x, y):
        v = (y - 20.) / 180.
        u = (x - 107.5) / 155.
        left, right = (1. - v) / 2. - u, (1. - v) / 2. + u
        return (left ** 2 + right ** 2) / self.front + v ** 2 / self.back + 1. / 6000.

    def surface(self, x, y):
        return -3.2 + .0004 * x - .0002 * y

    def press_in(self, x, y):
        return self.trigger_g * self.softness(x, y) + self.late

    def grams(self):
        x, y, z = self.pos
        press = self.surface(x, y) - z
        soft = 12. * max(0., self.dirt + press) if press < 0 else 12. * self.dirt
        return (press / self.softness(x, y) if press > 0. else 0.) + soft

    def pause(self, until):
        while self.next_reading <= until:
            if not self.stale:
                g = self.grams()
                self.max_g = max(self.max_g, g)
                raw = 8283951 + (g + self.random.gauss(0., self.noise) + .002 * (self.next_reading - 100.)) * CPG
                self.dc.raw_history.append((self.next_reading, int(raw), 1))
            self.next_reading += .28
        self.t = max(self.t, until)

    def move(self, target, speed):
        old = list(self.pos)
        self.pos = [o if n is None else n for o, n in zip(old, target)]
        if self.pos[:2] != old[:2]:
            assert self.pos[2] > self.surface(*self.pos[:2]) + 2., 'moved sideways close to the bed'
        self.t += max(.01, math.dist(old, self.pos) / speed)
        self.lowest[tuple(self.pos[:2])] = min(self.lowest.get(tuple(self.pos[:2]), 99.), self.pos[2])

    def run(self, script):
        for line in script.splitlines():
            self.scripts.append(line)
            name, *rest = shlex.split(line)
            p = dict(r.split('=', 1) for r in rest if '=' in r)
            if name == 'G1':
                assert rest[0] == 'Z5'
                self.pos[2] = 5.
            elif name == 'PROBE':
                x, y = self.pos[:2]
                z = self.surface(x, y) - self.press_in(x, y) + self.random.gauss(0., .001)
                self.pos[2] = z
                self.status = dict(last_probe_position=(x, y, z + .25)) if self.klipper == 14 else dict(last_z_result=z)
                self.triggers = dict(getattr(self, 'triggers', {}), **{str((x, y)): z})
            elif name == 'SAVE_VARIABLE':
                assert p['VARIABLE'] == p['VARIABLE'].lower()
                self.saved[p['VARIABLE']] = ast.literal_eval(p['VALUE'])
            else:
                assert name in ('G90', 'LOAD_CELL_TARE', 'M104', 'M140'), line

    def command(self, name, **p):
        cmd = Cmd(**p)
        self.commands['DEEP_CALIBRATION_CONTACT_' + name](cmd)
        return '\n'.join(cmd.out)

    # -- meshes
    def _native_set_mesh(self, mesh):
        self.active_mesh = mesh

    def probe_mesh(self, count=9, pps=2, name='auto', lo=0., hi=215.):
        params = dict(min_x=lo, max_x=hi, min_y=lo, max_y=hi, x_count=count, y_count=count, mesh_x_pps=pps, mesh_y_pps=pps,
                      algo='bicubic' if count > 3 else 'lagrange', tension=.2)
        at = [lo + (hi - lo) * i / (count - 1) for i in range(count)]
        points = [[self.surface(x, y) - self.press_in(x, y) + .25 for x in at] for y in at]
        return self.load(params, name, points)

    def load(self, params, name, points):
        mesh = bed_mesh.ZMesh(params, name)
        mesh.build_mesh(points)
        self.bed.set_mesh(mesh)
        return points

    def error(self, x, y):
        """How far the mesh is from the real surface there, compared with the middle."""
        e = lambda a, b: self.active_mesh.calc_z(a, b) - self.surface(a, b)
        return e(x, y) - e(107.5, 107.5)


CORNERS = [(20., 20.), (195., 20.), (20., 195.), (195., 195.), (107.5, 195.), (107.5, 20.), (20., 107.5)]
# a printer like the one in kiln-zero-gram-mesh's README: the back gives way more
SOFT_BACK = dict(front=6000., back=2600.)


class Measuring(unittest.TestCase):

    def test_finds_the_real_contact_on_both_klippers(self):
        for klipper in (13, 14):
            with self.subTest(klipper=klipper):
                p = Printer(klipper=klipper, **SOFT_BACK)
                out = p.command('MAP')
                m = p.saved[dcc.VARIABLE]
                for j, y in enumerate((20., 107.5, 195.)):
                    for i, x in enumerate((20., 107.5, 195.)):
                        self.assertAlmostEqual(m['press_in'][j][i], p.press_in(x, y), delta=.006)
                        self.assertAlmostEqual(m['stiffness'][j][i] * p.softness(x, y), 1., delta=.08)
                self.assertIn('nothing changed yet', out)
                self.assertEqual(p.module.get_status(0), dict(measured=True, correct=False, last=None))

    def test_never_presses_harder_than_the_probe(self):
        p = Printer(**SOFT_BACK)
        p.command('MAP', ROUNDS=1)
        self.assertEqual(len(p.triggers), 9)
        for (x, y), z in p.lowest.items():
            if str((x, y)) in p.triggers:
                self.assertGreaterEqual(z, p.triggers[str((x, y))] - 1e-9)
        self.assertLess(p.max_g, 300. + .02 * 5000.)        # stopped at the first step over max_force

    def test_probes_like_the_meshes_and_turns_the_heaters_off(self):
        p = Printer(**SOFT_BACK)
        p.command('MAP', HEATERS_OFF=1)
        probes = [l for l in p.scripts if l.startswith('PROBE')]
        self.assertEqual(len(probes), 18)
        self.assertEqual(set(probes), {'PROBE PROBE_SPEED=1.000 SAMPLES=3 SAMPLES_RESULT=median'})
        self.assertEqual([l for l in p.scripts if l.startswith('M1')], ['M104 S0', 'M140 S0'])

    def refused(self, text, saved=False, **kw):
        kw, rounds = dict(kw), kw.pop('ROUNDS', 2)
        before = kw.pop('before', None)
        p = Printer(**kw)
        if before:
            before(p)
        with self.assertRaises(RuntimeError) as e:
            p.command('MAP', ROUNDS=rounds, HEATERS_OFF=1)
        self.assertIn(text, str(e.exception))
        self.assertNotIn(dcc.VARIABLE, p.saved)
        return p

    def test_not_now(self):
        self.refused('not during a print', before=lambda p: setattr(p, 'state', 'printing'))
        self.refused('not during a print or a recording', before=lambda p: setattr(p.dc, 'active', True))
        self.refused('home first', before=lambda p: setattr(p, 'homed', 'xy'))
        p = self.refused('ZCONTROL_OFF', before=lambda p: setattr(p.dc.reader, 'zcontrol', 1))
        self.assertEqual(p.scripts, [])                     # nothing moved

    def test_a_silent_load_cell_lifts_the_nozzle(self):
        p = self.refused('no load cell readings', before=lambda p: setattr(p, 'stale', True))
        self.assertGreater(p.pos[2], p.surface(*p.pos[:2]) + 4.)
        self.assertEqual(p.scripts[-2:], ['M104 S0', 'M140 S0'])

    def test_noise_and_rounds_that_disagree_are_not_saved(self):
        p = Printer(max_spread=.0005)
        with self.assertRaises(RuntimeError) as e:
            p.command('MAP')
        self.assertIn('not saved: two rounds differ', str(e.exception))
        self.refused('', noise=80.)

    def test_even_bed(self):
        # soft everywhere, but by the same amount: nothing to correct
        p = Printer()
        p.softness = lambda x, y: 1. / 3000.
        self.assertIn('no correction needed', p.command('MAP'))

    def test_plastic_on_the_nozzle_does_not_move_the_contact(self):
        p = Printer(dirt=.3, **SOFT_BACK)
        p.command('MAP')
        self.assertAlmostEqual(p.saved[dcc.VARIABLE]['press_in'][1][1], p.press_in(107.5, 107.5), delta=.01)


class Correcting(unittest.TestCase):

    def ready(self, on=1, **kw):
        p = Printer(**dict(SOFT_BACK, **kw))
        p.command('MAP')
        p.command('CORRECT', ENABLE=on)
        return p

    def test_front_and_back_match_the_real_bed(self):
        p = self.ready(on=0)
        p.probe_mesh()
        before = max(abs(p.error(x, y)) for x, y in CORNERS)
        p.command('CORRECT', ENABLE=1)
        p.probe_mesh()
        after = max(abs(p.error(x, y)) for x, y in CORNERS)
        self.assertGreater(before, .03)
        self.assertLess(after, .006)
        self.assertIn('mesh corrected by', p.messages[-1])

    def test_the_middle_keeps_its_height(self):
        """So a learned Z offset still fits."""
        p = self.ready(on=0)
        p.probe_mesh()
        z = p.active_mesh.calc_z(107.5, 107.5)
        p.command('CORRECT', ENABLE=1)
        p.probe_mesh()
        self.assertAlmostEqual(p.active_mesh.calc_z(107.5, 107.5), z, delta=.0005)

    def test_an_adaptive_mesh_gets_the_same_correction(self):
        p = self.ready()
        p.probe_mesh(count=4, lo=140., hi=200.)
        z = p.active_mesh.calc_z(190., 190.)
        p.probe_mesh()
        self.assertAlmostEqual(p.active_mesh.calc_z(190., 190.), z, delta=.002)

    def test_saved_meshes_stay_as_probed(self):
        p = self.ready()
        points = p.probe_mesh()
        mesh = p.active_mesh
        for got, want in zip(mesh.get_probed_matrix(), points):         # what Klipper saves
            for a, b in zip(got, want):
                self.assertAlmostEqual(a, b, delta=1e-6)
        z = mesh.calc_z(190., 190.)
        # saved, loaded again: corrected once, not twice
        p.load(dict(mesh.get_mesh_params()), 'auto', mesh.get_probed_matrix())
        self.assertAlmostEqual(p.active_mesh.calc_z(190., 190.), z, delta=1e-5)
        # the same mesh set again: not corrected again
        p.bed.set_mesh(p.active_mesh)
        self.assertAlmostEqual(p.active_mesh.calc_z(190., 190.), z, delta=1e-5)

    def test_off_and_cleared(self):
        p = self.ready(on=0)
        points = p.probe_mesh(pps=0)
        self.assertAlmostEqual(p.active_mesh.calc_z(215., 215.), points[-1][-1], delta=1e-6)
        p = self.ready()
        p.bed.set_mesh(None)
        self.assertIsNone(p.active_mesh)

    def test_a_broken_map_leaves_the_mesh_alone(self):
        good = self.ready().saved[dcc.VARIABLE]
        for bad in ('x', {}, dict(good, c=[1, 2]), dict(good, x1=good['x0']), dict(good, c=[0, 0, float('nan'), 0, 0, 0]),
                    dict(good, c=[0, 0, .5, 0, 0, 0])):
            with self.subTest(bad=bad):
                p = Printer(saved={dcc.VARIABLE: bad, dcc.SWITCH: 1}, **SOFT_BACK)
                points = p.probe_mesh(pps=0)
                self.assertAlmostEqual(p.active_mesh.calc_z(215., 215.), points[-1][-1], delta=1e-6)

    def test_needs_a_map(self):
        p = Printer()
        with self.assertRaises(RuntimeError):
            p.command('CORRECT', ENABLE=1)
        self.assertIn('nothing measured yet', p.command('STATUS'))

    def test_quick_enough_for_the_largest_mesh(self):
        """Work while Klipper waits stopped AD5X printers before ("Timer too close"). 21 x 21 points at 5 between them."""
        p = self.ready(on=0)
        p.probe_mesh(count=21, pps=5)
        rows = p.active_mesh.mesh_matrix
        self.assertEqual((len(rows), len(rows[0])), (121, 121))
        xs = [float(i) for i in range(121)]
        t = time.perf_counter()
        for _ in range(10):
            dcc.corrected_rows(p.saved[dcc.VARIABLE], rows, xs, xs)
        self.assertLess((time.perf_counter() - t) / 10., .02)

    def test_status(self):
        p = self.ready()
        p.probe_mesh()
        out = p.command('STATUS')
        self.assertIn('correction ON; last mesh auto corrected by', out)
        self.assertIn('back ', out)


class Macro(unittest.TestCase):
    """DEEP_CALIBRATION_CONTACT_CALIBRATE, rendered as Klipper does."""

    @classmethod
    def setUpClass(cls):
        import configparser
        import jinja2
        cls.cp = configparser.RawConfigParser(strict=False, inline_comment_prefixes=('#', ';'))
        cls.cp.optionxform = str
        cls.cp.read(os.path.join(HERE, '..', 'deep_calibration_contact.cfg'))
        cls.macro = jinja2.Environment('{%', '%}', '{', '}').from_string(cls.cp.get('gcode_macro DEEP_CALIBRATION_CONTACT_CALIBRATE', 'gcode'))

    def render(self, state='standby', running=False, commands=(), **params):
        def fail(m):
            raise RuntimeError(m)
        printer = {'gcode': {'commands': {c: {} for c in commands}}, 'print_stats': {'state': state},
                   'gcode_macro DEEP_CALIBRATION_SOAK_CALIBRATE': {'running': running}, 'configfile': {'settings': {}}}
        out = self.macro.render(printer=printer, params={k: str(v) for k, v in params.items()}, action_raise_error=fail)
        return [l.strip() for l in out.splitlines() if l.strip()]

    def test_with_and_without_auto_trims_clean(self):
        out = self.render(commands=('_AUTO_TRIM_TRASH_CLEAN', '_GOTO_TRASH', '_CLEAR_REZINA', '_G28'), BED=70, EXTRUDER=240, SOAK=10)
        self.assertIn('_AUTO_TRIM_TRASH_CLEAN EXTRUDER_TEMP=240.0 BED_TEMP=70.0', out)
        self.assertNotIn('G28', out)
        self.assertEqual(out.count('G4 P60000'), 10)
        self.assertEqual(out[-1], 'DEEP_CALIBRATION_CONTACT_MAP ROUNDS=2 HEATERS_OFF=1')
        out = self.render()
        self.assertIn('G28', out)
        self.assertEqual(out.count('G4 P60000'), 15)

    def test_refuses(self):
        for kw in (dict(state='printing'), dict(running=True), dict(BED=20), dict(EXTRUDER=120), dict(SOAK=90), dict(ROUNDS=0), dict(BED='x')):
            with self.subTest(**kw), self.assertRaises(RuntimeError):
                self.render(**kw)

    def test_the_section_and_its_options_exist(self):
        text = open(os.path.join(HERE, '..', 'deep_calibration_contact.cfg')).read()
        code = open(os.path.join(HERE, '..', 'deep_calibration_contact.py')).read()
        import re
        options = dict(re.findall(r"config\.get(?:float|int)\('(\w+)', ([\d.]+)", code))
        shown = dict(re.findall(r'^#(\w+): ([\d.]+)$', text, re.M))
        for name, value in shown.items():
            self.assertEqual(float(options[name]), float(value), name)
        self.assertTrue(self.cp.has_section('deep_calibration_contact'))


class KlipperNames(unittest.TestCase):
    """What the module takes from Klipper is there in zMod's Klipper 14 and in the Klipper 13 reference."""

    def test_names(self):
        for folder in ('klipper14', '.'):
            text = open(os.path.join(HERE, '..', 'reference', folder, 'bed_mesh.py')).read()
            for name in ('def set_mesh(self, mesh)', 'def get_x_coordinate(self, index)', 'def get_y_coordinate(self, index)',
                         'def get_profile_name(self)', 'self.bedmesh.set_mesh(', 'self.mesh_matrix'):
                with self.subTest(folder=folder, name=name):
                    self.assertIn(name, text)
            # saving takes the probed points, never the corrected mesh
            save = text[text.index('def save_profile'):text.index('def load_profile')]
            self.assertIn('get_probed_matrix()', save)
            self.assertNotIn('mesh_matrix', save.replace('get_probed_matrix', '').replace('probed_matrix', ''))
        self.assertIn('def manual_move(self, coord, speed)', open(os.path.join(HERE, '..', 'reference', 'klipper14', 'toolhead.py')).read())


class Author(unittest.TestCase):

    def test_with_the_numbers_of_kiln_zero_gram_mesh(self):
        """Its README's five points (press-in in mm): front 0.202 and 0.197, middle 0.201, back 0.235 and 0.237."""
        pts = [(-1., -1., .202), (1., -1., .197), (0., 0., .201), (-1., 1., .235), (1., 1., .237)]
        # five points do not fix all six terms; with a straight left-to-right line between them:
        rows = [(u, v, z) for u, v, z in pts] + [(0., -1., .1995), (0., 1., .236), (-1., 0., .201), (1., 0., .201)]
        c, rms = dcc.fit_surface(rows)
        self.assertLess(rms, .002)
        m = dict(x0=45., x1=175., y0=25., y1=195., c=c)
        self.assertAlmostEqual(dcc.correction(m, 110., 195.), .036, delta=.003)
        self.assertAlmostEqual(dcc.correction(m, 110., 25.), 0., delta=.003)


if __name__ == '__main__':
    unittest.main()
