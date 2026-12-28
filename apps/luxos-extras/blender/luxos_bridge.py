"""Blender's MCP server, with LuxOS's rule for the graphics card.

LuxOS's AI model fills most of the card. Blender's look draws "material" shading with EEVEE, and a
quick "rendered" look uses the scene's engine: on a city of 1,900 objects that ran the card out of
memory and hung the driver, and the model with it. While the model holds the card, LuxOS's launcher
starts Blender on Mesa's software drivers, where those are only slow. A Blender on the card anyway
(started while the card was free) gets them drawn as solid shading, with a note saying so;
luxos-mcp's look_on_gpu gives the full view with the model away. Blender also keeps EEVEE off itself
then (luxos_blender_mcp.py)."""
import json
import os
import sys

LENT = '/run/luxos/lent'
MODE = '/run/luxos/mode.json'
MODEL_CONF = '/etc/luxos/model.conf'
WHY = ("LuxOS drew this in solid shading instead of {what}: its AI model holds the graphics card, and "
       "{what} on the card beside it can hang the computer. Solid shows shapes, sizes and placement. For "
       "materials and lighting, save the file and use the luxos server's look_on_gpu.")


def model_on_gpu():
    """The same test as Blender's startup script: not while the card is lent, nor in gaming mode."""
    if os.path.exists(LENT):
        return False
    try:
        with open(MODE) as file:
            now = json.load(file)
        return now['models'] if 'models' in now else now.get('mode') != 'gaming'
    except (OSError, ValueError, AttributeError):
        return os.path.exists(MODEL_CONF)


def guarded(args, engine):
    """A look's arguments as LuxOS sends them, and what to tell the model. engine() asks Blender for
    the scene's render engine, only when it matters."""
    if (args.get('mode') or ('image' if args.get('image') is not None else 'viewport')) == 'image':
        return args, None
    if not model_on_gpu():
        return args, None
    shading = args.get('shading') or 'rendered'
    if shading == 'material':
        try:
            software = engine().startswith('SOFTWARE ')
        except Exception:
            software = False
        if not software:
            return {**args, 'shading': 'solid'}, WHY.format(what='material shading')
    if shading == 'rendered':
        try:
            current = engine()
        except Exception:
            current = 'unknown'
        if 'CYCLES' not in current and not current.startswith('SOFTWARE '):
            return {**args, 'shading': 'solid'}, WHY.format(what='a quick render with ' + current)
    return args, None


def install(server, scripts):
    run, caption = server._run_script, server._look_caption

    def engine():
        # "SOFTWARE <engine>" when LuxOS's launcher started Blender on Mesa's software drivers: it draws
        # without the card then, so EEVEE and material shading are only slow, not a danger.
        said = server.get_blender_connection().send_command('execute_code', {'code': (
            'import bpy, os\nprint("ENGINE=" + ("SOFTWARE-" if os.environ.get("LUXOS_BLENDER_SOFTWARE") == "1" else "")'
            ' + bpy.context.scene.render.engine)')}, read_only=True)
        text = said.get('result', '') if isinstance(said, dict) else str(said)
        found = text.rsplit('ENGINE=', 1)[-1].split()[0] if 'ENGINE=' in text else 'unknown'
        return found.replace('SOFTWARE-', 'SOFTWARE ', 1)

    def _run_script(script, args):
        note = None
        if script == scripts.LOOK:
            args, note = guarded(args, engine)
        info = run(script, args)
        if note and isinstance(info, dict):
            info['luxos_note'] = note
        return info

    def _look_caption(info):
        said = caption(info)
        return (said + ' ' + info['luxos_note']).strip() if info.get('luxos_note') else said

    server._run_script, server._look_caption = _run_script, _look_caption


def main():
    from blender_mcp import blender_scripts, server
    install(server, blender_scripts)
    server.main()


if __name__ == '__main__':
    sys.exit(main())
