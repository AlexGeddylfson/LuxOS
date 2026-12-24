"""LuxOS: switches on MCP for Blender (blender_mcp, among Blender's own add-ons) the first time each
person opens Blender, so that Crane can work in it. Switched off in Preferences, it stays off."""
import os

import addon_utils
import bpy

MARK = os.path.join(bpy.utils.user_resource('CONFIG'), 'luxos-blender-mcp')
# The add-on would fetch its newest version from GitHub at each start and offer to put it in place
# of this one: LuxOS's Extras updates it, to a version that was looked at. (Startup scripts load
# before add-ons, and its check waits five seconds.)
os.environ.setdefault('BLENDERMCP_NO_UPDATE_CHECK', '1')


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


def register():
    if not bpy.app.background:
        bpy.app.timers.register(_first_time, first_interval=1.0)


def unregister():
    pass
