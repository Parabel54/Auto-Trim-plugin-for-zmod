#!/usr/bin/env python3
"""Test patch for zMod's load cell driver (zmod_tenz.py), version 2.1: adds
LOAD_CELL_POLL TIME=<s> WAIT=<s>. zMod pauses 0.2 s after every reading (TIME)
and waits 0.05 s after every request before reading the reply (WAIT), about
3.3 readings per second. The reply is read with readline(), which waits for
the whole reply line anyway, so WAIT can be shortened safely; it applies only to
the regular readings (H7): zMod's special commands (tare and so on) keep their
0.05 s. Nothing else changes: the reporting interval Klipper is told stays
0.2 s, and a reboot sets both back to zMod's values.

    python3 patch_zmod_tenz_poll.py            apply (keeps a backup)
    python3 patch_zmod_tenz_poll.py --restore  put the original back

On the AD5X, run it with Klipper's Python (see TEST.md), then reboot the
printer: Klipper's RESTART does not reload Python files. zMod links
klippy/extras/zmod_tenz.py to its own copy in zmod/.shell; that copy is the one
patched. A zMod update replaces it and removes the patch.
"""
import os, py_compile, shutil, sys, tempfile

DIRS = ['/usr/data/zmod/klipper/klippy/extras', '/usr/prog/klipper/klippy/extras']
MARK = '# LOAD_CELL_POLL test patch v2'
MARK_V1 = '# LOAD_CELL_POLL test patch'
BACKUP = 'zmod_tenz.py.before_poll_patch'

EDITS = [
    # 1. the pause, per driver, starting at zMod's value
    ("        self.name = config.get_name().split()[-1]\n",
     "        self.name = config.get_name().split()[-1]\n"
     "        self.poll_time = HOST_REPORT_TIME  " + MARK + "\n"
     "        self.poll_wait = 0.05  " + MARK + "\n"),
    # the wait after a request: shortened for regular readings only
    ("                    self.ser.write(command.encode() + b'\\n')\n"
     "                    time.sleep(0.05)\n",
     "                    self.ser.write(command.encode() + b'\\n')\n"
     "                    time.sleep(self.poll_wait if command_id == -1 else 0.05)  " + MARK + "\n"),
    # 2. the command
    ("        self.gcode.register_command('H7', self.cmd_H7)\n",
     "        self.gcode.register_command('H7', self.cmd_H7)\n"
     "        self.gcode.register_command('LOAD_CELL_POLL', self.cmd_LOAD_CELL_POLL)  " + MARK + "\n"),
    # 3. the reading loop uses it (the reporting interval below does not)
    ("                    time.sleep(HOST_REPORT_TIME)\n",
     "                    time.sleep(self.poll_time)  " + MARK + "\n"),
    # 4. the command itself
    ("    def get_report_time_delta(self):\n",
     "    def cmd_LOAD_CELL_POLL(self, gcmd):  " + MARK + "\n"
     "        t = gcmd.get_float('TIME', None, minval=0.0, maxval=1.0)\n"
     "        w = gcmd.get_float('WAIT', None, minval=0.0, maxval=0.5)\n"
     "        if t is not None:\n"
     "            self.poll_time = t\n"
     "        if w is not None:\n"
     "            self.poll_wait = w\n"
     "        gcmd.respond_info('Load cell: %.3f s pause after each reading, %.3f s wait for each reply (zMod: %.3f and 0.050); at most about %.0f readings per second'\n"
     "                          % (self.poll_time, self.poll_wait, HOST_REPORT_TIME, 1.0 / (self.poll_time + self.poll_wait + 0.03)))\n"
     "\n"
     "    def get_report_time_delta(self):\n"),
]

def find():
    for d in DIRS:
        p = os.path.join(d, 'zmod_tenz.py')
        if os.path.isfile(p):
            return p
    sys.exit('zmod_tenz.py not found in ' + ' or '.join(DIRS) + '. Nothing changed.')

def main():
    link = find()
    # zMod links extras/zmod_tenz.py to its own copy (zmod/.shell) and puts
    # the link back when Klipper starts: patch the file the link points to
    path = os.path.realpath(link)
    backup = path + '.before_poll_patch'
    if path != link:
        print('%s is a link to %s: using that file.' % (link, path))
        stray = os.path.join(os.path.dirname(link), BACKUP)
        if os.path.isfile(stray) and not os.path.islink(stray):
            os.remove(stray)
            print('Removed the backup an earlier version of this script left next to the link.')
    text = open(path).read()
    if '--restore' in sys.argv:
        if MARK_V1 not in text:
            # Not patched: a zMod update has already put its own driver back.
            # A backup left from before that update is older zMod code and
            # must never be copied over the current driver.
            if os.path.isfile(backup):
                os.remove(backup)
                print('zmod_tenz.py is not patched (a zMod update probably replaced it): nothing to restore. Removed the outdated backup.')
            else:
                print('zmod_tenz.py is not patched: nothing to restore.')
            return
        if not os.path.isfile(backup):
            sys.exit('No backup (%s): cannot restore. Reinstall zMod to get its original driver.' % backup)
        shutil.copy2(backup, path); os.remove(backup)
        print('Original zmod_tenz.py restored. Reboot the printer to load it.'); return
    if MARK in text:
        print('Already patched (version 2). Use LOAD_CELL_POLL in the console, or --restore to undo.'); return
    if MARK_V1 in text:
        if not os.path.isfile(backup):
            sys.exit('Version 1 of this patch is installed but its backup (%s) is missing. Nothing changed.' % backup)
        text = open(backup).read()
        if MARK_V1 in text:
            sys.exit('The backup is not zMod\'s original. Nothing changed.')
        print('Version 1 of this patch is installed: starting again from zMod\'s original (the backup).')
    new = text
    for old, rep in EDITS:
        if new.count(old) != 1:
            sys.exit('This zmod_tenz.py does not match the expected zMod code (%r found %d times). '
                     'Nothing changed.' % (old.strip()[:50], new.count(old)))
        new = new.replace(old, rep)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix='.py')
    with os.fdopen(fd, 'w') as f:
        f.write(new)
    try:
        py_compile.compile(tmp, doraise=True)
    except py_compile.PyCompileError as e:
        os.remove(tmp); sys.exit('Patched file does not compile, nothing changed: %s' % e)
    if MARK_V1 not in open(path).read():
        # The driver on disk is zMod's own, unpatched (first install, or after a
        # zMod update): it is the original to keep, replacing any older backup
        shutil.copy2(path, backup)
    os.replace(tmp, path)
    print('Patched %s (original kept as %s).' % (path, BACKUP))
    print('Reboot the printer (RESTART does not reload Python files), then for example: LOAD_CELL_POLL TIME=0 WAIT=0')

if __name__ == '__main__':
    main()
