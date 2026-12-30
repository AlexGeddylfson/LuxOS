"""Talking to the home server's Poly: its sign-in and /api/assist. The standard library only.

The key goes in the Authorization header, never in a URL. Nothing here logs it.
"""
import base64
import http.client
import json
import os
import socket
import ssl
import urllib.parse

TIMEOUT = 15          # seconds to connect, and between lines of an answer (the server sends {} every 15)
ANSWER_WAIT = 130
MOST_UPLOAD = 40 << 20  # bytes in one file sent with a question


class Trouble(Exception):
    """Something to show the person, in words."""


class SignIn(Trouble):
    """The key is wrong or has ended: ask for the password again."""


class Starting(Trouble):
    def __init__(self, seconds):
        super().__init__("Poly is starting. Trying again in {} seconds.".format(seconds))
        self.seconds = seconds


class Unreachable(Trouble):
    pass


def words(body, fallback):
    try:
        said = json.loads(body).get('error')
        if isinstance(said, dict):
            said = said.get('message')
        return str(said) if said else fallback
    except (ValueError, AttributeError):
        return fallback


class Poly:
    def __init__(self, server, key=''):
        self.server, self.key = server.rstrip('/'), key
        parts = urllib.parse.urlsplit(self.server)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise Trouble("That isn't an address. It looks like http://server:8899.")
        self.https, self.host, self.port = parts.scheme == 'https', parts.hostname, parts.port

    def connection(self, timeout):
        if self.https:
            return http.client.HTTPSConnection(self.host, self.port, timeout=timeout, context=ssl.create_default_context())
        return http.client.HTTPConnection(self.host, self.port, timeout=timeout)

    def request(self, method, path, body=None, timeout=TIMEOUT, key=True, content_type=None):
        """The open response, after the status is checked. body: a dict (sent as JSON) or bytes."""
        headers = {'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = content_type or 'application/json'
        if key and self.key:
            headers['Authorization'] = 'Bearer ' + self.key
        connection = self.connection(timeout)
        try:
            connection.request(method, path, body=body if body is None or isinstance(body, bytes) else json.dumps(body), headers=headers)
            response = connection.getresponse()
        except (OSError, http.client.HTTPException) as e:
            connection.close()
            raise Unreachable("Can't reach Poly at {} ({}).".format(self.server, type(e).__name__ if not str(e) else e))
        if response.status == 200:
            response.connection = connection
            return response
        text = response.read(20000).decode('utf-8', 'replace')
        connection.close()
        if response.status == 401:
            raise SignIn(words(text, 'Sign in again.'))
        if response.status == 503 and response.getheader('Retry-After', '').isdigit():
            raise Starting(int(response.getheader('Retry-After')))
        raise Trouble(words(text, 'Poly said {}.'.format(response.status)))

    def json(self, method, path, body=None, key=True):
        response = self.request(method, path, body, key=key)
        try:
            return json.loads(response.read(2_000_000))
        except ValueError:
            raise Trouble("Poly's answer didn't make sense.")
        finally:
            response.connection.close()

    # ── signing in ──

    def health(self):
        """{'ok': True, 'login': True} on a server with accounts."""
        try:
            return self.json('GET', '/health', key=False)
        except Trouble:
            raise
        except Exception:
            return {}

    def sign_in(self, name, password, device):
        """The key and who it is for. The password goes nowhere else."""
        try:
            got = self.json('POST', '/auth/device', {'name': name, 'password': password, 'device': device}, key=False)
        except SignIn as e:
            raise Trouble(str(e))
        if not isinstance(got, dict) or not str(got.get('key', '')).startswith('cd_'):
            raise Trouble("Poly didn't give a key.")
        return got['key'], got.get('person') or {}

    def me(self):
        return self.json('GET', '/auth/me')

    def sign_out(self):
        """Ends this key on the server. Forgetting it is the caller's part, whatever happens here."""
        try:
            self.json('POST', '/auth/logout', {})
        except Trouble:
            pass

    # ── asking ──

    def agents(self):
        """Every agent on the server, the phone's default one first: id, name, voice, prompt_text, built_in,
        on_phone. An older server tells only the phone's."""
        phone = self.json('GET', '/api/phone-agents')
        on_phone = [a for a in phone.get('agents', []) if isinstance(a, dict) and a.get('id')]
        try:
            everyone = [p for p in self.json('GET', '/api/personas').get('personas', []) if isinstance(p, dict) and p.get('id')]
        except Trouble:
            return [dict(a, on_phone=True) for a in on_phone]
        phone_ids = [a['id'] for a in on_phone]
        listed = [dict(p, voice=p.get('phone_voice') or '', on_phone=p['id'] in phone_ids) for p in everyone]
        return sorted(listed, key=lambda a: (a['id'] not in phone_ids[:1], not a['on_phone'], str(a.get('name') or '').lower()))

    def save_agent(self, agent, name, prompt_text, voice):
        """Its name, instructions and voice ('' for the usual one). The rest of it, like its tools, stays."""
        body = {'name': name, 'prompt_text': prompt_text, 'phone_voice': voice}
        return self.json('PUT', '/api/personas/' + urllib.parse.quote(agent, safe=''), body).get('persona') or {}

    def add_agent(self, name, prompt_text, voice=''):
        made = self.json('POST', '/api/personas', {'name': name, 'prompt_text': prompt_text, 'phone_voice': voice})
        return made.get('persona') or {} if isinstance(made, dict) else {}

    def remove_agent(self, agent):
        self.json('DELETE', '/api/personas/' + urllib.parse.quote(agent, safe=''))

    def studio_progress(self):
        """How far the pictures, videos and songs being made are: job, chat, kind, percent, stage. [] from an
        older Poly without it."""
        try:
            got = self.json('GET', '/api/studio/progress')
        except Trouble:
            return []
        return [one for one in got if isinstance(one, dict) and isinstance(one.get('percent'), int)] if isinstance(got, list) else []

    def chats(self):
        """Past chats, newest first: id, last_ts, preview, persona_name."""
        got = self.json('GET', '/api/sessions')
        return [c for c in got if isinstance(c, dict) and c.get('id')] if isinstance(got, list) else []

    def messages(self, chat, last=30):
        """What was said in a chat: the question and answer steps (type user or assistant, content)."""
        got = self.json('GET', '/api/sessions/{}/messages?last={}'.format(urllib.parse.quote(chat, safe=''), int(last)))
        return [m for m in got if isinstance(m, dict) and m.get('type') in ('user', 'assistant') and m.get('content')] \
            if isinstance(got, list) else []

    def made(self, stored_name, folder):
        """A picture, video or song the user's computer made for a chat (Poly's Studio): kept in `folder`,
        once. Returns its path."""
        name = os.path.basename(stored_name)
        if not name or name.startswith('.'):
            raise Trouble('That file has no name.')
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            os.makedirs(folder, exist_ok=True)
            response = self.request('GET', '/api/uploads/' + urllib.parse.quote(name), timeout=120)
            try:
                with open(path + '.part', 'wb') as out:
                    while True:
                        part = response.read(1 << 20)
                        if not part:
                            break
                        out.write(part)
            finally:
                response.connection.close()
            os.replace(path + '.part', path)
        return path

    def made_list(self):
        """Everything Poly made, newest first: name, type, stored_name, session_id, ts, chat, here."""
        got = self.json('GET', '/api/made')
        return [m for m in got if isinstance(m, dict) and m.get('stored_name')] if isinstance(got, list) else []

    def branch(self, chat, message_id):
        """A new chat with everything up to and with that message. Returns its id."""
        got = self.json('POST', '/api/sessions/{}/fork?before_event_id={}'.format(
            urllib.parse.quote(chat, safe=''), int(message_id) + 1))
        if not isinstance(got, dict) or not got.get('new_session_id'):
            raise Trouble(str((got or {}).get('error') or 'That chat could not be copied.'))
        return got['new_session_id']

    def upload(self, path):
        """A file for the next question (a picture, a text, anything): what /api/upload answers."""
        size = os.path.getsize(path)
        if size > MOST_UPLOAD:
            raise Trouble('{} is too big to send ({} MB; {} MB at most).'.format(
                os.path.basename(path), size >> 20, MOST_UPLOAD >> 20))
        with open(path, 'rb') as file:
            data = file.read()
        boundary = 'polyfile' + base64.b16encode(os.urandom(8)).decode().lower()
        name = os.path.basename(path).replace('"', '').replace('\r', '').replace('\n', '')[:120] or 'file'
        body = ('--{}\r\nContent-Disposition: form-data; name="file"; filename="{}"\r\n'
                'Content-Type: application/octet-stream\r\n\r\n'.format(boundary, name).encode('utf-8')
                + data + '\r\n--{}--\r\n'.format(boundary).encode())
        response = self.request('POST', '/api/upload', body, timeout=180,
                                content_type='multipart/form-data; boundary=' + boundary)
        try:
            got = json.loads(response.read(100000))
        except ValueError:
            raise Trouble("Poly's answer didn't make sense.")
        finally:
            response.connection.close()
        if not isinstance(got, dict) or not got.get('path'):
            raise Trouble(str((got or {}).get('error') or 'The file was not taken.'))
        return got

    def forget(self, chat):
        self.json('DELETE', '/api/sessions/{}'.format(urllib.parse.quote(chat, safe='')))

    # ── own voices, cloned on the server from a short recording ──

    def own_voices(self):
        """{'enabled': bool, 'voices': [{id, name, voice: 'own:<id>', seconds}]}"""
        got = self.json('GET', '/api/voices/own')
        return got if isinstance(got, dict) else {'enabled': False, 'voices': []}

    def add_voice(self, name, sound, file_name='sample.wav', said=''):
        """A new voice from a recording (bytes of any common sound file). Returns the voice."""
        boundary = 'polyvoice' + base64.b16encode(os.urandom(8)).decode().lower()
        parts = []
        for field, value in (('name', name), ('said', said)):
            parts.append('--{}\r\nContent-Disposition: form-data; name="{}"\r\n\r\n{}\r\n'.format(boundary, field, value).encode())
        safe = ''.join(c for c in file_name if c.isalnum() or c in '._-')[:60] or 'sample.wav'
        parts.append('--{}\r\nContent-Disposition: form-data; name="sample"; filename="{}"\r\nContent-Type: application/octet-stream\r\n\r\n'
                     .format(boundary, safe).encode() + sound + b'\r\n')
        parts.append('--{}--\r\n'.format(boundary).encode())
        response = self.request('POST', '/api/voices/own', b''.join(parts), timeout=180,
                                content_type='multipart/form-data; boundary=' + boundary)
        try:
            return json.loads(response.read(100000))
        except ValueError:
            raise Trouble("Poly's answer didn't make sense.")
        finally:
            response.connection.close()

    def remove_voice(self, voice_id):
        self.json('DELETE', '/api/voices/own/' + urllib.parse.quote(voice_id, safe=''))

    def say_own(self, voice_id, text, speed=1.0):
        """A WAV (bytes) of text in one of the person's own voices."""
        response = self.request('POST', '/api/voices/own/{}/say'.format(urllib.parse.quote(voice_id, safe='')),
                                {'text': text[:600], 'speed': speed}, timeout=120)
        try:
            return response.read(50_000_000)
        finally:
            response.connection.close()

    def ask(self, text, session='', agent='', spoken=False, image=None, screen_text='', asked=None, thinking=None,
            attachments=None):
        """The answer's events, one dict each, as they come. `asked` (an Asked) can cut it off."""
        body = {'text': text[:4000], 'spoken': bool(spoken)}
        if session:
            body['session'] = session
        if agent:
            body['agent'] = agent
            body['any_agent'] = True        # a computer may talk to any of them; the phone only to its own
        if thinking is not None:
            body['thinking'] = bool(thinking)
        if image:
            body['image'] = base64.b64encode(image).decode('ascii')
            body['image_is'] = 'screen'
        if screen_text:
            body['screen_text'] = screen_text
        if attachments:
            body['attachments'] = attachments       # what upload() answered, one each
        response = self.request('POST', '/api/assist', body, timeout=ANSWER_WAIT)
        if asked is not None:
            asked.response = response
        try:
            while True:
                try:
                    line = response.readline(1_000_000)
                except (OSError, http.client.HTTPException, socket.timeout, AttributeError, ValueError):
                    if asked is not None and asked.dropped:
                        return
                    raise Unreachable('The answer stopped coming.')
                if not line:
                    return
                if asked is not None and asked.dropped:
                    return
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get('type'):
                    yield event
                    if event['type'] == 'run_end':
                        return
        finally:
            response.connection.close()


class Asked:
    """A question on its way: drop() stops reading its answer."""

    def __init__(self):
        self.dropped, self.response = False, None

    def drop(self):
        self.dropped = True
        response = self.response
        if response is not None:
            try:
                response.connection.sock.shutdown(socket.SHUT_RDWR)
            except (OSError, AttributeError):
                pass
