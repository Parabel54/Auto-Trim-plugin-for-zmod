# NoPoop Chute CFG 0.3.3: rendered with Klipper's template environment.
# Run: python3 -m pytest tests (needs jinja2).
# ('{%', '%}', '{', '}'), variables parsed as Klipper does (ast.literal_eval).
import ast, configparser, copy, jinja2, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_033 = os.path.join(HERE, '..', 'nopoop_chute.cfg')
CFG_032 = os.path.join(HERE, 'nopoop_chute_0.3.2.cfg')   # the previous release, for comparison

class MacroError(Exception):
    pass

def load(path):
    cp = configparser.RawConfigParser(strict=False, inline_comment_prefixes=('#', ';'), interpolation=None)
    cp.optionxform = str
    cp.read(path)
    env = jinja2.Environment('{%', '%}', '{', '}')
    macros = {}
    for sec in cp.sections():
        if sec.startswith('gcode_macro '):
            name = sec.split(None, 1)[1]
            variables = {k[9:]: ast.literal_eval(v) for k, v in cp.items(sec) if k.startswith('variable_')}
            macros[name] = (env.from_string(cp.get(sec, 'gcode', fallback='')), variables)
    return macros

V032 = load(CFG_032)
V033 = load(CFG_033)

def raise_error(msg):
    raise MacroError(msg)

def printer(macros, temp=205., target=205., adc=.9, state='printing', paused=False, **status):
    p = {name: dict(vars_) for name, (_, vars_) in macros.items()}
    p = {'gcode_macro ' + k: v for k, v in p.items()}
    p['gcode_macro NOPOOP_CHUTE_STATUS'].update(status)
    p['gcode_macro _CLIENT_VARIABLE'] = {'ad5x': True}
    p['gcode_macro _SCREEN'] = {'screen': False}
    p.update(extruder={'temperature': temp, 'target': target}, query_adc={'value': adc},
             toolhead={'estimated_print_time': 100., 'homed_axes': 'xyz', 'extruder': 'extruder'},
             print_stats={'state': state, 'info': {'current_layer': 3}}, pause_resume={'is_paused': paused},
             save_variables={'variables': {}})
    return p

def render(macros, name, p, params=None, rawparams=''):
    t, own = macros[name]
    ctx = dict(own, printer=p, params=params or {}, rawparams=rawparams,
               action_raise_error=raise_error, action_respond_info=lambda m: '', action_emergency_stop=raise_error)
    return t.render(ctx)

class Syntax(unittest.TestCase):
    def test_all_macros_compile_and_versions(self):
        self.assertEqual(len(V033), len(V032))
        text = open(CFG_033).read()
        self.assertIn('CFG 0.3.3-dev', text); self.assertNotIn('0.3.2-dev', text)

class TemperatureRace(unittest.TestCase):
    # the friend's 06:06 log: wait accepted, nozzle 202.8 C at the check, target 205
    def tick(self, macros, since):
        p = printer(macros, temp=203.1, waiting=True, wait_target=205., wait_started=90., stable_since=since, next_wipe=205.)
        return render(macros, '_NC_TEMP_TICK', p)

    def test_wait_needs_two_seconds_stable(self):
        self.assertIn('VARIABLE=waiting VALUE=False', self.tick(V032, 99.5))       # 0.3.2: 0.5 s was enough
        self.assertNotIn('VARIABLE=waiting VALUE=False', self.tick(V033, 99.5))    # 0.3.3: keeps waiting
        self.assertIn('VARIABLE=waiting VALUE=False', self.tick(V033, 98.0))       # 2 s stable: done

    def verify(self, macros, **kw):
        return render(macros, '_NC_VERIFY_RETURN', printer(macros, final_temp=205., **kw))

    def test_logged_case_no_longer_blocks(self):
        with self.assertRaises(MacroError): self.verify(V032, temp=202.8)           # what stopped the print
        self.verify(V033, temp=202.8)                                                # 0.3.3: passes

    def test_real_faults_still_block(self):
        for kw in (dict(temp=200.5), dict(temp=209.5), dict(target=210.), dict(adc=.5)):
            with self.assertRaises(MacroError, msg=kw): self.verify(V033, **kw)
        # the paused/cancelled guard lives in _NC_CHECK, which the return check calls first
        self.assertEqual(self.verify(V033).split()[0], '_NC_CHECK')
        with self.assertRaises(MacroError): render(V033, '_NC_CHECK', printer(V033, state='paused', paused=True))

class Resume(unittest.TestCase):
    # the friend's 11:15-11:18 log: RESUME -> _RESUME_MACRO -> END_CHANGE_FILAMENT RESUME=1, still paused
    def end(self, macros, params, raw, **kw):
        p = printer(macros, state='paused', paused=True, pending=True, phase='ready', final_temp=205., **kw)
        return render(macros, 'END_CHANGE_FILAMENT', p, params, raw)

    def test_resume_is_handed_to_zmod(self):
        out = self.end(V033, {'RESUME': '1'}, 'RESUME=1')
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        self.assertNotIn('_NC_READY', lines)
        self.assertIn('_NC_STOCK_END RESUME=1', lines)
        self.assertIn('SET_GCODE_VARIABLE MACRO=NOPOOP_CHUTE_STATUS VARIABLE=pending VALUE=False', lines)
        self.assertTrue(any('resume after a stopped change' in l for l in lines))
        self.assertLess(lines.index('SET_GCODE_VARIABLE MACRO=NOPOOP_CHUTE_STATUS VARIABLE=pending VALUE=False'),
                        lines.index('_NC_STOCK_END RESUME=1'))

    def test_032_sent_every_resume_into_the_guard(self):
        lines = [l.strip() for l in self.end(V032, {'RESUME': '1'}, 'RESUME=1').splitlines() if l.strip()]
        self.assertEqual(lines[0], '_NC_READY')        # which ran _NC_CHECK: "print paused or cancelled"

    def test_normal_end_still_guarded(self):
        p = printer(V033, pending=True, phase='ready', final_temp=205.)
        lines = [l.strip() for l in render(V033, 'END_CHANGE_FILAMENT', p).splitlines() if l.strip()]
        self.assertEqual(lines[0], '_NC_READY')

class Unchanged(unittest.TestCase):
    def test_only_the_intended_macros_changed(self):
        changed = sorted(n for n in V033 if V033[n][1] != V032[n][1] or
                         open(CFG_033).read().count('[gcode_macro %s]' % n) != 1)
        import configparser as c
        def bodies(path):
            cp = c.RawConfigParser(strict=False, inline_comment_prefixes=('#', ';'), interpolation=None); cp.optionxform = str; cp.read(path)
            return {s: [l.strip() for l in cp.get(s, 'gcode', fallback='').splitlines() if l.strip()] for s in cp.sections()}
        a, b = bodies(CFG_032), bodies(CFG_033)
        diff = sorted(s for s in b if a.get(s) != b[s])
        self.assertEqual(diff, ['gcode_macro END_CHANGE_FILAMENT', 'gcode_macro NOPOOP_CHUTE_STATUS',
                                'gcode_macro _NC_TEMP_TICK', 'gcode_macro _NC_VERIFY_RETURN'])

if __name__ == '__main__':
    unittest.main()
