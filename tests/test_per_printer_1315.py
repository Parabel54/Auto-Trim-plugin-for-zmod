# 10.3.15: per-printer calibration and name, babystep report, warnings
import types
import unittest
import test_zero_and_time as zero_fixture
from test_capture import Command


class Saved:
    def __init__(self): self.values = {}
    def set(self, section, option, value): self.values[(section, option)] = value


class Fixture(unittest.TestCase):
    def setUp(self):
        self.z = zero_fixture.ZeroAndTimeTests('test_measurement_time_window'); self.z.setUp(); self.addCleanup(self.z.doCleanups)
        self.c = self.z.c
        self.saved = Saved(); self.z.f.objects['configfile'] = self.saved

    def gcmd(self, **params):
        return Command(**{k: str(v) for k, v in params.items()})


class CountsPerGramTests(Fixture):
    def test_value_is_set_and_saved(self):
        self.c.cmd_COUNTS_PER_GRAM(self.gcmd(VALUE=52.56))
        self.assertEqual(self.c.cpg, 52.56)
        self.assertEqual(self.saved.values[('deep_calibration', 'counts_per_gram')], '52.5600')

    def test_implausible_value_refused(self):
        for v in (2, 900):
            with self.assertRaises(Exception): self.c.cmd_COUNTS_PER_GRAM(self.gcmd(VALUE=v))

    def test_not_during_a_recording(self):
        self.z.f.feed(); self.c.cmd_START(Command(RUN='first'))
        with self.assertRaises(Exception): self.c.cmd_COUNTS_PER_GRAM(self.gcmd(VALUE=52.56))

    def measure(self, raws, generation=1):
        start = [100.]
        self.c.reactor = types.SimpleNamespace(monotonic=lambda: start[0], pause=lambda t: None)
        for i, r in enumerate(raws):
            self.c.raw_history.append((start[0] + .2 * i, r, generation))

    def test_two_step_measurement(self):
        self.measure([8000000 + (i % 3) for i in range(20)])
        self.c.cmd_COUNTS_PER_GRAM(self.gcmd(STEP='EMPTY'))
        self.c.raw_history.clear()
        self.measure([8000000 + 30485 + (i % 3) for i in range(20)])     # 580 g at 52.56 counts/g
        self.c.cmd_COUNTS_PER_GRAM(self.gcmd(STEP='WEIGHT', WEIGHT=580))
        self.assertAlmostEqual(self.c.cpg, 30485 / 580., places=3)
        self.assertIn(('deep_calibration', 'counts_per_gram'), self.saved.values)

    def test_tare_between_steps_refused(self):
        self.measure([8000000] * 20, generation=1)
        self.c.cmd_COUNTS_PER_GRAM(self.gcmd(STEP='EMPTY'))
        self.c.raw_history.clear(); self.measure([8030485] * 20, generation=2)
        with self.assertRaises(Exception): self.c.cmd_COUNTS_PER_GRAM(self.gcmd(STEP='WEIGHT', WEIGHT=580))

    def test_unsteady_readings_refused(self):
        self.measure([8000000 + (i % 2) * 2000 for i in range(20)])
        with self.assertRaises(Exception): self.c.cmd_COUNTS_PER_GRAM(self.gcmd(STEP='EMPTY'))

    def test_too_few_readings_refused(self):
        self.measure([8000000] * 4)
        with self.assertRaises(Exception): self.c.cmd_COUNTS_PER_GRAM(self.gcmd(STEP='EMPTY'))


class PrinterNameTests(Fixture):
    def test_name_saved_and_recorded(self):
        self.c.cmd_PRINTER_NAME(self.gcmd(NAME='5x2_work'))
        self.assertEqual(self.saved.values[('deep_calibration', 'printer_name')], '5x2_work')
        self.z.f.feed(); self.c.cmd_START(Command(RUN='first'))
        session = [r for r in self.z.log()[0] if r.get('type') == 'session'][0]
        self.assertEqual(session['printer_name'], '5x2_work'); self.assertTrue(session['hostname'])

    def test_invalid_name_refused(self):
        for bad in ('has space', 'x' * 41, 'semi;colon'):
            with self.assertRaises(Exception): self.c.cmd_PRINTER_NAME(self.gcmd(NAME=bad))


