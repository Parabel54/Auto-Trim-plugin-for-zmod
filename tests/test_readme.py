"""The README against plugin.cfg: every setting, default, command and message it lists is really in the plugin, and
no setting or stop is missing from it. Also its version, start G-code and contents links.

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = (ROOT / 'plugin.cfg').read_text(encoding='utf-8')
README = (ROOT / 'README.md').read_text(encoding='utf-8')
CHANGELOG = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
VERSION = json.loads((ROOT / 'plugin.json').read_text(encoding='utf-8'))['version']

# what a macro keeps for itself during a print; every other variable is a setting
STATE = {'AUTO_TRIM': {'version', 'material', 'nozzle', 'nozzle_key', 'expected', 'applied', 'first_run', 'ready',
                       'learned', 'learned_offset', 'mesh', 'seen_low', 'high_count', 'filament', 'mesh_rule', 'layer_notice'},
         '_AUTO_TRIM_FORCE': {'zero', 'started', 'n', 'nz', 'total', 'hi', 'steps', 'nudged', 'zmin'}}


def sections(cfg):
    out, name = {}, None
    for line in cfg.splitlines():
        head = re.match(r'\[(?:gcode_macro|delayed_gcode) (\S+)\]', line)
        if head:
            name = head.group(1)
            out[name] = []
        elif line.startswith('['):
            name = None
        elif name:
            out[name].append(line)
    return {k: '\n'.join(v) for k, v in out.items()}


MACROS = sections(CFG)


def settings(macro):
    return dict(re.findall(r'^variable_(\w+)\s*:\s*(.*?)\s*$', MACROS[macro], re.M))


def options(macro):
    code = '\n'.join(l for l in MACROS[macro].splitlines() if not l.lstrip().startswith('#'))
    return set(re.findall(r'params\.([A-Z0-9_]+)', code))


def part(title, level=2):
    """The text under a heading, down to the next heading of the same level or above."""
    m = re.search(r'^%s %s\n(.*?)(?=^#{1,%d} |\Z)' % ('#' * level, re.escape(title), level), README, re.M | re.S)
    if m is None:
        raise AssertionError('README has no section "%s"' % title)
    return m.group(1)


def rows(text):
    """The body rows of the tables in text."""
    lines = [l for l in text.splitlines() if l.startswith('|')]
    out = []
    for i, line in enumerate(lines):
        rule = re.fullmatch(r'\|[\s\-|:]+\|', line)
        header = i + 1 < len(lines) and re.fullmatch(r'\|[\s\-|:]+\|', lines[i + 1])
        if not rule and not header:
            out.append([c.strip() for c in line.strip().strip('|').split(' | ')])
    return out


def literals(call):
    """The fixed texts of every message sent with call(...) or call MSG="..."."""
    if call == 'action_raise_error':
        return [re.findall(r'"([^"]*)"', m) for m in re.findall(r'action_raise_error\((.*)\) \}', CFG)]
    return [[re.sub(r'\{.*?\}(?!\})', '\0', m)] for m in re.findall(r'RESPOND PREFIX="[^"]*" MSG="(.*)"$', CFG, re.M)]


class Version(unittest.TestCase):

    def test_one_version_everywhere(self):
        date = re.search(r'^## \[%s\] - (\d{4}-\d\d-\d\d)$' % re.escape(VERSION), CHANGELOG, re.M)
        self.assertIsNotNone(date)
        self.assertIn('\nVersion %s (%s), in line with' % (VERSION, date.group(1)), README)
        self.assertIn('variable_version: "kiln-%s"' % VERSION, CFG)
        self.assertIn('# (docs: README.md). Auto Trim for Kiln OS %s (%s)' % (VERSION, date.group(1)), CFG)

    def test_no_older_version_in_the_steps(self):
        self.assertNotRegex(part('Installation'), r'\bv?(?:kiln-)?\d+\.\d+\.\d+\b')


class Settings(unittest.TestCase):

    def table(self):
        return rows(part('Settings'))

    def test_every_listed_setting_and_its_default(self):
        table = self.table()
        self.assertTrue(table)
        for row in table:
            macro = row[0].strip('`')
            names = re.findall(r'`(\w+)`', row[1])
            for name in names:
                with self.subTest(macro=macro, setting=name):
                    self.assertIn(name, settings(macro))
            if row[2].startswith('see '):       # seed_trims, checked below
                continue
            shown = [re.sub(r'\s*(mm|g)$', '', v.strip('`')) for v in row[2].split(' / ')]
            self.assertEqual(len(shown), len(names), row)
            for name, want in zip(names, shown):
                with self.subTest(macro=macro, setting=name, default=want):
                    real = ast.literal_eval(settings(macro)[name])
                    self.assertEqual(want if isinstance(real, (str, bool)) else float(want),
                                     str(real) if isinstance(real, (str, bool)) else float(real))

    def test_every_setting_is_listed(self):
        listed = {(r[0].strip('`'), n) for r in self.table() for n in re.findall(r'`(\w+)`', r[1])}
        for macro in MACROS:
            for name in set(settings(macro)) - STATE.get(macro, set()):
                with self.subTest(macro=macro, setting=name):
                    self.assertIn((macro, name), listed)

    def test_the_example(self):
        example = re.search(r'```\n(\[gcode_macro (\w+)\])\nvariable_(\w+): .*\n```', part('Settings'))
        self.assertIn(example.group(3), settings(example.group(2)))

    def test_starting_adjustments(self):
        block = re.search(r'^variable_seed_trims:\s*(\{.*?\})', MACROS['AUTO_TRIM'], re.M | re.S).group(1)
        seeds = ast.literal_eval(re.sub(r'\s+', ' ', block))
        listed = {}
        for names, value in rows(part('Starting adjustments per filament', 3)):
            for name in names.split(', '):
                listed[name.lower().replace('-', '_')] = float(value.replace('(the base)', ''))
        self.assertEqual((listed.pop('pla'), listed.pop('anything else')), (0, 0))
        self.assertEqual(listed, seeds)


class Commands(unittest.TestCase):

    def test_every_command_and_its_options(self):
        listed = set()
        for row in rows(part('Commands')):
            command = re.match(r'`(\w+)', row[0]).group(1)
            listed.add(command)
            with self.subTest(command=row[0]):
                self.assertIn(command, MACROS)
                self.assertEqual(set(re.findall(r'\b([A-Z_]+)=', row[0])) - options(command), set())
        self.assertEqual(listed, {m for m in MACROS if m.startswith('AUTO_TRIM')})

    def test_the_start_and_end_gcode(self):
        text = part('2. Set up OrcaSlicer', 3)
        blocks = re.findall(r'^```\n(.*?)^```', text, re.M | re.S)
        start, layer, end = [[l.split()[0] for l in b.splitlines()] for b in blocks]
        self.assertEqual(start, ['AUTO_TRIM', 'PRINT_START', 'SET_PRINT_STATS_INFO', 'AUTO_TRIM_FIRST_LAYER'])
        self.assertEqual(layer, ['SET_PRINT_STATS_INFO'])
        self.assertEqual(end, ['AUTO_TRIM_LEARN', 'PRINT_END'])
        line = blocks[0].splitlines()[0]
        self.assertEqual(set(re.findall(r'\b([A-Z_]+)=', line)), options('AUTO_TRIM') - {'MESH', 'MATERIAL_MESH'})        # optional
        self.assertIn('#   ' + line, CFG)       # the same line as at the top of plugin.cfg


class Messages(unittest.TestCase):

    def quoted(self, title):
        return [q for r in rows(part(title, 3)) for q in re.findall(r'`([^`]+)`', r[0])]

    def test_every_stop_is_listed(self):
        quoted = self.quoted('Stops of a print') + self.quoted('Stops of a command')
        stops = literals('action_raise_error')
        self.assertEqual(len(stops), CFG.count('action_raise_error('))
        for texts in stops:
            with self.subTest(stop=texts[0]):
                self.assertTrue([q for q in quoted if any(q in t for t in texts)])

    def test_every_listed_message_exists(self):
        stops = [t for texts in literals('action_raise_error') for t in texts]
        for title in ('Stops of a print', 'Stops of a command'):
            for q in self.quoted(title):
                with self.subTest(message=q):
                    self.assertTrue([t for t in stops if q in t])
        for q in self.quoted('Information lines'):
            with self.subTest(message=q):
                self.assertIn(q, CFG)

    def test_the_quoted_console_lines(self):
        """The example lines in the README have the wording of the plugin's messages."""
        messages = [re.compile('.*'.join(re.escape(p) for p in t[0].split('\0')) + '$') for t in literals('RESPOND')]
        lines = re.findall(r'^(AUTO TRIM: .*)$', README, re.M)
        self.assertGreaterEqual(len(lines), 9)
        for line in lines:
            with self.subTest(line=line):
                self.assertTrue([m for m in messages if m.match(line)])


class Contents(unittest.TestCase):

    @staticmethod
    def anchor(title):
        title = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', title).replace('`', '').strip().lower()
        return re.sub(r'[^\w\- ]', '', title).replace(' ', '-')

    def headings(self):
        plain = re.sub(r'^```.*?^```', '', README, flags=re.M | re.S)
        return [(len(h), t.strip()) for h, t in re.findall(r'^(#{2,6}) (.+)$', plain, re.M)]

    def test_every_link_leads_to_a_heading(self):
        anchors = [self.anchor(t) for _, t in self.headings()]
        self.assertEqual(len(anchors), len(set(anchors)))
        for link in re.findall(r'\]\(#([^)]+)\)', README):
            with self.subTest(link=link):
                self.assertIn(link, anchors)

    def test_the_contents_list_every_section_in_order(self):
        contents = re.findall(r'\]\(#([^)]+)\)', part('Contents'))
        self.assertEqual(contents, [self.anchor(t) for level, t in self.headings() if level <= 3 and t != 'Contents'])


if __name__ == '__main__':
    unittest.main()
