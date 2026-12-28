"""Blender renders on the graphics card, which Crane's model lends for the time.

The card rarely has room for the model and a render: the two together once froze a computer. Crane's
model has nothing to do while Crane waits for a tool, so it leaves the card then and is back before the
answer. Every way out gives it back:

- The render runs as its own user unit, luxos-gpu-render.service. Before rendering, that unit borrows the
  card (luxos-lend@MINUTES.service, a system unit) and waits until the memory is free. Its ExecStopPost
  gives the card back however it ends: done, failed, crashed, stopped, out of time, or never started.
  If this tool, the MCP server or Crane goes away meanwhile, the render goes on and still gives it back.
- The render has MINUTES at most (RuntimeMaxSec), then it is stopped. The lend unit has ten more
  minutes of its own, then the model comes back even if nothing else worked.
- While the card is lent, luxos-model.service does not start (ConditionPathExists=!/run/luxos/lent), so
  nothing can load the model beside the render: not gaming mode ending, nor a hand, nor another program.
- A render whose output stops for STALL seconds is taken to be stuck and is stopped.
- After a restart of the computer /run is empty: the model starts as always."""

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request

from . import registry
from .models import _config, mode, models_run, reserved
from .registry import ToolError, run, tool

UNIT = 'luxos-gpu-render.service'
LENT = '/run/luxos/lent'
MOST = 480                  # minutes; luxos-lend@.service allows this and GRACE
GRACE = 10                  # minutes the lend lasts beyond the render, as the last resort
STALL = 20 * 60             # seconds without a line from Blender
FREE_FOR = 120              # seconds to wait for the graphics memory to be free
ENOUGH = 8                  # GB free graphics memory, once the models are gone
MODEL_BACK = 300            # seconds to wait for the model to answer again
# How the unit reaches the lend and its own steps; tests put user units and stand-ins here.
LEND_SYSTEMCTL = ['/usr/bin/systemctl', '--no-ask-password']
LEND_IS_USER = False
STEP = '/usr/bin/luxos-mcp'
MINUTE = 'min'              # RuntimeMaxSec's unit
FRAMES = re.compile(r'^(all|[0-9]{1,6}|[0-9]{1,6}-[0-9]{1,6})$')
ONE = threading.Lock()
STOP = {}                   # the call that is rendering: its id, and what ends it

# Run in Blender before rendering: every graphics card, OptiX if it can (NVIDIA RTX), otherwise CUDA,
# HIP (AMD) or oneAPI (Intel). EEVEE uses the card anyway.
GPU = '''
import bpy
prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
    try:
        prefs.compute_device_type = kind
    except TypeError:
        continue
    prefs.get_devices()
    cards = [d for d in prefs.devices if d.type == kind]
    if cards:
        for d in prefs.devices:
            d.use = d.type == kind
        break
else:
    kind = "NONE"
for scene in bpy.data.scenes:
    scene.cycles.device = "GPU" if kind != "NONE" else "CPU"
s = bpy.context.scene
print("LUXOS: rendering", s.name, "with", s.render.engine, "on", kind, "frames", s.frame_start, "to", s.frame_end, "to", s.render.filepath, flush=True)
'''


def place():
    """Where the render's log and result go: the unit is told, since it does not share this environment."""
    return os.environ.get('LUXOS_RENDER_DIR') or os.environ.get('XDG_RUNTIME_DIR') or '/tmp'


def log_file():
    return os.path.join(place(), 'luxos-gpu-render.log')


def result_file():
    return log_file()[:-4] + '.result'


def cancelled(call):
    if call in STOP:
        STOP[call].set()


def _fetch(url, timeout=3):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as answer:
        return json.load(answer)


def model_address():
    return 'http://127.0.0.1:{}'.format(_config().get('PORT', '1234'))


def model_busy():
    """How many conversations the main model is answering now; None if it can't say."""
    try:
        slots = _fetch(model_address() + '/slots')
        return sum(1 for slot in slots if slot.get('is_processing'))
    except (OSError, ValueError, TypeError, AttributeError, urllib.error.URLError):
        return None


def model_answers():
    try:
        return _fetch(model_address() + '/health').get('status') == 'ok'
    except (OSError, ValueError, AttributeError, urllib.error.URLError):
        return False


def unit_state(name, user=True):
    out = run(['systemctl'] + (['--user'] if user else []) + ['show', name, '-p', 'ActiveState', '--value'],
              ok=(0, 1, 3, 4)).strip()
    return out or 'inactive'


