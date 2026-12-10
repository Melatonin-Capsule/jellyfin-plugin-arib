import importlib.util
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('arib_bridge', Path(__file__).parents[1] / 'bridge_server.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class FakeProcess:
    def __init__(self, *args, **kwargs):
        self.stdout = io.BytesIO(b'\x47' + b'\x00' * 187)
    def terminate(self): pass
    def wait(self, timeout=None): return 0


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.server = bridge.Server(('127.0.0.1', 0), bridge.Handler)
        self.server.services = {123}
        self.server.overrides = {}
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = 'http://127.0.0.1:' + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_unknown_service_and_url_parameters_do_not_open_process(self):
        with patch.object(bridge.subprocess, 'Popen') as process:
            for path in ['/live/999.ts', '/live/123.ts?url=http://example.invalid', '/live/../file.ts']:
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(self.base + path)
                self.assertEqual(error.exception.code, 404)
            process.assert_not_called()

    def test_known_service_uses_configured_source_and_streams_ts(self):
        self.server.overrides = {123: 'http://127.0.0.1:12345/dual-mono.ts'}
        with patch.object(bridge.subprocess, 'Popen', side_effect=FakeProcess) as process:
            with urllib.request.urlopen(self.base + '/live/123.ts') as response:
                self.assertEqual(response.headers.get_content_type(), 'video/mp2t')
                self.assertEqual(len(response.read()), 188)
            self.assertEqual(process.call_args.args[0][1], 'http://127.0.0.1:12345/dual-mono.ts')

    def test_override_schema_requires_local_configured_http_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'overrides.json'
            path.write_text(json.dumps({'123': 'file:///etc/passwd'}))
            with self.assertRaises(ValueError):
                bridge.load_overrides(path)
