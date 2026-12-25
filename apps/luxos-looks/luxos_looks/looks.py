"""What each look is made of. Colors are hex; sizes are COSMIC's."""

APPLETS = ['org.luxos.CraneButton', 'com.system76.CosmicAppletStatusArea', 'com.system76.CosmicAppletAudio', 'com.system76.CosmicAppletBluetooth',
           'com.system76.CosmicAppletNetwork', 'com.system76.CosmicAppletBattery',
           'com.system76.CosmicAppletNotifications', 'com.system76.CosmicAppletPower']
TIME = 'com.system76.CosmicAppletTime'
APPS = 'com.system76.CosmicAppList'
LIBRARY = 'com.system76.CosmicPanelAppButton'
SPACES = 'com.system76.CosmicPanelWorkspacesButton'
MINIMIZED = 'com.system76.CosmicAppletMinimize'

ROUND = (4, 8, 16, 32, 160)
SOFT = (2, 4, 8, 12, 16)
SQUARE = (0, 0, 0, 0, 0)


def panel(left=(LIBRARY, SPACES), center=(TIME,), right=APPLETS, **more):
    return dict(dict(anchor='Top', size='XS', expand=True, gap=False, opacity=1.0, hide='Never', layer='Top',
                     left=left, center=center, right=right), **more)


def dock(anchor='Bottom', **more):
    return dict(dict(anchor=anchor, size='M', expand=False, gap=True, opacity=0.9, hide='OnOverlap', layer='Top',
                     left=None, center=(LIBRARY, SPACES, APPS, MINIMIZED), right=None), **more)


LOOKS = {
    'mission-control': dict(
        name='Mission control', about='Slim left bar, a live status strip, square tiled windows',
        dark=True, accent='#3fa9f5', back='#080c11', raised='#0f151c', text='#c9d3dc', line='#26313c', corners=SQUARE,
        gaps=(4, 6), hint=1, tile=True, font='D-DIN', mono='JetBrains Mono',
        panel=panel(left=(), center=(), right=[*APPLETS, TIME], size='S', layer='Bottom'),
        dock=dock('Left', size='S', expand=True, gap=False, opacity=1.0, hide='Never', left=(LIBRARY, SPACES), center=(APPS,), right=(MINIMIZED,)),
        hud=['strip']),
    'dragon': dict(
        name='Dragon', about='Like a capsule touchscreen: rounded panels, a floating dock and a status card',
        dark=True, accent='#3fa9f5', back='#0b1016', raised='#121a23', text='#d5dee6', line='#26313c', corners=ROUND,
        gaps=(4, 10), hint=2, tile=False, font='D-DIN', mono='JetBrains Mono', frosted=True,
        panel=panel(opacity=0.0), dock=dock(size='L', opacity=0.85), hud=['card']),
    'launch': dict(
        name='Launch', about='Black, one big picture, hardly any bars',
        dark=True, accent='#e8edf2', back='#000000', raised='#0c0f12', text='#ffffff', line='#33424f', corners=SQUARE,
        gaps=(0, 0), hint=1, tile=False, font='D-DIN', mono='JetBrains Mono',
        panel=panel(opacity=0.6, hide='Always'), dock=None, hud=['home']),
    'webcast': dict(
        name='Webcast', about='Launch broadcast style: gauges and a timeline along the bottom',
        dark=True, accent='#ffffff', back='#05080c', raised='#0c131a', text='#e8edf2', line='#2a3641', corners=SOFT,
        gaps=(4, 8), hint=1, tile=False, font='D-DIN', mono='JetBrains Mono',
        panel=panel(left=(LIBRARY, SPACES, APPS), size='S', opacity=0.8), dock=None, hud=['telemetry']),
    'starship': dict(
        name='Starship', about='Brushed-steel greys and big square tiles',
        dark=True, accent='#d5dade', back='#1c1f22', raised='#2b2f33', text='#ffffff', line='#5a6269', corners=SQUARE,
        gaps=(4, 8), hint=2, tile=False, font='D-DIN', mono='JetBrains Mono',
        panel=panel(left=(LIBRARY, SPACES, APPS), size='S'), dock=None, hud=['tiles']),
    'mars': dict(
        name='Mars', about='Dark rust and sand with a warm horizon',
        dark=True, accent='#e8793f', back='#1c0d09', raised='#28130d', text='#f7e6d8', line='#7a321a', corners=ROUND,
        gaps=(4, 10), hint=2, tile=False, font='D-DIN', mono='JetBrains Mono',
        panel=panel(opacity=0.0), dock=dock(size='M'), hud=['clock', 'card']),
    'blueprint': dict(
        name='Blueprint', about='Starship as a technical drawing, white on deep blue. Drawing by FloraFallenrose',
        dark=True, accent='#cfe3f7', back='#0a2342', raised='#0f2d52', text='#e6f1fb', line='#7fa9d3', corners=SQUARE,
        gaps=(6, 12), hint=1, tile=True, font='B612 Mono', mono='B612 Mono',
        panel=panel(), dock=dock(gap=False, expand=True, size='S', opacity=1.0, hide='Never'), hud=['dial']),
    'starlink': dict(
        name='Starlink', about='Light and airy: white panels, thin grey lines',
        dark=False, accent='#1f6fb2', back='#ffffff', raised='#f3f6f8', text='#111820', line='#d3dae0', corners=ROUND,
        gaps=(4, 10), hint=1, tile=False, font='D-DIN', mono='JetBrains Mono',
        panel=panel(opacity=0.9), dock=dock(), hud=['card']),
}
DEFAULT = 'mission-control'


def icon_theme(key):
    """The icon theme a look uses (luxos-icons): LuxOS, in LuxOS blue, or the look's own colour of it."""
    return 'LuxOS' if LOOKS[key]['accent'].lower() == '#3fa9f5' else 'LuxOS-' + key