def free_memory():
    """Free and total graphics memory in GB, of the card with the most free; None if no card says;
    'hung' if the driver has stopped answering, when nothing may be started on the card."""
    try:
        out = run(['nvidia-smi', '--query-gpu=memory.free,memory.total', '--format=csv,noheader,nounits'], timeout=20)
        best = max((int(free), int(total)) for free, total in (line.split(',') for line in out.splitlines() if line.strip()))
        return best[0] / 1024, best[1] / 1024
    except ToolError as problem:
        return 'hung' if 'stopped answering' in str(problem) else None
    except ValueError:
        return None


def frame_arguments(frames):
    if frames == 'all':
        return ['-a']
    if '-' in frames:
        first, last = (int(part) for part in frames.split('-'))
        if first > last:
            raise ToolError('frames: the first frame comes after the last.')
        return ['-s', str(first), '-e', str(last), '-a']
    return ['-f', frames]


def _blender():
    found = shutil.which('blender')
    if not found:
        raise ToolError('Blender is not on this computer. The person can get it in the app Extras.')
    return found


# ---- the steps of luxos-gpu-render.service, run as `luxos-mcp gpu-free` and `luxos-mcp gpu-return LEND`

def gpu_free():
    """ExecStartPre, after the lend: Ollama's models leave too, then wait for the memory. Fails (and so
    the render does not start, and the card is given back) if the model still runs or it stays full."""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://127.0.0.1:11434/api/ps', timeout=5) as answer:
            loaded = json.load(answer).get('models', [])
        for entry in loaded:
            request = urllib.request.Request('http://127.0.0.1:11434/api/generate', headers={'Content-Type': 'application/json'},
                                             data=json.dumps({'model': entry['name'], 'keep_alive': 0}).encode())
            opener.open(request, timeout=60).close()
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        pass    # Ollama isn't running
    end = time.monotonic() + FREE_FOR
    while True:
        model = unit_state('luxos-model.service', user=False)
        memory = free_memory()
        if memory == 'hung':
            print("LUXOS: the graphics card's driver has stopped answering: nothing is started on it. "
                  'Save what you can; the computer may need its power button held to restart.', flush=True)
            return 1
        if model not in ('active', 'activating', 'deactivating') and (memory is None or memory[0] >= ENOUGH):
            print('LUXOS: the graphics card is free{}.'.format('' if memory is None else ': {:.1f} of {:.0f} GB'.format(*memory)), flush=True)
            return 0
        if time.monotonic() > end:
            print('LUXOS: the graphics card did not become free: the model is {}{}.'.format(
                model, '' if memory is None else ', {:.1f} of {:.0f} GB free'.format(*memory)), flush=True)
            return 1
        time.sleep(2)


def gpu_return(lend):
    """ExecStopPost: gives the card back. Tries again, since nothing else would until the lend runs out."""
    if not re.match(r'^luxos-lend@[0-9]{1,3}\.service$', lend):
        return 2
    try:
        with open(result_file(), 'w') as file:
            json.dump({key.lower(): os.environ.get(key, '') for key in ('SERVICE_RESULT', 'EXIT_CODE', 'EXIT_STATUS')}, file)
    except OSError:
        pass
    for attempt in range(6):
        done = subprocess.run(LEND_SYSTEMCTL + ['stop', lend], capture_output=True, text=True)
        if done.returncode == 0:
            print('LUXOS: the graphics card is given back.', flush=True)
            return 0
        print('LUXOS: giving the card back failed ({}), trying again.'.format(done.stderr.strip()), flush=True)
        time.sleep(5)
    return 1


# ---- the tool

def start(file, frames, minutes, before=''):
    lend = 'luxos-lend@{}.service'.format(minutes + GRACE)
    for path in (log_file(), result_file()):
        with open(path, 'w'):
            pass
    command = [
        'systemd-run', '--user', '--unit=' + UNIT, '--collect', '--no-block', '--quiet',
        '--working-directory=' + os.path.dirname(file),
        '--setenv=LUXOS_RENDER_DIR=' + place(),
        '-p', 'Description=Blender renders {} on the graphics card'.format(os.path.basename(file)),
        '-p', 'RuntimeMaxSec={}{}'.format(minutes, MINUTE),
        '-p', 'TimeoutStartSec={}'.format(FREE_FOR + 120),
        '-p', 'TimeoutStopSec=60',
        '-p', 'KillMode=control-group',
        '-p', 'ExecStartPre=' + ' '.join(LEND_SYSTEMCTL + ['start', lend]),
        '-p', 'ExecStartPre={} gpu-free'.format(STEP),
        '-p', 'ExecStopPost={} gpu-return {}'.format(STEP, lend),
        # append: truncate would empty it again at each of the steps
        '-p', 'StandardOutput=append:' + log_file(),
        '-p', 'StandardError=append:' + log_file(),
        _blender(), '-b', file, '--python-expr', before + GPU] + frame_arguments(frames)
    run(command, timeout=30)
    return lend


