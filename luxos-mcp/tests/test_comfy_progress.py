"""comfy_progress against a small websocket that speaks like ComfyUI."""
import json
import os
import socket
import struct
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from luxos_mcp import comfy_progress  # noqa: E402


def frame(text):
    data = text.encode()
    head = bytes([0x81, len(data)]) if len(data) < 126 else bytes([0x81, 126]) + struct.pack('>H', len(data))
    return head + data


class Progress(unittest.TestCase):
    def serve(self, messages):
        server = socket.socket()
        server.bind(('127.0.0.1', 0))
        server.listen(1)

        def run():
            conn, _ = server.accept()
            asked = b''
            while b'\r\n\r\n' not in asked:
                asked += conn.recv(1024)
            self.asked = asked.decode()
            conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            time.sleep(0.2)
            conn.sendall(bytes([0x82, 3]) + b'\x00\x01\x02')        # a preview picture: ignored
            for message in messages:
                conn.sendall(frame(json.dumps(message)))
            time.sleep(0.3)
            conn.close()
            server.close()
        threading.Thread(target=run, daemon=True).start()
        return 'http://127.0.0.1:{}'.format(server.getsockname()[1])

    def test_steps_and_the_end(self):
        job = 'p1'
        messages = [{'type': 'execution_cached', 'data': {'nodes': ['1', '2'], 'prompt_id': job}},
                    {'type': 'executing', 'data': {'node': '3', 'prompt_id': job}},
                    {'type': 'progress', 'data': {'value': 5, 'max': 20, 'prompt_id': job}},
                    {'type': 'progress', 'data': {'value': 3, 'max': 20, 'prompt_id': 'someone-else'}},
                    {'type': 'progress', 'data': {'value': 20, 'max': 20, 'prompt_id': job}},
                    {'type': 'executed', 'data': {'node': '3', 'prompt_id': job}},
                    {'type': 'executing', 'data': {'node': None, 'prompt_id': job}}]
        told = []
        address = self.serve(messages)
        watch = comfy_progress.Watch(address, 'me', nodes=5, told=told.append)
        watch.follow(job, 5)
        time.sleep(1)
        watch.close()
        self.assertIn('clientId=me', self.asked)
        percents = [one['percent'] for one in told]
        self.assertEqual(percents, sorted(percents))           # never back
        self.assertEqual(percents[-1], 100)
        self.assertIn((5, 20), [(one['step'], one['steps']) for one in told])
        self.assertNotIn((3, 20), [(one['step'], one['steps']) for one in told])

    def test_no_comfyui_no_progress(self):
        watch = comfy_progress.Watch('http://127.0.0.1:9', 'me', told=lambda said: self.fail(said))
        watch.follow('p', 3)
        watch.close()


if __name__ == '__main__':
    unittest.main()
