"""The Welcome app's pages. In order they're the tour, at the first start; each is also a help topic.

Each page: its key, title, symbolic icon, paragraphs (Pango markup) and buttons (label, command).
The Backups and Report pages have their own parts too, made by the app.
"""

CRANE = ['gapplication', 'action', 'org.luxos.CraneBar', 'toggle']
LOOKS = ['luxos-look']
EXTRAS = ['gtk-launch', 'org.luxos.Extras']
MONITOR = ['gtk-launch', 'com.system76.CosmicMonitor']
GPU = ['/usr/lib/luxos/luxos-gpu-watch']
STORE = ['cosmic-store']
SETTINGS = ['cosmic-settings']
DISKS = ['gtk-launch', 'org.gnome.DiskUtility']

PAGES = [
    dict(key='welcome', title='Welcome to LuxOS', icon='go-home-symbolic', text=[
        'LuxOS is a desktop with an AI that runs on this computer itself: no account, no '
        'subscription, and what you ask stays here.',
        'This tour takes a minute. Everything in it is also here later: open <b>Help</b> from '
        'the apps.',
    ]),
    dict(key='looks', title='Your look', icon='applications-graphics-symbolic', text=[
        'A look sets the colours, the wallpaper, the fonts, the icons\' colour and the status '
        'strip all at once. Mission control is the first; there are others, from Mars to a '
        'blueprint.',
        'Change any part of it in Settings afterwards: it stays until you choose another look.',
    ], buttons=[('Choose a look', LOOKS)]),
    dict(key='crane', title='Crane, your assistant', icon='dialog-question-symbolic', text=[
        'Press <b>Super+C</b> (the Windows key and C), or click <b>Ask Crane</b> in the top bar, and '
        'type. Crane can answer, look things up on this computer, write and run code, and drive '
        'programs such as Blender.',
        'It asks before it changes anything outside its own folder. You can answer those questions '
        'from your phone, too, on Crane\'s web page.',
        'While it works, a small card shows what it is doing, then tucks itself into the bar.',
    ], buttons=[('Ask Crane', CRANE)]),
    dict(key='strip', title='The status strip', icon='utilities-system-monitor-symbolic', text=[
        'The strip along the top shows the mode, the model and how busy the computer is. Every '
        'figure on it opens something:',
        '<b>Mode</b>: AI, General or Gaming, and your own presets.\n'
        '<b>Model</b>: the other models on this computer, and which graphics card to load one on.\n'
        '<b>GPU</b> and <b>VRAM</b>: the graphics card, live.\n'
        '<b>CPU</b> and <b>RAM</b>: the System Monitor, with what each program takes.',
        'With more than one screen, the top bar, the dock and the strip can stay on the main one '
        '(handy when another stands on its side): the switch is at the bottom of <b>Looks</b>.',
    ], buttons=[('System Monitor', MONITOR), ('Graphics card', GPU), ('Looks', LOOKS)]),
    dict(key='modes', title='AI, General and Gaming', icon='input-gaming-symbolic', text=[
        '<b>AI</b>: the model is loaded and ready. It uses most of the graphics card\'s memory.\n'
        '<b>General</b>: no model, normal power: the graphics card is free for other programs.\n'
        '<b>Gaming</b>: no model, and the computer set up to play.',
        'Starting a game from Steam switches to Gaming by itself, and back when you stop playing. '
        'Turn that off in the mode menu, or with <tt>luxos-mode auto off</tt>.',
        'Your own presets (a mode, a model, a card) are saved from the mode menu: set things as you '
        'like them, then <b>Save as a preset</b>.',
    ]),
    dict(key='models', title='Models', icon='applications-science-symbolic', text=[
        'The model is the AI itself. Extras offers the ones that fit your graphics card; the strip\'s '
        'model menu switches between them.',
        'In a terminal: <tt>luxos-model</tt> says what is running, <tt>luxos-model list</tt> what '
        'else is here, and <tt>sudo luxos-model import FILE.gguf</tt> adds one you downloaded. Each '
        'model keeps its own settings, in <tt>/etc/luxos/models.d</tt>.',
        'While the model runs the computer doesn\'t go to sleep, so an answer is never cut off. It '
        'sleeps as usual in General or Gaming mode.',
    ], buttons=[('Extras', EXTRAS)]),
    dict(key='extras', title='Extras', icon='system-software-install-symbolic', text=[
        'Extras installs what LuxOS doesn\'t carry on its disk: AI models sized for your card, '
        'Blender, ComfyUI, Android tools, game streaming and more. It also adds Steam libraries '
        'from other drives.',
        'Ordinary apps are in the <b>Store</b>.',
    ], buttons=[('Extras', EXTRAS), ('Store', STORE)]),
    dict(key='backups', title='Backups', icon='drive-harddisk-symbolic', text=[
        'Keep copies of your own files (your home folder) on another drive. Choose the drive once; '
        'LuxOS can then back up every day by itself while it is connected.',
        'Each backup is a folder of plain files, named by its date: to get something back, open it '
        'and copy the file. Only what changed takes new space.',
    ]),
    dict(key='windows', title='Coming from Windows', icon='folder-documents-symbolic', text=[
        '<b>Before installing, in Windows:</b>',
        '• <b>Turn off Fast Startup</b>: Control Panel, Power Options, <i>Choose what the power buttons '
        'do</i>, untick <i>Turn on fast startup</i>. Otherwise Windows never quite shuts down and keeps its '
        'drive half in use, and LuxOS opens it only to read.',
        '• <b>BitLocker:</b> many Windows 11 computers encrypt their drive without asking (Settings, '
        'Privacy &amp; security, Device encryption). LuxOS can\'t read a locked drive: turn it off there, '
        'and let it finish, before installing.',
        '• <b>OneDrive:</b> files kept only online aren\'t on the drive. Right-click the OneDrive folder and '
        'choose <i>Always keep on this device</i>.',
        '<b>Where LuxOS goes.</b> On a drive of its own, Windows stays as it is, and the installer offers to '
        'copy each person\'s Windows files (Documents, Pictures, Desktop, Videos, Music, Downloads, OneDrive) '
        'and Steam games installed in Windows, in the background once LuxOS has started. Windows keeps them '
        'too. On the drive Windows is on, everything there is erased: copy what you want to keep to another '
        'drive first. That drive can stay as it is (NTFS or exFAT): no formatting needed.',
        '<b>Later:</b> Extras, <i>Your other drives</i>, <i>Look</i>, then <i>Bring over</i>. Copies never '
        'replace a file that is already there.',
        '<b>Steam games</b> from Windows go to <tt>~/Games/SteamLibrary</tt>, and Steam shows them after you '
        'sign in again. Steam runs them with Proton, from the same files. A game that has a Linux version '
        'may download it: to keep the Windows one, set Proton in the game\'s Properties, Compatibility. '
        'Steam libraries stay where they are on Linux drives; on Windows drives (NTFS) games often break, '
        'which is why they are copied.',
        '<b>Making a drive LuxOS\'s</b> (it erases everything on it): in <b>Disks</b>, choose the drive, '
        'the menu, <i>Format Disk</i>; then <b>+</b>, <i>Ext4</i>, and a name. Then in Extras, <i>Look on '
        'the other drives</i> to keep AI models there, and in Steam, Settings, Storage, <i>Add drive</i>. '
        'Steam moves games between drives there too, without downloading them.',
        '<b>What doesn\'t come:</b> Windows programs; install their Linux ones from the Store or Extras '
        '(Roblox and Roblox Studio are in Extras). Saves of games outside Steam Cloud are often in '
        'Documents\\My Games and come with Documents.',
    ], buttons=[('Extras', EXTRAS), ('Disks', DISKS)]),
    dict(key='remote', title='Remote control', icon='preferences-desktop-remote-desktop-symbolic', text=[
        'See this desktop and use it from another computer or a phone, with any VNC viewer '
        '(TigerVNC, RealVNC Viewer, Remmina, macOS Screen Sharing). Nothing asks on this screen '
        'first: the password keeps others out, and a notice says when someone connects.',
        'The viewer sees the main screen first. <b>Ctrl+Alt+Shift+Right</b> or <b>Left</b> in the '
        'viewer shows the next screen. It works from the home network and from VPNs; from '
        'anywhere else, connect through a VPN.',
        '<b>All grey?</b> The screen is locked: type your password and press Enter.',
        '<b>Only while you\'re logged in.</b> After a restart nobody can connect until someone logs '
        'in at the computer, unless it logs in by itself (automatic login, chosen when installing).',
        '<b>A viewer that won\'t connect</b> (some phone apps know only the old VNC password): tick '
        '<i>Also let in old viewers</i>. Only the first 8 letters of the password count then.',
        '<b>Shared the password?</b> Make a new one: viewers connected now have to sign in again.',
    ]),
    dict(key='updates', title='Updates', icon='software-update-available-symbolic', text=[
        'LuxOS\'s own programs (Crane, the looks, the model service) update from LuxOS\'s feed, '
        'and the rest of the system from Pop!_OS and Ubuntu, together. <b>LuxOS Updates</b> says '
        'when there are some; install them from the Store.',
        'In a terminal: <tt>sudo apt update &amp;&amp; sudo apt full-upgrade</tt>.',
    ], buttons=[('Store', STORE)]),
    dict(key='trouble', title='If something goes wrong', icon='dialog-warning-symbolic', text=[
        '<b>Crane doesn\'t answer.</b> Look at the model on the strip: if it says it\'s loading, '
        'wait. If it says it\'s off, choose AI mode.',
        '<b>"The graphics card isn\'t answering."</b> The graphics driver has hung. Save your work and '
        'restart the computer: until then LuxOS doesn\'t start anything on the card, so nothing '
        'else hangs with it.',
        '<b>The screen reader talks.</b> <b>Super+Alt+S</b> turns it off (and on).',
        '<b>Something else.</b> Make a problem report: it says how this computer is, without your '
        'name or addresses, for you to attach to a report.',
    ], buttons=[('Graphics card', GPU)]),
    dict(key='report', title='Report a problem', icon='mail-send-symbolic', text=[
        'This makes a text file about how LuxOS is on this computer: its version and packages, the '
        'graphics card, the model, and the errors since it started. Your user name, computer name, '
        'network addresses and anything like a password are taken out.',
        'Nothing is sent: read it, then attach it to a report on LuxOS\'s page if you like.',
    ]),
    dict(key='keys', title='Keyboard shortcuts', icon='input-keyboard-symbolic', text=[
        '<b>Super+C</b>  Ask Crane\n'
        '<b>Super+A</b>  all the apps\n'
        '<b>Super+T</b>  a terminal\n'
        '<b>Super+F</b>  your files\n'
        '<b>Super+Alt+S</b>  the screen reader, on or off\n'
        '<b>Print Screen</b>  a screenshot',
        'All of them, and your own, are in Settings, under Keyboard.',
    ], buttons=[('Settings', SETTINGS)]),
    dict(key='done', title='That\'s the tour', icon='emblem-ok-symbolic', text=[
        'Everything here is in <b>Help</b>, in the apps, whenever you want it again.',
        'Enjoy LuxOS.',
    ]),
]
TOUR_ONLY = {'done'}


def page(key):
    return next((p for p in PAGES if p['key'] == key), PAGES[0])
