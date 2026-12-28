"""Glass for GTK windows (menus, Crane's bar and corner) in the glass looks: see-through, a sheen on the
top half, light on the top edge, a glow of the look's color at the bottom, and glass buttons.

gtk(look, '.luxos-menu') is CSS to add after a window's own, or '' when the look isn't glass. The
window needs an RGBA visual for what is behind to show through.
"""


def gtk(look, panel, buttons='button', fields='entry'):
    """panel: the selector of what is the sheet of glass; buttons, fields: the selectors of those in it."""
    if not look.get('glass'):
        return ''
    return '''
{panel} {{
    background-color: alpha({back}, .74);
    background-image: linear-gradient(to bottom, alpha(white, .13), alpha(white, .035) 40%, alpha(white, 0) 41%),
                      linear-gradient(to top, alpha({accent}, .12), alpha({accent}, 0) 45%);
    border: 1px solid alpha(white, .16);
    border-top-color: alpha(white, .45);
    box-shadow: inset 0 1px alpha(white, .10), inset 0 -1px alpha(white, .07);
}}
{buttons} {{
    background-color: alpha(white, .07);
    background-image: linear-gradient(to bottom, alpha(white, .10), alpha(white, 0) 60%);
    border: 1px solid alpha(white, .14);
    border-top-color: alpha(white, .30);
}}
{buttons}:hover, {buttons}:focus {{ background-color: alpha(white, .13); border-color: alpha({accent}, .8); }}
{fields} {{ background-color: alpha(black, .22); border: 1px solid alpha(white, .12); border-top-color: alpha(black, .25); }}
'''.format(panel=panel, buttons=buttons, fields=fields, back=look['back'], accent=look['accent'])