class BabystepReportTests(Fixture):
    def feed(self, t0, t1, counts, grams):
        t = t0
        while t < t1:
            self.c._step_observe(t, counts, grams, True); t += .2

    def test_force_change_across_a_babystep(self):
        self.c._steps_state()
        self.feed(70., 100., 500., 9.5)                    # before: 9.5 g
        self.c._step_begin(100., -.120, -.125, -.005, 'TOO_HIGH')
        self.feed(100., 135., 1500., 28.5)                 # after: 28.5 g
        st = self.c.steps_done[-1]
        self.assertAlmostEqual(st['delta_g'], 19.0, places=6); self.assertAlmostEqual(st['delta_counts'], 1000., places=6)
        self.assertAlmostEqual(st['g_per_0_01mm'], 38.0, places=6)
        self.assertFalse(st['interrupted']); self.assertGreater(st['n_before'], 100); self.assertGreater(st['n_after'], 100)
        self.assertEqual(st['delta_g_se'], 0.)                            # constant blocks: no spread

    def test_next_babystep_shortens_the_window(self):
        self.c._steps_state()
        self.feed(70., 100., 0., 0.)
        self.c._step_begin(100., -.120, -.125, -.005, 'TOO_HIGH')
        self.feed(100., 115., 100., 2.)
        self.c._step_begin(115., -.125, -.130, -.005, 'TOO_HIGH')
        self.feed(115., 160., 300., 6.)
        first, second = self.c.steps_done[0], self.c.steps_done[1]
        self.assertTrue(first['interrupted']); self.assertAlmostEqual(first['after_s'], 12., places=6)
        self.assertAlmostEqual(second['before_s'], 12., places=6)       # not reaching back past the first step
        self.assertAlmostEqual(first['delta_g'], 2., places=6); self.assertAlmostEqual(second['delta_g'], 4., places=6)

    def test_unfinished_step_closed_at_the_end(self):
        self.c._steps_state()
        self.feed(70., 100., 0., 0.)
        self.c._step_begin(100., -.120, -.121, -.001, 'TOO_HIGH')
        self.feed(100., 110., 50., 1.)
        steps = self.c._steps_flush()
        self.assertEqual(len(steps), 1); self.assertTrue(steps[0]['interrupted'])
        self.assertAlmostEqual(steps[0]['delta_g'], 1., places=6)

    def test_too_few_readings_gives_no_number(self):
        self.c._steps_state()
        self.feed(99., 100., 0., 0.)                       # 5 readings before
        self.c._step_begin(100., -.12, -.13, -.01, 'TOO_HIGH')
        self.c._steps_flush()
        self.assertIsNone(self.c.steps_done[-1]['delta_g']) if self.c.steps_done else None


class UncertaintyTests(Fixture):
    def test_correlated_noise_gives_an_honest_uncertainty(self):
        # slow wander (correlated) plus small jitter: the block-based uncertainty
        # must reflect the wander, not the many readings
        import math
        self.c._steps_state()
        t = 70.
        while t < 100.:
            self.c._step_observe(t, 0., 5. * math.sin(t / 3.) + .1 * ((t * 10) % 2), True); t += .2
        self.c._step_begin(100., -.12, -.13, -.01, 'TOO_HIGH')
        while t < 135.:
            self.c._step_observe(t, 0., 5. * math.sin(t / 3.) + .1 * ((t * 10) % 2), True); t += .2
        st = self.c.steps_done[-1]
        self.assertGreater(st['delta_g_se'], 1.)          # per-reading formula would say about 0.4

    def test_too_short_for_an_uncertainty(self):
        self.c._steps_state()
        t = 96.
        while t < 100.: self.c._step_observe(t, 0., 1., True); t += .2
        self.c._step_begin(100., -.12, -.13, -.01, 'TOO_HIGH')
        while t < 135.: self.c._step_observe(t, 0., 2., True); t += .2
        st = self.c.steps_done[-1]
        self.assertAlmostEqual(st['delta_g'], 1., places=6); self.assertIsNone(st['delta_g_se'])


class WarningTests(Fixture):
    def test_uncalibrated_and_unpatched_printer_warned(self):
        self.c.cpg = 0.; self.c.poll_accelerate = True
        self.z.f.feed(); self.c.cmd_START(Command(RUN='first'))
        self.z.run_readings(3, 8000000, z=1., ev=0.)
        events = [e['event'] for e in self.z.log()[2]]
        self.assertIn('calibration_warning', events)
        if not callable(getattr(self.c.reader, 'cmd_LOAD_CELL_POLL', None)):
            self.assertIn('poll_patch_missing', events)


if __name__ == '__main__':
    unittest.main()
