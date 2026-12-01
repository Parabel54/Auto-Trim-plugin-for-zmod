# zMod 1.7.7 compatibility of the plugin's frozen copy of zMod's _INSERT_PRUTOK_IFS.
# zMod 1.7.7 moved the "flatten the purge" wiggle out of _INSERT_PRUTOK_IFS into a macro, _FLATTEN_PURGE.
# The plugin keeps zMod 1.7.5's inline moves (relative, G91). Both must trace the same path.
import ast
import configparser
import os
import re
import unittest

import jinja2

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(HERE, '..', 'nopoop_chute.cfg')
ZMOD_177 = os.path.join(HERE, 'zmod_1.7.7_flatten_purge.cfg')
ENV = jinja2.Environment('{%', '%}', '{', '}')


def gcode_of(path, section):
    cp = configparser.RawConfigParser(strict=False, inline_comment_prefixes=('#', ';'), interpolation=None)
    cp.optionxform = str
    cp.read(path)
    return cp.get(section, 'gcode')


def moves(lines, x0, y0):
    """Absolute (x, y) of every G1 in a block, whether written in G90 or G91."""
    x, y, absolute, out = x0, y0, True, []
    for line in lines:
        words = line.split()
        if not words: continue
        if words[0] == 'G90': absolute = True
        elif words[0] == 'G91': absolute = False
        elif words[0] == 'G1':
            vals = {w[0]: float(w[1:]) for w in words[1:] if w[0] in 'XY'}
            if absolute:
                x, y = vals.get('X', x), vals.get('Y', y)
            else:
                x, y = x + vals.get('X', 0.), y + vals.get('Y', 0.)
            out.append((round(x, 4), round(y, 4)))
    return out


class FlattenPurgeTests(unittest.TestCase):
    def zmod_path(self, x0, y0):
        text = ENV.from_string(gcode_of(ZMOD_177, 'gcode_macro _FLATTEN_PURGE')).render(
            printer={'gcode_move': {'gcode_position': {'x': x0, 'y': y0}}})
        return moves([l.strip() for l in text.splitlines()], x0, y0)

    def plugin_path(self, x0, y0):
        macro = gcode_of(PLUGIN, 'gcode_macro _NC_STOCK_INSERT')
        block = re.search(r'SAVE_GCODE_STATE NAME=nopoop_flatten\n(.*?)RESTORE_GCODE_STATE NAME=nopoop_flatten', macro, re.S).group(1)
        return moves([l.strip() for l in block.splitlines()], x0, y0)

    def test_same_path_from_several_start_positions(self):
        for x0, y0 in ((100., 100.), (7.3, 215.0), (0., 0.), (180.25, 33.5)):
            self.assertEqual(self.plugin_path(x0, y0), self.zmod_path(x0, y0), (x0, y0))

    def test_both_return_to_the_start(self):
        for path in (self.plugin_path(50., 60.), self.zmod_path(50., 60.)):
            self.assertEqual(path[-1], (50., 60.))
            self.assertEqual(len(path), 9)

    def test_the_plugin_still_carries_the_inline_copy(self):
        # zMod 1.7.5 and 1.7.6 have no _FLATTEN_PURGE, so the plugin keeps the inline moves for all three versions
        self.assertIn('SAVE_GCODE_STATE NAME=nopoop_flatten', open(PLUGIN).read())


if __name__ == '__main__':
    unittest.main()
