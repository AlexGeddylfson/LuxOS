"""A stand-in for the home server's Poly, with accounts, for the tests: what it was sent is kept."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PEOPLE = {'sam': ('right-password', 'Sam')}


class Fake(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, login=True):
        super().__init__(('127.0.0.1', 0), Handler)
        self.login, self.keys, self.seen, self.starting = login, {}, [], 0
        self.voices, self.uploads, self.files = {}, [], {}
        self.personas = {'poly': {'id': 'poly', 'name': 'Poly', 'prompt_text': '', 'phone_voice': 'kokoro:bf_emma', 'built_in': True},
                         'glados': {'id': 'glados', 'name': 'GLaDOS', 'prompt_text': 'Cake.', 'phone_voice': 'glados', 'built_in': True},
                         'persona_abc': {'id': 'persona_abc', 'name': 'Archie', 'prompt_text': 'A gardener.', 'phone_voice': '', 'built_in': False}}
        self.chats = {'c1': [{'type': 'user', 'content': 'What is on today?'}, {'type': 'assistant', 'content': 'Lunch with **Ann**.'}]}
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def address(self):
        return 'http://127.0.0.1:{}'.format(self.server_address[1])


class Handler(BaseHTTPRequestHandler):
    def voice_upload(self):
        import email.parser
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self.server.seen.append(('POST', self.path, self.headers.get('Authorization', ''), {}))
        if self.server.login and not self.person():
            return self.reply(401, {'error': 'Sign in.', 'login': '/login'})
        message = email.parser.BytesParser().parsebytes(b'Content-Type: ' + self.headers['Content-Type'].encode() + b'\r\n\r\n' + raw)
        fields = {part.get_param('name', header='content-disposition'): part.get_payload(decode=True) for part in message.get_payload()}
        self.server.uploads.append(fields)
        voice = {'id': 'abcdef123456', 'name': fields['name'].decode(), 'voice': 'own:abcdef123456', 'seconds': 12.0}
        self.server.voices[voice['id']] = voice
        return self.reply(200, voice)

    def log_message(self, *_):
        pass

    def reply(self, status, body, headers=()):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def person(self):
        said = self.headers.get('Authorization', '')
        return self.server.keys.get(said[7:]) if said.startswith('Bearer ') else None

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')

    def do_GET(self):
        self.server.seen.append(('GET', self.path, self.headers.get('Authorization', '')))
        if self.path == '/health':
            return self.reply(200, {'ok': True, 'login': self.server.login})
        if self.server.login and not self.person():
            return self.reply(401, {'error': 'Sign in.', 'login': '/login'})
        if self.path == '/api/phone-agents':
            return self.reply(200, {'agents': [{'id': 'poly', 'name': 'Poly', 'voice': 'kokoro:bf_emma'}, {'id': 'glados', 'name': 'GLaDOS', 'voice': 'glados'}]})
        if self.path == '/api/personas':
            return self.reply(200, {'personas': list(self.server.personas.values())})
        if self.path == '/auth/me':
            return self.reply(200, {'person': {'name': self.person(), 'level': 'user'}})
        if self.path == '/api/voices/own':
            return self.reply(200, {'enabled': True, 'voices': list(self.server.voices.values())})
        if self.path == '/api/studio/progress':
            return self.reply(200, [{'job': 'abc', 'chat': 's1', 'kind': 'video', 'percent': 40, 'stage': ''}, {'job': 'bad'}])
        if self.path == '/api/sessions':
            return self.reply(200, [{'id': chat, 'last_ts': '2026-12-27T14:05:00', 'preview': said[0]['content'], 'persona_name': 'Poly'}
                                    for chat, said in self.server.chats.items()])
        if self.path == '/api/uploads/made-abc.flac':      # what a LuxOS computer made for a chat
            self.send_response(200)
            self.send_header('Content-Type', 'audio/flac')
            self.send_header('Content-Length', '9')
            self.end_headers()
            return self.wfile.write(b'fLaC-song')
        if self.path == '/api/made':
            return self.reply(200, [{'name': 'red amp', 'type': 'image', 'stored_name': 'made-amp.png', 'session_id': 'c1',
                                     'ts': 1798600000.0, 'chat': 'What is on today?', 'here': True}, {'name': 'no file'}])
        if self.path.startswith('/api/sessions/') and '/messages' in self.path:
            chat = self.path.split('/')[3]
            return self.reply(200, self.server.chats.get(chat, []) + [{'type': 'tool', 'name': 'x'}])
        self.reply(404, {'error': 'no'})

    def do_PUT(self):
        body = self.body()
        self.server.seen.append(('PUT', self.path, self.headers.get('Authorization', ''), body))
        if self.server.login and not self.person():
            return self.reply(401, {'error': 'Sign in.', 'login': '/login'})
        persona = self.server.personas.get(self.path.split('/')[3]) if self.path.startswith('/api/personas/') else None
        if not persona:
            return self.reply(404, {'error': 'persona not found'})
        persona.update(name=body['name'], prompt_text=body.get('prompt_text', ''), phone_voice=body.get('phone_voice', persona['phone_voice']))
        return self.reply(200, {'ok': True, 'persona': persona})

    def do_DELETE(self):
        self.server.seen.append(('DELETE', self.path, self.headers.get('Authorization', '')))
        if self.server.login and not self.person():
            return self.reply(401, {'error': 'Sign in.', 'login': '/login'})
        if self.path.startswith('/api/voices/own/'):
            self.server.voices.pop(self.path.split('/')[4], None)
            return self.reply(200, {'ok': True})
        if self.path.startswith('/api/personas/'):
            gone = self.server.personas.get(self.path.split('/')[3])
            if not gone or gone['built_in']:
                return self.reply(400, {'error': 'cannot delete a built-in persona'})
            del self.server.personas[gone['id']]
            return self.reply(200, {'ok': True})
        if self.path.startswith('/api/sessions/'):
            self.server.chats.pop(self.path.split('/')[3], None)
            return self.reply(200, {'ok': True})
        self.reply(404, {'error': 'no'})

    def file_upload(self):
        import email.parser
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self.server.seen.append(('POST', self.path, self.headers.get('Authorization', ''), {}))
        if self.server.login and not self.person():
            return self.reply(401, {'error': 'Sign in.', 'login': '/login'})
        message = email.parser.BytesParser().parsebytes(b'Content-Type: ' + self.headers['Content-Type'].encode() + b'\r\n\r\n' + raw)
        part = message.get_payload()[0]
        name, data = part.get_filename(), part.get_payload(decode=True)
        self.server.files[name] = data
        return self.reply(200, {'id': 'f1', 'name': name, 'stored_name': name, 'path': '/srv/uploads/' + name,
                                'type': 'image' if name.endswith('.png') else 'text', 'size': len(data)})

    def do_POST(self):
        if self.path == '/api/voices/own':
            return self.voice_upload()
        if self.path == '/api/upload':
            return self.file_upload()
        if self.path.startswith('/api/voices/own/') and self.path.endswith('/say'):
            body = self.body()
            self.server.seen.append(('POST', self.path, self.headers.get('Authorization', ''), body))
            import io, wave
            out = io.BytesIO()
            with wave.open(out, 'wb') as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b'\1\0' * 2400)
            data = out.getvalue()
            self.send_response(200)
            self.send_header('Content-Type', 'audio/wav')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        body = self.body()
        self.server.seen.append(('POST', self.path, self.headers.get('Authorization', ''), body))
        if self.path == '/auth/device':
            want = PEOPLE.get(body.get('name'))
            if not want or want[0] != body.get('password'):
                return self.reply(403, {'error': 'That name and password don\'t match.'})
            key = 'cd_test_{}'.format(len(self.server.keys) + 1)
            self.server.keys[key] = body['name']
            return self.reply(200, {'key': key, 'person': {'id': 1, 'name': body['name'], 'shown': want[1], 'level': 'user'}})
        if self.server.login and not self.person():
            return self.reply(401, {'error': 'Your sign-in has ended.', 'login': '/login'})
        if self.path == '/auth/logout':
            self.server.keys.pop(self.headers['Authorization'][7:], None)
            return self.reply(200, {'ok': True})
        if self.path == '/api/personas':
            made = {'id': 'persona_new', 'name': body['name'], 'prompt_text': body.get('prompt_text', ''),
                    'phone_voice': body.get('phone_voice', ''), 'built_in': False}
            self.server.personas[made['id']] = made
            return self.reply(200, {'ok': True, 'persona': made})
        if self.path.startswith('/api/sessions/') and '/fork?before_event_id=' in self.path:
            chat = self.path.split('/')[3]
            self.server.chats['c1-copy'] = list(self.server.chats.get(chat, []))
            return self.reply(200, {'ok': True, 'new_session_id': 'c1-copy'})
        if self.path == '/api/assist':
            if self.server.starting:
                self.server.starting -= 1
                return self.reply(503, {'error': 'starting'}, [('Retry-After', '2')])
            self.send_response(200)
            self.send_header('Content-Type', 'application/x-ndjson')
            self.end_headers()
            answer = ['You said: ', body.get('text', ''), '.', ' Done!'] if not body.get('image') else ['I see a picture.']
            for event in ({'type': 'session', 'id': body.get('session') or 'session_abcdefghij12'}, {'type': 'thinking', 'label': 'thinking'},
                          {}, *({'type': 'token', 'content': piece} for piece in answer),
                          {'type': 'something_new'}, {'type': 'done', 'content': ''.join(answer)}, {'type': 'run_end'}):
                self.wfile.write((json.dumps(event) + '\n').encode())
                self.wfile.flush()
            return
        self.reply(404, {'error': 'no'})