def ended_yet():
    try:
        return os.path.getsize(result_file()) > 0
    except OSError:
        return False


def watch(lend, stop, minutes):
    """Follows the render until its unit has gone. Returns what Blender said, and how it ended."""
    seen, last_line, began, why, started = 0, time.monotonic(), time.monotonic(), None, False
    text = ''
    while True:
        try:
            with open(log_file(), errors='replace') as log:
                log.seek(seen)
                new = log.read()
        except OSError:
            new = ''
        if new:
            seen += len(new.encode(errors='replace'))
            text += new
            last_line = time.monotonic()
        state = unit_state(UNIT)
        started = started or state not in ('inactive', 'failed') or ended_yet()
        if not started and time.monotonic() - began > 60:
            return text, 'never started'
        if started and state in ('inactive', 'failed'):
            if unit_state(lend, user=LEND_IS_USER) not in ('inactive', 'failed'):
                # Its last step could not give the card back: try once more, else the lend's own end does it.
                subprocess.run(LEND_SYSTEMCTL + ['stop', lend], capture_output=True, timeout=120)
            return text, why
        if state in ('active', 'activating') and not why:
            if stop.is_set():
                why = 'stopped'
            elif time.monotonic() - last_line > STALL:
                why = 'stalled'
            if why:
                subprocess.run(['systemctl', '--user', 'stop', '--no-block', UNIT], capture_output=True, timeout=30)
        if time.monotonic() - began > (minutes + GRACE + 5) * 60:
            # Beyond both limits: something is wrong with systemd. The lend's own end is the backstop.
            return text, why or 'lost'
        time.sleep(2)


def outcome():
    try:
        with open(result_file()) as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


@tool('Renders a saved Blender file on the graphics card, from the shell (blender -b), for final renders and '
      'animations. Your own model leaves the card meanwhile and is back before the answer; nothing else can use '
      'the model then. Several to many times faster than the processor. Save the file first, with its '
      'output path, format and frame range set. Blocks until the render ends. For a picture of one frame, look_on_gpu.',
      {'file': {'type': 'string', 'description': 'The saved .blend file, a full path.'},
       'frames': {'type': 'string', 'description': '"all" (the file\'s frame range, the default), one frame like "12", or a range like "1-120".'},
       'max_minutes': {'type': 'integer', 'description': 'The longest it may take, after which it is stopped. Default 60, at most 480.'}},
      required=('file',), changes=True, when=lambda: shutil.which('blender') is not None)
def render_on_gpu(file, frames='all', max_minutes=60):
    return on_the_card(file, frames, max_minutes)


