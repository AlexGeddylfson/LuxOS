"""LuxOS: switches on MCP for Blender (blender_mcp, among Blender's own add-ons) the first time each
person opens Blender, so that Crane can work in it. Switched off in Preferences, it stays off."""
import os
import sys

import addon_utils
import bpy

MARK = os.path.join(bpy.utils.user_resource('CONFIG'), 'luxos-blender-mcp')
# The add-on would fetch its newest version from GitHub at each start and offer to put it in place
# of this one: LuxOS's Extras updates it, to a version that was looked at. (Startup scripts load
# before add-ons, and its check waits five seconds.)
os.environ.setdefault('BLENDERMCP_NO_UPDATE_CHECK', '1')


class _Steady:
    """Blender's output, where a write that fails goes to /dev/null from then on. Started by a
    program that has since quit, Blender writes into a closed pipe, and every print fails: one in the
    MCP add-on's command loop stopped it for good, and Crane's commands went unanswered."""

    def __init__(self, stream):
        self._stream = stream

    def _fall_back(self):
        self._stream = open(os.devnull, 'w')

    def write(self, text):
        try:
            return self._stream.write(text)
        except (OSError, ValueError):
            self._fall_back()
            return len(text)

    def flush(self):
        try:
            self._stream.flush()
        except (OSError, ValueError):
            self._fall_back()

    def __getattr__(self, name):
        return getattr(self._stream, name)


for _name in ('stdout', 'stderr'):
    if getattr(sys, _name, None) is not None and not isinstance(getattr(sys, _name), _Steady):
        setattr(sys, _name, _Steady(getattr(sys, _name)))


def _no_stale_copy():
    """A copy of the add-on in the person's own add-ons folder (`install-addon` puts one there) comes
    before Blender's, and would keep its version when Extras updates Blender's. One that is the same
    file goes; one that differs is somebody's own, and stays."""
    import filecmp
    try:
        own = os.path.join(bpy.utils.user_resource('SCRIPTS', path='addons'), 'blender_mcp.py')
        core = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'addons_core', 'blender_mcp.py')
        if os.path.isfile(own) and os.path.isfile(core) and filecmp.cmp(own, core, shallow=False):
            os.remove(own)
    except Exception as problem:  # Blender carries on
        print('LuxOS: could not look at the MCP add-on copy:', problem)


REMEMBERED = os.path.expanduser('~/.config/luxos/blender-compute-device')


def _model_on_gpu():
    """Whether LuxOS's AI model has the graphics card: not in gaming mode, which unloads it, nor while
    it is lent (/run/luxos/lent: a render through luxos-mcp's render_on_gpu, or a picture)."""
    import json
    if os.path.exists('/run/luxos/lent'):
        return False
    try:
        with open('/run/luxos/mode.json') as file:
            now = json.load(file)
        return now['models'] if 'models' in now else now.get('mode') != 'gaming'
    except (OSError, ValueError, AttributeError):
        return os.path.exists('/etc/luxos/model.conf')


@bpy.app.handlers.persistent
def _cpu_while_the_model_runs(*_):
    """The AI model fills most of the graphics card. A GPU render beside it ran the card out of memory
    and froze the computer, so while the model is loaded Cycles renders on the processor: with no
    compute device, Blender has no GPU to pick, whatever a file asks for. EEVEE always uses the card,
    so Crane is told to render with Cycles."""
    try:   # the Cycles add-on may not be loaded yet when the first file opens
        prefs = bpy.context.preferences.addons['cycles'].preferences
    except (KeyError, AttributeError):
        prefs = None
    if not _model_on_gpu():
        # The person's own choice of card comes back, as Blender saves its preferences.
        if prefs is not None and prefs.compute_device_type == 'NONE' and os.path.exists(REMEMBERED):
            try:
                with open(REMEMBERED) as file:
                    prefs.compute_device_type = file.read().strip()
                os.remove(REMEMBERED)
            except (OSError, TypeError):
                pass
        return None
    if prefs is not None and prefs.compute_device_type != 'NONE':
        try:
            os.makedirs(os.path.dirname(REMEMBERED), exist_ok=True)
            with open(REMEMBERED, 'w') as file:
                file.write(prefs.compute_device_type)
        except OSError:
            pass
        prefs.compute_device_type = 'NONE'
    for scene in bpy.data.scenes:
        try:
            if scene.cycles.device != 'CPU':
                scene.cycles.device = 'CPU'
        except (AttributeError, TypeError):
            pass
    return None


ENGINE_WAS = 'luxos_engine'      # a scene's own engine, kept in the file while EEVEE is off


