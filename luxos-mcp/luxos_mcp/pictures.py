"""Pictures and videos for the Crane server of this computer, made by ComfyUI, and songs made by ACE
Music. Only Crane gets these tools: crane-server starts "luxos-mcp pictures".

Which workflow makes them is the person's choice, in ComfyUI's "Settings for Crane" (comfyui settings,
kept in ~/.config/comfyui.json as "pictures" and "videos"). Pictures may also be "the best picture model
there is"; videos always come from the workflow chosen for them.

A picture takes a minute or two, so Crane waits for it. A video can take far longer than Crane waits for
any tool, so it is a job of its own (a user unit, luxos-crane-job-ID): the tool starts it and answers at
once, the job begins when Crane has finished answering, and the person gets a notice when it is done. No
clock ends it: it is watched instead (Watch), and ends when ComfyUI stops, drops the job, or the card
stays idle. The card is lent for 8 hours at most, the backstop if everything else failed.

A song is a job the same way. ACE Music's own unit (ace-music.service, from the extra) lends the card
when it starts and gives it back when it stops; the job starts it if it isn't running, asks it for the
song over its HTTP API, and stops it again after. It is watched as ComfyUI is: its unit has to keep
running and ACE Music to keep answering.

A graphics card rarely has room for a language model and a picture model. Crane's model has nothing
to do while Crane waits for a tool, so it makes room for ComfyUI then, and is back before the answer.
luxos-lend.service does that, and puts the model back by itself if this ends early."""

import base64
import io
import json
import os
import random
import re
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import comfy_graph, comfy_progress, registry
from .models import OLLAMA, _config, fetch, mode, models_run, reserved
from .registry import ToolError, run, tool

COMFY = 'http://127.0.0.1:8188'
HERE = '/var/lib/luxos/extras/comfyui/done'
ACE_HERE = '/var/lib/luxos/extras/acemusic/done'
ACE = 'http://127.0.0.1:23765'
ACE_UNIT = 'ace-music.service'
ACE_DEAF = 5 * 60           # seconds ACE Music may not answer, once it answered, before the job counts as stuck
LENT = '/run/luxos/lent'    # the card is lent: ACE Music, a render, another picture
LEND = 'luxos-lend.service'
LONGEST = 12 * 60           # Crane waits 18 minutes at most, and the model has to load again
JOB_LEND = 'luxos-lend@480.service'     # a video job's lend: 8 hours at most, then the model comes back anyway
JOB_LONGEST = 470 * 60      # seconds; inside the lend, so the job ends and gives back before it does
QUIET_FOR = 10              # seconds the model must have nothing to answer before a job takes the card
STILL_FOR = {False: 3 * 60, True: 10 * 60}   # seconds the card may show no work before the job counts as stuck
WATCH_EVERY = 5             # seconds between looks at ComfyUI while it works
MOVING = ('.mp4', '.webm', '.mov', '.mkv', '.gif', '.webp', '.apng')
SHAPES = {'square': (1024, 1024), 'wide': (1344, 768), 'tall': (768, 1344)}
VIDEO = re.compile(r'wan|ltx|svd|hunyuan|minimax|cosmos|mochi|audio|upscal|refiner|inpaint', re.I)
ONE = threading.Lock()
STOP = {}                   # the call that is making a picture: its id, and what ends it


def cancelled(call):
    if call in STOP:
        STOP[call].set()


def comfy(path, data=None, timeout=20):
    return fetch(COMFY + path, data, timeout)


def answers(address):
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(address, timeout=3).close()
        return True
    except OSError:
        return False


# ---- what to run

def choices(nodes, node, field):
    """The files that a node of ComfyUI's can load."""
    try:
        given = nodes[node]['input']['required'][field]
    except KeyError:
        return []
    return given[0] if isinstance(given[0], list) else (given[1].get('options', []) if len(given) > 1 else [])


def first(files, pattern):
    return next((file for file in files if re.search(pattern, file, re.I)), None)


def plain(prompt, avoid, width, height, seed, steps, cfg, sampler, scheduler, loaders, model, clip, vae, latent='EmptySD3LatentImage', encode=None):
    graph = dict(loaders)
    if encode:  # it takes the text under another name
        graph['good'] = {'class_type': encode, 'inputs': {'clip': clip, 'prompt': prompt}}
        graph['bad'] = {'class_type': encode, 'inputs': {'clip': clip, 'prompt': avoid}}
    else:
        graph['good'] = {'class_type': 'CLIPTextEncode', 'inputs': {'clip': clip, 'text': prompt}}
        graph['bad'] = {'class_type': 'CLIPTextEncode', 'inputs': {'clip': clip, 'text': avoid}}
    graph['size'] = {'class_type': latent, 'inputs': {'width': width, 'height': height, 'batch_size': 1}}
    graph['make'] = {'class_type': 'KSampler', 'inputs': {
        'model': model, 'positive': ['good', 0], 'negative': ['bad', 0], 'latent_image': ['size', 0], 'seed': seed,
        'steps': steps, 'cfg': cfg, 'sampler_name': sampler, 'scheduler': scheduler, 'denoise': 1.0}}
    graph['picture'] = {'class_type': 'VAEDecode', 'inputs': {'samples': ['make', 0], 'vae': vae}}
    graph['save'] = {'class_type': 'SaveImage', 'inputs': {'images': ['picture', 0], 'filename_prefix': 'Crane'}}
    return graph


