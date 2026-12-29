from __future__ import print_function
import sys
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if sys.version_info[0] == 2:
    import imp
    b = imp.load_source('betterstack_update', os.path.join(ROOT, 'betterstack-update.py'))
else:
    import importlib.util
    spec = importlib.util.spec_from_file_location('betterstack_update', os.path.join(ROOT, 'betterstack-update.py'))
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
OLD = set(['8.8.8.8', '9.9.9.9'])
NEW = set(['8.8.8.8', '1.1.1.1'])


def feed(values):
    return json.dumps({'as': [], 'au': [], 'eu': [], 'us': values}).encode('utf-8')


class FakeEdge(object):
    def __init__(self, current=None, fail=None, drift=False, bad_commit=False):
        self.active = set(OLD if current is None else current)
        self.candidate = None
        self.calls = []
        self.fail = fail
        self.drift = drift
        self.bad_commit = bad_commit
        self.reads = 0

    def current(self):
        self.reads += 1
        if self.drift and self.reads == 2:
            self.active.add('4.2.2.2')
        return set(self.active)

    def run(self, *args):
        self.calls.append(args)
        verb = args[0]
        if verb == self.fail:
            raise subprocess.CalledProcessError(1, list(args))
        if verb == 'begin':
            self.candidate = set(self.active)
        elif verb in ('set', 'delete'):
            assert list(args[1:-1]) == b.PREFIX
            if verb == 'set':
                self.candidate.add(args[-1])
            else:
                self.candidate.remove(args[-1])
        elif verb == 'commit' and not self.bad_commit:
            self.active = set(self.candidate)
        elif verb == 'end':
            self.candidate = None


