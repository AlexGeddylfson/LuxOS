"""The strip's menus, drawn as layer windows of their own. GTK's popup menus are xdg popups, which COSMIC
refuses on a layer surface (a protocol error that closes the overlay), so a menu here is a window on the
overlay layer under the click, with a clear window over the whole screen behind it that closes it when
anything else is clicked."""

import gi

gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # noqa: E402

from luxos_looks import glass  # noqa: E402

MARKS = {'on': '●', 'off': '○', 'checked': '✓', 'unchecked': '  '}
OPEN = []      # the menu that is open, and its catcher: one at a time


def css(look):
    radius = min(10, (look.get('corners') or [0, 0, 0])[2] or 0)
    provider = Gtk.CssProvider()
    provider.load_from_data(('''
        .luxos-menu {{ background: {back}; border: 1px solid {line}; border-radius: {radius}px; padding: 6px 0; }}
        .luxos-menu label {{ color: {text}; font-family: "{font}"; }}
        .luxos-menu button {{ background: none; border: none; box-shadow: none; border-radius: 0; padding: 5px 16px;
            min-height: 0; }}
        .luxos-menu button:hover {{ background: {raised}; }}
        .luxos-menu button:hover label {{ color: {accent}; }}
        .luxos-menu button:disabled label {{ color: alpha({text}, .45); }}
        .luxos-menu .mark {{ color: {accent}; min-width: 18px; }}
        .luxos-menu .heading {{ color: {accent}; font-size: 8pt; letter-spacing: 2px; padding: 8px 16px 2px 16px; }}
        .luxos-menu .about {{ color: alpha({text}, .6); font-size: 9pt; }}
        .luxos-menu .remove {{ padding: 5px 12px; }}
        .luxos-menu separator {{ background: {line}; margin: 5px 0; min-height: 1px; }}
        .luxos-catcher {{ background: transparent; }}
    '''.format(radius=radius, **look) + glass.gtk(look, '.luxos-menu', '.luxos-menu .remove', '.luxos-menu entry') + ('''
        .luxos-menu button:hover { background: alpha(white, .10); }
        .luxos-menu separator { background: alpha(white, .12); }
    ''' if look.get('glass') else '')).encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def close(*_):
    while OPEN:
        OPEN.pop().destroy()
    return True


def layer(window, monitor, edges, margins=(0, 0)):
    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, 'luxos-menu')
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_monitor(window, monitor)
    GtkLayerShell.set_exclusive_zone(window, -1)       # over the panels too
    for edge in edges:
        GtkLayerShell.set_anchor(window, getattr(GtkLayerShell.Edge, edge.upper()), True)
    GtkLayerShell.set_margin(window, GtkLayerShell.Edge.TOP, margins[0])
    GtkLayerShell.set_margin(window, GtkLayerShell.Edge.LEFT, margins[1])
    visual = window.get_screen().get_rgba_visual()
    if visual:
        window.set_visual(visual)


class Menu(Gtk.Window):
    """Built like a menu (heading, item, separator), then shown at x, y of a monitor."""

    def __init__(self):
        super().__init__()
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.box.get_style_context().add_class('luxos-menu')
        self.add(self.box)

    def heading(self, text):
        label = Gtk.Label(label=text.upper(), xalign=0)
        label.get_style_context().add_class('heading')
        self.box.add(label)

    def separator(self):
        self.box.add(Gtk.Separator())

    def item(self, text, action=None, sensitive=True, mark=None, about=None, remove=None):
        row = Gtk.Box()
        button = Gtk.Button()
        inside = Gtk.Box(spacing=6)
        if mark:
            sign = Gtk.Label(label=MARKS[mark])
            sign.get_style_context().add_class('mark')
            inside.add(sign)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        words.add(Gtk.Label(label=text, xalign=0))
        if about:
            small = Gtk.Label(label=about, xalign=0)
            small.get_style_context().add_class('about')
            words.add(small)
        inside.add(words)
        button.add(inside)
        button.set_sensitive(sensitive and action is not None)
        if action:
            button.connect('clicked', lambda *_: (close(), GLib.idle_add(lambda: action() and False)))
        row.pack_start(button, True, True, 0)
        if remove:
            cross = Gtk.Button(label='×', tooltip_text='Remove')
            cross.get_style_context().add_class('remove')
            cross.connect('clicked', lambda *_: (close(), remove()))
            row.pack_end(cross, False, False, 0)
        self.box.add(row)

    def show_at(self, monitor, x, y, upward=False):
        """At x, y of the monitor: below that point, or above it near the bottom of the screen."""
        close()
        catcher = Gtk.Window()
        layer(catcher, monitor, ('top', 'bottom', 'left', 'right'))
        catcher.set_app_paintable(True)
        catcher.get_style_context().add_class('luxos-catcher')
        catcher.connect('draw', clear)
        catcher.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        catcher.connect('button-press-event', close)
        catcher.show_all()
        area = monitor.get_geometry()
        self.box.show_all()
        width = self.box.get_preferred_width()[1]        # its own width, to keep it on the screen
        x = int(max(8, min(x, area.width - width - 8)))
        if upward:
            layer(self, monitor, ('bottom', 'left'), (0, x))
            GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, int(max(0, area.height - y + 24)))
        else:
            layer(self, monitor, ('top', 'left'), (int(y), x))
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)   # Escape closes it
        self.set_app_paintable(True)
        self.connect('draw', clear)
        self.connect('key-press-event', lambda _, event: close() if event.keyval == Gdk.KEY_Escape else False)
        self.show_all()
        OPEN.extend([self, catcher])


def clear(widget, context):
    context.set_source_rgba(0, 0, 0, 0)
    context.set_operator(1)
    context.paint()
    context.set_operator(2)
    return False