def build(nodes, prompt, avoid, width, height, seed):
    """A graph for the best model that is here and that this knows how to use."""
    whole = [file for file in choices(nodes, 'CheckpointLoaderSimple', 'ckpt_name') if not VIDEO.search(file)]
    parts = choices(nodes, 'UNETLoader', 'unet_name')
    texts, vaes = choices(nodes, 'CLIPLoader', 'clip_name'), choices(nodes, 'VAELoader', 'vae_name')

    def checkpoint(file):
        return {'files': {'class_type': 'CheckpointLoaderSimple', 'inputs': {'ckpt_name': file}}}, ['files', 0], ['files', 1], ['files', 2]

    z, text, vae = first(parts, r'z.?image'), first(texts, r'qwen.?3.?4b'), first(vaes, r'(^|/)ae\.|flux.?1?.?vae|z.?image')
    if z and text and vae:
        turbo = 'turbo' in z.lower()
        loaders = {'model': {'class_type': 'UNETLoader', 'inputs': {'unet_name': z, 'weight_dtype': 'default'}},
                   'text': {'class_type': 'CLIPLoader', 'inputs': {'clip_name': text, 'type': 'lumina2'}},
                   'vae': {'class_type': 'VAELoader', 'inputs': {'vae_name': vae}},
                   'shift': {'class_type': 'ModelSamplingAuraFlow', 'inputs': {'model': ['model', 0], 'shift': 3.0}}}
        return z, plain(prompt, avoid, width, height, seed, 8 if turbo else 30, 1.0 if turbo else 4.0, 'res_multistep', 'simple', loaders, ['shift', 0], ['text', 0], ['vae', 0])
    quick = first(whole, r'qwen.*(rapid|aio)|(rapid|aio).*qwen')
    if quick and 'TextEncodeQwenImageEditPlus' in nodes:
        return quick, plain(prompt, avoid, width, height, seed, 4, 1.0, 'euler_ancestral', 'beta', *checkpoint(quick), encode='TextEncodeQwenImageEditPlus')
    known = first(whole, r'xl|pony|illustrious|noob|juggernaut|dreamshaper')
    if known:
        fast = re.search(r'turbo|lightning|hyper|lcm', known, re.I)
        return known, plain(prompt, avoid, width, height, seed, 8 if fast else 28, 1.5 if fast else 6.0, 'euler_ancestral' if fast else 'dpmpp_2m',
                            'simple' if fast else 'karras', *checkpoint(known), latent='EmptyLatentImage')
    old = first(whole, r'sd.?1|v1-5|1\.5')
    if old:
        return old, plain(prompt, avoid, width // 2 // 8 * 8, height // 2 // 8 * 8, seed, 28, 7.0, 'dpmpp_2m', 'karras', *checkpoint(old), latent='EmptyLatentImage')
    raise ToolError('ComfyUI has no picture model that this knows how to use. The person can choose one of their own saved workflows '
                    'in ComfyUI\'s Settings for Crane (right-click ComfyUI), or in Poly\'s Settings → Studio.')


EMPTY = re.compile(r'^Empty.*Latent')
LONGEST_SIDE = 1600             # a picture given to start from is made this small first


def rework(graph, picture, strength):
    """The graph, starting from the uploaded picture instead of an empty canvas: its sampler's empty latent becomes
    the picture (scaled to the canvas's size), and strength (0.1-1) says how much it may change. False if the graph
    has no sampler that starts from an empty latent, or no way to read the picture into the model's space."""
    for name, node in list(graph.items()):
        inputs = node.get('inputs') or {}
        link = inputs.get('latent_image')
        if not ('denoise' in inputs and isinstance(link, list) and link and str(link[0]) in graph):
            continue
        canvas = graph[str(link[0])]
        if not EMPTY.match(str(canvas.get('class_type', ''))):
            continue
        vae = next((one['inputs']['vae'] for one in graph.values() if one.get('class_type') == 'VAEDecode'
                    and isinstance(one.get('inputs', {}).get('vae'), list)), None)
        if vae is None:
            return False
        size = canvas.get('inputs') or {}
        graph['crane_given'] = {'class_type': 'LoadImage', 'inputs': {'image': picture}}
        graph['crane_sized'] = {'class_type': 'ImageScale', 'inputs': {
            'image': ['crane_given', 0], 'upscale_method': 'lanczos', 'width': int(size.get('width') or 1024),
            'height': int(size.get('height') or 1024), 'crop': 'center'}}
        graph['crane_start'] = {'class_type': 'VAEEncode', 'inputs': {'pixels': ['crane_sized', 0], 'vae': vae}}
        inputs['latent_image'] = ['crane_start', 0]
        inputs['denoise'] = round(min(1.0, max(0.1, float(strength))), 2)
        return True
    return False


def small_enough(data):
    """The picture as PNG, its longest side at most LONGEST_SIDE; ToolError if it isn't a picture."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as picture:
            picture.load()
            picture = picture.convert('RGBA' if 'A' in picture.getbands() else 'RGB')
            picture.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
            out = io.BytesIO()
            picture.save(out, 'PNG')
            return out.getvalue()
    except (OSError, ValueError, ImportError) as problem:
        raise ToolError('That is not a picture this can read ({}).'.format(type(problem).__name__))


def read_picture(path):
    """A picture file the person pointed at, as bytes."""
    path = os.path.expanduser(str(path or '').strip())
    if not os.path.isfile(path):
        raise ToolError('There is no picture at {}.'.format(path))
    if os.path.getsize(path) > 40 * 1024 * 1024:
        raise ToolError('That picture is too big (over 40 MB).')
    with open(path, 'rb') as file:
        return file.read()


def own(file, prompt, avoid, width, height, seed, resize=True, info=None, picture=None):
    """The person's own workflow, with this prompt in it. A video's size and length stay the workflow's.
    Saved as ComfyUI saves them or with Export (API); info: ComfyUI's /object_info, for the first.
    picture: the name of an uploaded picture, for the workflow's Load Image nodes."""
    try:
        graph = comfy_graph.load(file)
        if not comfy_graph.is_api(graph):
            graph = comfy_graph.to_api(graph, info if info is not None else node_info())
    except (OSError, ValueError, AttributeError, TypeError) as error:
        raise ToolError('The chosen workflow {} cannot be used: {}.'.format(file, error))
    if picture:
        for node in graph.values():
            if node.get('class_type') in comfy_graph.PICTURE_IN:
                node['inputs']['image'] = picture

    def write(link, words, seen=()):
        """Follows a link back to the first text."""
        name = str(link[0]) if isinstance(link, list) and link else None
        if name not in graph or name in seen:
            return False
        inputs = graph[name]['inputs']
        for field in ('text', 'prompt', 'value', 'string', 'text_g', 'clip_l', 't5xxl'):
            if isinstance(inputs.get(field), str):
                inputs[field] = words
                for other in ('text_l', 't5xxl', 'clip_g'):
                    if isinstance(inputs.get(other), str):
                        inputs[other] = words
                return True
        return any(write(inputs[field], words, (*seen, name)) for field in inputs if isinstance(inputs[field], list))

    written = False
    for node in graph.values():
        inputs = node['inputs']
        for field in ('positive', 'conditioning'):
            if not written and field in inputs and not str(node['class_type']).startswith('Conditioning'):
                written = write(inputs[field], prompt)
        if avoid and 'negative' in inputs:
            write(inputs['negative'], avoid)
        for field in ('seed', 'noise_seed'):
            if isinstance(inputs.get(field), int):
                inputs[field] = seed
        if resize and all(isinstance(inputs.get(field), int) for field in ('width', 'height', 'batch_size')):
            inputs.update(width=width, height=height, batch_size=1)
    if not written:
        raise ToolError('This found no place for the prompt in the workflow {}.'.format(file))
    return os.path.basename(file), graph


def node_info():
    """ComfyUI's /object_info, which it answers while it runs; kept, so that Settings can tell what a workflow lacks."""
    info = comfy('/object_info', timeout=120)
    if not info:
        return info
    try:
        os.makedirs(os.path.dirname(INFO_KEPT), exist_ok=True)
        with open(INFO_KEPT + '.new', 'w') as out:
            json.dump(info, out)
        os.replace(INFO_KEPT + '.new', INFO_KEPT)
    except OSError:
        pass
    return info


INFO_KEPT = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'luxos', 'comfyui-nodes.json')


def kept_info():
    try:
        with open(INFO_KEPT) as text:
            return json.load(text) or None
    except (OSError, ValueError):
        return None


