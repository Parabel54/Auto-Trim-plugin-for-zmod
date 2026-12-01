# Deep Calibration Development Beta, AD5X/zMod. GPL-3.0-only.
# Observes native replies; never owns the serial port or changes motion.
import collections
import datetime
import json
import logging
import math
import os
import queue
import re
import socket
import shutil
import statistics
import threading
import time
import uuid
try:
    from .deep_calibration_sensors import SensorExtension
    from .deep_calibration_mesh import DeepCalibrationMesh
    from .deep_calibration_gcode import GcodeContext, digest
except ImportError:
    from deep_calibration_sensors import SensorExtension
    from deep_calibration_mesh import DeepCalibrationMesh
    from deep_calibration_gcode import GcodeContext, digest

VERSION = '0.1.0-beta.10.3.16'
REPLY = re.compile(r'command\s+H7\s+ok\.\s*(-?\d+)\s+(-?\d+(?:\.\d+)?)\s*g\b', re.I)


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def safe(value):
    """JSON-safe status snapshot, copied before it reaches the writer thread."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): safe(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [safe(v) for v in value]
    return str(value)


def parse_reply(response):
    match = REPLY.search(response or '')
    if match is None:
        return None
    raw, grams = int(match.group(1)), float(match.group(2))
    return (raw, grams) if finite(grams) else None


class SignalFilter:
    """Causal median-3 followed by time-aware EMA; not a shaper notch."""
    def __init__(self, tau=.5):
        self.tau = tau
        self.reset()

    def reset(self):
        self.values = collections.deque(maxlen=3)
        self.times = collections.deque(maxlen=40)
        self.last = self.ema = None

    def feed(self, stamp, raw, generation):
        if self.last is not None and (generation != self.generation
                or stamp <= self.last or stamp-self.last > 1.5):
            self.reset()
        self.values.append(raw)
        self.times.append(stamp)
        median = statistics.median(self.values)
        alpha = 1. if self.last is None else -math.expm1(-(stamp-self.last)/self.tau)
        self.ema = median if self.ema is None else self.ema+alpha*(median-self.ema)
        self.last, self.generation = stamp, generation
        span = self.times[-1]-self.times[0]
        rate = (len(self.times)-1)/span if span > 0 else None
        return dict(median_raw=median, filtered_raw=self.ema, rate_hz=rate,
                    nyquist_hz=rate/2 if rate else None,
                    filter='causal_median3_then_ema', filter_tau=self.tau,
                    filter_warmup=len(self.values)<3)


class JsonWriter:
    """Bounded queue; disk I/O is performed only in a background thread."""
    def __init__(self, path, max_bytes=100*1024*1024, queue_size=2048, reserve_bytes=0):
        self.path, self.max_bytes = path, max_bytes
        self.queue = queue.Queue(maxsize=queue_size)
        self.stop_event = threading.Event()
        self.error = None
        self.rows = self.bytes = 0
        self.reserve_bytes=reserve_bytes
        # Open exclusively before starting, so start fails visibly on bad paths.
        self.stream = open(path, 'x', buffering=65536)
        self.thread = threading.Thread(target=self._run, name='deep-calibration-writer', daemon=True)
        self.thread.start()

    def put(self, record):
        if self.error or self.stop_event.is_set():
            return False
        try:
            self.queue.put_nowait(safe(record))
            return True
        except queue.Full:
            self.error = 'writer queue overflow; session incomplete'
            self.stop_event.set()
            return False

    def close(self):
        self.stop_event.set()

    def _run(self):
        try:
            while not self.stop_event.is_set() or not self.queue.empty():
                try:
                    record = self.queue.get(timeout=.2)
                except queue.Empty:
                    self.stream.flush()
                    continue
                line = json.dumps(record, allow_nan=False, separators=(',', ':'))+'\n'
                size = len(line.encode('utf-8'))
                if self.bytes+size > self.max_bytes:
                    self.error = 'file size limit reached; session incomplete'
                    break
                self.stream.write(line)
                self.rows += 1
                self.bytes += size
                if self.rows % 50 == 0:
                    if self.reserve_bytes and shutil.disk_usage(os.path.dirname(self.path)).free<self.reserve_bytes:
                        raise OSError('free storage below configured reserve')
                    self.stream.flush()
        except Exception as exc:
            self.error = 'writer failure: '+str(exc)
        finally:
            self.stop_event.set()
            try:
                self.stream.flush()
                self.stream.close()
            except Exception as exc:
                self.error = 'writer close failure: '+str(exc)


# Load guard levels (10.3.1): each records less, nothing is stopped and the
# recording never ends because of load. Context tick interval per level
# (acceleration and ADC thinning per level: deep_calibration_sensors).
GUARD_MAX_LEVEL = 6
GUARD_TICK_INTERVAL = (0., .2, .2, .5, .5, .5, 1.)
GUARD_LEVEL_TEXT = ('full recording', 'printer state every 0.2 s', 'acceleration every 2nd sample',
                    'printer state every 0.5 s', 'acceleration every 4th sample',
                    'load cell at the native pace, ADC every 2nd report',
                    'acceleration every 8th sample, printer state every 1 s, ADC every 4th report')


class DisplaySensor:
    """A Klipper sensor (for [temperature_sensor]) fed by Deep Calibration."""
    def __init__(self):
        self.callback = None
        self.min_value = self.max_value = None
        self.value = 0.

    def setup_minmax(self, min_temp, max_temp):
        self.min_value, self.max_value = min_temp, max_temp

    def setup_callback(self, cb):
        self.callback = cb

    def get_report_time_delta(self):
        return .2

    def push(self, print_time, value):
        self.value = value
        if self.callback is not None:
            self.callback(print_time, value)


class RecordingLoadGuard:
    """Record less one level at a time; record more one level at a time after
    sustained headroom. Never stops a stream or the recording."""
    def __init__(self, enabled):
        self.enabled = enabled
        self.reset()

    def reset(self):
        self.level = self.bad = 0
        self.quiet_since = self.due = None
        self.work = self.lag = 0.

    def update(self, now, interval, pressure, lower_interval=None):
        # 10.3.3: the tick's work counts as a share of its interval. A fixed
        # 0.05 s limit escalated to the last level within 43 s and never
        # recovered on an AD5X whose tick took 0.05-0.09 s at every interval
        # (slicer batch matching), with Klipper never behind (lag < 0.03 s).
        self.lag = max(0., now - self.due) if self.due is not None else 0.
        if not self.enabled:
            return self.level
        duty = self.work / interval if interval > 0 else 0.
        lower = lower_interval if lower_interval and lower_interval > 0 else interval
        if self.lag > max(.075, .65 * interval) or duty > .5 or pressure >= .25:
            self.quiet_since = None
            self.bad += 1
            if self.bad >= (2 if self.level < 3 else 3):
                self.bad = 0
                return min(GUARD_MAX_LEVEL, self.level + 1)
        else:
            self.bad = 0
            # recover only if the work would still be a small share at the
            # lower level's shorter interval (no bouncing between levels)
            if self.lag < .025 and self.work / lower < .35 and pressure < .10:
                if self.quiet_since is None:
                    self.quiet_since = now
                if self.level and now - self.quiet_since >= 5.:
                    self.quiet_since = now
                    return self.level - 1
            else:
                self.quiet_since = None
        return self.level

    def status(self):
        return dict(enabled=self.enabled, level=self.level, lag_s=round(self.lag, 5),
                    previous_tick_work_s=round(self.work, 5))


class DeepCalibration:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.directory = config.get('log_directory', '/usr/data/config/mod_data/deep_calibration_data')
        if not os.path.isabs(self.directory):
            raise config.error('deep_calibration: log_directory must be absolute')
        self.interval = config.getfloat('context_interval', .1, minval=.1, maxval=1.)
        self.load_guard = RecordingLoadGuard(config.getboolean('load_guard', True))
        self.mesh_digest_cache = None
        self.tau = config.getfloat('filter_tau', .5, minval=.1, maxval=5.)
        if not finite(self.interval) or not finite(self.tau):
            raise config.error('deep_calibration: context_interval and filter_tau must be finite')
        self.cpg = config.getfloat('counts_per_gram', 0.)
        # 10.3.15: per-printer values are not shipped; each printer saves its
        # own with SAVE_CONFIG (DEEP_CALIBRATION_COUNTS_PER_GRAM,
        # DEEP_CALIBRATION_PRINTER_NAME), so updates never overwrite them
        self.printer_name = config.get('printer_name', None)
        self.raw_history = collections.deque(maxlen=600)       # (stamp, raw, generation)
        self.weigh_empty = None
        # babystep report: force across each babystep, drift-robust
        self.step_before_s = config.getfloat('step_before_s', 30., minval=5., maxval=300.)
        self.step_after_s = config.getfloat('step_after_s', 30., minval=5., maxval=300.)
        self.step_settle_s = config.getfloat('step_settle_s', 3., minval=0., maxval=60.)
        self.step_readings = collections.deque(maxlen=4000)    # (stamp, counts, grams)
        self.steps_pending = []
        self.steps_done = []
        # The load cell's own creep while the printer warms up, measured with
        # nothing touching: a quick part (creep_recovery_g, time constant
        # creep_tau minutes) and a slow part starting at creep_rate g/min and
        # fading with time constant creep_slow_tau minutes (0: never fades).
        # 10.3.10: counted from when the bed reached its temperature, not
        # from the tare: on a printer already warm the force stayed flat.
        # 0 disables. Readings get creep-corrected force next to the plain one.
        self.creep_recovery = config.getfloat('creep_recovery_g', 0., minval=0., maxval=500.)
        self.creep_tau = config.getfloat('creep_tau', .5, above=0., maxval=60.)
        self.creep_rate = config.getfloat('creep_rate', 0., minval=-50., maxval=50.)
        self.creep_slow_tau = config.getfloat('creep_slow_tau', 120., minval=0., maxval=10000.)
        self.bed_target = None
        self.bed_seen_cold = False
        self.bed_warm_t = None
        self.bed_warm_source = None
        self.output_listening = False
        self.tare_zero = None
        # 10.3.13: the plastic laid on the bed adds to the load cell's
        # reading; its weight comes from the filament fed since the zero.
        # plastic_density in g/cm3; 0 picks it from the recipe's material.
        self.plastic_density = config.getfloat('plastic_density', 0., minval=0., maxval=5.)
        self.last_e = None
        # 10.3.14: Fluidd/Mainsail display. zMod's own load cell sensor pushes
        # the board's grams (19 g steps, sign dropped). These sensor types
        # report from the raw counts instead (about 0.02 g at 52.56 counts/g):
        # [temperature_sensor ...] with sensor_type deep_calibration_grams or
        # deep_calibration_nozzle. zMod's sensor is left alone (ZCONTROL uses it).
        self.displays = {'grams': [], 'nozzle': []}
        self.display_ref = None
        self.display_generation = None
        try:
            pheaters = self.printer.load_object(config, 'heaters')
            pheaters.add_sensor_factory('deep_calibration_grams', lambda cfg: self._display_sensor('grams'))
            pheaters.add_sensor_factory('deep_calibration_nozzle', lambda cfg: self._display_sensor('nozzle'))
        except Exception:
            logging.exception('deep_calibration: display sensors not registered')
        self.tare_generation = None
        self.tare_t = None
        if not finite(self.cpg):
            raise config.error('deep_calibration: counts_per_gram must be finite')
        self.part_fan = config.get('part_fan', 'fan_generic fanM106')
        self.max_bytes = config.getint('max_file_mb', 256, minval=1, maxval=512)*1024*1024
        self.lock = threading.Lock()
        self.pending = collections.deque(maxlen=2048)
        self.history = collections.deque(maxlen=80)
        # 10.3.5: when each reading was actually measured. The board converts
        # every board_period; a reply carries a fresh conversion (no repeats
        # since the poll patch), made after the previous reply and at most one
        # period before this one.
        self.board_period = config.getfloat('board_period', .1, minval=.02, maxval=1.)
        self.last_receipt = None
        # 10.3.5: automatic force zero after the last tare, before the first
        # layer touches. (Drift checks from in-air moments, 10.3.5-10.3.7, were
        # removed in 10.3.8: during printing the toolhead's acceleration
        # scattered in-air readings between -70 and +200 g.)
        self.auto_zero = config.getboolean('auto_zero', True)
        self.auto_zero_max_iqr = config.getfloat('auto_zero_max_iqr', 500., minval=10.)
        # 10.3.6: the window between the re-tare and the first extrusion is
        # about 2 s; 10 readings over 2 s missed by one on an AD5X
        self.auto_zero_min_readings = config.getint('auto_zero_min_readings', 6, minval=3)
        self.auto_zero_min_span = config.getfloat('auto_zero_min_span', 1., minval=.2)
        self.zero_candidates = collections.deque(maxlen=200)
        self.auto_zero_closed = False
        self.sequence = self.dropped = 0
        self.reader = self.original = self.wrapper = None
        self.source = None
        self.writer = None
        self.active = False
        self.ending = False
        self.started = self.deadline = 0.
        self.recipe = {}
        self.label = 'UNLABELLED'
        self.adjustment_since = None
        self.offset_original = None
        self.auto_adjust_labels = config.getboolean('auto_adjust_labels', True)
        # First print test without console input: DEEP_CALIBRATION_ARM on the
        # start G-code; recording starts with the first layer, and when layer
        # auto_stop_layer starts the offset kept last is labelled GOOD (unless
        # labelled by hand) and recording stops.
        self.auto_capture = config.getboolean('auto_capture', True)
        self.auto_stop_layer = config.getint('auto_stop_layer', 2, minval=2, maxval=100)
        self.armed = None
        self.auto_session = False
        self.manual_since_adjust = False
        self.z_above_since = None
        # Physical timing: Klipper runs ahead of the nozzle by the queued
        # moves. Layer markers and babysteps are placed at the time they
        # take effect, not when the command is read.
        self.first_layer_t = None
        self.stop_at = None
        # Knee search (DEEP_CALIBRATION_KNEE): the only part of Deep
        # Calibration that changes the print. During the first layer it lowers
        # the nozzle in small steps until the load cell shows the steep rise
        # where the nozzle starts pressing the line, then backs off by a margin.
        self.poll_saved = None
        self.poll_accelerate = config.getboolean('poll_accelerate', True)
        # The load cell driver's pause after each reading and wait for each
        # reply while recording (10.2.7; restored afterwards). Each reading
        # takes about 0.10 s plus the pause (measured: pause 0 gave 9.8/s,
        # 0.02 gave 7.9/s, 0.2 gave 3.3/s): 0.1 s gives about 5 per second.
        self.poll_pause = config.getfloat('poll_pause', .05, minval=0., maxval=1.)
        self.poll_wait = config.getfloat('poll_wait', .05, minval=0., maxval=.5)
        self.knee_require_margin = config.getboolean('knee_require_margin', True)
        self.knee_cfg = dict(
            start=config.getfloat('knee_start', .10, minval=0., maxval=.5),
            step=config.getfloat('knee_step', .01, minval=.002, maxval=.05),
            hold=config.getfloat('knee_hold', 6., minval=2., maxval=60.),
            hold_max=config.getfloat('knee_hold_max', 20., minval=2., maxval=120.),
            fast_hold=config.getfloat('knee_fast_hold', 2., minval=2., maxval=60.),
            up_hold=config.getfloat('knee_up_hold', 12., minval=6., maxval=120.),
            up_settle=config.getfloat('knee_up_settle', 6., minval=1.5, maxval=120.),
            se=config.getfloat('knee_se_g', 2., minval=.1, maxval=50.),
            rise=config.getfloat('knee_rise_g', 12., minval=1., maxval=500.),
            rise_min=config.getfloat('knee_rise_min_g', 6., minval=1., maxval=500.),
            noise_k=config.getfloat('knee_noise_k', 4., minval=1., maxval=20.),
            # Legacy fallback only; unlearned recipes require explicit MARGIN by default.
            margin=config.getfloat('knee_margin', .125, minval=0., maxval=.3),
            max_force=config.getfloat('knee_max_force_g', 80., minval=5., maxval=2000.),
            travel=config.getfloat('knee_max_travel', .35, minval=.02, maxval=1.),
            min_readings=config.getint('knee_min_readings', 8, minval=3, maxval=200),
            confirm=config.getboolean('knee_confirm', True),
            learn_rate=config.getfloat('knee_learn_rate', .5, minval=0., maxval=1.))
        # Flow-keyed margins; legacy height-only entries are never auto-migrated.
        self.knee_margin_file = os.path.join(self.directory, 'knee_margins.json')
        self.knee_last = None
        self.knee = None
        self.context_id = 0
        self.last_signature = None
        self.last_context = None
        self.baseline = None
        self.signal = SignalFilter(self.tau)
        self.fans = []
        self.settings = {}
        self.seen_printing = False
        self.last_sample = None
        self.sensors = SensorExtension(self, config)
        self.mesh = DeepCalibrationMesh(config)
        self.slicer = GcodeContext(self, config)
        self.filament_reports_pending = set()
        self.printer.register_event_handler('klippy:connect', self._connect)
        self.printer.register_event_handler('klippy:ready', self._install_adjustment_observer)
        self.printer.register_event_handler('klippy:ready', self.slicer.install)
        self.printer.register_event_handler('klippy:shutdown', self._shutdown)
        self.printer.register_event_handler('klippy:disconnect', self._disconnect)
        self.timer = self.reactor.register_timer(self._tick)
        for name in ('START','STOP','STATUS','MARK','SET','ZERO','ARM','DISARM','KNEE','KNEE_ABORT','KNEE_MARGIN','FILAMENT',
                     'COUNTS_PER_GRAM','PRINTER_NAME'):
            self.gcode.register_command('DEEP_CALIBRATION_'+name, getattr(self, 'cmd_'+name))

    def _install_adjustment_observer(self):
        if not self.auto_adjust_labels or self.offset_original is not None:
            return
        original = self.gcode.register_command('SET_GCODE_OFFSET', None)
        if original is None:
            self.gcode.respond_info('DEEP CALIBRATION: automatic labels unavailable: no SET_GCODE_OFFSET handler')
            return
        self.offset_original = original
        self.gcode.register_command('SET_GCODE_OFFSET', self._offset_observer)

    def _offset_observer(self, gcmd):
        # Observe only user-style relative babysteps. Absolute startup/cleanup
        # offsets (including Auto Trim) must never become training labels.
        before = self._status('gcode_move', self.reactor.monotonic()).get('homing_origin')
        if self.active and gcmd.get('Z_ADJUST', None) is not None:
            try:
                self._flush_force_tail()
            except Exception:
                logging.exception('deep_calibration: adjustment tail flush failed')
        result = self.offset_original(gcmd)  # preserve native command and errors
        after = self._status('gcode_move', self.reactor.monotonic()).get('homing_origin')
        if self.active and gcmd.get('Z_ADJUST', None) is not None:
            try:
                self._label_adjustment(before, after)
            except Exception:
                # An observer must never turn a successful native motion
                # command into an error or execute a second motion.
                logging.exception('deep_calibration: adjustment annotation failed')
        return result

    def _queue_lead(self, now):
        # Seconds of moves queued ahead of the nozzle; long moves must not be truncated.
        th = self._status('toolhead', now)
        try:
            lead = float(th.get('print_time')) - float(th.get('estimated_print_time'))
        except (TypeError, ValueError):
            return 0.
        return max(lead, 0.) if finite(lead) else 0.

    def _label_adjustment(self, before, after):
        now = self.reactor.monotonic()
        effect = now + self._queue_lead(now)
        if not before or not after or not finite(before[2]) or not finite(after[2]):
            return
        delta = after[2]-before[2]
        if abs(delta) < 0.000001:
            return
        ps = self._status('print_stats', now)
        at = self._status('gcode_macro AUTO_TRIM', now)
        layer = (ps.get('info') or {}).get('current_layer')
        knee = getattr(self, 'knee', None)
        if knee is not None and knee['phase'] in ('wait', 'down', 'up') and knee.get('own_move'):
            # The knee search's own step: recorded as a search step, not a label
            knee['own_move'] = False
            self.adjustment_since = effect
            return
        if knee is None and getattr(self, 'knee_last', None) is not None and not self.knee_last.get('user_adjusted'):
            self.knee_last['user_adjusted'] = True
        # Commands are read in order: a babystep read after layer 2 was
        # announced changes layer 2 moves, so it belongs to layer 2. Its
        # effect starts when the moves queued before it have printed.
        if ps.get('state') != 'printing' or (layer is not None and layer != 1) or (at and not at.get('prepared')):
            self.adjustment_since = effect
            return
        start = self.adjustment_since if self.adjustment_since is not None else self.started
        label = 'TOO_HIGH' if delta < 0 else 'TOO_LOW'
        try:
            self._step_begin(effect, before[2], after[2], delta, label)
        except Exception:
            logging.exception('deep_calibration: babystep report')
        self._event('adjustment_label', label=label, start_t=start, end_t=effect,
                    queue_lead=effect-now,
                    from_z=before[2], to_z=after[2], delta_z=delta,
                    inferred=True, source='relative_babystep_direction',
                    applies_to='preceding_interval', physical_settle_time_unknown=True)
        # New setting remains unknown. Explicit manual GOOD/other labels in
        # preceding rows remain authoritative in offline annotation.
        self.label = 'UNLABELLED'
        self.adjustment_since = effect
        self._event('label', label='UNLABELLED', source='after_adjustment', offset=after)
        self.manual_since_adjust = False
        self.gcode.respond_info('DEEP CALIBRATION: Z %.3f was %s (%s, from your babystep); new offset Z %.3f being recorded'
                                % (before[2], 'too high' if label == 'TOO_HIGH' else 'too close',
                                   label, after[2]))

    def _connect(self):
        if self.reader is not None:
            return
        for name, obj in self.printer.lookup_objects():
            if name.startswith('temperature_load') and hasattr(obj, 'extract_last_value_before_g'):
                self.source, self.reader = name, obj
                break
        if self.reader is None:
            logging.warning('deep_calibration: no compatible native AD5X zmod_tenz parser; recording disabled')
            return
        self.original = self.reader.extract_last_value_before_g
        config_status = self.printer.lookup_object('configfile').get_status(self.reactor.monotonic())
        self.settings = safe({name:config_status.get('settings',{}).get(name,{})
                              for name in ('probe','extruder','input_shaper','bed_mesh')})
        def wrapper(response):
            try:
                parsed = parse_reply(response)
                if parsed is not None:
                    stamp = self.reactor.monotonic()
                    with self.lock:
                        self.sequence += 1
                        if len(self.pending) == self.pending.maxlen:
                            self.dropped += 1
                        self.pending.append((self.sequence, stamp, *parsed,
                                             getattr(self.reader, '_command_id', None)))
            except Exception:
                logging.exception('deep_calibration: reply observer failed')
            return self.original(response)
        self.wrapper = wrapper
        self.reader.extract_last_value_before_g = wrapper
        self.fans = [(name, obj) for name, obj in self.printer.lookup_objects()
                     if name == 'fan' or name.startswith(('fan_generic ', 'heater_fan ', 'controller_fan ', 'temperature_fan '))]
        self.reactor.update_timer(self.timer, self.reactor.monotonic())

    def _poll_begin(self):
        # Only a recognized patched native driver is eligible. No firmware
        # installation, WAIT changes, or extra serial polling by the recorder.
        if self.active and not self.cpg and not getattr(self, 'calibration_warned', False):
            # 10.3.15: force in grams needs this printer's own counts_per_gram
            self.calibration_warned = True
            self._event('calibration_warning', missing='counts_per_gram')
            self._respond('DEEP CALIBRATION: counts_per_gram is not set for this printer: force is recorded in raw counts '
                          'only (no grams, plastic or nozzle force). Calibrate with DEEP_CALIBRATION_COUNTS_PER_GRAM.')
        if (self.active and self.poll_accelerate and self.poll_saved is None
                and not callable(getattr(self.reader, 'cmd_LOAD_CELL_POLL', None))
                and not getattr(self, 'poll_warned', False)):
            # 10.3.15: say so instead of recording at the driver's 3 readings/s
            self.poll_warned = True
            self._event('poll_patch_missing', reader=type(self.reader).__name__ if self.reader is not None else None)
            self._respond('DEEP CALIBRATION: the load cell poll patch is not installed on this printer: about 3 readings '
                          'per second instead of about 6. Install it (tools/patch_zmod_tenz_poll.py in the Deep Calibration folder) for full detail.')
        if (not self.active or not self.poll_accelerate or self.poll_saved is not None
                or not callable(getattr(self.reader, 'cmd_LOAD_CELL_POLL', None))):
            return
        old = getattr(self.reader, 'poll_time', None)
        if not finite(old) or old < 0:
            return
        run_pause = getattr(self, 'run_poll_pause', None)
        pause = run_pause if run_pause is not None else getattr(self, 'poll_pause', .1)
        old_wait = getattr(self.reader, 'poll_wait', None)
        wait = getattr(self, 'poll_wait', .05)
        self.poll_saved = (self.reader, old, old_wait)
        self.reader.poll_time = pause
        if finite(old_wait):
            self.reader.poll_wait = wait            # only on the patched driver that has it
        self._event('poll_policy', pause=pause, previous_pause=old,
                    wait=wait if finite(old_wait) else None, previous_wait=old_wait, measured_board_ceiling_hz=10.)

    def _poll_restore(self):
        saved = self.poll_saved
        if saved is not None:
            saved[0].poll_time = saved[1]
            if len(saved) > 2 and finite(saved[2]):
                saved[0].poll_wait = saved[2]
            self.poll_saved = None

    def _update_load_guard(self, now):
        guard = self.load_guard
        if not self.active or not guard.enabled:
            return
        queues = (getattr(self.writer, 'queue', None), getattr(self.sensors.writer, 'queue', None))
        pressure = max((q.qsize() / q.maxsize for q in queues if q is not None and q.maxsize), default=0.)
        level = guard.update(now, self._tick_interval(), pressure, self._tick_interval(guard.level - 1))
        if level == guard.level:
            return
        old, guard.level = guard.level, level
        self._event('recording_load_guard', previous_level=old, level=level,
                    timer_lag_s=guard.lag, previous_tick_work_s=guard.work, queue_pressure=pressure)
        self.gcode.respond_info('DEEP CALIBRATION: recording load guard level %d (was %d): %s'
                                % (level, old, GUARD_LEVEL_TEXT[level]))
        if not self.active:
            return
        # The load cell goes back to the driver's own pace from level 5 and
        # to the recording's pace below it; the knee search continues (its
        # steps lengthen with the slower rate)
        if level >= 5 > old:
            self._poll_restore()
        elif old >= 5 > level:
            self._poll_begin()
        self.sensors.set_load_level(level)

    def _tick_interval(self, level=None):
        if level is None:
            level = self.load_guard.level if self.active else 0
        return max(self.interval, GUARD_TICK_INTERVAL[max(0, min(level, GUARD_MAX_LEVEL))])

    def _shutdown(self):
        self.slicer.stop()
        try:
            if self.active:
                self._end('printer_shutdown')
        finally:
            self._poll_restore()

    def _disconnect(self):
        self._shutdown()
        if self.reader is not None and self.reader.extract_last_value_before_g is self.wrapper:
            self.reader.extract_last_value_before_g = self.original
        self.reactor.update_timer(self.timer, self.reactor.NEVER)

    def _status(self, name, now):
        obj = self.printer.lookup_object(name, None)
        return safe(obj.get_status(now)) if obj is not None else {}

    @staticmethod
    def _probe_contact_z(status, configured_offset):
        position = (status or {}).get('last_probe_position')
        z = None
        if isinstance(position, dict):
            z = position.get('z')
        elif isinstance(position, (list, tuple)) and len(position) >= 3:
            z = position[2]
        if finite(z):
            return dict(z=z, source='last_probe_position',
                        note='last_probe_position.z (Klipper 13/14); latest completed probe, not live printing gap')
        reported = (status or {}).get('last_z_result')
        if finite(reported) and finite(configured_offset):
            return dict(z=reported - configured_offset, source='last_z_result',
                        note='last_z_result minus configured probe offset; latest completed probe, not live printing gap')
        return None

    def _motion_at(self, stamp):
        """Read native trap queues at the receipt clock, avoiding status cache.

        Mirrors supplied motion_report.get_status without changing its cache.
        Receipt is still later than the unknown ADC acquisition time.
        """
        report = self.printer.lookup_object('motion_report', None)
        mcu = self.printer.lookup_object('mcu', None)
        th = self.printer.lookup_object('toolhead')
        queues = getattr(report, 'dtrapqs', {})
        if mcu is not None and 'toolhead' in queues and hasattr(th,'get_extra_axes'):
            clock = mcu.estimated_print_time(stamp)
            pos, velocity = queues['toolhead'].get_trapq_position(clock)
            if pos is not None:
                axes = th.get_extra_axes()
                live = [None]*max(4,len(axes))
                live[:3] = pos[:3]
                evelocity = None
                for index, axis in enumerate(axes):
                    if axis is None: continue
                    handler = queues.get(axis.get_name())
                    if handler is None: continue
                    epos, ev = handler.get_trapq_position(clock)
                    if epos is not None:
                        live[index] = epos[0]
                        if index==3: evelocity = ev
                return safe(dict(live_position=live,live_velocity=velocity,
                                 live_extruder_velocity=evelocity, print_time=clock,
                                 sample_time=stamp,method='native_trapq_at_host_receipt',
                                 adc_latency_unknown=True))
        cached = self._status('motion_report',self.reactor.monotonic())
        cached.update(method='cached_status_fallback',sample_time=None,adc_latency_unknown=True)
        return cached

    def _shaper(self):
        obj = self.printer.lookup_object('input_shaper', None)
        values = {}
        for shaper in getattr(obj, 'shapers', ()):
            params = getattr(shaper, 'params', None)
            if params is not None and hasattr(params, 'get_status'):
                values[shaper.get_name()] = safe(params.get_status())
        return values

    def _context_conditions(self):
        # Native get_status calls only: no queue flush, file reads or motion.
        now = self.reactor.monotonic()
        return dict(gcode=self._status('gcode_move', now),
                    extruder_state=self._status('extruder', now),
                    heaters={name:self._status(name, now) for name in ('extruder','heater_bed')},
                    fans={name:self._status(name, now) for name, obj in self.fans})

    def _context(self, now):
        gm = self._status('gcode_move', now)
        th = self.printer.lookup_object('toolhead')
        ts = safe(th.get_status(now))
        motion = self._motion_at(now)
        ps = self._status('print_stats', now)
        settings = self.settings
        position = list(th.get_position())
        data = dict(t=now, id=self.context_id, gcode=gm,
                    toolhead_planned=position, toolhead=ts,
                    motion_requested=motion, print_stats=ps,
                    fans={name:self._status(name, now) for name, obj in self.fans},
                    part_fan=self._status(self.part_fan, now),
                    heaters={name:self._status(name, now) for name in ('extruder','heater_bed')},
                    configured_probe_offset=settings.get('probe', {}).get('z_offset'),
                    shaper=self._shaper(), recipe=dict(self.recipe), label=self.label,
                    native_command_generation=getattr(self.reader, '_command_id', None),
                    cell_age=now-self.last_sample['t'] if self.last_sample else None,
                    auto_trim_cell=self._status('auto_trim_cell', now),
                    probe_status=self._status('probe', now),
                    extruder_state=self._status('extruder', now),
                    slicer_context=self.slicer.status(), mesh_identity=None,
                    clock_note='host monotonic receipt/context times; requested motion is software, not an encoder')
        # 10.3.16: Klipper 13 and 14 report the contact estimate directly as
        # last_probe_position (offsets applied); last_z_result, deprecated
        # in Klipper 14 and due to be removed, is that plus the probe's
        # z_offset. Native Klipper 12 has only last_z_result.
        estimate = self._probe_contact_z(data['probe_status'], data['configured_probe_offset'])
        if estimate is not None:
            data['last_probe_contact_estimate'] = estimate
        bm = self.printer.lookup_object('bed_mesh', None)
        mesh = bm.get_mesh() if bm is not None else None
        if mesh is not None:
            mesh_status = bm.get_status(now)
            if mesh_status.get('mesh_matrix') and mesh_status.get('probed_matrix'):
                cache = self.mesh_digest_cache
                if cache is None or cache[0] is not mesh or cache[1] is not mesh_status:
                    cache = self.mesh_digest_cache = (mesh, mesh_status, digest({key:mesh_status.get(key) for key in
                        ('profile_name','mesh_matrix','probed_matrix','mesh_min','mesh_max',
                         'fade_start','fade_end','fade_target')}))
                data['mesh_identity'] = cache[2]
            pos = list(bm.last_position)
            factor = bm.get_z_factor(pos[2])
            expected = factor*(mesh.calc_z(pos[0],pos[1])-bm.fade_target)+bm.fade_target
            splitter = getattr(bm, 'splitter', None)
            endpoint = getattr(splitter, 'next_pos', None)
            coherent = (all(abs(position[i]-pos[i]) < 1.e-7 for i in range(2))
                        and not (factor and getattr(splitter,'traverse_complete',True) is False)
                        and not (factor and endpoint is not None and
                                 any(abs(endpoint[i]-pos[i]) > 1.e-7 for i in range(3))))
            root = self.printer.lookup_object('gcode_move').move_transform
            chain = []
            seen = set()
            while root is not None and id(root) not in seen and len(chain)<16:
                seen.add(id(root)); chain.append(type(root).__name__)
                if root is bm: break
                root = getattr(root,'next_transform',None)
            callback = self.printer.lookup_object('gcode_move').move_with_transform
            declared = self.printer.lookup_object('gcode_move').move_transform
            live = motion.get('live_position')
            data['mesh'] = dict(profile=bm.get_status(now).get('profile_name'), input=pos,
                                factor=factor, expected_adjustment=expected,
                                observed_adjustment=position[2]-pos[2],
                                comparable=coherent, chain=chain, in_chain=root is bm,
                                callback_matches=callback==getattr(declared,'move',None),
                                live_xy_interpolation=mesh.calc_z(live[0],live[1]) if live and len(live)>=2 else None)
        data['probe_approach'] = self._status('deep_calibration_approach', now)
        data['z_command_counts'] = {s.get_name():s.get_mcu_position()
                                   for s in th.get_kinematics().get_steppers()
                                   if s.get_name().startswith('stepper_z')}
        return safe(data)

    def _write(self, record):
        if self.writer and not self.writer.put(record):
            self._poll_restore()
            self.active = False
            self.slicer.clear_motion()
            self.gcode.respond_info('DEEP CALIBRATION: recording stopped: '+str(self.writer.error))
            self.writer.close()
            self.sensors.stop()
            return False
        return True

    def _event(self, name, **values):
        return self._write(dict(type='event', event=name, t=self.reactor.monotonic(), **values))

    def _tick(self, now):
        began = self.reactor.monotonic()
        try:
            self._update_load_guard(began)
            self.slicer.poll()
            with self.lock:
                pending = list(self.pending)
                self.pending.clear()
                dropped = self.dropped
            context = self._context(now)
            self._track_bed((context.get('heaters') or {}).get('heater_bed') or {}, now)
            if not self.output_listening:
                self.output_listening = True
                register = getattr(self.gcode, 'register_output_handler', None)
                if callable(register):
                    register(self._auto_trim_output)
            self.context_id += 1
            self.last_context = context
            if self.active:
                self._batch_slicer(pending, context)
            signature = safe([context['gcode'].get('homing_origin'),
                              context['gcode'].get('speed_factor'), context['gcode'].get('extrude_factor'),
                              {name:value.get('speed') for name,value in context['fans'].items()},
                              context['shaper'], context['native_command_generation'],
                              context['print_stats'].get('info'), self.recipe])
            if self.active:
                self.sensors.tick(now)
                if self.writer.error:
                    self._poll_restore()
                    self.active = False
                    self.slicer.clear_motion()
                    self.writer.close()
                    self.sensors.stop()
                    self.gcode.respond_info('DEEP CALIBRATION: '+str(self.writer.error))
                elif dropped != self.session_dropped:
                    self._event('data_loss', dropped=dropped-self.session_dropped)
                    self._end('raw_queue_overflow')
                else:
                    if signature != self.last_signature:
                        self._event('conditions_changed', signature=signature)
                    self._write(dict(type='context', **context))
            self.last_signature = signature
            self._drain_force(pending,now,context)
            if self.active and self.last_sample and now-self.last_sample['t']>1.5:
                raise RuntimeError('native force stream stale for more than 1.5 s')
            state = context['print_stats'].get('state')
            if self.knee is not None:
                try:
                    self._knee_tick(now, context)
                except Exception as exc:
                    logging.exception('deep_calibration: knee search')
                    self._knee_stop(now, context, 'error: '+str(exc), restore=True)
            if self.auto_capture:
                try:
                    self._auto(now, context)
                except Exception as exc:
                    logging.exception('deep_calibration: automatic capture')
                    self.armed = None
                    self.gcode.respond_info('DEEP CALIBRATION: automatic capture stopped: '+str(exc))
            self.seen_printing = self.seen_printing or (self.active and state=='printing')
            if self.active and now>=self.deadline:
                self._end('duration_limit')
            elif self.active and self.seen_printing and state in ('complete','cancelled','error'):
                self._end('print_'+state)
        except Exception as exc:
            logging.exception('deep_calibration: capture error')
            if self.active:
                self._event('capture_error', error=str(exc))
                self._end('capture_error')
                self.gcode.respond_info('DEEP CALIBRATION: capture stopped: '+str(exc))
        self.load_guard.work = max(0., self.reactor.monotonic() - began)
        interval = self._tick_interval()
        self.load_guard.due = now + interval
        return self.load_guard.due

    def _drain_force(self,pending,now,context):
        attributed_start = len(pending) - 16
        for index, (sequence, stamp, raw, grams, generation) in enumerate(pending):
            self.raw_history.append((stamp, raw, generation))
            nozzle_display = None
            if generation != self.tare_generation:
                # a new tare (the driver's command counter moved): creep
                # restarts. Tracked for every reading, recording or not:
                # Auto Trim re-tares during print preparation.
                self.tare_generation, self.tare_t = generation, stamp
            self._display(stamp, raw, generation)
            # Keep raw data exact. Context is taken on the reactor thread
            # and deliberately has a separate timestamp/id and lag field.
            filtered = self.signal.feed(stamp, raw, generation)
            acquired, acquired_uncertainty = self._acquisition(stamp, self.last_receipt)
            self.last_receipt = stamp
            if self.auto_zero and (self.active or self.armed is not None):
                zero_motion = self._motion_at(acquired) if index >= attributed_start else None
                ev = (zero_motion or {}).get('live_extruder_velocity')
                if self.auto_zero_closed is False and not (finite(ev) and ev > .05):
                    self._note_e(zero_motion)       # extruder position before any plastic is laid
                self._zero_observe(acquired, raw, grams, generation, zero_motion)
            velocity = context['motion_requested'].get('live_velocity')
            ev = context['motion_requested'].get('live_extruder_velocity')
            self.history.append((stamp, raw, generation,
                                 0<=now-stamp<=.35 and finite(velocity) and abs(velocity)<.05
                                 and finite(ev) and abs(ev)<.01 and abs(grams)<=5120))
            if not (self.active or self.knee is not None):
                self.last_sample = dict(t=stamp, raw=raw, board_grams=grams, sequence=sequence,
                                        native_command_generation=generation, board_overload=abs(grams)>5120, **filtered)
                continue
            motion_at_receipt = (self._motion_at(stamp) if index >= attributed_start else
                                 dict(method='unattributed_force_backlog', sample_time=stamp))
            # decisions use the motion at the estimated measurement time
            motion = self._motion_at(acquired) if index >= attributed_start else motion_at_receipt
            gate = self.slicer.sample(acquired, motion, context)
            k = self.knee
            if k is not None and k['phase'] in ('down', 'up'):
                if self.slicer.enabled:
                    valid = gate['eligible'] and gate.get('fingerprint') == k.get('feature_fingerprint')
                    if not valid:
                        k['last_eligible_sample'] = None
                        k.setdefault('gate_blocked_since', stamp)
                        k['gate_reasons'] = gate['reasons'] or ['different_extrusion_recipe']
                    else:
                        k.pop('gate_blocked_since', None)
                if stamp >= k['window'][0]:
                    kev = motion.get('live_extruder_velocity'); kv = motion.get('live_velocity')
                    valid = not self.slicer.enabled or (gate['eligible'] and gate.get('fingerprint') == k.get('feature_fingerprint'))
                    if valid and finite(kev) and finite(kv) and kev > .2 and kv > 10 and abs(grams) <= 5120:
                        k['readings'].append(raw)
                        previous = k.get('last_eligible_sample')
                        if self.slicer.enabled and previous is not None and 0 < stamp - previous <= .35:
                            k['eligible_duration'] += stamp - previous
                        k['last_eligible_sample'] = stamp
            self.last_sample = dict(t=stamp, raw=raw, board_grams=grams, sequence=sequence,
                                    native_command_generation=generation, board_overload=abs(grams)>5120, **filtered)
            if self.active and stamp >= self.started:
                baseline_ok = self.baseline is not None and self.baseline['generation'] == generation and abs(grams)<=5120
                delta = filtered['filtered_raw']-self.baseline['raw'] if baseline_ok else None
                creep = self._creep_since_zero(stamp) if baseline_ok and self.cpg else None
                plastic = self._plastic_weight(motion) if baseline_ok else None
                if delta is not None and self.cpg and plastic is not None:
                    nozzle_display = delta / self.cpg - (creep or 0.) - plastic
                if self.displays['nozzle']:
                    try:
                        self._push_nozzle(self.printer.lookup_object('mcu').estimated_print_time(stamp), nozzle_display)
                    except Exception:
                        self._push_nozzle(stamp, nozzle_display)
                shaper_frequencies = [float(v['shaper_freq']) for v in context['shaper'].values()
                                      if v.get('shaper_freq') is not None and float(v['shaper_freq'])>0]
                live = motion.get('live_position')
                bed = self.printer.lookup_object('bed_mesh',None)
                current_mesh = bed.get_mesh() if bed else None
                interpolation = (current_mesh.calc_z(live[0],live[1])
                                 if current_mesh and live and all(finite(v) for v in live[:2]) else None)
                self._write(dict(type='sample', t=stamp, sequence=sequence, raw=raw, board_grams=grams,
                                 context_id=context['id'], context_t=now, context_lag=now-stamp,
                                 board_overload=abs(grams)>5120,
                                 native_command_generation=generation, baseline_valid=baseline_ok,
                                 baseline_raw=self.baseline['raw'] if baseline_ok else None,
                                 filtered_delta_counts=delta,
                                 filtered_grams=delta/self.cpg if delta is not None and self.cpg else None,
                                 creep_correction_g=creep,
                                 time_since_tare_s=(stamp - self.tare_t) if self.tare_t is not None else None,
                                 time_since_bed_warm_s=(stamp - self.bed_warm_t) if self.bed_warm_t is not None else None,
                                 bed_warm_source=self.bed_warm_source if self.bed_warm_t is not None else None,
                                 filtered_grams_creep_corrected=(delta/self.cpg - creep) if delta is not None and self.cpg and creep is not None else None,
                                 plastic_weight_g=plastic,
                                 filtered_grams_nozzle=(delta/self.cpg - (creep or 0.) - plastic) if delta is not None and self.cpg and plastic is not None else None,
                                 counts_per_gram=self.cpg or None,
                                 motion_at_receipt=motion_at_receipt, slicer_context=gate,
                                 acquisition_t=acquired, acquisition_uncertainty_s=acquired_uncertainty,
                                 motion_at_acquisition=motion,
                                 baseline_kind=self.baseline.get('kind') if baseline_ok else None,
                                 mesh_interpolation_at_receipt=interpolation,
                                 shaper_resolvable=bool(shaper_frequencies and filtered['nyquist_hz']
                                     and max(shaper_frequencies)<.4*(filtered['rate_hz'] or 0)),
                                 **filtered))
                self._step_observe(stamp, delta, delta / self.cpg if delta is not None and self.cpg else None,
                                   bool((gate or {}).get('eligible')))

    def _display_sensor(self, kind):
        sensor = DisplaySensor()
        self.displays[kind].append(sensor)
        return sensor

    def _display(self, stamp, raw, generation, nozzle=None):
        # grams since the last tare, from raw counts: the tare's own raw
        # reading when captured, else the first reading after the tare
        if not (self.displays['grams'] or self.displays['nozzle']):
            return
        if generation != self.display_generation:
            tz = self.tare_zero
            self.display_ref = tz['raw'] if tz is not None and tz.get('generation') == generation else raw
            self.display_generation = generation
        elif (self.tare_zero is not None and self.tare_zero.get('generation') == generation
              and self.display_ref != self.tare_zero['raw']):
            self.display_ref = self.tare_zero['raw']           # the tare reply arrived after the first reading
        value = (raw - self.display_ref) / self.cpg if self.cpg else float(raw - self.display_ref)
        try:
            print_time = self.printer.lookup_object('mcu').estimated_print_time(stamp)
        except Exception:
            print_time = stamp
        for sensor in self.displays['grams']:
            sensor.push(print_time, value)
        if not self.active:
            self._push_nozzle(print_time, 0.)      # the nozzle force only exists while recording

    def _push_nozzle(self, print_time, value):
        for sensor in self.displays['nozzle']:
            sensor.push(print_time, value if value is not None else 0.)

    DENSITIES = {'PLA': 1.24, 'PETG': 1.27, 'PET': 1.27, 'ABS': 1.04, 'ASA': 1.07, 'TPU': 1.21,
                 'PA': 1.14, 'PC': 1.20, 'HIPS': 1.04, 'PVA': 1.23}

    def _plastic_weight(self, motion):
        # grams of plastic fed onto the bed since the zero (retractions net out)
        zero_e = self.baseline.get('e') if self.baseline else None
        pos = (motion or {}).get('live_position')
        e = pos[3] if isinstance(pos, (list, tuple)) and len(pos) > 3 and finite(pos[3]) else None
        if zero_e is None or e is None:
            return None
        density = self.plastic_density
        if not density:
            material = str(self.recipe.get('material', 'PLA')).upper()
            density = next((d for k, d in self.DENSITIES.items() if material.startswith(k)), 1.24)
        diameter = float(self.recipe.get('filament', 1.75) or 1.75)
        return max(0., e - zero_e) * math.pi * (diameter / 2.) ** 2 * density / 1000.

    def _note_e(self, motion):
        pos = (motion or {}).get('live_position')
        if isinstance(pos, (list, tuple)) and len(pos) > 3 and finite(pos[3]):
            self.last_e = pos[3]

    # ---- 10.3.15: babystep report -------------------------------------
    def _steps_state(self):
        # created on first use: the report must never stand in the way of a label
        if getattr(self, 'steps_pending', None) is None:
            self.steps_pending, self.steps_done = [], []
            self.step_readings = collections.deque(maxlen=4000)
        for key, default in (('step_before_s', 30.), ('step_after_s', 30.), ('step_settle_s', 3.)):
            if not hasattr(self, key):
                setattr(self, key, default)

    def _step_begin(self, effect, from_z, to_z, dz, label):
        self._steps_state()
        # a new babystep ends the after-window of any step still collecting
        for st in self.steps_pending:
            st['after_end'] = min(st['after_end'], effect)
            st['interrupted'] = True
        # the before-window never reaches back across the previous babystep
        last = getattr(self, 'step_last_effect', None)
        before_start = effect - self.step_before_s
        if last is not None:
            before_start = max(before_start, last + self.step_settle_s)
        self.step_last_effect = effect
        self.steps_pending.append(dict(effect=effect, from_z=from_z, to_z=to_z, dz=dz, label=label,
                                       before_start=before_start, before_end=effect,
                                       after_start=effect + self.step_settle_s,
                                       after_end=effect + self.step_settle_s + self.step_after_s,
                                       interrupted=False))

    def _step_observe(self, stamp, counts, grams, eligible):
        self._steps_state()
        if eligible and counts is not None:
            self.step_readings.append((stamp, counts, grams))
        done = [st for st in self.steps_pending if stamp >= st['after_end']]
        for st in done:
            self.steps_pending.remove(st)
            self._step_finish(st)

    @classmethod
    def _block_se(cls, rows, idx, block_s=2.):
        blocks = {}
        for r in rows:
            blocks.setdefault(int((r[0] - rows[0][0]) // block_s), []).append(r[idx])
        meds = [cls._robust(v)[0] for v in blocks.values()]
        if len(meds) < 3:
            return None
        mean = sum(meds) / len(meds)
        sd = math.sqrt(sum((m - mean) ** 2 for m in meds) / (len(meds) - 1))
        return sd / math.sqrt(len(meds))

    @staticmethod
    def _robust(values):
        v = sorted(values); n = len(v)
        if not n:
            return None, None, 0
        med = v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.
        iqr = v[(3 * n) // 4] - v[n // 4] if n >= 4 else 0.
        return med, iqr / 1.349, n                    # spread as a standard deviation

    def _step_finish(self, st, at_end=False):
        before = [r for r in self.step_readings if st['before_start'] <= r[0] < st['before_end']]
        after = [r for r in self.step_readings if st['after_start'] <= r[0] < st['after_end']]
        out = dict(from_z=st['from_z'], to_z=st['to_z'], dz=st['dz'], label=st['label'], effect_t=st['effect'],
                   interrupted=st['interrupted'] or at_end, n_before=len(before), n_after=len(after),
                   before_s=round(st['before_end'] - st['before_start'], 2), after_s=round(max(0., st['after_end'] - st['after_start']), 2),
                   settle_s=self.step_settle_s)
        for key, idx in (('counts', 1), ('g', 2)):
            b = [r for r in before if r[idx] is not None]
            a = [r for r in after if r[idx] is not None]
            mb = self._robust([r[idx] for r in b])[0]; ma = self._robust([r[idx] for r in a])[0]
            out['before_' + key] = mb; out['after_' + key] = ma
            if len(b) >= 5 and len(a) >= 5:
                out['delta_' + key] = ma - mb
                # Neighbouring readings are strongly correlated (same line,
                # same drift): the uncertainty comes from 2 s block medians
                eb, ea = self._block_se(b, idx), self._block_se(a, idx)
                out['delta_' + key + '_se'] = (math.sqrt(eb ** 2 + ea ** 2)
                                               if eb is not None and ea is not None else None)
            else:
                out['delta_' + key] = out['delta_' + key + '_se'] = None
        out['enough_readings'] = out['delta_counts'] is not None
        if out.get('delta_g') is not None and st['dz']:
            out['g_per_0_01mm'] = out['delta_g'] / (abs(st['dz']) * 100.)
        self.steps_done.append(out)
        self._event('babystep_step', **out)
        if out.get('delta_g') is not None:
            self._respond('DEEP CALIBRATION: babystep %+.3f mm (%.3f -> %.3f, %s): force %+.1f g%s'
                          % (st['dz'], st['from_z'], st['to_z'], st['label'], out['delta_g'],
                             (' +- %.1f' % out['delta_g_se']) if out['delta_g_se'] is not None else ' (uncertainty: too short)'))

    def _steps_flush(self):
        self._steps_state()
        for st in list(self.steps_pending):
            self.steps_pending.remove(st)
            self._step_finish(st, at_end=True)
        done, self.steps_done = self.steps_done, []
        return done

    def _respond(self, msg):
        try:
            self.gcode.respond_info(msg)
        except Exception:
            pass

    # ---- 10.3.15: per-printer calibration and name ---------------------
    def _measure_raw(self, since, seconds):
        rows = [r for r in self.raw_history if r[0] >= since]
        if len(rows) < 8:
            raise ValueError('only %d load cell readings in %.0f s; at least 8 needed' % (len(rows), seconds))
        if len(set(r[2] for r in rows)) != 1:
            raise ValueError('the load cell was tared during the measurement; repeat it')
        raws = sorted(r[1] for r in rows); n = len(raws)
        iqr = raws[(3 * n) // 4] - raws[n // 4]
        if iqr > 300:
            raise ValueError('readings not steady (spread %d counts); keep the bed still and repeat' % iqr)
        return raws[n // 2], rows[0][2], n

    def _save_setting(self, option, value):
        cf = self.printer.lookup_object('configfile', None)
        if cf is not None:
            cf.set('deep_calibration', option, value)

    def cmd_COUNTS_PER_GRAM(self, gcmd):
        value = gcmd.get_float('VALUE', 0., minval=0.) or None
        step = gcmd.get('STEP', '').upper()
        if value is None and step not in ('EMPTY', 'WEIGHT'):
            gcmd.respond_info('DEEP CALIBRATION: counts_per_gram %s. Measure: DEEP_CALIBRATION_COUNTS_PER_GRAM STEP=EMPTY, '
                              'then with a known weight on the bed STEP=WEIGHT WEIGHT=<grams>; or set VALUE=<counts per gram>. '
                              'SAVE_CONFIG keeps it for this printer.' % (('%.4f' % self.cpg) if self.cpg else 'not set'))
            return
        if self.active:
            raise gcmd.error('DEEP CALIBRATION: not during a recording')
        if value is None:
            seconds = gcmd.get_float('SECONDS', 5., minval=2., maxval=60.)
            start = self.reactor.monotonic()
            self.reactor.pause(start + seconds)
            try:
                raw, generation, n = self._measure_raw(start, seconds)
            except ValueError as exc:
                raise gcmd.error('DEEP CALIBRATION: ' + str(exc))
            if step == 'EMPTY':
                self.weigh_empty = (raw, generation)
                gcmd.respond_info('DEEP CALIBRATION: empty bed %d counts (%d readings). Now place the weight and run '
                                  'DEEP_CALIBRATION_COUNTS_PER_GRAM STEP=WEIGHT WEIGHT=<grams>' % (raw, n))
                return
            weight = gcmd.get_float('WEIGHT', above=0.)
            if self.weigh_empty is None:
                raise gcmd.error('DEEP CALIBRATION: run STEP=EMPTY first')
            if self.weigh_empty[1] != generation:
                raise gcmd.error('DEEP CALIBRATION: the load cell was tared since STEP=EMPTY; repeat STEP=EMPTY')
            value = (raw - self.weigh_empty[0]) / weight
            gcmd.respond_info('DEEP CALIBRATION: %.0f g raised the reading by %d counts (%d readings)'
                              % (weight, raw - self.weigh_empty[0], n))
        if not 5. <= value <= 500.:
            raise gcmd.error('DEEP CALIBRATION: %.3f counts per gram is implausible (expected 5-500); check the weight and repeat' % value)
        self.cpg = value
        self._save_setting('counts_per_gram', '%.4f' % value)
        self.weigh_empty = None
        gcmd.respond_info('DEEP CALIBRATION: counts_per_gram %.4f for this printer. Run SAVE_CONFIG to keep it.' % value)

    def cmd_PRINTER_NAME(self, gcmd):
        name = gcmd.get('NAME', '')
        if not name:
            gcmd.respond_info('DEEP CALIBRATION: printer name %s' % (self.printer_name or '(not set; hostname %s)' % socket.gethostname()))
            return
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,40}', name):
            raise gcmd.error('DEEP CALIBRATION: use 1-40 letters, digits, _ . or -')
        self.printer_name = name
        self._save_setting('printer_name', name)
        gcmd.respond_info('DEEP CALIBRATION: printer name %s. Run SAVE_CONFIG to keep it.' % name)

    def _creep_fast(self, minutes):
        # settling after a tare (10.3.12: counted from the tare)
        return self.creep_recovery * (1. - math.exp(-max(0., minutes) / self.creep_tau))

    def _creep_slow(self, minutes):
        # drift while the printer warms up (counted from the bed's warm-up)
        minutes = max(0., minutes)
        return (self.creep_rate * self.creep_slow_tau * (1. - math.exp(-minutes / self.creep_slow_tau))
                if self.creep_slow_tau > 0 else self.creep_rate * minutes)

    def _creep_model(self, minutes):
        return self._creep_fast(minutes) + self._creep_slow(minutes)

    def _track_bed(self, bed, now):
        # When did the bed reach its temperature? Only known if the heating
        # was seen: a bed already hot when first seen (e.g. after a restart)
        # leaves it unknown, and then no creep correction is applied.
        try:
            target, temperature = float(bed.get('target') or 0.), float(bed.get('temperature'))
        except (TypeError, ValueError, AttributeError):
            return
        if target <= 0.:
            self.bed_target, self.bed_seen_cold, self.bed_warm_t = None, temperature < 40., None
            return
        if target != self.bed_target:
            if self.bed_target is not None or self.bed_warm_source != 'auto_trim_soak':
                self.bed_warm_t = None
            self.bed_target = target
            self.bed_seen_cold = temperature < target - 1.
        if temperature < target - 1.:
            if self.bed_warm_t is None:
                self.bed_seen_cold = True
        elif self.bed_warm_t is None and self.bed_seen_cold:
            self.bed_warm_t, self.bed_warm_source = now, 'observed'
            self._event('bed_warm', target=target, source='observed')

    AUTO_TRIM_SOAK = (re.compile(r'AUTO TRIM: bed heat soak \d+ s .*?, (\d+) s covered by .*?, waiting \d+ s'),
                      re.compile(r'AUTO TRIM: bed heat soak \d+ s .*? already covered: (\d+) s by '),
                      re.compile(r'AUTO TRIM: bed heat soak \d+ s .*? already covered by the (\d+) s nozzle clean'),
                      re.compile(r'AUTO TRIM: no bed heat soak \(bed hot for (\d+) s'))

    TARE_REPLY = re.compile(r'H1 > command H1 ok\. (-?\d+)')

    def _auto_trim_output(self, msg):
        # 10.3.12: the load cell's tare reply carries the board's raw reading
        # at the moment of the tare: the exact zero, no settling window needed
        try:
            if isinstance(msg, str) and 'H1 > command H1 ok' in msg:
                m = self.TARE_REPLY.search(msg)
                if m:
                    self.tare_zero = dict(raw=int(m.group(1)), t=self.reactor.monotonic(),
                                          generation=getattr(self.reader, '_command_id', None))
                return
        except Exception:
            logging.exception('deep_calibration: tare reply')
        # 10.3.11: when the bed's warm-up was not seen here (e.g. Klipper
        # restarted with a hot bed), Auto Trim's soak says how long the bed
        # has been hot (3.9.16 runs a full soak when it does not know either)
        try:
            if self.bed_warm_t is not None or not isinstance(msg, str) or 'AUTO TRIM' not in msg:
                return
            for pattern in self.AUTO_TRIM_SOAK:
                m = pattern.search(msg)
                if m:
                    now = self.reactor.monotonic()
                    self.bed_warm_t, self.bed_warm_source = now - float(m.group(1)), 'auto_trim_soak'
                    self._event('bed_warm', target=self.bed_target, source='auto_trim_soak', hot_for_s=float(m.group(1)))
                    return
        except Exception:
            logging.exception('deep_calibration: Auto Trim soak message')

    def _creep_since_zero(self, stamp):
        # The settling counts from the tare, the warm-up drift from when the
        # bed reached its temperature; each part applies when its moment is
        # known. The zero already holds the creep up to when it was taken, so
        # a reading's correction is creep(now) - creep(at the zero).
        if not (self.creep_recovery or self.creep_rate):
            return None
        zero_t = self.baseline.get('t') if self.baseline else None
        if zero_t is None or (self.tare_t is None and self.bed_warm_t is None):
            return None
        total = 0.
        if self.tare_t is not None and self.creep_recovery:
            total += (self._creep_fast((stamp - self.tare_t) / 60.)
                      - self._creep_fast((zero_t - self.tare_t) / 60.))
        if self.bed_warm_t is not None and self.creep_rate:
            total += (self._creep_slow((stamp - self.bed_warm_t) / 60.)
                      - self._creep_slow((zero_t - self.bed_warm_t) / 60.))
        return total

    def _acquisition(self, stamp, previous):
        # the board's conversion: after the previous reply, at most one board
        # period before this one (replies carry fresh conversions)
        lo = stamp - self.board_period if previous is None else max(previous, stamp - self.board_period)
        hi = max(lo, stamp - .002)
        return (lo + hi) / 2., (hi - lo) / 2.

    def _zero_observe(self, t, raw, grams, generation, motion):
        if motion is None:
            return
        if self.auto_zero_closed:
            return
        ev = motion.get('live_extruder_velocity')
        if self.active and finite(ev) and ev > .05:
            # extruding: the first layer touches; the zero window closes
            self._auto_zero(t, generation)
            return
        if finite(ev) and abs(ev) < .01 and abs(grams) <= 5120:
            self.zero_candidates.append((t, raw, generation))

    def _auto_zero(self, t, generation):
        self.auto_zero_closed = True
        if self.baseline is not None and self.baseline.get('generation') == generation:
            return                                    # a valid manual zero takes precedence
        tz = self.tare_zero
        if tz is not None and tz.get('generation') == generation and tz['t'] <= t:
            # 10.3.12: the board's own reading at the tare (no re-tare since)
            self.baseline = dict(t=tz['t'], raw=float(tz['raw']), generation=generation, kind='board_tare', e=self.last_e)
            self._event('baseline', baseline=self.baseline)
            return
        c = [x for x in self.zero_candidates if x[2] == generation and t - x[0] <= 20.]
        if len(c) < self.auto_zero_min_readings or c[-1][0] - c[0][0] < self.auto_zero_min_span:
            self._event('auto_zero_unavailable', reason='too_few_quiet_readings_after_tare', readings=len(c))
            return
        raws = sorted(x[1] for x in c)
        iqr = raws[3 * len(raws) // 4] - raws[len(raws) // 4]
        if iqr > self.auto_zero_max_iqr:
            self._event('auto_zero_unavailable', reason='unsteady', readings=len(c), iqr_counts=iqr)
            return
        self.baseline = dict(t=c[-1][0], raw=statistics.median(raws), generation=generation, e=self.last_e,
                             kind='auto_after_tare', readings=len(c), span_s=c[-1][0] - c[0][0], iqr_counts=iqr)
        self._event('baseline', baseline=self.baseline)

    def _flush_force_tail(self):
        if not self.active:return
        with self.lock:
            pending=list(self.pending);self.pending.clear()
        if not pending:return
        now=self.reactor.monotonic()
        context=self._context(now);self.context_id+=1;self.last_context=context
        self._batch_slicer(pending, context)
        self._write(dict(type='context',**context))
        self._drain_force(pending,now,context)

    def _batch_slicer(self, pending, context):
        try:
            # 10.3.6: the gate looks up each reading's motion at its estimated
            # measurement time; match motion at those times too (and at receipt)
            stamps, previous = [], self.last_receipt
            for entry in pending:
                acquired = self._acquisition(entry[1], previous)[0]
                previous = entry[1]
                stamps.extend((acquired, entry[1]))
            self.slicer.batch(stamps[-32:], context)
        except Exception:
            self.slicer.clear_motion()
            self.slicer.history_drops += 1
            logging.exception('deep_calibration: motion history attribution')

    def _recipe(self, gcmd, previous=None):
        data = dict(previous or {})
        for key, default, low, high in (('HEIGHT',.2,.04,1.),('WIDTH',.45,.1,2.),
                                      ('SPEED',40.,1.,600.),('FAN',0.,0.,100.),
                                      ('LAYER',1,1,100000),('FILAMENT',1.75,1.,3.)):
            value = gcmd.get_float(key, data.get(key.lower(),default), minval=low,maxval=high)
            if not finite(value): raise gcmd.error('DEEP CALIBRATION: '+key+' must be finite')
            if key=='LAYER' and value!=int(value): raise gcmd.error('DEEP CALIBRATION: LAYER must be an integer')
            data[key.lower()] = value
        material = str(gcmd.get('MATERIAL',data.get('material','PLA'))).strip()
        if not re.fullmatch(r'[A-Za-z0-9_.+-]{1,48}',material):
            raise gcmd.error('DEEP CALIBRATION: MATERIAL must be a short identifier')
        data['material'] = material
        return data

    def _first_layer_state(self, context):
        ps = context['print_stats']
        layer = (ps.get('info') or {}).get('current_layer')
        layer = int(layer) if isinstance(layer, (int, float)) and layer > 0 else None
        pos = context['gcode'].get('gcode_position') or [0., 0., 99., 0.]
        return ps.get('state'), layer, float(pos[2])

    def _auto(self, now, context):
        state, layer, z = self._first_layer_state(context)
        if self.armed is not None and not self.active:
            if state in ('complete', 'cancelled', 'error') or (state == 'standby' and self.armed['seen']):
                self.armed = None
                self.gcode.respond_info('DEEP CALIBRATION: print ended before its first layer, nothing recorded')
                return
            if state != 'printing':
                return
            self.armed['seen'] = True
            at = self._status('gcode_macro AUTO_TRIM', now)
            if at and not at.get('prepared', True):
                return
            height = self.armed['recipe']['height']
            if layer == 1 or (layer is None and 0. < z <= height + 0.1):
                params = dict(self.armed['params'])
                params.setdefault('RUN', self.armed['recipe']['material'] + '_firstlayer')
                params['LAYER'] = '1'
                line = 'DEEP_CALIBRATION_START ' + ' '.join('%s=%s' % kv for kv in sorted(params.items()))
                self.armed = None
                self.cmd_START(self.gcode.create_gcode_command('DEEP_CALIBRATION_START', line, params))
                self.auto_session = True
                self.manual_since_adjust = False
                self.z_above_since = None
                self.stop_at = None
                # The first layer starts when its first queued move runs
                self.first_layer_t = now + self._queue_lead(now)
                self.adjustment_since = self.first_layer_t
                self._event('first_layer_start', t_physical=self.first_layer_t, queue_lead=self.first_layer_t-now,
                            source='layer_number' if layer == 1 else 'nozzle_height')
            return
        if not (self.active and self.auto_session and (state == 'printing' or self.stop_at is not None)):
            return
        stop_layer = self.auto_stop_layer
        done = False
        if layer is not None:
            done = layer >= stop_layer
        else:
            # No layer numbers: the nozzle stays at the height of layer
            # auto_stop_layer for 3 s (a Z-hop does not)
            if z >= self.recipe['height'] * stop_layer - 0.01:
                if self.z_above_since is None:
                    self.z_above_since = now
                done = now - self.z_above_since >= 3.
            else:
                self.z_above_since = None
        if done and self.stop_at is None:
            # Layer 2 is announced while the end of layer 1 is still queued:
            # keep recording until it has printed
            self.stop_at = now + self._queue_lead(now)
            self._event('first_layer_end', t_physical=self.stop_at, queue_lead=self.stop_at-now,
                        source='layer_number' if layer is not None else 'nozzle_height')
        if self.stop_at is None or now < self.stop_at:
            return
        end = self.stop_at
        offset = (context['gcode'].get('homing_origin') or [0., 0., 0.])[2]
        if not self.manual_since_adjust:
            start = self.adjustment_since if self.adjustment_since is not None else self.started
            if self.first_layer_t is not None:
                start = max(start, self.first_layer_t)
            self._event('adjustment_label', label='GOOD', start_t=start, end_t=end,
                        from_z=offset, to_z=offset, delta_z=0., inferred=True,
                        source='held_through_first_layer', applies_to='preceding_interval',
                        physical_settle_time_unknown=True)
            self.gcode.respond_info('DEEP CALIBRATION: first layer done: Z %.3f, the offset you kept, labelled GOOD'
                                    % offset)
        self._end('first_layer_done')
        self.gcode.respond_info('DEEP CALIBRATION: recording stopped after the first layer; '
                                'the files finish writing in the background (DEEP_CALIBRATION_STATUS)')

    # ------------------------------------------------------------------
    # Knee search
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Knee search helpers
    # ------------------------------------------------------------------
    def _knee_offset(self, context):
        # Read live: a step moved since the last snapshot must not be missed
        live = self._status('gcode_move', self.reactor.monotonic()).get('homing_origin')
        if live:
            return float(live[2])
        return float((context['gcode'].get('homing_origin') or [0., 0., 0.])[2])

    def _knee_move(self, dz):
        dz = round(dz, 4)
        if abs(dz) < 1e-6:
            return
        self.knee['own_move'] = True
        self.gcode.run_script('SET_GCODE_OFFSET Z_ADJUST=%.4f MOVE=1' % dz)

    def _knee_next_window(self, now):
        k = self.knee
        begin = now + self._queue_lead(now) + (k['cfg']['up_settle'] if k['phase'] == 'up' else 1.5)
        k['window'] = [begin, begin + max(k['cfg']['hold_max'], k['cfg']['up_hold'] if k['phase'] == 'up' else 0.)]
        k['readings'] = []
        k['eligible_duration'] = 0.
        k['last_eligible_sample'] = None

    @staticmethod
    def _median(vals):
        v = sorted(vals); n = len(v)
        return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.

    @staticmethod
    def _hinge_fit(points, lo, hi, res=.0005):
        """Fit force = b for z >= zk, b + s*(zk - z) below it (s > 0).
        points: (z, g, weight). Returns (zk, b, s, sse) or None."""
        if len(points) < 3:
            return None
        best = None
        n = int(round((hi - lo) / res))
        for i in range(n + 1):
            zk = lo + i * res
            sw = swx = swy = swxx = swxy = 0.
            for z, g, w in points:
                x = max(0., zk - z)
                sw += w; swx += w * x; swy += w * g; swxx += w * x * x; swxy += w * x * g
            det = sw * swxx - swx * swx
            if det <= 1e-12:
                continue
            slope = (sw * swxy - swx * swy) / det
            if slope <= 0:
                continue
            b = (swy - slope * swx) / sw
            sse = sum(w * (g - b - slope * max(0., zk - z)) ** 2 for z, g, w in points)
            if best is None or sse < best[3] - 1e-12:
                best = (round(zk, 4), b, slope, sse)
        return best

    def _knee_noise(self, flat):
        """Step-to-step noise of the flat steps, robust to slow drift:
        consecutive differences, median absolute value, scaled to a standard
        deviation (1.4826 / sqrt(2))."""
        if len(flat) < 4:
            return None
        diffs = [abs(flat[i] - flat[i - 1]) for i in range(1, len(flat))]
        return 1.4826 * self._median(diffs) / 2 ** .5

    def _knee_key(self, material=None, flow=None, height=None, width=None, speed=None, filament=None):
        r = self.recipe or {}
        h = float(height if height is not None else r.get('height', .2))
        w = float(width if width is not None else r.get('width', .45))
        v = float(speed if speed is not None else r.get('speed', 40.))
        f = float(filament if filament is not None else r.get('filament', 1.75))
        if not all(finite(x) and x > 0 for x in (h, w, v, f)):
            raise ValueError('Knee recipe dimensions and speed must be finite and positive')
        q = h * w * v
        if not finite(q):
            raise ValueError('Knee nominal flow must be finite')
        if flow is not None and (not finite(flow) or abs(flow-q) > max(.001, q * .001)):
            raise ValueError('FLOW must match HEIGHT * WIDTH * SPEED (within 0.1 percent)')
        mat = str(material or r.get('material', 'PLA')).lower().replace('-', '_').replace(' ', '_')
        return '%s_h%.4f_w%.4f_s%.4f_f%.4f_q%.4f' % (mat, h, w, v, f, q)

    def _knee_margins(self):
        try:
            with open(self.knee_margin_file) as f:
                return json.load(f)
        except Exception:
            return {}

    def _knee_save_margins(self, data):
        tmp = self.knee_margin_file + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(data, f, indent=1, sort_keys=True)
        os.replace(tmp, self.knee_margin_file)

    # ------------------------------------------------------------------
    # Knee search
    # ------------------------------------------------------------------
    def _knee_begin(self, now, context):
        k = self.knee
        if self.slicer.enabled:
            gate = self.slicer.last_gate or {}
            if not gate.get('eligible') or not gate.get('fingerprint'):
                self.knee = None
                raise ValueError('Slicer context not ready for a steady first-layer model segment; recording continues')
            k['feature_fingerprint'] = gate['fingerprint']
            k['physics_sha256'] = gate['physics_sha256']
            k['live_conditions'] = gate['live']
        k['original'] = self._knee_offset(context)
        k['offset'] = round(k['original'] + k['cfg']['start'], 4)
        k['floor'] = round(k['offset'] - k['cfg']['travel'], 4)
        k['phase'] = 'down'
        k['steps'] = []
        k['candidate'] = None
        k['recipe_key'] = self._knee_key()
        k['key'] = k['recipe_key'] + ('_ctx' + k['feature_fingerprint'] if self.slicer.enabled else '')
        k['motion_factors'] = [context['gcode'].get('speed_factor'), context['gcode'].get('extrude_factor')]
        if k.get('margin_fixed') is None:
            m = self._knee_margins().get(k['key'])
            if m is None and self.knee_require_margin:
                self.knee = None
                raise ValueError('Uncalibrated flow recipe: specify MARGIN explicitly or set DEEP_CALIBRATION_KNEE_MARGIN MATERIAL=... HEIGHT=... WIDTH=... SPEED=... MARGIN=...; no universal margin is established')
            k['margin'] = float(m['margin']) if m else k['cfg']['margin']
            k['margin_src'] = ('learned from %d print%s' % (m['n'], '' if m['n'] == 1 else 's')) if m else 'default'
        else:
            k['margin'] = k['margin_fixed']; k['margin_src'] = 'set on the command'
        if not finite(k['margin']) or not 0 <= k['margin'] <= .3:
            self.knee = None
            raise ValueError('Knee margin must be finite and in 0..0.3 mm')
        self._knee_move(k['cfg']['start'])
        self._knee_next_window(now)
        self._event('knee_start', original=k['original'], start=k['offset'], floor=k['floor'], cfg=k['cfg'],
                    key=k['key'], margin=k['margin'], margin_source=k['margin_src'])
        self.gcode.respond_info('DEEP CALIBRATION: knee search started at Z %.3f (%.3f above Z %.3f), stepping down %.3f mm; margin %.3f (%s)'
                                % (k['offset'], k['cfg']['start'], k['original'], k['cfg']['step'], k['margin'], k['margin_src']))

    def _knee_stop(self, now, context, reason, restore=False, target=None, knee=None, extra=None):
        k = self.knee
        if k is None:
            return
        current = self._knee_offset(context)
        if target is not None:
            self._knee_move(target - current)
        elif restore and k.get('original') is not None:
            self._knee_move(k['original'] - current)
        k['phase'] = 'done'
        result = dict(reason=reason, accepted=target is not None and reason == 'knee', knee=knee, target=target, original=k.get('original'), steps=k.get('steps', []),
                      key=k.get('key'), margin=k.get('margin'), margin_source=k.get('margin_src'))
        result.update(extra or {})
        self._event('knee_result', **result)
        if target is not None and reason == 'knee':
            self.knee_last = dict(knee=knee, target=target, margin=k['margin'], key=k['key'],
                                  fixed=k.get('margin_fixed') is not None, user_adjusted=False,
                                  feature_fingerprint=k.get('feature_fingerprint'),
                                  physics_sha256=k.get('physics_sha256'), live_conditions=k.get('live_conditions'))
            rep = (extra or {}).get('repeatability')
            self.gcode.respond_info('DEEP CALIBRATION: knee found at Z %.4f%s: the nozzle starts pressing the line there. '
                                    'Offset set to Z %.4f (knee + %.3f, %s); Auto Trim learns it when layer 3 starts.'
                                    % (knee, (' (down %.4f, up %.4f, repeatability %.4f mm)' % (extra['knee_down'], extra['knee_up'], rep)) if rep is not None else '',
                                       target, k['margin'], k['margin_src']))
            if rep is not None and rep > 2 * k['cfg']['step']:
                self.gcode.respond_info('DEEP CALIBRATION: !! the knee going down and going up differ by %.4f mm: this result is less certain. Check the first layer.' % rep)
        else:
            self.knee_last = None
            self.gcode.respond_info('DEEP CALIBRATION: knee search stopped (%s)%s' % (
                reason, ', offset back to Z %.3f' % k['original'] if restore and k.get('original') is not None else ''))
        self.knee = None

    def _knee_measure(self, now):
        """The current step's median force in grams once it is precise enough:
        at least HOLD seconds, then until its standard error is within knee_se_g
        or HOLD_MAX is reached. Returns (g, n, se), 'wait', or 'skip'."""
        k = self.knee
        w0 = k['window'][0]
        vals = k['readings']; n = len(vals)
        elapsed = now - w0
        hold = k['cfg']['hold']
        if k['phase'] == 'up':
            hold = max(hold, k['cfg']['up_hold'])
        elif self.poll_saved is not None and elapsed > 0 and n / elapsed >= 5.:
            # Fast polling: the minimum step is the time for about 20
            # readings (2 s at 10/s, 3.3 s at 6/s), never below knee_fast_hold;
            # the precision check below still decides when the step is done
            hold = min(hold, max(k['cfg']['fast_hold'], 20. / (n / elapsed)))
        hold_max = max(k['cfg']['hold_max'], hold)
        if self.slicer.enabled and k.get('eligible_duration', 0.) < hold:
            return 'skip' if now >= w0 + hold_max else 'wait'
        if now < w0 + hold:
            return 'wait'
        cpg = self.cpg or 43.
        if n >= k['cfg']['min_readings']:
            med = self._median(vals)
            sd = statistics.pstdev(vals) / cpg
            se = 1.2533 * sd / n ** .5
            if se <= k['cfg']['se'] or now >= w0 + hold_max:
                if k.get('ref') is None:
                    k['ref'] = med
                return ((med - k['ref']) / cpg, n, se)
            return 'wait'
        return 'skip' if now >= w0 + hold_max else 'wait'

    def _knee_tick(self, now, context):
        k = self.knee
        state, layer, z = self._first_layer_state(context)
        if k['phase'] == 'wait':
            if layer is not None and layer >= 2:
                return self._knee_stop(now, context, 'first layer ended before eligible slicer context')
            if self.slicer.enabled and not (self.slicer.last_gate or {}).get('eligible'):
                if state in ('complete', 'cancelled', 'error'):
                    return self._knee_stop(now, context, 'print ended before eligible slicer context')
                return
            if self.active and self.auto_session and self.first_layer_t is not None and now >= self.first_layer_t + 3.:
                self._knee_begin(now, context)
            elif state in ('complete', 'cancelled', 'error'):
                self._knee_stop(now, context, 'print ended before the first layer')
            return
        if k['phase'] not in ('down', 'up'):
            return
        if not self.active:
            return self._knee_stop(now, context, 'recording stopped', restore=True)
        if state != 'printing':
            return self._knee_stop(now, context, 'print not running', restore=True)
        if layer is not None and layer >= 2:
            return self._knee_stop(now, context, 'the first layer ended before a knee was found', restore=True)
        factors = [context['gcode'].get('speed_factor'), context['gcode'].get('extrude_factor')]
        if self._knee_key() != k.get('recipe_key', k['key']) or factors != k['motion_factors']:
            return self._knee_stop(now, context, 'recipe or speed/extrusion override changed', restore=True)
        if self.slicer.enabled:
            gate = self.slicer.last_gate or {}
            live = gate.get('live')
            if live and live != k.get('live_conditions'):
                return self._knee_stop(now, context, 'live thermal/fan/PA/mesh conditions changed', restore=True)
            if gate.get('eligible') and gate.get('fingerprint') != k.get('feature_fingerprint'):
                return self._knee_stop(now, context, 'extrusion role/geometry/flow changed', restore=True)
            blocked = k.get('gate_blocked_since')
            if blocked is not None:
                if now - blocked > max(30., k['cfg']['hold_max']):
                    return self._knee_stop(now, context, 'no continuous eligible extrusion: ' + ','.join(k.get('gate_reasons', [])), restore=True)
                return
        m = self._knee_measure(now)
        if m == 'wait':
            return
        if m == 'skip':
            if self.slicer.enabled:
                return self._knee_stop(now, context, 'insufficient steady extrusion in measurement window', restore=True)
            self._event('knee_step', offset=k['offset'], direction=k['phase'], readings=len(k['readings']), skipped=True)
            return self._knee_advance(now, context)
        g, n, se = m
        flat = [st['g'] for st in k['steps'] if st['direction'] == 'down' and st.get('flat')]
        base = self._median(flat[-3:]) if flat else g
        noise = self._knee_noise(flat)
        rise = max(k['cfg']['rise_min'], k['cfg']['noise_k'] * noise) if noise is not None else k['cfg']['rise']
        k['rise_now'] = rise
        step = dict(offset=k['offset'], direction=k['phase'], g=round(g, 2), se=round(se, 2), base=round(base, 2),
                    rise=round(rise, 2), noise=None if noise is None else round(noise, 2), readings=n)
        k['steps'].append(step)
        if k['phase'] == 'up':
            return self._knee_up_step(now, context, step, base, rise)
        cand = k['candidate']
        if flat and g - base >= k['cfg']['max_force']:
            step['candidate'] = False
            self._event('knee_step', **step)
            knee = cand['offset'] if cand else k['offset']
            return self._knee_stop(now, context, 'force limit', target=round(knee + k['margin'], 4), knee=knee)
        if cand is not None:
            if g >= cand['g'] + rise / 2.:
                step['confirms'] = True
                self._event('knee_step', **step)
                return self._knee_found_down(now, context, cand)
            cand['flat'] = True                  # not confirmed: noise, keep going
            k['candidate'] = None
        if len(flat) >= 2 and g - base >= rise:
            step['candidate'] = True
            k['candidate'] = step
        else:
            step['flat'] = True
        self._event('knee_step', **step)
        self.gcode.respond_info('DEEP CALIBRATION: knee search Z %.3f: %.1f g (recent level %.1f g, rise needed %.1f g, +/-%.1f g, %d readings)'
                                % (k['offset'], g, base, rise, se, n))
        self._knee_advance(now, context)

    def _knee_points(self, steps):
        return [(st['offset'], st['g'], 1. / max(st.get('se') or 1., .5) ** 2) for st in steps]

    def _knee_fit(self, steps, cand_offset):
        k = self.knee; stp = k['cfg']['step']
        # The rise can start up to two steps above the first step that passed
        # the threshold (a gentle rise, or a threshold raised by noise)
        lo = cand_offset - .5 * stp; hi = cand_offset + 2.5 * stp
        fit = self._hinge_fit(self._knee_points(steps), lo, hi)
        return fit

    def _knee_found_down(self, now, context, cand):
        k = self.knee
        down = [st for st in k['steps'] if st['direction'] == 'down']
        fit = self._knee_fit(down, cand['offset'])
        k['knee_threshold'] = cand['offset']
        k['knee_down'] = fit[0] if fit else cand['offset']
        if not k['cfg']['confirm']:
            knee = k['knee_down']
            return self._knee_stop(now, context, 'knee', target=round(knee + k['margin'], 4), knee=knee,
                                   extra=dict(knee_threshold=cand['offset'], knee_down=k['knee_down'], fitted=fit is not None))
        # Confirm from the other side: step back up until the force is flat again
        k['phase'] = 'up'; k['up_flat'] = 0
        self.gcode.respond_info('DEEP CALIBRATION: knee going down at Z %.4f; stepping back up to confirm it' % k['knee_down'])
        k['offset'] = round(k['offset'] + k['cfg']['step'], 4)
        self._knee_move(k['cfg']['step'])
        self._knee_next_window(now)

    def _knee_up_step(self, now, context, step, base, rise):
        k = self.knee
        flat_now = step['g'] - base < rise / 2.
        step['flat'] = flat_now
        self._event('knee_step', **step)
        self.gcode.respond_info('DEEP CALIBRATION: knee check going up Z %.3f: %.1f g (%s)' % (k['offset'], step['g'], 'flat' if flat_now else 'still pressing'))
        k['up_flat'] = k['up_flat'] + 1 if flat_now else 0
        if k['up_flat'] < 2 and k['offset'] < k['knee_threshold'] + 4 * k['cfg']['step']:
            k['offset'] = round(k['offset'] + k['cfg']['step'], 4)
            self._knee_move(k['cfg']['step'])
            self._knee_next_window(now)
            return
        down_flat = [st for st in k['steps'] if st['direction'] == 'down' and st.get('flat')]
        rising_down = [st for st in k['steps'] if st['direction'] == 'down' and not st.get('flat')]
        ups = [st for st in k['steps'] if st['direction'] == 'up']
        # The deepest step, where the search turned, is the start of the way
        # up: with it the upward fit has at least two pressing points
        turn = [min(rising_down, key=lambda st: st['offset'])] if rising_down else []
        fit_up = self._knee_fit(down_flat + turn + ups, k['knee_threshold'])
        knee_up = fit_up[0] if fit_up else None
        # Ascending data may be contaminated by pressure/path history.
        # Report its disagreement; do not move the descending estimate.
        knee = k['knee_down']
        rep = round(abs(knee_up - k['knee_down']), 4) if knee_up is not None else None
        return self._knee_stop(now, context, 'knee', target=round(knee + k['margin'], 4), knee=knee,
                               extra=dict(knee_threshold=k['knee_threshold'], knee_down=k['knee_down'],
                                          knee_up=knee_up, repeatability=rep, fitted=True, estimate_source='descending_only'))

    def _knee_advance(self, now, context):
        k = self.knee
        if k['phase'] == 'up':
            k['offset'] = round(k['offset'] + k['cfg']['step'], 4)
            self._knee_move(k['cfg']['step'])
            self._knee_next_window(now)
            return
        nxt = round(k['offset'] - k['cfg']['step'], 4)
        if nxt < k['floor'] - 1e-9:
            return self._knee_stop(now, context, 'no knee within %.2f mm' % k['cfg']['travel'], restore=True)
        k['offset'] = nxt
        self._knee_move(-k['cfg']['step'])
        self._knee_next_window(now)

    def _knee_learn(self):
        """Learn the margin above the knee from the offset kept to the end of
        the first layer, when you babystepped after a knee search."""
        last = self.knee_last
        if last is None or last.get('fixed') or not last.get('user_adjusted'):
            return
        kept = float(self._status('gcode_move', self.reactor.monotonic()).get('homing_origin', [0, 0, 0])[2])
        obs = kept - last['knee']
        if not finite(obs) or not 0 <= obs <= .3:
            self._event('knee_margin_rejected', observed=obs)
            return
        if self.slicer.enabled:
            gate = self.slicer.last_gate or {}
            eligible = self.slicer.last_eligible or {}
            if (gate.get('physics_sha256') != last.get('physics_sha256')
                    or gate.get('live') != last.get('live_conditions')
                    or eligible.get('fingerprint') != last.get('feature_fingerprint')
                    or self.reactor.monotonic() - eligible.get('t', -1000.) > 10.):
                self._event('knee_margin_rejected', reason='slicer settings identity changed')
                return
        data = self._knee_margins()
        old = data.get(last['key'], {'margin': last['margin'], 'n': 0})
        rate = self.knee_cfg['learn_rate']
        new = round(min(max(old['margin'] + rate * (obs - old['margin']), 0.), .3), 4)
        data[last['key']] = {'margin': new, 'n': int(old['n']) + 1, 'last_observed': round(obs, 4),
                             'feature_fingerprint': last.get('feature_fingerprint'),
                             'physics_sha256': last.get('physics_sha256')}
        self._knee_save_margins(data)
        self._event('knee_margin_learned', key=last['key'], observed=round(obs, 4), old=old['margin'], new=new, n=data[last['key']]['n'])
        self.gcode.respond_info('DEEP CALIBRATION: knee margin for %s learned: you kept Z %.4f, %.4f above the knee; margin %.4f -> %.4f'
                                % (last['key'].replace('_', ' ').upper(), kept, obs, old['margin'], new))

    cmd_KNEE_help = 'Knee search (explicit/learned flow margin required): lower the nozzle during the first layer until the load cell shows the nozzle pressing, then back off by a margin. ARM=1 waits for the first layer of an armed recording'
    def cmd_KNEE(self, gcmd):
        if self.knee is not None:
            raise gcmd.error('DEEP CALIBRATION: a knee search is already running (DEEP_CALIBRATION_KNEE_ABORT)')
        cfg = dict(self.knee_cfg)
        for key, name in (('start', 'START'), ('step', 'STEP'), ('hold', 'HOLD'), ('hold_max', 'HOLD_MAX'), ('se', 'SE'),
                          ('rise', 'RISE'), ('rise_min', 'RISE_MIN'), ('noise_k', 'NOISE_K'),
                          ('max_force', 'MAX_FORCE'), ('travel', 'TRAVEL')):
            cfg[key] = gcmd.get_float(name, cfg[key], minval=0.)
        cfg['confirm'] = bool(gcmd.get_int('CONFIRM', 1 if cfg['confirm'] else 0))
        if not all(finite(v) for key, v in cfg.items() if key != 'confirm'):
            raise gcmd.error('Knee settings must be finite')
        margin = gcmd.get('MARGIN', None)
        if margin is not None:
            margin = float(margin)
            if not finite(margin) or not 0 <= margin <= .3:
                raise gcmd.error('MARGIN must be finite and in 0..0.3 mm')
        if not (0 < cfg['step'] <= .05 and cfg['hold'] >= 2 and cfg['hold_max'] >= cfg['hold'] and cfg['travel'] >= cfg['step']):
            raise gcmd.error('DEEP CALIBRATION: STEP 0 to 0.05 mm, HOLD at least 2 s, HOLD_MAX at least HOLD, TRAVEL at least one STEP')
        self.knee = dict(cfg=cfg, phase='wait', own_move=False, readings=[], window=[0., 0.], ref=None,
                         margin_fixed=None if margin is None else float(margin))
        self.knee_last = None
        if gcmd.get_int('ARM', 0):
            if not self.auto_capture:
                self.knee = None
                raise gcmd.error('DEEP CALIBRATION: ARM=1 needs auto_capture and DEEP_CALIBRATION_ARM')
            gcmd.respond_info('DEEP CALIBRATION: knee search armed: it starts 3 s into the first layer of this print')
            return
        now = self.reactor.monotonic(); context = self.last_context or self._context(now)
        state, layer, z = self._first_layer_state(context)
        if not self.active or state != 'printing' or (layer is not None and layer != 1):
            self.knee = None
            raise gcmd.error('DEEP CALIBRATION: the knee search runs during the first layer of a recording (or use ARM=1 on the start G-code)')
        self._knee_begin(now, context)

    cmd_KNEE_ABORT_help = 'Stop a running knee search and put the offset back'
    def cmd_KNEE_ABORT(self, gcmd):
        if self.knee is None:
            gcmd.respond_info('DEEP CALIBRATION: no knee search running'); return
        now = self.reactor.monotonic()
        self._knee_stop(now, self.last_context or self._context(now), 'stopped by you', restore=True)

    cmd_KNEE_MARGIN_help = 'Show the learned knee margins; MATERIAL= HEIGHT= WIDTH= SPEED= [FILAMENT=] with MARGIN=, ADJUST= or RESET=1 changes one'
    def cmd_KNEE_MARGIN(self, gcmd):
        data = self._knee_margins()
        mat = gcmd.get('MATERIAL', None)
        if mat is None:
            if not data:
                gcmd.respond_info('DEEP CALIBRATION: no learned knee margins yet (default %.3f)' % self.knee_cfg['margin']); return
            lines = ['%s: %.4f (%d print%s)' % (k.replace('_', ' ').upper(), v['margin'], v['n'], '' if v['n'] == 1 else 's') for k, v in sorted(data.items())]
            gcmd.respond_info('DEEP CALIBRATION: knee margins: ' + '; '.join(lines)); return
        if any(gcmd.get(name, None) is None for name in ('HEIGHT', 'WIDTH', 'SPEED')):
            raise gcmd.error('Use MATERIAL=... HEIGHT=... WIDTH=... SPEED=... [FILAMENT=1.75] [FLOW=...]; flow-only/height-only margins are legacy')
        try:
            key = self._knee_key(mat,
                None if gcmd.get('FLOW', None) is None else gcmd.get_float('FLOW'),
                gcmd.get_float('HEIGHT'), gcmd.get_float('WIDTH'), gcmd.get_float('SPEED'),
                gcmd.get_float('FILAMENT', 1.75))
        except ValueError as exc:
            raise gcmd.error(str(exc))
        if self.slicer.enabled:
            fingerprint = gcmd.get('FINGERPRINT', None)
            gate = self.slicer.last_gate or {}
            if fingerprint is None and gate.get('eligible'):
                fingerprint = gate.get('fingerprint')
            if not isinstance(fingerprint, str) or not re.fullmatch('[a-f0-9]{64}', fingerprint):
                raise gcmd.error('Use FINGERPRINT=<recorded segment fingerprint> or seed during an eligible recording; legacy unscoped margins are preserved')
            key += '_ctx' + fingerprint
        old = data.get(key, {'margin': self.knee_cfg['margin'], 'n': 0})
        if gcmd.get_int('RESET', 0):
            data.pop(key, None); self._knee_save_margins(data)
            gcmd.respond_info('DEEP CALIBRATION: knee margin for %s reset to the default %.3f' % (key.replace('_', ' ').upper(), self.knee_cfg['margin'])); return
        if gcmd.get('MARGIN', None) is not None:
            new = gcmd.get_float('MARGIN', minval=0., maxval=.3)
        elif gcmd.get('ADJUST', None) is not None:
            new = min(max(old['margin'] + gcmd.get_float('ADJUST'), 0.), .3)
        else:
            gcmd.respond_info('DEEP CALIBRATION: knee margin for %s: %.4f (%d print%s)' % (key.replace('_', ' ').upper(), old['margin'], old['n'], '' if old['n'] == 1 else 's')); return
        data[key] = {'margin': round(new, 4), 'n': int(old['n']), 'set_by_hand': True}
        self._knee_save_margins(data)
        gcmd.respond_info('DEEP CALIBRATION: knee margin for %s set to %.4f' % (key.replace('_', ' ').upper(), new))

    def cmd_ARM(self, gcmd):
        if not self.auto_capture:
            raise gcmd.error('DEEP CALIBRATION: auto_capture is off in [deep_calibration]')
        if self.active:
            raise gcmd.error('DEEP CALIBRATION: recording already active')
        recipe = self._recipe(gcmd)
        params = {k: v for k, v in gcmd.get_command_parameters().items()
                  if k in ('RUN', 'MATERIAL', 'HEIGHT', 'WIDTH', 'SPEED', 'FAN', 'FILAMENT', 'ACCEL', 'ADC', 'MAX')}
        params['MATERIAL'] = recipe['material']
        if 'RUN' in params and not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', str(params['RUN'])):
            raise gcmd.error('DEEP CALIBRATION: invalid RUN identifier')
        if self.slicer.start_policy == 'arm':
            self.slicer.request()
        self.armed = dict(params=params, recipe=recipe, seen=False)
        gcmd.respond_info('DEEP CALIBRATION: armed for this print (%s, first layer %.2f mm): recording starts with '
                          'the first layer, babysteps label the offsets, and it stops when layer %d starts'
                          % (recipe['material'], recipe['height'], self.auto_stop_layer))

    def cmd_DISARM(self, gcmd):
        self.armed = None
        gcmd.respond_info('DEEP CALIBRATION: not armed')

    def cmd_START(self, gcmd):
        if self.active or (self.writer and self.writer.thread.is_alive()):
            raise gcmd.error('DEEP CALIBRATION: recording active or previous writer still finishing')
        calibration = self.printer.lookup_object('gcode_macro DEEP_CALIBRATION_SOAK_CALIBRATE',None)
        if calibration is not None and calibration.get_status(self.reactor.monotonic()).get('running',False):
            raise gcmd.error('DEEP CALIBRATION: finish or abort soak calibration before starting capture')
        if self.reader is None:
            raise gcmd.error('DEEP CALIBRATION: native AD5X raw reader not found')
        if self.printer.lookup_object(self.part_fan, None) is None:
            raise gcmd.error('DEEP CALIBRATION: configured part_fan object not found: '+self.part_fan)
        now = self.reactor.monotonic()
        if self.last_sample is None or now-self.last_sample['t']>1.5:
            raise gcmd.error('DEEP CALIBRATION: fresh native load-cell samples unavailable')
        seconds = gcmd.get_float('MAX',3600.,minval=30.,maxval=21600.)
        if not finite(seconds): raise gcmd.error('DEEP CALIBRATION: MAX must be finite')
        run = str(gcmd.get('RUN','capture'))
        # 10.3.4: POLL_PAUSE= for this recording only (e.g. 0 for about 10
        # readings per second in idle tests); prints keep poll_pause
        getp = getattr(gcmd, 'get_command_parameters', None)
        raw_pause = (getp() if callable(getp) else getattr(gcmd, 'params', {}) or {}).get('POLL_PAUSE')
        self.run_poll_pause = None
        if raw_pause is not None:
            try:
                self.run_poll_pause = float(raw_pause)
            except ValueError:
                self.run_poll_pause = -1.
            if not finite(self.run_poll_pause) or not 0. <= self.run_poll_pause <= 1.:
                self.run_poll_pause = None
                raise gcmd.error('DEEP CALIBRATION: POLL_PAUSE must be 0 to 1 s')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',run):
            raise gcmd.error('DEEP CALIBRATION: invalid RUN identifier')
        recipe = self._recipe(gcmd)
        sensor_settings = self.sensors.configure(gcmd)
        try:
            os.makedirs(self.directory, exist_ok=True)
            identity = os.path.join(self.directory, '.printer_id')
            try:
                with open(identity, 'x') as stream:
                    stream.write(uuid.uuid4().hex+'\n')
            except FileExistsError:
                pass
            with open(identity) as stream:
                printer_id = stream.read().strip()
        except OSError as exc:
            raise gcmd.error('DEEP CALIBRATION: cannot access log directory: '+str(exc))
        if not re.fullmatch(r'[a-f0-9]{32}',printer_id):
            raise gcmd.error('DEEP CALIBRATION: invalid data-directory .printer_id; preserve it and repair before recording')
        name = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+run+'_'+uuid.uuid4().hex[:8]+'.jsonl'
        try:
            self.writer = JsonWriter(os.path.join(self.directory,name), self.max_bytes,
                                     reserve_bytes=self.sensors.reserve_bytes)
        except OSError as exc:
            raise gcmd.error('DEEP CALIBRATION: cannot open log: '+str(exc))
        if self.slicer._requested_for_current_file():
            self.slicer.request()
        self.load_guard.reset()
        self.slicer.start_recording()
        self.slicer.reset_gate()
        self.slicer.emitted_hash = None
        self.recipe, self.label = recipe, 'UNLABELLED'
        self.adjustment_since = now
        self.started, self.deadline = now, now+seconds
        self.seen_printing = False
        self.session_dropped = self.dropped
        self.auto_zero_closed = False
        # 10.3.15: a fresh babystep report and warnings for each recording
        self.steps_pending, self.steps_done = [], []
        self.step_readings = collections.deque(maxlen=4000)
        self.step_last_effect = None
        self.poll_warned = self.calibration_warned = False
        self.active = True
        self.last_signature = None
        self.signal.reset()
        config = self.settings
        bm = self.printer.lookup_object('bed_mesh',None)
        self._write(dict(type='session',schema=1,version=VERSION,t=now,run=run,
                         printer_id=printer_id, printer_name=self.printer_name, hostname=socket.gethostname(),
                         slicer_context=self.slicer.status(),
                         utc=time.time(),recipe=recipe,source=self.source,
                         baseline=self.baseline,counts_per_gram=self.cpg or None,
                         configured_probe=config.get('probe'),
                         bed_mesh=bm.get_status(now) if bm else None,
                         shaper=self._shaper(), filter_tau=self.tau,
                         context_interval=self.interval,
                         load_guard=self.load_guard.status(),
                         sensor_capture=sensor_settings,
                         limitations=['native reply rate limits bandwidth','receipt clock is not ADC clock',
                                      'live motion is requested motion, not encoder feedback',
                                      'queued offset/layer markers may lead physical execution',
                                      'no automatic offset or flow control']))
        try:
            self.sensors.start(self.writer.path[:-6])
        except Exception as exc:
            self._event('sensor_start_error',error=str(exc))
            self._end('sensor_start_error')
            raise gcmd.error('DEEP CALIBRATION: continuous sensor startup failed: '+str(exc))
        self._poll_begin()
        gcmd.respond_info('DEEP CALIBRATION: live recording started: '+self.writer.path+
                          '. MARK labels/SET record metadata; they do not move or change printing.')

    def _end(self, reason, flush=True):
        if not self.active or self.ending:return
        self.ending=True
        self.run_poll_pause=None         # POLL_PAUSE= applies to its own recording only
        try:
            with self.lock:
                unwritten_tail = len(self.pending) if not flush else 0
            try:
                if flush:self._flush_force_tail()
            except Exception as exc:
                reason='capture_end_error';self._event('capture_error',error=str(exc))
            self.sensors.stop()
            try:
                if flush:self._flush_force_tail()
            except Exception as exc:
                reason='capture_end_error';self._event('capture_error',error=str(exc))
            self.auto_session = False
            self.stop_at = None
            self.first_layer_t = None
            if reason == 'first_layer_done':
                try:
                    self._knee_learn()
                except Exception:
                    logging.exception('deep_calibration: knee margin learning')
            self.knee_last = None
            if self.active:
                try:
                    steps = self._steps_flush()
                except Exception:
                    logging.exception('deep_calibration: babystep report at the end')
                    steps = None
                self._event('session_end',reason=reason,raw_dropped=self.dropped-self.session_dropped,
                            sensor_capture=self.sensors.status(), load_guard=self.load_guard.status(),
                            slicer_matching=self.slicer.match_status(),
                            unwritten_force_tail=unwritten_tail, babystep_steps=steps)
                self.active=False
                self.writer.close()
        finally:
            self.slicer.clear_motion()
            self._poll_restore()
            self.ending=False

    def cmd_STOP(self, gcmd):
        self._end('user_stop')
        gcmd.respond_info('DEEP CALIBRATION: stopped; writer drains asynchronously. Use STATUS before downloading.')

    def cmd_MARK(self, gcmd):
        if not self.active: raise gcmd.error('DEEP CALIBRATION: start recording first')
        label = str(gcmd.get('LABEL','UNLABELLED')).upper()
        if label not in ('UNLABELLED','TOO_HIGH','TOO_LOW','GOOD','TRAVEL','TRANSITION'):
            raise gcmd.error('DEEP CALIBRATION: LABEL is UNLABELLED, TOO_HIGH, TOO_LOW, GOOD, TRAVEL or TRANSITION')
        self.label = label
        self.adjustment_since = self.reactor.monotonic()
        self.manual_since_adjust = True
        self._event('label',label=label,note=str(gcmd.get('NOTE',''))[:256],
                    offset=self._status('gcode_move',self.reactor.monotonic()).get('homing_origin'))
        gcmd.respond_info('DEEP CALIBRATION: label='+label+'; allow the queue and force filter to settle before judging it')

    def cmd_SET(self, gcmd):
        if not self.active: raise gcmd.error('DEEP CALIBRATION: start recording first')
        if self.knee is not None:
            raise gcmd.error('Abort the knee search before changing its recipe')
        self.recipe = self._recipe(gcmd,self.recipe)
        self.knee_last = None
        self._event('recipe',recipe=self.recipe)
        gcmd.respond_info('DEEP CALIBRATION: metadata updated; printer speed/fan/extrusion were not changed')

    def cmd_ZERO(self, gcmd):
        now = self.reactor.monotonic()
        motion = self._status('motion_report',now)
        if (self._status('print_stats',now).get('state') in ('printing','paused')
                or not finite(motion.get('live_velocity')) or abs(motion['live_velocity'])>=.05
                or not finite(motion.get('live_extruder_velocity')) or abs(motion['live_extruder_velocity'])>=.01):
            raise gcmd.error('DEEP CALIBRATION: ZERO requires idle, stationary, non-extruding conditions with nozzle clear')
        samples = [s for s in self.history if now-5.<=s[0]<=now]
        if (len(samples)<10 or now-samples[-1][0]>1.5 or samples[-1][0]-samples[0][0]<2.
                or not all(s[3] for s in samples) or len(set(s[2] for s in samples))!=1):
            raise gcmd.error('DEEP CALIBRATION: need at least ten fresh, quiet samples over two seconds')
        self.baseline = dict(t=now,raw=statistics.median(s[1] for s in samples),
                             generation=samples[-1][2],kind='software_idle_reference_not_board_tare',e=self.last_e)
        if self.active: self._event('baseline',baseline=self.baseline)
        gcmd.respond_info('DEEP CALIBRATION: software reference recorded; no H1/tare sent. Native special commands invalidate it conservatively.')

    def _auto_status(self):
        return dict(knee=None if self.knee is None else dict(phase=self.knee['phase'], offset=self.knee.get('offset'),
                                                             steps=len(self.knee.get('steps', [])), rise=self.knee.get('rise_now')),
                    armed=self.armed is not None, auto_session=self.auto_session,
                    auto_capture=self.auto_capture, auto_stop_layer=self.auto_stop_layer)

    def get_status(self, eventtime):
        context = self.last_context or {}
        valid = bool(self.last_sample and self.baseline
                     and self.last_sample['native_command_generation']==self.baseline['generation']
                     and eventtime-self.last_sample['t']<=1.5 and not self.last_sample.get('board_overload'))
        delta = self.last_sample['filtered_raw']-self.baseline['raw'] if valid else None
        return dict(self._auto_status(),host_time=eventtime,version=VERSION,recording=self.active,connected=self.reader is not None,
                    source=self.source,last_sample=self.last_sample,
                    polling_accelerated=self.poll_saved is not None,
                    load_guard=self.load_guard.status(),
                    slicer_context=self.slicer.status(), segment_eligibility=self.slicer.last_gate,
                    probe_approach=self._status('deep_calibration_approach',eventtime),
                    age=eventtime-self.last_sample['t'] if self.last_sample else None,
                    baseline=self.baseline,recipe=self.recipe,label=self.label,
                    auto_adjust_labels=self.auto_adjust_labels, adjustment_observer_installed=self.offset_original is not None,
                    raw_dropped=self.dropped,path=self.writer.path if self.writer else None,
                    writer_alive=self.writer.thread.is_alive() if self.writer else False,
                    writer_error=self.writer.error if self.writer else None,
                    rows_written=self.writer.rows if self.writer else 0,
                    bytes_written=self.writer.bytes if self.writer else 0,
                    sensor_capture=self.sensors.status(),
                    preparation=self.mesh.get_status(eventtime),
                    force_reference_valid=valid,filtered_delta_counts=delta,
                    filtered_grams=delta/self.cpg if delta is not None and self.cpg else None,
                    live_diagnostics=dict(t=context.get('t'),mesh=context.get('mesh'),
                                          requested_motion=context.get('motion_requested'),
                                          global_origin=context.get('gcode',{}).get('homing_origin'),
                                          part_fan=context.get('part_fan'),fans=context.get('fans'),
                                          probe_reference=context.get('configured_probe_offset')),
                    automatic_corrections=False)

    cmd_FILAMENT_help = 'Read-only current-file filament scan: SHOW=SUMMARY, HIDDEN or ALL'
    def cmd_FILAMENT(self, gcmd):
        show=str(gcmd.get('SHOW','SUMMARY')).upper()
        if show not in ('SUMMARY','HIDDEN','ALL'):raise gcmd.error('SHOW is SUMMARY, HIDDEN or ALL')
        try:selected=self.slicer._path()
        except Exception:selected=None
        if self.slicer.snapshot is None or self.active or self.armed is not None or selected is not None:
            self.slicer.request()
        self.slicer.poll()
        report=(self.slicer.snapshot or {}).get('filament_profile')
        if report is None:
            if self.slicer.state == 'loading':
                self.filament_reports_pending.add(show)
                gcmd.respond_info('DEEP CALIBRATION: filament scan started; the result will appear automatically')
                return
            gcmd.respond_info('DEEP CALIBRATION: filament scan '+self.slicer.state+'; select/arm an uploaded G-code file or use scan_filament_profile.py with an exported preset')
            return
        self._filament_report(show,gcmd.respond_info)

    def _filament_report(self, show, respond):
        report=(self.slicer.snapshot or {}).get('filament_profile')
        if report is None:
            respond('DEEP CALIBRATION: filament scan '+self.slicer.state+': '+str(self.slicer.error or 'no exported filament settings'))
            return
        output={k:v for k,v in report.items() if k!='settings'}
        output['source_file']=self.slicer.path
        output['gcode_sha256']=self.slicer.snapshot['file_sha256']
        output['live_printer_now']=dict(t=self.reactor.monotonic(),**self.slicer.conditions(self._context_conditions()))
        if show!='SUMMARY':output['settings']=[r for r in report['settings'] if show=='ALL' or r['hidden_categories']]
        respond('DEEP CALIBRATION FILAMENT: '+json.dumps(safe(output),allow_nan=False))

    def cmd_STATUS(self, gcmd):
        gcmd.respond_info('DEEP CALIBRATION: '+json.dumps(safe(self.get_status(self.reactor.monotonic())),allow_nan=False))


def load_config(config):
    return DeepCalibration(config)
