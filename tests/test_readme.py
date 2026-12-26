"""The README against auto_trim.cfg: every setting, default, start option, command and stop message it lists is
really in the file, under the macro it names, and no setting or stop is missing from it. Also its contents links,
the table of the version that added each setting, and the list of what only the zMod edition has.

Run: pip install -r tests/requirements.txt, then python3 -m pytest tests
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = (ROOT / 'auto_trim.cfg').read_text(encoding='utf-8')
README = (ROOT / 'README.md').read_text(encoding='utf-8')
CHANGELOG = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')

# read by the macro, but not something to put on the start line: START_PRINT's values, used without them
NOT_START_OPTIONS = {'EXTRUDER_TEMP', 'BED_TEMP'}
# what a macro keeps for itself; every other variable is a setting
STATE = {
    'AUTO_TRIM': {'version', 'applied', 'material', 'nozzle', 'nozzle_key', 'first_run', 'drift', 'check_points',
                  'check_spread', 'print_drift', 'print_checked', 'saved_shift', 'seen_low', 'high_count',
                  'layer_notice', 'prepared', 'learned', 'learned_offset'},
    'AUTO_TRIM_PREPARE': set(),
    'AUTO_TRIM_LEARN': set(),
}
# how the README writes a default that is not the plain value
IN_WORDS = {'none': '""', 'on': 'True'}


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
    return set(re.findall(r'params\.([A-Z0-9_]+)', code)) - {'X', 'Y'}


def part(title, level=2):
    """The text under a heading, down to the next heading of the same level or above."""
    m = re.search(r'^%s %s\n(.*?)(?=^#{1,%d} |\Z)' % ('#' * level, re.escape(title), level), README, re.M | re.S)
    if m is None:
        raise AssertionError('README has no section "%s"' % title)
    return m.group(1)


def rows(text):
    """The body rows of every table in text."""
    out = []
    for line in text.splitlines():
        if not line.startswith('|') or re.match(r'\|[\s\-|:]+\|$', line):
            continue
        out.append([c.strip() for c in line.strip().strip('|').split(' | ')])
    return [r for r in out if r[0] not in ('Setting', 'Add', 'Command', 'Added in', 'Only in the zMod edition')]


class SettingsTables(unittest.TestCase):

    def tables(self):
        text = part('Advanced settings')
        found = re.findall(r'^In `(\w+)`:\n(.*?)(?=^In `|^Notes:|\Z)', text, re.M | re.S)
        self.assertEqual([m for m, _ in found], ['AUTO_TRIM', 'AUTO_TRIM_LEARN', 'AUTO_TRIM_PREPARE'])
        return {macro: rows(body) for macro, body in found}

    def test_every_listed_setting_is_in_the_macro_the_readme_names(self):
        for macro, table in self.tables().items():
            self.assertTrue(table)
            for row in table:
                for name in re.findall(r'`(\w+)`', row[0]):
                    with self.subTest(macro=macro, setting=name):
                        self.assertIn(name, settings(macro))

    def test_every_setting_in_the_file_is_listed(self):
        for macro, table in self.tables().items():
            listed = {n for row in table for n in re.findall(r'`(\w+)`', row[0])}
            with self.subTest(macro=macro):
                self.assertEqual(set(settings(macro)) - STATE[macro] - listed, set())

    def test_defaults(self):
        for macro, table in self.tables().items():
            for row in table:
                names = re.findall(r'`(\w+)`', row[0])
                if row[1].startswith('see '):       # seed_trims, checked below
                    continue
                shown = row[1].split(' / ')
                self.assertEqual(len(shown), len(names), row)
                for name, want in zip(names, shown):
                    with self.subTest(macro=macro, setting=name):
                        real = settings(macro)[name]
                        want = want.strip('`')
                        want = IN_WORDS.get(want, re.sub(r'\s*(mm/s|mm|s|C)$', '', want))
                        try:
                            self.assertEqual(float(want), float(real))
                        except ValueError:
                            self.assertEqual(want.strip('"').lower(), real.strip('"').lower())

    def test_starting_adjustments(self):
        block = re.search(r'^variable_seed_trims:\s*\{(.*?)\}', MACROS['AUTO_TRIM'], re.M | re.S).group(1)
        seeds = {k.upper(): float(v) for k, v in re.findall(r"'([\w+]+)'\s*:\s*([-\d.]+)", block)}
        self.assertTrue(seeds)
        text = part('Starting adjustments per filament', 3)
        listed = {}
        for row in rows(text):
            if re.fullmatch(r'[+-]?\d+(\.\d+)?( mm)?', row[1]):
                for name in re.split(r'\s*,\s*', row[0].replace('`', '')):
                    listed[name.upper().replace('-', '_')] = float(row[1].replace(' mm', ''))
        self.assertEqual(listed.pop('ANYTHING ELSE'), 0)
        for name, value in listed.items():
            with self.subTest(filament=name):
                self.assertEqual(seeds.get(name), value)
        self.assertEqual(set(seeds) - set(listed), set())

    def test_the_readme_says_how_a_setting_is_written_in_the_file(self):
        text = part('Advanced settings')
        self.assertIn('`variable_', text)
        # the line it quotes is the line in the file
        for line in re.findall(r'`(variable_\w+: [^`]+)`', text):
            with self.subTest(line=line):
                self.assertRegex(CFG, r'(?m)^%s$' % re.escape(line))


class StartOptions(unittest.TestCase):

    def test_every_listed_option_is_read_by_auto_trim_prepare(self):
        table = rows(part('Start options'))
        self.assertTrue(table)
        for row in table:
            for name in re.findall(r'`([A-Z_]+)=', row[0]):
                with self.subTest(option=name):
                    self.assertIn(name, options('AUTO_TRIM_PREPARE'))

    def test_every_option_is_listed(self):
        text = part('Start options')
        for name in sorted(options('AUTO_TRIM_PREPARE') - NOT_START_OPTIONS):
            with self.subTest(option=name):
                self.assertRegex(text, r'\b%s=' % name)

    def test_the_notes_at_the_top_of_the_file_list_every_option(self):
        notes = CFG[:CFG.index('\n[')]
        for name in sorted(options('AUTO_TRIM_PREPARE') - NOT_START_OPTIONS):
            with self.subTest(option=name):
                self.assertRegex(notes, r'\b%s=' % name)

    def test_every_start_line_uses_known_options(self):
        lines = re.findall(r'^AUTO_TRIM_PREPARE .*$', README, re.M)
        self.assertGreaterEqual(len(lines), 2)
        for line in lines:
            for name in re.findall(r'(?<![\w{])([A-Z_]+)=', line):
                with self.subTest(option=name):
                    self.assertIn(name, options('AUTO_TRIM_PREPARE'))


class Commands(unittest.TestCase):

    def test_every_command_and_its_options_exist(self):
        table = rows(part('Commands'))
        self.assertTrue(table)
        for row in table:
            command = re.match(r'`(\w+)', row[0]).group(1)
            with self.subTest(command=command):
                self.assertIn(command, MACROS)
                for name in re.findall(r'\b([A-Z_]+)=', row[0] + ' ' + row[2]):
                    self.assertIn(name, options(command), row[0])

    def test_every_command_a_user_can_type_is_listed(self):
        text = part('Commands')
        for name in MACROS:
            if name.startswith('AUTO_TRIM'):
                with self.subTest(command=name):
                    # AUTO_TRIM itself runs inside AUTO_TRIM_PREPARE
                    self.assertIn('`' + name, README if name == 'AUTO_TRIM' else text)


class Stops(unittest.TestCase):
    """The tables of messages that stop a print or a command."""

    @staticmethod
    def quoted():
        tables = rows(part('Stops before the print', 3)) + rows(part('Stops of a command', 3))
        # (with `CHECK=AREA`) says when a message can come, it is not part of it
        return [q for row in tables if row[0] != 'Message contains'
                for q in re.findall(r'`([^`]+)`', re.sub(r'\(with `[^`]*`\)', '', row[0]))]

    @staticmethod
    def stops():
        """The fixed texts of every action_raise_error."""
        calls = re.findall(r'action_raise_error\((.*)\) \}', CFG)
        assert len(calls) == CFG.count('action_raise_error(')
        return [[a or b for a, b in re.findall(r'"([^"]*)"|\'([^\']*)\'', c)] for c in calls]

    @staticmethod
    def fits(quote, texts):
        """Every piece of a quote (... stands for what changes) is in the message."""
        return all(any(piece in t for t in texts) for piece in quote.split(' ... '))

    def test_every_listed_stop_exists(self):
        for quote in self.quoted():
            with self.subTest(message=quote):
                self.assertTrue([t for t in self.stops() if self.fits(quote, t)])

    def test_every_stop_is_listed(self):
        quoted = [q for q in self.quoted() if len(q) > 8]       # not BED= and the like
        for texts in self.stops():
            with self.subTest(stop=texts[0]):
                self.assertTrue([q for q in quoted if self.fits(q, texts)])


class Versions(unittest.TestCase):

    def test_one_version_everywhere(self):
        version = re.search(r'^variable_version: "forgex-([\d.]+)"$', CFG, re.M).group(1)
        newest, date = re.search(r'^## ([\d.]+) \((\d{4}-\d\d-\d\d)\)$', CHANGELOG, re.M).groups()
        self.assertEqual(newest, version)
        self.assertIn('\nForge-X edition, version %s (%s).' % (version, date), README)
        self.assertIn('# Forge-X edition %s (%s). See CHANGELOG.md.' % (version, date), CFG)

    def test_what_an_older_version_is_missing(self):
        table = rows(part('What an older version is missing', 3))
        self.assertTrue(table)
        everything = {n for m in MACROS for n in settings(m)} | {n for m in MACROS for n in options(m)} | set(MACROS)
        for row in table:
            with self.subTest(version=row[0]):
                self.assertIn('\n## %s (' % row[0], CHANGELOG)
                for name in re.findall(r'`(\w+)', row[1]):
                    self.assertIn(name, everything)

    def test_what_only_the_zmod_edition_has(self):
        """Reported for the zMod README: a setting it describes (wipe_count) was not in the file."""
        table = rows(part('What is different from the zMod edition'))
        names = {n for row in table for n in re.findall(r'`(\w+)`', row[0])}
        opts = {n for row in table for n in re.findall(r'`([A-Z_]+)=', row[0])}
        self.assertTrue({'wipe_count', 'keep_saved_mesh'} <= names and {'WIPE_COUNT', 'SAVED_MESH'} <= opts)
        for name in (names | opts) - {'AUTO_TRIM_MESH_CALIBRATE', 'MESH', 'NAME'}:
            with self.subTest(name=name):
                self.assertNotRegex(CFG, r'(?i)\b(variable_|params\.)%s\b' % name)
        self.assertNotIn('NAME', options('AUTO_TRIM_MESH_CALIBRATE'))
        self.assertNotIn('SHAPE', CFG)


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
        wanted = [self.anchor(t) for level, t in self.headings() if level <= 3 and t != 'Contents']
        self.assertEqual(contents, wanted)


if __name__ == '__main__':
    unittest.main()