def _drawing_on_the_card():
    """Whether Blender draws (viewport, EEVEE) on the card the model holds. LuxOS's blender launcher
    starts it on Mesa's software drivers then (LUXOS_BLENDER_SOFTWARE), which use no graphics memory:
    EEVEE and material previews are only slow there. A Blender started while the card was free (a game,
    a render) is on the card, and the model may come back meanwhile."""
    return os.environ.get('LUXOS_BLENDER_SOFTWARE') != '1' and _model_on_gpu()


def _no_eevee_while_the_model_runs():
    """EEVEE draws and renders only on the graphics card. While the model holds it, a scene set to EEVEE
    renders with Cycles (on the processor), in renders from the shell too, and gets its own engine back
    once the card is free: in render_on_gpu's Blender, after a game, when the model is gone. The engine
    it had is kept in the file, so a file saved meanwhile still renders with it on the card."""
    on = _drawing_on_the_card()
    for scene in bpy.data.scenes:
        try:
            render = scene.render
            if on and 'EEVEE' in render.engine:
                scene[ENGINE_WAS] = render.engine
                render.engine = 'CYCLES'
            elif not on and scene.get(ENGINE_WAS):
                render.engine = scene[ENGINE_WAS]
                del scene[ENGINE_WAS]
        except (AttributeError, TypeError, KeyError):
            pass
    return on


def _solid_views():
    """Material preview is EEVEE on the card: views on the screen showing it go to solid."""
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type != 'VIEW_3D':
                    continue
                for space in area.spaces:
                    if space.type == 'VIEW_3D' and space.shading.type == 'MATERIAL':
                        space.shading.type = 'SOLID'
    except (AttributeError, TypeError, ReferenceError):
        pass


@bpy.app.handlers.persistent
def _keep_the_card_safe(*_):
    if _no_eevee_while_the_model_runs() and not bpy.app.background:
        _solid_views()


def _watch_the_card():
    try:
        _keep_the_card_safe()
    except Exception as problem:   # a timer that raises is never run again
        print('LuxOS: could not check the graphics card:', problem)
    return 1.0


def _first_time():
    if os.path.exists(MARK):
        return None
    try:
        addon_utils.enable('blender_mcp', default_set=True, persistent=True)
        bpy.ops.wm.save_userpref()
    except Exception as problem:  # Blender carries on without it
        print('LuxOS: could not switch on MCP for Blender:', problem)
        return None
    os.makedirs(os.path.dirname(MARK), exist_ok=True)
    open(MARK, 'w').close()
    return None


KEEP_EVERY = 120   # seconds
KEPT = os.path.expanduser('~/Blender/recovery')
_changed = [False]


@bpy.app.handlers.persistent
def _note_a_change(*_):
    # Code run through the MCP edits bpy.data directly, which does not always mark the file unsaved.
    _changed[0] = True


@bpy.app.handlers.persistent
def _nothing_new(*_):
    _changed[0] = False


def _keep_a_copy():
    """Every two minutes, when something changed since the last copy or save, a copy of the open file goes to
    ~/Blender/recovery (one per file name; 'untitled' for a file never saved). The copy leaves the
    file being edited as it was: same name, still unsaved. Blender's own autosave goes to /tmp,
    which a restart empties, so after a crash this is what is left of the work."""
    try:
        if (_changed[0] or bpy.data.is_dirty) and bpy.data.objects:
            name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or 'untitled'
            os.makedirs(KEPT, exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(KEPT, name + '.blend'), copy=True,
                                        check_existing=False)
            _changed[0] = False
    except Exception as problem:   # a timer that raises is never run again
        print('LuxOS: could not keep a copy of the work:', problem)
    return KEEP_EVERY


def register():
    _no_stale_copy()
    # At the start (the Cycles add-on is loaded by then), and for every file opened, in renders from
    # the shell (blender -b) too.
    bpy.app.timers.register(_cpu_while_the_model_runs, first_interval=0.5)
    if _cpu_while_the_model_runs not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_cpu_while_the_model_runs)
    if _cpu_while_the_model_runs not in bpy.app.handlers.render_init:
        bpy.app.handlers.render_init.append(_cpu_while_the_model_runs)
    # EEVEE off while the model holds the card: at each file opened (renders from the shell included),
    # and every second in the open Blender, whatever code the model runs there. Not as a render starts:
    # its engine is chosen by then.
    if _keep_the_card_safe not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_keep_the_card_safe)
    if not bpy.app.background:
        bpy.app.timers.register(_watch_the_card, first_interval=1.0, persistent=True)
    if not bpy.app.background:
        bpy.app.timers.register(_first_time, first_interval=1.0)
        bpy.app.handlers.depsgraph_update_post.append(_note_a_change)
        bpy.app.handlers.save_post.append(_nothing_new)
        bpy.app.handlers.load_post.append(_nothing_new)
        bpy.app.timers.register(_keep_a_copy, first_interval=KEEP_EVERY, persistent=True)


def unregister():
    pass
