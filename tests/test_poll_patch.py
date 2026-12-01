# 10.3.16: the load cell poll patch against the real zMod driver (reference/zmod_tenz.py, the driver of
# zMod 1.7.5 to 1.7.7)
import filecmp
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVER = os.path.join(HERE, '..', 'reference', 'zmod_tenz.py')
PATCH = os.path.join(HERE, '..', 'tools', 'patch_zmod_tenz_poll.py')


def load():
    spec = importlib.util.spec_from_file_location('poll_patch', PATCH)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


class PollPatchTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.dir, True)
        self.driver = os.path.join(self.dir, 'zmod_tenz.py'); shutil.copy(DRIVER, self.driver)
        self.patch = load(); self.patch.DIRS = [self.dir]

    def run_patch(self, *args):
        argv, sys.argv = sys.argv, ['patch'] + list(args)
        try:
            self.patch.main(); return 0
        except SystemExit as exc:
            return exc.code or 0
        finally:
            sys.argv = argv

    def test_applies_compiles_and_adds_the_command(self):
        self.assertEqual(self.run_patch(), 0)
        text = open(self.driver).read()
        compile(text, 'zmod_tenz.py', 'exec')
        self.assertIn('def cmd_LOAD_CELL_POLL', text)
        self.assertIn("register_command('LOAD_CELL_POLL'", text)
        self.assertIn('self.poll_time', text); self.assertIn('self.poll_wait', text)
        self.assertTrue(os.path.exists(self.driver + '.before_poll_patch'))

    def test_applying_twice_changes_nothing(self):
        self.run_patch(); once = open(self.driver).read()
        self.assertEqual(self.run_patch(), 0)
        self.assertEqual(open(self.driver).read(), once)

    def test_restore_returns_the_driver_byte_for_byte(self):
        self.run_patch()
        self.assertEqual(self.run_patch('--restore'), 0)
        self.assertTrue(filecmp.cmp(self.driver, DRIVER, shallow=False))
        self.assertFalse(os.path.exists(self.driver + '.before_poll_patch'))

    def test_refuses_a_driver_it_does_not_recognise(self):
        text = open(self.driver).read().replace("time.sleep(HOST_REPORT_TIME)", "time.sleep(0.2)")
        open(self.driver, 'w').write(text)
        self.assertNotEqual(self.run_patch(), 0)
        self.assertEqual(open(self.driver).read(), text)                    # untouched
        self.assertFalse(os.path.exists(self.driver + '.before_poll_patch'))

    def test_restore_after_a_zmod_update_removes_only_the_stale_backup(self):
        self.run_patch()
        shutil.copy(DRIVER, self.driver)                                    # zMod's update put its own driver back
        self.assertEqual(self.run_patch('--restore'), 0)
        self.assertTrue(filecmp.cmp(self.driver, DRIVER, shallow=False))
        self.assertFalse(os.path.exists(self.driver + '.before_poll_patch'))


if __name__ == '__main__':
    unittest.main()