def comfy_folder():
    """The person's ComfyUI folder (models, workflows), as the comfyui command finds it."""
    try:
        with open(os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'comfyui.json')) as text:
            own_folder = json.load(text).get('folder')
        if own_folder and os.path.isdir(own_folder):
            return own_folder
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open('/var/lib/luxos/extras/comfyui-folder') as text:
            shared = text.read().strip()
        if os.path.isdir(shared):
            return shared
    except OSError:
        pass
    import glob
    user = os.path.basename(os.path.expanduser('~'))
    for pattern in ('/media/{}/*/ComfyUI'.format(user), '/run/media/{}/*/ComfyUI'.format(user), '/mnt/*/ComfyUI'):
        for place in sorted(glob.glob(pattern)):
            if os.path.isdir(os.path.join(place, 'models')):
                return place
    return os.path.expanduser('~/ComfyUI')


def workflows(info=None):
    """The person's saved workflows, for Settings: [{path, name, makes, needs_picture, problems, usable}].
    usable: for pictures, needs no picture of its own; for videos, a picture is made first if it needs one."""
    import glob
    info = info if info is not None else kept_info()
    folder = os.path.join(comfy_folder(), 'user', 'default', 'workflows')
    found = []
    for path in sorted(glob.glob(os.path.join(folder, '**', '*.json'), recursive=True), key=lambda one: one.lower()):
        try:
            told = comfy_graph.survey(comfy_graph.load(path), info)
        except (OSError, ValueError):
            continue
        problems = list(told['problems'])
        if told['makes'] == 'picture' and told['needs_picture']:
            problems.append('it changes a picture it is given')
        found.append({'path': path, 'name': os.path.relpath(path, folder)[:-5], 'makes': told['makes'],
                      'needs_picture': told['needs_picture'], 'problems': problems, 'usable': told['makes'] is not None and not problems})
    return found


def choose(changes):
    """Sets "pictures" and/or "videos" in ~/.config/comfyui.json: a workflow's path, or None (pictures: the best model)."""
    file = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'comfyui.json')
    try:
        with open(file) as text:
            settings = json.load(text)
        settings = settings if isinstance(settings, dict) else {}
    except (OSError, ValueError):
        settings = {}
    for key, value in changes.items():
        if value:
            settings[key] = value
        else:
            settings.pop(key, None)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file + '.new', 'w') as out:
        json.dump(settings, out, indent=2)
    os.replace(file + '.new', file)


def chosen(kind='pictures'):
    """The workflow file chosen for "pictures" or "videos", or None (pictures: the best model there is)."""
    file = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'comfyui.json')
    try:
        with open(file) as text:
            return json.load(text).get(kind) or None
    except (OSError, ValueError, AttributeError):
        return None


# ---- the graphics card

def free():
    """The free graphics memory in GB, if there is a card that says."""
    try:
        out = run(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], timeout=20)
        return max(int(line) for line in out.split()) / 1024
    except ToolError as problem:
        if 'stopped answering' in str(problem):
            raise    # a hung driver: nothing may be started on the card
        return None
    except ValueError:
        return None


def make_room():
    """Unloads the language models. Returns whether the main one has to come back."""
    room = free()
    if room is not None and room >= 22:
        return False
    try:
        for entry in fetch(OLLAMA + '/api/ps').get('models', []):
            fetch(OLLAMA + '/api/generate', {'model': entry['name'], 'keep_alive': 0}, timeout=60)
    except ToolError:
        pass  # it isn't running
    if run(['systemctl', 'is-active', 'luxos-model.service'], ok=(0, 1, 2, 3, 4)).strip() != 'active':
        return False
    run(['systemctl', '--no-ask-password', 'start', LEND], timeout=90)
    return True


def give_back():
    run(['systemctl', '--no-ask-password', 'stop', LEND], timeout=90)
    if mode() != 'ai':      # it comes back with AI mode
        return
    port, end = _config().get('PORT', '1234'), time.monotonic() + 240
    while not answers('http://127.0.0.1:{}/health'.format(port)) and time.monotonic() < end:
        time.sleep(1)


def card_busy():
    """Whether the graphics card is doing work now (any card, over 10 %), or None if it can't say."""
    try:
        out = run(['nvidia-smi', '--query-gpu=utilization.gpu', '--format=csv,noheader,nounits'], timeout=20)
        return max(int(line) for line in out.split()) > 10
    except (ToolError, ValueError):
        return None


def last_words():
    """The end of ComfyUI's log, for when it went wrong."""
    try:
        return subprocess.run(['journalctl', '--user', '-u', 'comfyui.service', '-n', '12', '-o', 'cat', '--no-pager'],
                              capture_output=True, text=True, timeout=20).stdout.strip()[-1500:]
    except (OSError, subprocess.SubprocessError):
        return ''