class FeedTests(unittest.TestCase):
    def test_live_snapshot(self):
        with open(os.path.join(ROOT, 'tests', 'live-feed-snapshot.json'), 'rb') as f:
            self.assertEqual(b.parse_feed(f.read()), set([
                '5.161.118.194', '5.161.90.230', '167.254.229.55', '167.254.229.56',
                '172.232.161.24', '172.232.176.119', '178.156.217.188', '178.156.210.11',
                '5.223.56.56', '5.223.60.188', '5.223.73.226', '5.223.75.121',
                '45.79.236.121', '172.105.162.156', '192.53.169.77', '194.195.248.157',
                '91.98.38.26', '91.99.189.210', '168.119.246.194', '172.104.157.4',
                '192.46.238.37', '195.63.225.173', '195.63.225.174']))

    def test_combines_all_regions_filters_v6_and_deduplicates(self):
        raw = json.dumps({'as': ['8.8.8.8', '2600:abcd::1'],
                          'au': ['1.1.1.1'], 'eu': ['8.8.8.8'],
                          'us': ['1.1.1.1']}).encode('utf-8')
        self.assertEqual(b.parse_feed(raw), NEW)

    def test_validates_ipv4_entries_in_every_region(self):
        raw = json.dumps({'as': ['8.8.8.8'], 'au': ['10.0.0.1'],
                          'eu': [], 'us': ['1.1.1.1']}).encode('utf-8')
        with self.assertRaises(b.UpdateError):
            b.parse_feed(raw)

    def test_rejects_unsafe_or_malformed_members(self):
        for address in ('0.0.0.0', '10.0.0.1', '100.64.0.1', '127.0.0.1',
                        '169.254.1.2', '172.16.1.1', '192.0.0.1', '192.0.2.1',
                        '192.88.99.1', '192.168.1.1', '198.18.0.1', '198.51.100.1',
                        '203.0.113.2', '224.0.0.1', '240.0.0.1', '255.255.255.255',
                        '1.2.3.256', '01.2.3.4', '1.2.3.4/32', '1.2.3.4-1.2.3.5',
                        '1.2.3.4\n', '1.2.3.4; reboot', 'localhost', '::NOT-IP',
                        'fe80::1%eth0', None, 1, {}, []):
            with self.assertRaises(b.UpdateError):
                b.parse_feed(feed(['8.8.8.8', '1.1.1.1', address]))

    def test_rejects_invalid_schema_or_count(self):
        for raw in (b'', b'not JSON', b'[]', b'{}', b'{"US":["1.1.1.1"]}',
                    b'{"us":null}', b'{"us":["::1"]}', b'{"us":["8.8.8.8"]}',
                    json.dumps({'as': [], 'au': [], 'eu': [], 'us': ['8.8.8.8'],
                                'other': []}).encode('utf-8'),
                    json.dumps({'as': [], 'au': [], 'eu': []}).encode('utf-8'),
                    json.dumps({'as': [], 'au': {}, 'eu': [], 'us': []}).encode('utf-8'),
                    b'{"us":[],"us":["1.1.1.1","8.8.8.8"]}', b' ' * 65537,
                    feed(['11.0.0.%d' % i for i in range(1, 66)]),
                    feed(['1.1.1.1'] * 129)):
            with self.assertRaises(b.UpdateError):
                b.parse_feed(raw)

    def test_parse_current(self):
        text = ("set firewall group address-group Better-Stack-IPv4 address '8.8.8.8'\n"
                "set firewall group address-group Better-Stack-IPv4 address 9.9.9.9\n"
                "set firewall group address-group Other address 10.0.0.1\n"
                "set firewall group address-group Better-Stack-IPv4 description 'test'\n"
                "set firewall name WAN_LOCAL rule 20 action accept")
        self.assertEqual(b.parse_current(text), OLD)
        for text in ('', "set firewall group address-group Better-Stack-IPv4 address 0.0.0.0",
                     "set firewall group address-group Better-Stack-IPv4 address '8.8.8.8' extra"):
            with self.assertRaises(b.UpdateError):
                b.parse_current(text)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp()
        self.marker = os.path.join(self.temp, 'pending')

    def tearDown(self):
        shutil.rmtree(self.temp)

    def verbs(self, edge):
        return [args[0] for args in edge.calls]

    def test_dry_run_read_only(self):
        edge = FakeEdge()
        b.sync(edge, NEW, self.marker, True)
        self.assertEqual(edge.calls, [])
        self.assertEqual(edge.active, OLD)
        self.assertFalse(os.path.exists(self.marker))

    def test_no_change_no_write(self):
        edge = FakeEdge()
        b.sync(edge, OLD, self.marker)
        self.assertEqual(edge.calls, [])

    def test_update_order_and_scope(self):
        edge = FakeEdge()
        b.sync(edge, NEW, self.marker)
        self.assertEqual(self.verbs(edge), ['begin', 'set', 'delete', 'commit', 'save', 'end'])
        self.assertEqual(edge.calls[1], tuple(['set'] + b.PREFIX + ['1.1.1.1']))
        self.assertEqual(edge.calls[2], tuple(['delete'] + b.PREFIX + ['9.9.9.9']))
        self.assertEqual(edge.active, NEW)
        self.assertFalse(os.path.exists(self.marker))

    def test_begin_error_no_changes(self):
        edge = FakeEdge(fail='begin')
        with self.assertRaises(subprocess.CalledProcessError):
            b.sync(edge, NEW, self.marker)
        self.assertEqual(self.verbs(edge), ['begin'])
        self.assertEqual(edge.active, OLD)

    def test_set_delete_fail_before_commit(self):
        for verb in ('set', 'delete'):
            edge = FakeEdge(fail=verb)
            with self.assertRaises(subprocess.CalledProcessError):
                b.sync(edge, NEW, self.marker)
            self.assertNotIn('commit', self.verbs(edge))
            self.assertNotIn('save', self.verbs(edge))
            self.assertEqual(edge.calls[-1], ('end',))
            self.assertEqual(edge.active, OLD)
            self.assertFalse(os.path.exists(self.marker))

    def test_drift_before_commit(self):
        edge = FakeEdge(drift=True)
        with self.assertRaises(b.UpdateError):
            b.sync(edge, NEW, self.marker)
        self.assertNotIn('commit', self.verbs(edge))
        self.assertFalse(os.path.exists(self.marker))

    def test_commit_error_blocks_retries(self):
        edge = FakeEdge(fail='commit')
        with self.assertRaises(subprocess.CalledProcessError):
            b.sync(edge, NEW, self.marker)
        self.assertNotIn('save', self.verbs(edge))
        self.assertTrue(os.path.exists(self.marker))
        with self.assertRaises(b.UpdateError):
            b.sync(FakeEdge(), NEW, self.marker)

    def test_post_commit_mismatch_not_saved(self):
        edge = FakeEdge(bad_commit=True)
        with self.assertRaises(b.UpdateError):
            b.sync(edge, NEW, self.marker)
        self.assertNotIn('save', self.verbs(edge))
        self.assertTrue(os.path.exists(self.marker))

    def test_save_failure_retains_pending(self):
        edge = FakeEdge(fail='save')
        with self.assertRaises(subprocess.CalledProcessError):
            b.sync(edge, NEW, self.marker)
        self.assertEqual(edge.active, NEW)
        with open(self.marker) as f:
            self.assertEqual(set(json.load(f)['previous']), OLD)
        self.assertTrue(os.path.exists(self.marker))

    def test_end_failure_retains_pending(self):
        edge = FakeEdge(fail='end')
        with self.assertRaises(subprocess.CalledProcessError):
            b.sync(edge, NEW, self.marker)
        self.assertTrue(os.path.exists(self.marker))

    def test_bad_desired_never_stages(self):
        edge = FakeEdge()
        with self.assertRaises(b.UpdateError):
            b.sync(edge, set(['1.1.1.1', '127.0.0.1']), self.marker)
        self.assertEqual(edge.calls, [])


class LockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp()
        self.path = os.path.join(self.temp, 'lock')

    def tearDown(self):
        shutil.rmtree(self.temp)

    def test_symlink_rejected(self):
        target = os.path.join(self.temp, 'target')
        with open(target, 'w') as f:
            f.write('untouched')
        os.symlink(target, self.path)
        with self.assertRaises(OSError):
            b.secure_lock(self.path)
        with open(target) as f:
            self.assertEqual(f.read(), 'untouched')

    @unittest.skipUnless(os.geteuid() == 0, 'root ownership required')
    def test_lock_contention_and_release(self):
        fd = b.secure_lock(self.path)
        try:
            with self.assertRaises(b.UpdateError):
                b.secure_lock(self.path)
        finally:
            os.close(fd)
        os.close(b.secure_lock(self.path))


class CurlTests(unittest.TestCase):
    def test_fetch_rejects_non200_nonzero_and_oversize(self):
        import io
        payload = feed(['1.1.1.1', '8.8.8.8'])
        old = b.subprocess.Popen
        try:
            for body, code in ((payload + b'\n302', 0),
                               (payload + b'\n200', 35),
                               (b' ' * (b.MAX_BYTES + 5), 0)):
                class FakeProc(object):
                    def __init__(self, *args, **kwargs):
                        self.stdout = io.BytesIO(body)
                        self.killed = False
                    def wait(self):
                        return code
                    def poll(self):
                        return code
                    def kill(self):
                        self.killed = True
                b.subprocess.Popen = FakeProc
                with self.assertRaises(b.UpdateError):
                    b.download()
        finally:
            b.subprocess.Popen = old

    def test_http_and_tls_flags(self):
        args_seen = []
        saved = b.subprocess.Popen

        class FakeProc(object):
            def __init__(self, args, **kwargs):
                import io
                args_seen.append((args, kwargs))
                self.stdout = io.BytesIO(feed(['1.1.1.1', '8.8.8.8']) + b'\n200')
            def wait(self):
                return 0
            def poll(self):
                return 0
        try:
            b.subprocess.Popen = FakeProc
            self.assertEqual(b.parse_feed(b.download()), NEW)
        finally:
            b.subprocess.Popen = saved
        args, kwargs = args_seen[0]
        self.assertEqual(args[1], '-q')
        for flag in ('--ipv4', '--fail', '--tlsv1.2', '--proto', '=https'):
            self.assertIn(flag, args)
        for bad in ('-k', '--insecure', '-L', '--location'):
            self.assertNotIn(bad, args)
        self.assertNotIn('https_proxy', kwargs['env'])


if __name__ == '__main__':
    unittest.main()
