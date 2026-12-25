"""Pictures for the Crane server of this computer, made by ComfyUI. Only Crane gets this tool:
crane-server starts "luxos-mcp pictures".

A graphics card rarely has room for a language model and a picture model. Crane's model has nothing
to do while Crane waits for a tool, so it makes room for ComfyUI then, and is back before the answer.
luxos-lend.service does that, and puts the model back by itself if this ends early."""

import base64
import json
import os
import random
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import registry
from .models import OLLAMA, _config, fetch, mode
from .registry import ToolError, run, tool

COMFY = 'http://127.0.0.1:8188'
HERE = '/var/lib/luxos/extras/comfyui/done'
LEND = 'luxos-lend.service'
LONGEST = 12 * 60           # Crane waits 18 minutes at most, and the model has to load again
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
    raise ToolError('ComfyUI has no picture model that this knows how to use. The person can choose one of their own workflows: in ComfyUI, '
                    'Export (API), then in a terminal: comfyui pictures FILE.json')


def own(file, prompt, avoid, width, height, seed):
    """The person's own workflow, with this prompt in it."""
    try:
        with open(file) as text:
            graph = json.load(text)
        if 'nodes' in graph or not all('class_type' in node for node in graph.values()):
            raise ValueError('it was not exported with Export (API)')
    except (OSError, ValueError, AttributeError, TypeError) as error:
        raise ToolError('The chosen workflow {} cannot be used: {}.'.format(file, error))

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
        if all(isinstance(inputs.get(field), int) for field in ('width', 'height', 'batch_size')):
            inputs.update(width=width, height=height, batch_size=1)
    if not written:
        raise ToolError('This found no place for the prompt in the workflow {}.'.format(file))
    return os.path.basename(file), graph


def chosen():
    file = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'comfyui.json')
    try:
        with open(file) as text:
            return json.load(text).get('pictures')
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


def paint(prompt, avoid, shape, stop):
    width, height = SHAPES[shape]
    seed = random.randrange(2 ** 48)
    running = answers(COMFY + '/system_stats')
    if running and any(comfy('/queue').values()):
        raise ToolError('ComfyUI is busy with something the person started. Ask them whether to wait.')
    lent, job = False, None
    try:
        lent = make_room()
        if not running:
            subprocess.run(['systemctl', '--user', 'start', 'comfyui.service'], check=True, capture_output=True, timeout=60)
        end = time.monotonic() + LONGEST
        while not answers(COMFY + '/system_stats'):
            state = run(['systemctl', '--user', 'is-active', 'comfyui.service'], ok=(0, 1, 2, 3, 4)).strip()
            if stop.is_set() or time.monotonic() > end or not running and state not in ('active', 'activating'):
                raise ToolError('ComfyUI did not start. The person can see why with: journalctl --user -u comfyui -e')
            time.sleep(1)
        file = chosen()
        name, graph = own(file, prompt, avoid, width, height, seed) if file else build(comfy('/object_info', timeout=120), prompt, avoid, width, height, seed)
        job = comfy('/prompt', {'prompt': graph}, timeout=120)['prompt_id']
        while True:
            told = comfy('/history/' + job, timeout=60).get(job)
            if told:
                break
            if stop.is_set():
                raise ToolError('Stopped.')
            if time.monotonic() > end:
                raise ToolError('It took longer than {} minutes, so it was stopped.'.format(LONGEST // 60))
            time.sleep(1)
        job = None
        pictures = [one for output in told.get('outputs', {}).values() for one in output.get('images', [])]
        if not pictures:
            problem = next((part[1].get('exception_message', '') for part in told.get('status', {}).get('messages', []) if part[0] == 'execution_error'), '')
            raise ToolError('ComfyUI made no picture. ' + problem.strip()[:1500])
        picture = next((one for one in pictures if one.get('type') == 'output'), pictures[0])
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                COMFY + '/view?' + urllib.parse.urlencode({key: picture.get(key, '') for key in ('filename', 'subfolder', 'type')}), timeout=60) as data:
            return data.read(), name
    finally:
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
                urllib.request.urlopen(urllib.request.Request(COMFY + '/free', data=b'{"unload_models": true, "free_memory": true}',
                                                              headers={'Content-Type': 'application/json'}), timeout=20).close()
        except (OSError, subprocess.SubprocessError):
            pass
        if lent:
            give_back()


@tool('Makes a picture from a description, on this computer, and shows it to the person. It takes a minute or more: the graphics card is '
      'shared, so your own model leaves it meanwhile and comes back. Make one picture for each request, and never repeat a call '
      'without being asked. The result says where the picture is saved.',
      {'prompt': {'type': 'string', 'description': 'What to show, in English: the subject, surroundings, style, light and colours.'},
       'avoid': {'type': 'string', 'description': 'What should not be in it. Optional.'},
       'shape': {'type': 'string', 'enum': list(SHAPES), 'description': 'square unless something else suits it better.'}},
      required=('prompt',), changes=True)
def generate_image(prompt, avoid='', shape='square'):
    if not os.path.exists(HERE):
        raise ToolError('ComfyUI is not on this computer. The person can get it in the app Extras.')
    if mode() == 'gaming':
        raise ToolError('The graphics card is in gaming mode. Tell the person; they can switch back with: luxos-mode ai')
    if not prompt.strip():
        raise ToolError('Describe the picture.')
    if not ONE.acquire(blocking=False):
        raise ToolError('Another picture is being made. Wait for it.')
    call = getattr(registry.CURRENT, 'id', None)
    stop = STOP[call] = threading.Event()
    try:
        data, name = paint(prompt.strip(), avoid.strip(), shape, stop)
    finally:
        STOP.pop(call, None)
        ONE.release()
    pictures = os.path.expanduser('~/Pictures')
    try:
        pictures = subprocess.run(['xdg-user-dir', 'PICTURES'], capture_output=True, text=True, timeout=5).stdout.strip() or pictures
    except OSError:
        pass
    kind = 'image/jpeg' if data[:2] == b'\xff\xd8' else 'image/webp' if data[:4] == b'RIFF' else 'image/png'
    folder = os.path.join(pictures, 'Crane')
    os.makedirs(folder, exist_ok=True)
    words = re.sub(r'[^a-z0-9]+', '-', prompt.lower()).strip('-')[:40].strip('-') or 'picture'
    file = os.path.join(folder, '{} {}.{}'.format(time.strftime('%Y-%m-%d %H.%M.%S'), words, kind.split('/')[1]))
    with open(file, 'wb') as out:
        out.write(data)
    return {'image': base64.b64encode(data).decode(), 'type': kind, 'text': 'Saved as {}. Made with {}.'.format(file, name.replace('|', ' '))}
