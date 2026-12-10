#!/usr/bin/env python3
"""Local ARIB-to-DVB bridge. No audio/video encoding or arbitrary URL input."""
import json
import logging
import os
import re
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
MIRAKURUN_URL = os.environ.get('MIRAKURUN_URL', 'http://127.0.0.1:40772').rstrip('/')
BIND = os.environ.get('ARIB_BIND', '127.0.0.1')
PORT = int(os.environ.get('ARIB_PORT', '40777'))
REMUX = os.environ.get('ARIB_REMUX_BINARY', str(ROOT / 'bin/arib-remux'))
MAX_STREAMS = int(os.environ.get('ARIB_MAX_STREAMS', '4'))
SLOTS = threading.BoundedSemaphore(MAX_STREAMS)


def load_overrides(path):
    if not path:
        return {}
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError('Service overrides must be a JSON object')
    result = {}
    for sid, url in data.items():
        if not str(sid).isdigit() or not isinstance(url, str) or urlsplit(url).scheme != 'http':
            raise ValueError('Overrides require numeric service IDs and HTTP URLs')
        result[int(sid)] = url
    return result


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def do_GET(self):
        if self.path == '/health':
            body = json.dumps({'status': 'ok', 'subtitle': 'ARIB to DVB bitmap',
                               'audio_video': 'copy', 'max_streams': MAX_STREAMS}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        match = re.fullmatch(r'/live/(\d+)\.ts', self.path)
        if not match or int(match[1]) not in self.server.services:
            self.send_error(404)
            return
        if not SLOTS.acquire(blocking=False):
            self.send_error(503, 'All ARIB conversion slots are occupied')
            return
        proc = None
        try:
            sid = int(match[1])
            source = self.server.overrides.get(sid, f'{MIRAKURUN_URL}/api/services/{sid}/stream')
            proc = subprocess.Popen([REMUX, source, 'pipe:1'], stdout=subprocess.PIPE,
                                    stderr=None, bufsize=0)
            first = proc.stdout.read(32768)
            if not first:
                self.send_error(502, 'No stream received')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'video/mp2t')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(first)
            while True:
                chunk = proc.stdout.read(32768)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        finally:
            if proc:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
            SLOTS.release()


class Server(ThreadingHTTPServer):
    daemon_threads = True


def main():
    with urllib.request.urlopen(MIRAKURUN_URL + '/api/services', timeout=10) as response:
        services = {int(s['id']) for s in json.load(response)}
    if not Path(REMUX).is_file():
        raise SystemExit('arib-remux がありません。ネイティブヘルパーを配置してください。')
    server = Server((BIND, PORT), Handler)
    server.services = services
    server.overrides = load_overrides(os.environ.get('ARIB_SERVICE_OVERRIDES_FILE'))
    logging.basicConfig(level=logging.INFO)
    with server:
        server.serve_forever()


if __name__ == '__main__':
    main()
