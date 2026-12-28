# Following LuxOS's look in an app

LuxOS writes the look in use to `~/.config/luxos/look.json` (or `$XDG_CONFIG_HOME/luxos/look.json`)
each time the look changes (`luxos-look`) and at each sign-in (luxos-overlay). An app that follows it
reads the file at start and looks at it again every few seconds (or watches it); it is replaced whole
(a new file renamed over it), never half written. With no file, or `"key": "none"`, the app keeps its
own look.

```json
{
 "version": 1,
 "key": "mars-glass",
 "name": "Mars glass",
 "dark": true,
 "glass": true,
 "colors": {"back": "#1c0d09", "raised": "#28130d", "text": "#f7e6d8", "line": "#7a321a", "accent": "#e8793f"},
 "corners": [6, 12, 20, 28, 160],
 "font": "D-DIN",
 "mono": "JetBrains Mono",
 "frost": "/home/NAME/.cache/luxos/frost-0123456789ab.png"
}
```

- `colors`: `back` the window's background, `raised` panels and fields on it, `text`, `line` borders
  and rules, `accent` what is chosen or active. Keep state colors (working, done, failed) your own.
- `corners`: COSMIC's radii, extra small to extra large; small (`corners[1]`) suits buttons and fields.
- `font`, `mono`: the look's fonts, both installed with LuxOS.
- `version` grows only if a field changes meaning; new fields can appear at any time.

## Glass

When `glass` is true, `frost` is the wallpaper COSMIC shows, blurred (480x270, stretch it to cover,
centered): the look's own `/usr/share/luxos/looks/KEY/frost.png`, or one made for a wallpaper someone
picked. It gets a new name for each wallpaper, so a new name means a new picture. Without `frost`
(LuxOS before luxos-looks 1.16), use the look's own. What the glass looks do, and what an app can do too:

- the window's background: `frost.png`, covering it, with `back` over it at about 35–60%;
- panels: `back` at about 45–50% over that, a sheen (white 9% at the top fading to nothing by 40%),
  a glow of `accent` (about 10%) along the bottom, a 1px border of white at 12–16% whose top edge is
  brighter (white 22–45%), and a soft shadow;
- buttons: white at 7–10% with a brighter top edge; fields: black at about 22%.

If the toolkit can blur what is behind an element (CSS `backdrop-filter: blur(22px) saturate(160%)`),
panels blur the frosted background again; if not, the frost alone looks right.

Who follows it so far: LuxOS's own menus, Crane's bar and corner (luxos-crane), Poly (luxos-poly),
Parental controls on the PC (luxos-parental), the Crane app
(Crane-Desktop, `crane_app/look.py` and the `look` event in `ui/app.js`), and Oracle
(`Services/LuxosLook.cs`, `MainWindow.Glass.cs`).

### How Oracle does it (Avalonia)

Avalonia can't blur inside a window on Linux, so the frost is the glass. Oracle shows it only while its
theme follows the desktop and nobody chose a backdrop picture of their own: the frost goes behind the
whole window, covered by the background color as much as Oracle's readability rule asks (so its paler
and red text stay readable), and the sidebar and tabs get a pane brush (part see-through, a sheen that
stops at 42%, an accent glow at the bottom, a white edge at 13%). It watches look.json and changes
within a moment.