class Watch:
    """Keeps an eye on ComfyUI while it works on a job: that its service still runs, that the job is still
    queued or running, and that the graphics card is doing something. Any of those failing ends the wait at
    once, so the model isn't kept off the card for nothing."""

    def __init__(self, job, video, own_service, now=time.monotonic):
        self.job, self.video, self.own_service, self.now = job, video, own_service, now
        self.busy_at = self.lost_at = now()

    def check(self):
        if self.own_service:
            state = run(['systemctl', '--user', 'is-active', 'comfyui.service'], ok=(0, 1, 2, 3, 4)).strip()
            if state not in ('active', 'activating', 'reloading'):
                raise ToolError('ComfyUI stopped while working on it ({}).{}'.format(state, ' Its log ended: ' + last_words() if last_words() else ''))
        queue = comfy('/queue', timeout=20)
        waiting = [entry[1] for key in ('queue_running', 'queue_pending') for entry in queue.get(key, []) if len(entry) > 1]
        if self.job in waiting:
            self.lost_at = self.now()
        elif self.now() - self.lost_at > 15:        # finished meanwhile: the history says so on the next look
            raise ToolError('ComfyUI dropped the job without a result.{}'.format(' Its log ended: ' + last_words() if last_words() else ''))
        busy = card_busy()
        if busy is None or busy:
            self.busy_at = self.now()
        elif self.now() - self.busy_at > STILL_FOR[self.video]:
            raise ToolError('ComfyUI looked stuck: the graphics card did nothing for {} minutes, so it was stopped.'.format(STILL_FOR[self.video] // 60))


def made(told, video):
    """What a finished job saved: a picture, or for a video the moving file (ComfyUI's own Save Video
    nodes list it under "images", Video Helper Suite under "gifs")."""
    files = [one for output in told.get('outputs', {}).values() for key in ('images', 'gifs', 'videos', 'video')
             for one in (output.get(key) or []) if isinstance(one, dict) and one.get('filename')]
    if video:
        files = [one for one in files if os.path.splitext(one['filename'])[1].lower() in MOVING]
    return next((one for one in files if one.get('type') == 'output'), files[0] if files else None)


def wait_for(job, video, own_service, stop, end, longest):
    """Until ComfyUI has done the job, watching it (Watch). Returns its history entry."""
    watch, looked = Watch(job, video, own_service), 0
    while True:
        told = comfy('/history/' + job, timeout=60).get(job)
        if told:
            return told
        if stop.is_set():
            raise ToolError('Stopped.')
        if time.monotonic() - looked >= WATCH_EVERY:
            watch.check()
            looked = time.monotonic()
        if time.monotonic() > end:
            raise ToolError('It took longer than {} minutes, so it was stopped.'.format(longest // 60))
        time.sleep(1)


def fetch_made(told, video=None):
    """The file a finished job saved, and its ending (".png")."""
    if video is None:
        video = any(key in output for output in told.get('outputs', {}).values() for key in ('gifs', 'videos', 'video'))
    picture = made(told, video)
    if not picture:
        problem = next((part[1].get('exception_message', '') for part in told.get('status', {}).get('messages', []) if part[0] == 'execution_error'), '')
        raise ToolError('ComfyUI made nothing. ' + problem.strip()[:1500])
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            COMFY + '/view?' + urllib.parse.urlencode({key: picture.get(key, '') for key in ('filename', 'subfolder', 'type')}), timeout=300) as data:
        return data.read(), os.path.splitext(picture['filename'])[1].lower()


def free_memory():
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(
            COMFY + '/free', data=b'{"unload_models": true, "free_memory": true}', headers={'Content-Type': 'application/json'}), timeout=20).close()
    except OSError:
        pass


def upload(data, name):
    """Puts a picture in ComfyUI's input folder. Returns the name it goes by there."""
    boundary = '----luxos{:016x}'.format(random.randrange(16 ** 16))
    body = ('--{b}\r\nContent-Disposition: form-data; name="image"; filename="{n}"\r\nContent-Type: application/octet-stream\r\n\r\n'
            .format(b=boundary, n=name).encode() + data + '\r\n--{b}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{b}--\r\n'
            .format(b=boundary).encode())
    request = urllib.request.Request(COMFY + '/upload/image', data=body, headers={'Content-Type': 'multipart/form-data; boundary=' + boundary})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=120) as answer:
            told = json.load(answer)
    except (OSError, ValueError) as problem:
        raise ToolError('The first picture could not be given to ComfyUI: {}'.format(problem))
    return (told.get('subfolder') + '/' if told.get('subfolder') else '') + told['name']


def paint(prompt, avoid, shape, stop, video=False, room=None, longest=LONGEST, progress=None, start=None, strength=0.6):
    """Makes it in ComfyUI. room: how the card is borrowed and given back (make_room, give_back). progress:
    called with {'percent', 'step', 'steps', 'stage'} as ComfyUI works (comfy_progress). start: a picture (bytes)
    to begin from: a video's first frame, or a picture reworked by strength (0.1 a little, 1 all of it); an
    editing workflow (one with Load Image) is given it as it is."""
    take, give = room or (make_room, give_back)
    width, height = SHAPES[shape]
    seed = random.randrange(2 ** 48)
    running = answers(COMFY + '/system_stats')
    if running and any(comfy('/queue').values()):
        raise ToolError('ComfyUI is busy with something the person started. Ask them whether to wait.')
    lent, job, watch, client, stage = False, None, None, uuid.uuid4().hex, ['']
    try:
        lent = take()
        if not running:
            subprocess.run(['systemctl', '--user', 'start', 'comfyui.service'], check=True, capture_output=True, timeout=60)
        end = time.monotonic() + longest
        while not answers(COMFY + '/system_stats'):
            state = run(['systemctl', '--user', 'is-active', 'comfyui.service'], ok=(0, 1, 2, 3, 4)).strip()
            if stop.is_set() or time.monotonic() > end or not running and state not in ('active', 'activating'):
                raise ToolError('ComfyUI did not start. The person can see why with: journalctl --user -u comfyui -e')
            time.sleep(1)
        if progress:
            watch = comfy_progress.Watch(COMFY, client, told=lambda said: progress(dict(said, stage=stage[0])))
        file = chosen('videos' if video else 'pictures')
        info = node_info()
        given = upload(small_enough(start), 'crane-start.png') if start else None
        if video:
            saved = comfy_graph.load(file) if file else None
            first = None
            takes_picture = saved is not None and comfy_graph.survey(saved)['needs_picture']
            if given and not takes_picture:
                raise ToolError('The workflow chosen for videos makes them from words only, so it cannot start from a picture. '
                                'The person can choose one that animates a picture (with a Load Image node).')
            if given:
                first = given
            elif takes_picture:
                # The workflow animates a picture: one is made first, from the same words.
                picture_file = chosen('pictures')
                if picture_file and comfy_graph.survey(comfy_graph.load(picture_file))['needs_picture']:
                    picture_file = None         # an editing workflow: the best model instead
                still_graph = own(picture_file, prompt, avoid, *SHAPES['wide'], seed, info=info)[1] if picture_file else \
                    build(info, prompt, avoid, *SHAPES['wide'], seed)
                stage[0] = 'first frame'
                job = comfy('/prompt', {'prompt': still_graph, 'client_id': client}, timeout=120)['prompt_id']
                if watch:
                    watch.follow(job, len(still_graph))
                data, ending = fetch_made(wait_for(job, False, not running, stop, end, longest), False)
                job = None
                first = upload(data, 'crane-first-frame' + ending)
                free_memory()           # the picture model makes way for the video's
            name, graph = own(file, prompt, avoid, width, height, seed, resize=False, info=info, picture=first)
        else:
            editing = bool(file) and comfy_graph.survey(comfy_graph.load(file))['needs_picture']
            if editing and not given:
                file = None             # an editing workflow needs a picture: the best model instead
            if file:
                name, graph = own(file, prompt, avoid, width, height, seed, info=info, picture=given if editing else None)
            else:
                name, graph = build(info, prompt, avoid, width, height, seed)
            if given and not editing and not rework(graph, given, strength):
                if file:            # the person's workflow has no empty canvas to swap: the best model reworks it
                    name, graph = build(info, prompt, avoid, width, height, seed)
                if not rework(graph, given, strength):
                    raise ToolError('This model cannot start from a picture.')
        stage[0] = ''
        job = comfy('/prompt', {'prompt': graph, 'client_id': client}, timeout=120)['prompt_id']
        if watch:
            watch.follow(job, len(graph))
        data, ending = fetch_made(wait_for(job, video, not running, stop, end, longest), video)
        job = None
        return data, name, ending
    finally:
        if watch:
            watch.close()
        try:
            if job:
                comfy('/queue', {'delete': [job]})
                urllib.request.urlopen(urllib.request.Request(COMFY + '/interrupt', data=b'{}', headers={'Content-Type': 'application/json'}), timeout=20).close()
        except (ToolError, OSError, ValueError):
            pass
        try:
            if not running:
                subprocess.run(['systemctl', '--user', 'stop', 'comfyui.service'], capture_output=True, timeout=60)
            else:
                free_memory()
        except (OSError, subprocess.SubprocessError):
            pass
        if lent:
            give()


@tool('Makes a picture from a description, on this computer, and shows it to the person. It takes a minute or more: the graphics card is '
      'shared, so your own model leaves it meanwhile and comes back. Make one picture for each request, and never repeat a call '
      'without being asked. The result says where the picture is saved.',
      {'prompt': {'type': 'string', 'description': 'What to show, in English: the subject, surroundings, style, light and colours.'},
       'avoid': {'type': 'string', 'description': 'What should not be in it. Optional.'},
       'shape': {'type': 'string', 'enum': list(SHAPES), 'description': 'square unless something else suits it better.'},
       'from_picture': {'type': 'string', 'description': 'A picture file to start from (absolute path), to change or restyle '
                        'it, or to use as a reference. Optional.'},
       'strength': {'type': 'number', 'description': 'With from_picture: how much may change, 0.1 (a touch) to 1 (only a '
                    'loose reference). 0.6 if left out.'}},
      required=('prompt',), changes=True)
def generate_image(prompt, avoid='', shape='square', from_picture='', strength=0.6):
    if not os.path.exists(HERE):
        raise ToolError('ComfyUI is not on this computer. The person can get it in the app Extras.')
    if reserved():
        raise ToolError('The graphics card is kept for games in {} mode. Tell the person; they can switch back with: luxos-mode ai'.format(mode()))
    lent_already()
    if not prompt.strip():
        raise ToolError('Describe the picture.')
    if running_job() or not ONE.acquire(blocking=False):
        raise ToolError('Another picture or video is being made. Wait for it.')
    start = read_picture(from_picture) if str(from_picture or '').strip() else None
    call = getattr(registry.CURRENT, 'id', None)
    stop = STOP[call] = threading.Event()
    try:
        data, name, _ = paint(prompt.strip(), avoid.strip(), shape, stop, start=start, strength=strength)
    finally:
        STOP.pop(call, None)
        ONE.release()
    kind = 'image/jpeg' if data[:2] == b'\xff\xd8' else 'image/webp' if data[:4] == b'RIFF' else 'image/png'
    file = keep(data, 'PICTURES', '~/Pictures', prompt, kind.split('/')[1])
    return {'image': base64.b64encode(data).decode(), 'type': kind, 'text': 'Saved as {}. Made with {}.'.format(file, name.replace('|', ' '))}


@tool('Makes game and app art on this computer and saves it in a folder, such as the project\'s assets folder: a logo, an '
      'app icon (all icon sizes and an .ico), a sprite sheet (frames on an exact grid, with a JSON frame map and each frame '
      'as its own file), a UI element (button, panel, badge…), or a tileable texture. Logos, icons, sprites and UI come with '
      'a transparent background. It takes a minute or more: your own model leaves the graphics card meanwhile. One call for '
      'each request; never repeat one without being asked. The result lists the files.',
      {'prompt': {'type': 'string', 'description': 'What it shows and its style, in English: "a fox knight, chunky outlines", '
                  '"a green play button, glossy". For a sprite sheet: the character and the animation ("walking", "idle").'},
       'kind': {'type': 'string', 'enum': ['logo', 'icon', 'sprite_sheet', 'ui', 'texture']},
       'folder': {'type': 'string', 'description': 'Where to save, an absolute path, such as the project\'s assets folder.'},
       'name': {'type': 'string', 'description': 'The file name, without an ending. Optional.'},
       'pixel_art': {'type': 'boolean', 'description': 'Pixel art: kept sharp when scaled. Optional.'},
       'columns': {'type': 'integer', 'description': 'Sprite sheet: frames across, 1-8 (default 4).'},
       'rows': {'type': 'integer', 'description': 'Sprite sheet: rows of frames, 1-4 (default 1).'},
       'frame_size': {'type': 'integer', 'description': 'Sprite sheet: each frame\'s width and height in pixels, 16-512 (default 64).'},
       'width': {'type': 'integer', 'description': 'Logo, UI or texture: the width to fit in. Optional.'},
       'height': {'type': 'integer', 'description': 'Logo, UI or texture: the height to fit in. Optional.'},
       'transparent': {'type': 'boolean', 'description': 'Take out the background (default yes, except textures).'},
       'avoid': {'type': 'string', 'description': 'What should not be in it. Optional.'}},
      required=('prompt', 'kind', 'folder'), changes=True)
def generate_asset(prompt, kind, folder, name='', pixel_art=False, columns=4, rows=1, frame_size=64, width=None, height=None,
                   transparent=None, avoid=''):
    try:
        from . import assets
    except ImportError:
        raise ToolError('This needs Pillow: sudo apt install python3-pil')
    if kind not in assets.KINDS:
        raise ToolError('kind is one of: ' + ', '.join(assets.KINDS))
    if not prompt.strip():
        raise ToolError('Describe it.')
    folder = os.path.realpath(os.path.expanduser(folder or ''))
    home = os.path.realpath(os.path.expanduser('~'))
    if not os.path.isabs(folder) or not (folder == home or folder.startswith(home + os.sep) or folder.startswith('/tmp/')):
        raise ToolError('Save it inside the home folder (or /tmp), as an absolute path, such as the project\'s assets folder.')
    columns, rows = max(1, min(8, int(columns or 4))), max(1, min(4, int(rows or 1)))
    frame_size = max(16, min(512, int(frame_size or 64)))
    size = (max(16, min(4096, int(width))), max(16, min(4096, int(height)))) if width and height else None
    transparent = kind != 'texture' if transparent is None else bool(transparent)
    shape = 'square' if kind != 'sprite_sheet' or columns == rows else ('wide' if columns > rows else 'tall')
    words = assets.wording(kind, prompt, columns, rows, pixel_art) if transparent or kind == 'texture' else \
        assets.wording(kind, prompt, columns, rows, pixel_art).replace(assets.BACKGROUND, 'plain background')
    made = generate_image(words, assets.avoiding(kind, avoid), shape)
    data = base64.b64decode(made['image'])
    base = assets.name_from(prompt, name)
    try:
        written, shown = assets.make(data, kind, folder, base, columns, rows, frame_size, size, transparent, pixel_art)
    except (OSError, ValueError) as problem:
        raise ToolError('The picture was made ({}) but could not be turned into the {}: {}'.format(made['text'], kind, problem))
    note = ''
    if kind == 'sprite_sheet':
        with open(os.path.join(folder, base + '.json')) as told:
            if not json.load(told)['meta']['found_figures']:
                note = (' The figures were not cleanly apart, so the picture was cut into equal cells: look at the frames, '
                        'and ask again (maybe fewer frames) if they are cut wrong.')
    return {'image': base64.b64encode(shown).decode(), 'type': 'image/png',
            'text': 'Saved: {}.{} {}'.format(', '.join(written), note, made['text'])}


def keep(data, place, usual, prompt, ending, who='Crane'):
    """Saves it in Crane's (or Poly's) folder of the person's Pictures, Videos or Music, named by the time and the prompt."""
    folder = os.path.join(user_dir(place, usual), who)
    os.makedirs(folder, exist_ok=True)
    words = re.sub(r'[^a-z0-9]+', '-', prompt.lower()).strip('-')[:40].strip('-') or 'made'
    file = os.path.join(folder, '{} {}.{}'.format(time.strftime('%Y-%m-%d %H.%M.%S'), words, ending.lstrip('.')))
    with open(file, 'wb') as out:
        out.write(data)
    return file


def lent_already():
    if os.path.exists(LENT):
        raise ToolError('The graphics card is lent already: ACE Music, a Blender render or another picture has it. '
                        'Ask the person to stop it (ACE Music: right-click it, Stop), or wait.')


def jobs_folder():
    return os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'), 'luxos', 'comfyui-jobs')


def job_file(job):
    if not re.match(r'^[0-9a-f]{12}$', str(job)):
        raise ToolError('No such job.')
    return os.path.join(jobs_folder(), job + '.json')


def read_job(job):
    try:
        with open(job_file(job)) as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


JOB_LOCK = threading.Lock()     # progress comes from another thread


def write_job(job, **changes):
    with JOB_LOCK:
        told = {**(read_job(job) or {'id': job}), **changes}
        if 'progress' in changes and told.get('state') != 'working':
            return told             # late news of a job that has ended
        os.makedirs(jobs_folder(), exist_ok=True)
        with open(job_file(job) + '.new', 'w') as file:
            json.dump(told, file, indent=1)
        os.replace(job_file(job) + '.new', job_file(job))
        return told


def unit_of(job):
    return 'luxos-crane-job-{}.service'.format(job)


MADE = {'picture': ('PICTURES', '~/Pictures', 'ComfyUI'), 'video': ('VIDEOS', '~/Videos', 'ComfyUI'),
        'song': ('MUSIC', '~/Music', 'ACE Music')}


def start_job(kind, who='Crane', **fields):
    """A job of its own (a user unit), that waits its turn behind the others. Returns its id."""
    job = '{:012x}'.format(random.randrange(16 ** 12))
    start = fields.pop('start', None)
    if start:
        os.makedirs(jobs_folder(), exist_ok=True)
        with open(job_file(job)[:-5] + '.start.png', 'wb') as file:
            file.write(start)
        fields['start'] = os.path.basename(job_file(job)[:-5] + '.start.png')
        fields['strength'] = round(min(1.0, max(0.1, float(fields.get('strength') or 0.6))), 2)
    write_job(job, kind=kind, state='waiting', asked=time.strftime('%Y-%m-%d %H:%M:%S'), asked_at=time.time(),
              **({'from': who} if who != 'Crane' or fields.get('via') else {}), **fields)
    try:
        run(['systemd-run', '--user', '--unit=' + unit_of(job), '--collect', '--no-block', '--quiet',
             '-p', 'Description={} makes a {} for {}'.format(MADE[kind][2], kind, who), '-p', 'TimeoutStopSec=120',
             '-p', 'ExecStopPost={} comfy-job-ended {}'.format(STEP, job),
             STEP, 'comfy-job', job], timeout=30)
    except ToolError as problem:
        write_job(job, state='failed', problem=str(problem))
        raise
    return job


def live_jobs():
    """The jobs waiting or working now, oldest first; a job whose unit is gone is marked failed."""
    try:
        names = sorted(os.listdir(jobs_folder()))
    except OSError:
        return []
    found = []
    for name in names:
        told = read_job(name[:-5]) if name.endswith('.json') else None
        if told and told.get('state') in ('waiting', 'working'):
            state = run(['systemctl', '--user', 'is-active', unit_of(told['id'])], ok=(0, 1, 2, 3, 4)).strip()
            if state in ('active', 'activating'):
                found.append(told)
            else:
                write_job(told['id'], state='failed', problem='it ended without saying why')
    return sorted(found, key=lambda one: (one.get('asked_at', 0), one['id']))


def ahead_of(job):
    """The jobs that go before this one: one at work, and those asked for earlier."""
    mine = read_job(job) or {}
    place = (mine.get('asked_at', 0), job)
    return [one for one in live_jobs() if one['id'] != job and
            (one.get('state') == 'working' or (one.get('asked_at', 0), one['id']) < place)]


def running_job():
    """The id of a job that is waiting or working now, if any."""
    try:
        names = sorted(os.listdir(jobs_folder()))
    except OSError:
        return None
    for name in names:
        told = read_job(name[:-5]) if name.endswith('.json') else None
        if told and told.get('state') in ('waiting', 'working'):
            state = run(['systemctl', '--user', 'is-active', unit_of(told['id'])], ok=(0, 1, 2, 3, 4)).strip()
            if state in ('active', 'activating'):
                return told['id']
            write_job(told['id'], state='failed', problem='it ended without saying why')
    return None


@tool('Makes a short video from a description, on this computer, with the workflow the person chose for videos. It '
      'starts the video and answers at once; making it begins as soon as you have finished your answer, and can take '
      'many minutes. Meanwhile your own model is off the graphics card, so you can\'t answer until it is done: tell '
      'the person that, and that a notice shows when it is ready (with Stop meanwhile). Make one video for each '
      'request, and never repeat a call without being asked. made_jobs says how it went and where it is saved.',
      {'prompt': {'type': 'string', 'description': 'What happens, in English: the subject, the movement, the camera, the setting and the light.'},
       'avoid': {'type': 'string', 'description': 'What should not be in it. Optional.'},
       'from_picture': {'type': 'string', 'description': 'A picture file to bring to life (absolute path): the video '
                        'starts from it. Optional; it needs a workflow that animates a picture.'}},
      required=('prompt',), changes=True)
def generate_video(prompt, avoid='', from_picture=''):
    if not os.path.exists(HERE):
        raise ToolError('ComfyUI is not on this computer. The person can get it in the app Extras.')
    if not chosen('videos'):
        raise ToolError('No workflow is chosen for videos. The person chooses one of their saved workflows in ComfyUI\'s '
                        'Settings for Crane (right-click ComfyUI in the dock or app list).')
    if reserved():
        raise ToolError('The graphics card is kept for games in {} mode. Tell the person; they can switch back with: luxos-mode ai'.format(mode()))
    lent_already()
    if not prompt.strip():
        raise ToolError('Describe the video.')
    if ONE.locked() or running_job():
        raise ToolError('Another picture or video is being made. Wait for it.')
    start = small_enough(read_picture(from_picture)) if str(from_picture or '').strip() else None
    job = start_job('video', prompt=prompt.strip(), avoid=avoid.strip(), start=start)
    return {'job': job, 'state': 'starts when you have finished this answer',
            'saved_in': os.path.join(user_dir('VIDEOS', '~/Videos'), 'Crane')}


@tool('Makes a song from a description, on this computer, with ACE Music: with lyrics (sections such as [Verse] and '
      '[Chorus] on their own lines) or instrumental. It starts the song and answers at once; making it begins as soon '
      'as you have finished your answer, and takes a few minutes. Meanwhile your own model is off the graphics card, so '
      'you can\'t answer until it is done: tell the person that, and that a notice shows when it is ready (with Stop '
      'meanwhile). One song for each request; never repeat a call without being asked. made_jobs says how it went.',
      {'prompt': {'type': 'string', 'description': 'The style, in English: genre, mood, instruments, voice, tempo. As "warm '
                  'jazz piano trio, brushed drums, slow".'},
       'lyrics': {'type': 'string', 'description': 'The words, with [Verse], [Chorus], [Bridge] lines. Leave it out for '
                  'music without words.'},
       'seconds': {'type': 'integer', 'description': 'How long, 10 to 600. Leave it out to let ACE Music choose.'}},
      required=('prompt',), changes=True, when=lambda: os.path.exists(ACE_HERE))
def generate_song(prompt, lyrics='', seconds=None):
    if not os.path.exists(ACE_HERE):
        raise ToolError('ACE Music is not on this computer. The person can get it in the app Extras.')
    if reserved():
        raise ToolError('The graphics card is kept for games in {} mode. Tell the person; they can switch back with: luxos-mode ai'.format(mode()))
    if not prompt.strip():
        raise ToolError('Describe the song.')
    if seconds is not None and not 10 <= int(seconds) <= 600:
        raise ToolError('A song is 10 to 600 seconds.')
    if ONE.locked() or running_job():
        raise ToolError('Another picture, video or song is being made. Wait for it.')
    ace_running = run(['systemctl', '--user', 'is-active', ACE_UNIT], ok=(0, 1, 2, 3, 4)).strip() == 'active'
    if not ace_running:
        lent_already()
    job = start_job('song', prompt=prompt.strip(), lyrics=(lyrics or '').strip(), seconds=seconds)
    return {'job': job, 'state': 'starts when you have finished this answer',
            'saved_in': os.path.join(user_dir('MUSIC', '~/Music'), 'Crane')}


@tool('The videos and songs you started (generate_video, generate_song), newest first: waiting, working, done (with the '
      'file), failed or stopped (with why). A working one says how far it is (progress percent).', {}, changes=False)
def made_jobs():
    try:
        names = [name for name in os.listdir(jobs_folder()) if name.endswith('.json')]
    except OSError:
        return []
    told = [read_job(name[:-5]) for name in names]
    told = sorted((one for one in told if one), key=lambda one: one.get('asked', ''), reverse=True)[:10]
    return [{key: one[key] for key in ('id', 'kind', 'state', 'prompt', 'asked', 'file', 'made_with', 'problem', 'minutes')
             + (('progress',) if one.get('state') == 'working' else ()) if key in one} for one in told]


# ---- the job, run as `luxos-mcp comfy-job ID` in its own user unit

STEP = '/usr/bin/luxos-mcp'
LEND_SYSTEMCTL = ['/usr/bin/systemctl', '--no-ask-password']


def user_dir(place, usual):
    try:
        return subprocess.run(['xdg-user-dir', place], capture_output=True, text=True, timeout=5).stdout.strip() or os.path.expanduser(usual)
    except OSError:
        return os.path.expanduser(usual)


def wait_for_quiet(stop, most=300):
    """Until the model has had nothing to answer for QUIET_FOR seconds: Crane finishing its answer."""
    from . import renders
    quiet, end = 0, time.monotonic() + most
    while quiet < QUIET_FOR and time.monotonic() < end and not stop.is_set():
        busy = renders.model_busy()
        quiet = quiet + 1 if not busy else 0
        time.sleep(1)


def job_room():
    """For a job: the long lend, then wait for the card's memory (as a render does)."""
    from . import renders

    def take():
        if run(['systemctl', 'is-active', 'luxos-model.service'], ok=(0, 1, 2, 3, 4)).strip() != 'active':
            make_room()     # Ollama's models, if any
            return False
        run(LEND_SYSTEMCTL + ['start', JOB_LEND], timeout=120)
        if renders.gpu_free() != 0:
            raise ToolError('The graphics card did not become free.')
        return True

    def give():
        for attempt in range(6):
            if subprocess.run(LEND_SYSTEMCTL + ['stop', JOB_LEND], capture_output=True, timeout=120).returncode == 0:
                break
            time.sleep(5)
        if models_run():
            port, end = _config().get('PORT', '1234'), time.monotonic() + 240
            while not answers('http://127.0.0.1:{}/health'.format(port)) and time.monotonic() < end:
                time.sleep(1)
    return take, give


def notice(title, body, buttons=(), wait=False, replace=None):
    """A desktop notice. With wait, returns [the button clicked] or [None]; with buttons alone, the running
    notify-send, which prints its id and then the button clicked. replace: the id of one to show in its place."""
    command = ['notify-send', '--app-name=Crane', '--icon=comfyui', title, body]
    if buttons and not wait:
        command[1:1] = ['--print-id']
    if replace:
        command[1:1] = ['--replace-id={}'.format(int(replace))]
    for key, label in buttons:
        command[1:1] = ['--action={}={}'.format(key, label)]
    if wait:
        command[1:1] = ['--wait']
    try:
        if wait:
            return subprocess.run(command, capture_output=True, text=True, timeout=None).stdout.strip().splitlines()[-1:] or [None]
        return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except (OSError, subprocess.SubprocessError):
        return None


def job_start(told):
    """The picture a job starts from, or None."""
    name = told.get('start')
    if not name or os.path.basename(name) != name:
        return None
    try:
        with open(os.path.join(jobs_folder(), name), 'rb') as file:
            return file.read()
    except OSError:
        raise ToolError('The picture it was to start from is gone.')


def job_main(job):
    told = read_job(job)
    if not told or told.get('state') != 'waiting':
        return 2
    stop = threading.Event()
    kind, who = told.get('kind', 'video'), told.get('from', 'Crane')
    thing = {'picture': 'picture', 'song': 'song'}.get(kind, 'video')
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    while ahead_of(job) and not stop.is_set():          # its turn: no clock, the others end by themselves
        time.sleep(5)
    began = time.monotonic()
    title, body = 'Making a {} for {}'.format(thing, who), 'The AI model is off the graphics card until it is done.'
    shown = {'asking': notice(title, body, [('stop', 'Stop')]), 'id': None, 'percent': -10}

    def heard(asking):
        if asking and asking.stdout:
            for line in asking.stdout:
                if line.strip() == 'stop':
                    stop.set()
                elif line.strip().isdigit() and asking is shown['asking']:
                    shown['id'] = line.strip()
    threading.Thread(target=heard, args=(shown['asking'],), daemon=True).start()

    def progress(said):
        """How far ComfyUI is: in the job (the studio tells Poly) and in the notice, every 10%."""
        write_job(job, progress=said)
        if shown['id'] and said['percent'] - shown['percent'] >= 10 and not stop.is_set():
            shown['percent'] = said['percent']
            old = shown['asking']
            again = notice(title, '{}% done{}. {}'.format(said['percent'], ' (its first frame)' if said.get('stage') else '', body),
                           [('stop', 'Stop')], replace=shown['id'])
            if again:
                shown['asking'] = again
                threading.Thread(target=heard, args=(again,), daemon=True).start()
                try:
                    old.terminate()
                except (OSError, AttributeError):
                    pass
    # systemctl --user stop (or the Stop button) ends it the same way: ComfyUI is put away, the card given back.
    try:
        wait_for_quiet(stop)
        if stop.is_set():
            raise ToolError('Stopped.')
        place, usual, _ = MADE[thing]
        if thing == 'song':
            data, name, ending = sing(job, told, stop)
        else:
            lent_already()      # the jobs before it gave the card back: ACE Music or a render has it now
            write_job(job, state='working', started_comfy=not answers(COMFY + '/system_stats'))
            data, name, ending = paint(told['prompt'], told.get('avoid', ''), told.get('shape') or ('wide' if thing == 'video' else 'square'),
                                       stop, video=thing == 'video', room=job_room(), longest=JOB_LONGEST, progress=progress,
                                       start=job_start(told), strength=told.get('strength') or 0.6)
            ending = ending or ('.mp4' if thing == 'video' else '.png')
        file = keep(data, place, usual, told['prompt'], ending, who)
        write_job(job, state='done', file=file, made_with=name.replace('|', ' '), minutes=round((time.monotonic() - began) / 60, 1))
    except ToolError as problem:
        write_job(job, state='stopped' if stop.is_set() else 'failed', problem=str(problem), minutes=round((time.monotonic() - began) / 60, 1))
    except Exception as problem:  # noqa: BLE001: the job must say how it ended
        write_job(job, state='failed', problem='{}: {}'.format(type(problem).__name__, problem))
    finally:
        if shown['asking']:
            try:
                shown['asking'].terminate()
            except OSError:
                pass
    told = read_job(job)
    if told.get('start'):
        try:
            os.remove(os.path.join(jobs_folder(), os.path.basename(told['start'])))
        except OSError:
            pass
    if told['state'] == 'done':
        if who != 'Crane':      # it goes to them; the notice only says so
            notice('{} for {} is ready'.format(thing.capitalize(), who), os.path.basename(told['file']))
            return 0
        clicked = notice('Your {} is ready'.format(thing), os.path.basename(told['file']), [('open', 'Open'), ('folder', 'Show in folder')], wait=True)
        if clicked and clicked[0] in ('open', 'folder'):
            subprocess.Popen(['xdg-open', told['file'] if clicked[0] == 'open' else os.path.dirname(told['file'])])
    elif told['state'] == 'failed':
        notice('The {} for {} was not made'.format(thing, who), told.get('problem', '')[:300])
    return 0


def job_ended(job):
    """ExecStopPost of the job's unit: however it ended, the card goes back and the job says so."""
    told = read_job(job) or {}
    if told.get('state') in ('waiting', 'working'):
        write_job(job, state='failed', problem='the job ended before it was done (its unit: {})'.format(os.environ.get('SERVICE_RESULT', '?')))
    if not re.match(r'^[0-9a-f]{12}$', job):
        return 2
    subprocess.run(LEND_SYSTEMCTL + ['stop', JOB_LEND], capture_output=True, timeout=120)
    for started, unit in (('started_comfy', 'comfyui.service'), ('started_ace', ACE_UNIT)):
        if told.get(started):
            try:      # ACE Music's own ExecStopPost gives the card back
                subprocess.run(['systemctl', '--user', 'stop', unit], capture_output=True, timeout=120)
            except (OSError, subprocess.SubprocessError):
                pass
    return 0


# ---- songs, from ACE Music

def ace(path, data=None, timeout=20):
    """ACE Music's HTTP API: JSON, or the bytes of a file. Its 503 while loading comes back as {"readiness": "loading"}."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(ACE + path, data=None if data is None else json.dumps(data).encode(),
                                     headers={'Content-Type': 'application/json'})
    try:
        with opener.open(request, timeout=timeout) as answer:
            body = answer.read()
            return json.loads(body) if answer.headers.get_content_type() == 'application/json' else body
    except urllib.error.HTTPError as problem:
        try:
            told = json.loads(problem.read() or b'{}')
        except ValueError:
            told = {}
        if problem.code == 503:
            return {'readiness': 'loading', **told}
        raise ToolError('ACE Music said: {}'.format(told.get('error') or problem.code))
    except (OSError, ValueError) as problem:
        raise ToolError('ACE Music did not answer: {}'.format(problem))


class AceWatch:
    """Its unit has to keep running, and ACE Music to answer (not for ACE_DEAF seconds: stuck)."""

    def __init__(self, now=time.monotonic):
        self.now = now
        self.heard = now()

    def check(self, stop):
        if stop.is_set():
            raise ToolError('Stopped.')
        state = run(['systemctl', '--user', 'is-active', ACE_UNIT], ok=(0, 1, 2, 3, 4)).strip()
        if state not in ('active', 'activating', 'reloading'):
            raise ToolError('ACE Music stopped ({}). To see why: journalctl --user -u ace-music -e'.format(state))

    def heard_from(self):
        self.heard = self.now()

    def deaf(self):
        if self.now() - self.heard > ACE_DEAF:
            raise ToolError('ACE Music stopped answering for {} minutes, so the song was given up.'.format(ACE_DEAF // 60))


def sing(job, told, stop, watch=None):
    """Starts ACE Music if it isn't running (its unit lends the card), asks for the song, waits for it watching
    ACE Music, and returns (the FLAC's bytes, what made it, ".flac")."""
    running = run(['systemctl', '--user', 'is-active', ACE_UNIT], ok=(0, 1, 2, 3, 4)).strip() == 'active'
    write_job(job, state='working', started_ace=not running)
    if not running:
        run(['systemctl', '--user', 'start', '--no-block', ACE_UNIT], timeout=60)
    watch = watch or AceWatch()
    while True:                         # until its models are loaded: no clock, the unit and stop decide
        watch.check(stop)
        try:
            ready = ace('/api/info', timeout=5).get('readiness') == 'ready'
            watch.heard_from()
        except ToolError:
            ready = False
        if ready:
            break
        time.sleep(2)
    asked = {'caption': told['prompt']}
    if told.get('lyrics'):
        asked['lyrics'] = told['lyrics']
    if told.get('seconds'):
        asked['duration'] = int(told['seconds'])
    session = ace('/api/sessions', asked, timeout=60)
    ident = session.get('id') if isinstance(session, dict) else None
    if not isinstance(ident, str) or not re.match(r'^[0-9a-f]{32}$', ident):
        raise ToolError('ACE Music did not take the song: {}'.format(session.get('error') if isinstance(session, dict) else session))
    write_job(job, session=ident)
    while True:
        watch.check(stop)
        try:
            now = ace('/api/sessions/' + ident, timeout=20)
            watch.heard_from()
        except ToolError:
            watch.deaf()
            time.sleep(WATCH_EVERY)
            continue
        status = str(now.get('status', ''))
        if status == 'complete':
            break
        if status in ('failed', 'error', 'stopped', 'paused', 'cancelled', 'canceled'):
            raise ToolError('ACE Music did not make it ({}): {}'.format(status, now.get('error') or ''))
        time.sleep(WATCH_EVERY)
    data = ace('/api/sessions/{}/flac'.format(ident), timeout=300)
    if not isinstance(data, bytes) or data[:4] != b'fLaC':
        raise ToolError('ACE Music gave no song back.')
    return data, 'ACE Music', '.flac'

