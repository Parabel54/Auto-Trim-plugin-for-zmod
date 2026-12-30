# Deep Calibration: how far the probe presses the bed down before it triggers,
# measured across the bed, and an optional correction of the mesh for it.
# GPL-3.0-only.
#
# The nozzle is the probe: it touches the bed, presses it down, and the load
# cells trigger. Klipper takes one fixed distance for that ([probe] z_offset,
# -0.25 on the AD5X). The bed stands on two screws in front and one at the
# back, so it gives way more in some places than in others, and the same probe
# presses further there. A mesh made with one fixed distance is then wrong by
# the difference: too low where the bed is softer.
#
# The idea, the finding on the AD5X and the way to find the contact (press down
# in steps, fit the force, extend the line to 0 g) are azkodi4u's
# kiln-zero-gram-mesh and Kiln OS's Z_OFFSET_ESTIMATE. This is a separate
# implementation for zMod with three differences:
#   - Only the difference to the middle of the bed is corrected. The mesh keeps
#     its height there, so learned Z offsets and filament trims stay valid.
#   - Nine points and a curved surface (a plate on three supports gives way as
#     the square of the distance), not five points and flat triangles.
#   - Only Klipper's interpolated mesh is changed, not the probed points.
#     Klipper saves the probed points, so a saved mesh stays as it was measured
#     and can never be corrected twice.
import logging
import math

VARIABLE = 'deep_calibration_contact'
SWITCH = 'deep_calibration_contact_correct'
NOMINAL_COUNTS_PER_GRAM = 56.


def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def fit_contact(points, min_force, share=.25):
    """points: [(mm above the trigger, grams)]. The line through the part that
    clearly presses, extended to 0 g: (contact height, g per mm, r2, points)
    or None."""
    peak = max([f for _, f in points] or [0.])
    use = [(z, f) for z, f in points if f >= max(min_force, share * peak)]
    n = len(use)
    if n < 4:
        return None
    mz, mf = sum(z for z, _ in use) / n, sum(f for _, f in use) / n
    szz = sum((z - mz) ** 2 for z, _ in use)
    szf = sum((z - mz) * (f - mf) for z, f in use)
    sff = sum((f - mf) ** 2 for _, f in use)
    if szz <= 0. or sff <= 0. or szf >= 0.:      # lower must mean more force
        return None
    slope = szf / szz
    return mz - mf / slope, -slope, szf * szf / (szz * sff), n


def terms(u, v):
    return (1., u, v, u * u, u * v, v * v)


def solve(matrix, vector):
    n = len(vector)
    a = [list(row) + [b] for row, b in zip(matrix, vector)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(a[r][i]))
        if abs(a[p][i]) < 1e-12:
            raise ValueError('the points do not define a surface')
        a[i], a[p] = a[p], a[i]
        for r in range(n):
            if r != i:
                k = a[r][i] / a[i][i]
                a[r] = [x - k * y for x, y in zip(a[r], a[i])]
    return [a[i][n] / a[i][i] for i in range(n)]


def fit_surface(samples):
    """Least-squares quadratic through [(u, v, value)], u and v from -1 to 1:
    (six coefficients, rms difference)."""
    rows = [terms(u, v) for u, v, _ in samples]
    ata = [[sum(r[i] * r[j] for r in rows) for j in range(6)] for i in range(6)]
    atb = [sum(r[i] * s[2] for r, s in zip(rows, samples)) for i in range(6)]
    c = solve(ata, atb)
    rms = math.sqrt(sum((sum(a * b for a, b in zip(c, r)) - s[2]) ** 2 for r, s in zip(rows, samples)) / len(samples))
    return c, rms


def valid_map(m):
    return (isinstance(m, dict) and all(finite(m.get(k)) for k in ('x0', 'x1', 'y0', 'y1'))
            and m['x1'] > m['x0'] and m['y1'] > m['y0']
            and isinstance(m.get('c'), (list, tuple)) and len(m['c']) == 6 and all(finite(v) for v in m['c']))


def scaled(value, lo, hi):
    """-1 to 1 between the outer measured points; nothing is extrapolated."""
    return max(-1., min(1., (2. * value - lo - hi) / (hi - lo)))