def on_the_card(file, frames, max_minutes, before=''):
    """The model leaves the card, Blender renders from the shell, the model comes back: for render_on_gpu
    and look_on_gpu. before: Python run in Blender ahead of the card's own."""
    file = os.path.expanduser(file.strip())
    if not os.path.isabs(file) or not file.endswith('.blend') or not os.path.isfile(file):
        raise ToolError('file must be the full path of a saved .blend file: {} is not one.'.format(file))
    frames = frames.strip().lower() or 'all'
    if not FRAMES.match(frames):
        raise ToolError('frames must be "all", a frame like "12", or a range like "1-120".')
    frame_arguments(frames)
    if not 1 <= max_minutes <= MOST:
        raise ToolError('max_minutes must be from 1 to {}.'.format(MOST))
    _blender()
    if reserved():
        raise ToolError('The graphics card is kept for games in {} mode, so it is not free. Render on the processor '.format(mode()) +
                        '(blender -b FILE -a), or ask the person to switch back with: luxos-mode ai')
    if not ONE.acquire(blocking=False):
        raise ToolError('A render is running already. Wait for it.')
    call = None
    try:
        if unit_state(UNIT) not in ('inactive', 'failed'):
            raise ToolError('A render is running already ({}). Wait for it.'.format(UNIT))
        if os.path.exists(LENT):
            raise ToolError('The graphics card is lent already, for a picture or another render. Wait for it.')
        busy = model_busy()
        if busy:
            raise ToolError('The model is answering {} other conversation{} now, which unloading it would cut off. '
                            'Try again in a minute, or render on the processor (blender -b FILE -a).'.format(busy, '' if busy == 1 else 's'))
        call = getattr(registry.CURRENT, 'id', None)
        stop = STOP[call] = threading.Event()
        began = time.monotonic()
        lend = start(file, frames, max_minutes, before)
        text, why = watch(lend, stop, max_minutes)
        took = time.monotonic() - began
    finally:
        STOP.pop(call, None)
        ONE.release()
    ended = outcome()
    back = None if models_run() else ('{} mode: it comes back after the game'.format(mode()) if reserved() else
                                      '{} mode: it comes back in a mode that runs it'.format(mode()))
    if back is None:
        end = time.monotonic() + MODEL_BACK
        while not model_answers() and time.monotonic() < end:
            time.sleep(2)
        back = 'back' if model_answers() else 'still loading'
    saved = re.findall(r"Saved: '([^']+)'", text)
    told = re.findall(r'^LUXOS: rendering .* on (\w+) frames .* to (.*)$', text, re.M)
    frames_done = len(set(re.findall(r'^Fra:(\d+)', text, re.M)))
    result = {
        'result': {'success': 'done', 'timeout': 'stopped: it took longer than {} minutes'.format(max_minutes),
                   }.get(ended.get('service_result'), ended.get('service_result') or 'unknown'),
        'minutes': round(took / 60, 1),
        'frames_rendered': frames_done,
        'saved': saved[-5:],
        'files_saved': len(saved),
        'model': back,
    }
    if told:
        result['device'], result['output'] = told[-1]
    if unit_state(lend, user=LEND_IS_USER) not in ('inactive', 'failed'):
        result['model'] = 'not given back yet: it comes back by itself within {} minutes'.format(max_minutes + GRACE)
    if why == 'stopped':
        result['result'] = 'stopped, as asked'
    elif why == 'stalled':
        result['result'] = 'stopped: Blender printed nothing for {} minutes'.format(STALL // 60)
    elif why == 'never started':
        result['result'] = 'it did not start'
    elif why == 'lost':
        result['result'] = 'lost track of it; the model comes back by itself within {} minutes'.format(GRACE)
    if result['result'] != 'done' or not saved:
        result['blender_said'] = '\n'.join(line for line in text.splitlines()
                                           if not line.startswith('Fra:'))[-3000:]
    return result


PREVIEWS = os.path.expanduser('~/Blender/previews')
# Run ahead of the card's own script: a smaller, quicker picture of one frame, into PREVIEWS. The file is
# not saved, so its own output and settings stay as they are.
PREVIEW = '''
import bpy
s = bpy.context.scene
s.render.resolution_percentage = max(1, min(100, int(s.render.resolution_percentage * {share} / 100)))
s.render.image_settings.file_format = "PNG"
s.render.use_file_extension = True
s.render.filepath = {out!r}
if s.render.engine == "CYCLES":
    s.cycles.samples = min(s.cycles.samples, {samples})
    s.cycles.use_denoising = True
'''


@tool('A picture of one frame of a saved Blender file with its real materials and lighting, rendered on the '
      'graphics card with the file\'s own engine (EEVEE too), smaller and quicker than a final render. Your model '
      'leaves the card meanwhile and is back before the answer. Use it when look can only draw solid shading '
      'because the model holds the card. Save the file first. Then read the picture it returns (read_image).',
      {'file': {'type': 'string', 'description': 'The saved .blend file, a full path.'},
       'frame': {'type': 'integer', 'description': 'The frame to show. Default 1.'},
       'size_percent': {'type': 'integer', 'description': 'Share of the file\'s resolution, 10 to 100. Default 50.'}},
      required=('file',), changes=True, when=lambda: shutil.which('blender') is not None)
def look_on_gpu(file, frame=1, size_percent=50):
    if not 0 <= frame <= 999999:
        raise ToolError('frame must be from 0 to 999999.')
    if not 10 <= size_percent <= 100:
        raise ToolError('size_percent must be from 10 to 100.')
    name = os.path.splitext(os.path.basename(file.strip()))[0] or 'preview'
    os.makedirs(PREVIEWS, exist_ok=True)
    out = os.path.join(PREVIEWS, re.sub(r'[^A-Za-z0-9_.-]', '_', name) + '_')
    done = on_the_card(file, str(frame), 15, PREVIEW.format(share=size_percent, out=out, samples=64))
    if done.get('saved'):
        done['image'] = done['saved'][-1]
        done['next'] = 'Read the picture with read_image.'
    return done