def correction(m, x, y):
    """mm to add to the mesh at x, y: 0 in the middle of the measured area."""
    t = terms(scaled(x, m['x0'], m['x1']), scaled(y, m['y0'], m['y1']))
    return sum(a * b for a, b in zip(m['c'][1:], t[1:]))


def corrected_rows(m, rows, xs, ys):
    """The mesh rows with the correction added, and its range. Worked out per
    row: this runs while Klipper waits, and a mesh can have 121 x 121 points."""
    _, cu, cv, cuu, cuv, cvv = m['c']
    us = [scaled(x, m['x0'], m['x1']) for x in xs]
    along = [cu * u + cuu * u * u for u in us]
    out, lo, hi = [], None, None
    for y, row in zip(ys, rows):
        v = scaled(y, m['y0'], m['y1'])
        base, tilt = cv * v + cvv * v * v, cuv * v
        dz = [base + a + tilt * u for a, u in zip(along, us)]
        out.append([z + d for z, d in zip(row, dz)])
        lo = min(dz) if lo is None else min(lo, min(dz))
        hi = max(dz) if hi is None else max(hi, max(dz))
    return out, lo, hi


class DeepCalibrationContact:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        # Distance of the outer points from the edge of the mesh area
        self.inset = config.getfloat('inset', 20., minval=5., maxval=60.)
        # The speed the meshes are probed at (Auto Trim: 1 mm/s). How far the
        # nozzle still travels after the contact depends on it.
        self.probe_speed = config.getfloat('probe_speed', 1., above=0., maxval=5.)
        # Steps down from start_above mm over the trigger height, at most to
        # the trigger height itself: never pressing harder than the probe does
        self.start_above = config.getfloat('start_above', .6, minval=.3, maxval=1.5)
        self.step = config.getfloat('step', .02, minval=.005, maxval=.05)
        self.max_force = config.getfloat('max_force', 300., minval=100., maxval=600.)
        self.min_force = config.getfloat('min_force', 25., minval=5., maxval=100.)
        self.settle = config.getfloat('settle', .3, minval=.1, maxval=3.)
        self.tare_wait = config.getfloat('tare_wait', 3., minval=0., maxval=30.)
        self.readings = config.getint('readings', 3, minval=1, maxval=20)
        # Limits for a map worth using
        self.max_spread = config.getfloat('max_spread', .02, above=0.)
        self.max_rms = config.getfloat('max_rms', .01, above=0.)
        self.max_correction = config.getfloat('max_correction', .1, above=0., maxval=.2)
        self.original = None
        self.last = None
        self.printer.register_event_handler('klippy:connect', self._connect)
        for name in ('MAP', 'CORRECT', 'STATUS'):
            self.gcode.register_command('DEEP_CALIBRATION_CONTACT_' + name, getattr(self, 'cmd_' + name),
                                        desc=getattr(self, 'cmd_%s_help' % name))

    # -- the mesh ---------------------------------------------------------------
    def _connect(self):
        bed_mesh = self.printer.lookup_object('bed_mesh', None)
        if bed_mesh is None or self.original is not None:
            return
        self.original = bed_mesh.set_mesh
        bed_mesh.set_mesh = self._set_mesh

    def _saved(self, name):
        store = self.printer.lookup_object('save_variables', None)
        return getattr(store, 'allVariables', {}).get(name) if store is not None else None

    def map(self):
        m = self._saved(VARIABLE)
        return m if valid_map(m) else None

    def enabled(self):
        return self._saved(SWITCH) == 1 and self.map() is not None

    def _set_mesh(self, mesh):
        """Every mesh passes here: probed, loaded from a profile, or the shape
        mesh. Whatever goes wrong, the mesh is used as it is."""
        try:
            if mesh is not None and self.enabled() and not getattr(mesh, 'deep_calibration_contact', False):
                m, rows = self.map(), mesh.mesh_matrix
                xs = [mesh.get_x_coordinate(i) for i in range(len(rows[0]))]
                ys = [mesh.get_y_coordinate(j) for j in range(len(rows))]
                rows, lo, hi = corrected_rows(m, rows, xs, ys)
                if not (finite(lo) and finite(hi)) or max(abs(lo), abs(hi)) > self.max_correction:
                    raise ValueError('correction from %s to %s mm' % (lo, hi))
                mesh.mesh_matrix = rows
                mesh.deep_calibration_contact = True
                self.last = dict(mesh=mesh.get_profile_name(), low=round(lo, 4), high=round(hi, 4))
                self.gcode.respond_info('DEEP CALIBRATION contact: mesh corrected by %+.3f to %+.3f mm for the bed giving '
                                        'way under the probe (0 in the middle)' % (lo, hi))
        except Exception as exc:
            logging.exception('deep_calibration_contact: mesh not corrected')
            self.gcode.respond_info('DEEP CALIBRATION contact: mesh NOT corrected (%s), used as probed' % exc)
        return self.original(mesh)

    # -- measuring ----------------------------------------------------------------
    def _run(self, script):
        self.gcode.run_script_from_command(script)

    def _move(self, x=None, y=None, z=None, speed=5.):
        toolhead = self.printer.lookup_object('toolhead')
        toolhead.manual_move([x, y, z], speed)       # past the mesh and the G-code offset, as the probe measures
        toolhead.wait_moves()

    def _pause(self, seconds):
        self.reactor.pause(self.reactor.monotonic() + seconds)

    def _raw(self, count):
        """Mean of the next raw readings, taken after now."""
        dc = self.printer.lookup_object('deep_calibration')
        began = self.reactor.monotonic()
        while True:
            new = [r[1] for r in list(dc.raw_history)[-4 * count - 8:] if r[0] > began]
            if len(new) >= count:
                return sum(new[-count:]) / float(count)
            if self.reactor.monotonic() - began > 1.5 + count:
                raise self.printer.command_error('DEEP CALIBRATION contact: no load cell readings for %.0f s' % (1.5 + count))
            self._pause(.05)

    def _trigger(self):
        """Toolhead Z where the probe triggered."""
        now = self.reactor.monotonic()
        settings = self.printer.lookup_object('configfile').get_status(now)['settings']
        status = self.printer.lookup_object('probe').get_status(now)
        position = status.get('last_probe_position')
        if position is not None:            # Klipper 13/14: the trigger minus the probe's z_offset
            z = (position.get('z') if isinstance(position, dict) else position[2]) + float(settings['probe']['z_offset'])
        else:
            z = status.get('last_z_result')
        if not finite(z):
            raise self.printer.command_error('DEEP CALIBRATION contact: the probe reported no position')
        return z

    def measure(self, x, y, counts_per_gram):
        """Probe at x, y, then press down in steps: the contact height above
        the trigger height, and the bed's stiffness there."""
        self._run('G90\nG1 Z5 F1800')
        self._move(x=x, y=y, speed=150.)
        self._run('LOAD_CELL_TARE\nPROBE PROBE_SPEED=%.3f SAMPLES=3 SAMPLES_RESULT=median' % self.probe_speed)
        trigger = self._trigger()
        top = trigger + self.start_above
        points = []
        try:
            self._move(z=top)
            self._pause(self.tare_wait)         # the reading creeps back after the probe's press
            zero = self._raw(2 * self.readings)
            steps = int(math.floor(self.start_above / self.step + 1e-6))
            for i in range(steps + 1):
                z = self.start_above - i * self.step
                self._move(z=trigger + max(0., z), speed=2.)
                self._pause(self.settle)
                force = (self._raw(self.readings) - zero) / counts_per_gram
                points.append((max(0., z), force))
                if i == 0 and abs(force) >= self.min_force:
                    raise self.printer.command_error('DEEP CALIBRATION contact: %.0f g already %.1f mm above the trigger '
                                                     'height. Clean the nozzle and try again.' % (force, self.start_above))
                if force >= self.max_force:
                    break
        finally:
            self._move(z=trigger + 5., speed=10.)
        logging.info('deep_calibration_contact: X%.1f Y%.1f trigger %.4f points %s', x, y, trigger,
                     [(round(a, 3), round(b, 1)) for a, b in points])
        fit = fit_contact(points, self.min_force)
        if fit is None or fit[2] < .95:
            raise self.printer.command_error('DEEP CALIBRATION contact: no clear contact at X%.0f Y%.0f (%s). Clean the '
                                             'nozzle and try again; the readings are in klippy.log.'
                                             % (x, y, 'r2 %.3f' % fit[2] if fit else 'highest force %.0f g' % max(f for _, f in points)))
        return dict(press_in=fit[0], stiffness=fit[1], r2=fit[2])

    def _grid(self):
        now = self.reactor.monotonic()
        area = self.printer.lookup_object('configfile').get_status(now)['settings']['bed_mesh']
        lo = [float(v) + self.inset for v in area['mesh_min']]
        hi = [float(v) - self.inset for v in area['mesh_max']]
        if min(hi[0] - lo[0], hi[1] - lo[1]) < 60.:
            raise self.printer.command_error('DEEP CALIBRATION contact: the mesh area is too small')
        return lo, hi

    cmd_MAP_help = 'Measure how far the probe presses the bed down, at 9 points: [ROUNDS=2] [HEATERS_OFF=1]'

    def cmd_MAP(self, gcmd):
        now = self.reactor.monotonic()
        rounds = gcmd.get_int('ROUNDS', 2, minval=1, maxval=5)
        dc = self.printer.lookup_object('deep_calibration', None)
        if dc is None or not hasattr(dc, 'raw_history'):
            raise gcmd.error('DEEP CALIBRATION contact: needs the [deep_calibration] section')
        if self.printer.lookup_object('print_stats').get_status(now)['state'] in ('printing', 'paused') or getattr(dc, 'active', False):
            raise gcmd.error('DEEP CALIBRATION contact: not during a print or a recording')
        if 'xyz' not in self.printer.lookup_object('toolhead').get_status(now)['homed_axes']:
            raise gcmd.error('DEEP CALIBRATION contact: home first (G28)')
        if getattr(getattr(dc, 'reader', None), 'zcontrol', 0):
            raise gcmd.error("DEEP CALIBRATION contact: zMod's nozzle control is on and would stop the printer when the nozzle "
                             'presses on the bed. Turn it off first (ZCONTROL_OFF).')
        cpg = getattr(dc, 'cpg', 0) or NOMINAL_COUNTS_PER_GRAM
        lo, hi = self._grid()
        axis = (-1., 0., 1.)
        nodes = [(u if j % 2 == 0 else -u, v) for j, v in enumerate(axis) for u in axis]
        found = {}
        try:
            for n in range(rounds):
                for u, v in nodes:
                    x, y = lo[0] + (u + 1.) / 2. * (hi[0] - lo[0]), lo[1] + (v + 1.) / 2. * (hi[1] - lo[1])
                    r = self.measure(x, y, cpg)
                    found.setdefault((u, v), []).append(r)
                    gcmd.respond_info('DEEP CALIBRATION contact: round %d of %d, X%.0f Y%.0f: contact %.3f mm above the trigger, '
                                      'bed %.0f g/mm' % (n + 1, rounds, x, y, r['press_in'], r['stiffness']))
        finally:
            if gcmd.get_int('HEATERS_OFF', 0):
                self._run('M104 S0\nM140 S0')
        self._finish(gcmd, found, lo, hi, rounds)

    def _finish(self, gcmd, found, lo, hi, rounds):
        mean = {k: sum(r['press_in'] for r in v) / len(v) for k, v in found.items()}
        spread = max(max(r['press_in'] for r in v) - min(r['press_in'] for r in v) for v in found.values())
        c, rms = fit_surface([(u, v, z) for (u, v), z in mean.items()])
        m = dict(x0=round(lo[0], 2), x1=round(hi[0], 2), y0=round(lo[1], 2), y1=round(hi[1], 2), c=[round(x, 6) for x in c],
                 rms=round(rms, 4), spread=round(spread, 4), rounds=rounds, speed=self.probe_speed,
                 press_in=[[round(mean[(u, v)], 4) for u in (-1., 0., 1.)] for v in (-1., 0., 1.)],
                 stiffness=[[int(round(sum(r['stiffness'] for r in found[(u, v)]) / len(found[(u, v)]))) for u in (-1., 0., 1.)]
                            for v in (-1., 0., 1.)])
        d = [correction(m, lo[0] + i * (hi[0] - lo[0]) / 10., lo[1] + j * (hi[1] - lo[1]) / 10.) for i in range(11) for j in range(11)]
        gcmd.respond_info(self._table(m))
        problem = None
        if rounds > 1 and spread > self.max_spread:
            problem = 'two rounds differ by up to %.3f mm (limit %.3f)' % (spread, self.max_spread)
        elif rms > self.max_rms:
            problem = 'the points do not form a smooth surface (%.3f mm, limit %.3f)' % (rms, self.max_rms)
        elif max(abs(v) for v in d) > self.max_correction:
            problem = 'the correction would be up to %.3f mm (limit %.3f)' % (max(abs(v) for v in d), self.max_correction)
        if problem:
            raise gcmd.error('DEEP CALIBRATION contact: not saved: %s. Clean the nozzle, let the bed settle, and measure again.' % problem)
        self._run('SAVE_VARIABLE VARIABLE=%s VALUE="%s"' % (VARIABLE, repr(m)))
        if max(d) - min(d) < max(.01, 2. * spread if rounds > 1 else 0.):
            gcmd.respond_info('DEEP CALIBRATION contact: saved. The bed gives way evenly (%.3f mm of difference): no correction needed.'
                              % (max(d) - min(d)))
        elif self._saved(SWITCH) == 1:
            gcmd.respond_info('DEEP CALIBRATION contact: saved. The next mesh is corrected by %+.3f to %+.3f mm.' % (min(d), max(d)))
        else:
            gcmd.respond_info('DEEP CALIBRATION contact: saved, nothing changed yet. It would correct a mesh by %+.3f to %+.3f mm '
                              '(0 in the middle). Turn it on with DEEP_CALIBRATION_CONTACT_CORRECT ENABLE=1.' % (min(d), max(d)))

    @staticmethod
    def _table(m):
        names = ('front ', 'middle', 'back  ')
        lines = ['DEEP CALIBRATION contact: mm the probe presses in before it triggers (bed stiffness, g/mm), left to right']
        for j in (2, 1, 0):
            lines.append('%s  ' % names[j] + '   '.join('%.3f (%d)' % (m['press_in'][j][i], m['stiffness'][j][i]) for i in range(3)))
        return '\n'.join(lines)

    cmd_CORRECT_help = 'Correct every mesh for the measured press-in: ENABLE=1 or 0'

    def cmd_CORRECT(self, gcmd):
        on = gcmd.get_int('ENABLE', minval=0, maxval=1)
        if on and self.map() is None:
            raise gcmd.error('DEEP CALIBRATION contact: nothing measured yet. Run DEEP_CALIBRATION_CONTACT_CALIBRATE first.')
        self._run('SAVE_VARIABLE VARIABLE=%s VALUE=%d' % (SWITCH, on))
        gcmd.respond_info('DEEP CALIBRATION contact: correction %s, from the next mesh on (probed or loaded)' % ('ON' if on else 'OFF'))

    cmd_STATUS_help = 'The measured press-in, and whether meshes are corrected for it'

    def cmd_STATUS(self, gcmd):
        m = self.map()
        if m is None:
            gcmd.respond_info('DEEP CALIBRATION contact: nothing measured yet. Run DEEP_CALIBRATION_CONTACT_CALIBRATE.')
            return
        if m.get('press_in') and m.get('stiffness'):
            gcmd.respond_info(self._table(m))
        gcmd.respond_info('DEEP CALIBRATION contact: correction %s%s' % (
            'ON' if self.enabled() else 'OFF',
            '; last mesh %(mesh)s corrected by %(low)+.3f to %(high)+.3f mm' % self.last if self.last else ''))

    def get_status(self, eventtime):
        return dict(measured=self.map() is not None, correct=self.enabled(), last=self.last)


def load_config(config):
    return DeepCalibrationContact(config)
