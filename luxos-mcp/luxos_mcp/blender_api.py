"""blender_api: what Blender's Python API really has, asked of the Blender on this computer.

Models write bpy from memory, and Blender's API changes between versions (operators renamed,
parameters moved, properties gone), so a guess fails or does the wrong thing. This asks the installed
Blender itself, in the background on the processor (never the graphics card, which the model holds),
for an operator's parameters, a type's properties and functions, or a module's members, and can
search the names. Each answer says the Blender version it's for. Nothing in Blender is changed.
"""
import json
import os
import re
import shutil
import subprocess

from .registry import ToolError, tool

MARK = '@@LUXOS-BLENDER-API@@'
LIMIT = 14000        # characters of answer at most: enough for the biggest types, not a flood
PATH = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$')

# Run inside Blender: argv after "--" is (what, text). Prints MARK and one JSON line.
LOOK = r'''
import bpy, difflib, inspect, json, sys, importlib
what, text = sys.argv[sys.argv.index('--') + 1:][:2]
MARK = '@@LUXOS-BLENDER-API@@'
out = {'blender': bpy.app.version_string}

def prop(p):
    d = {'name': p.identifier, 'type': p.type}
    if p.description:
        d['description'] = p.description
    if p.type == 'ENUM':
        d['items'] = [i.identifier for i in p.enum_items][:60]
        if p.is_enum_flag:
            d['flags'] = True
    if p.type in ('POINTER', 'COLLECTION') and getattr(p, 'fixed_type', None):
        d['of'] = p.fixed_type.identifier
    if p.type in ('INT', 'FLOAT', 'BOOLEAN', 'STRING', 'ENUM'):
        try:
            array = getattr(p, 'is_array', False) and p.array_length
            d['default'] = list(p.default_array) if array else (sorted(p.default_flag) if p.type == 'ENUM' and p.is_enum_flag else p.default)
        except Exception:
            pass
        if p.type in ('INT', 'FLOAT') and getattr(p, 'hard_min', None) is not None:
            d['range'] = [p.hard_min, p.hard_max]
    if getattr(p, 'is_array', False) and p.array_length:
        d['length'] = p.array_length
    if p.is_readonly:
        d['readonly'] = True
    return d

def props(rna):
    return [prop(p) for p in rna.properties if p.identifier != 'rna_type']

def function(f):
    d = {'name': f.identifier, 'parameters': [prop(p) for p in f.parameters if not p.is_output]}
    if f.description:
        d['description'] = f.description
    returns = [prop(p) for p in f.parameters if p.is_output]
    if returns:
        d['returns'] = returns
    return d

def near(name, names):
    return difflib.get_close_matches(name, list(names), n=8, cutoff=0.55)

def operator(path):
    parts = path.split('.')
    if len(parts) == 3:              # bpy.ops.mesh: its operators
        group = getattr(bpy.ops, parts[2], None)
        names = dir(group) if group is not None else []
        if not names:
            return {'error': 'no operator group ' + path, 'near': ['bpy.ops.' + n for n in near(parts[2], dir(bpy.ops))]}
        return {'kind': 'operator group', 'path': path, 'operators': names}
    group, name = getattr(bpy.ops, parts[2], None), parts[3]
    try:
        rna = getattr(group, name).get_rna_type()
    except Exception:
        return {'error': 'no operator ' + path,
                'near': ['bpy.ops.%s.%s' % (parts[2], n) for n in near(name, dir(group) if group else [])]}
    return {'kind': 'operator', 'path': path, 'name': rna.name, 'description': rna.description,
            'parameters': props(rna), 'call': 'bpy.ops.%s.%s(%s)' % (parts[2], name, ', '.join(
                p.identifier + '=...' for p in rna.properties if p.identifier != 'rna_type'))}

def rna_type(path):
    parts = path.split('.')
    if parts[0] == 'bpy' and len(parts) > 1 and parts[1] == 'types':
        parts = parts[2:]
    elif parts[0] == 'bpy' and len(parts) > 1 and parts[1] in ('data', 'context'):
        holder = bpy.types.BlendData if parts[1] == 'data' else bpy.types.Context
        rna = holder.bl_rna
        if len(parts) == 2:
            return {'kind': 'type', 'path': path, 'type': holder.__name__, 'properties': props(rna)}
        p = rna.properties.get(parts[2])
        if p is None:
            return {'error': 'no %s.%s' % (path.rsplit('.', 1)[0], parts[2]), 'near': near(parts[2], [q.identifier for q in rna.properties])}
        found = {'kind': 'property', 'path': path, 'property': prop(p)}
        if getattr(p, 'fixed_type', None) is not None and len(parts) == 3:
            found['its_type'] = {'type': p.fixed_type.identifier, 'properties': props(p.fixed_type),
                                 'functions': [function(f) for f in p.fixed_type.functions]}
        return found
    if not parts:
        return {'error': 'which type?'}
    cls = getattr(bpy.types, parts[0], None)
    if cls is None or not hasattr(cls, 'bl_rna'):
        return {'error': 'no type bpy.types.' + parts[0], 'near': ['bpy.types.' + n for n in near(parts[0], dir(bpy.types))]}
    rna = cls.bl_rna
    if len(parts) == 1:
        base = rna.base.identifier if rna.base else None
        return {'kind': 'type', 'path': 'bpy.types.' + parts[0], 'description': rna.description, 'base': base,
                'properties': props(rna), 'functions': [function(f) for f in rna.functions]}
    p, f = rna.properties.get(parts[1]), rna.functions.get(parts[1])
    if p is not None:
        return {'kind': 'property', 'path': path, 'property': prop(p)}
    if f is not None:
        return {'kind': 'function', 'path': path, 'function': function(f)}
    names = [q.identifier for q in rna.properties] + [q.identifier for q in rna.functions]
    return {'error': 'bpy.types.%s has no %s' % (parts[0], parts[1]), 'near': near(parts[1], names)}

# Only Blender's own modules: importing others could run code (some print, one opens a browser).
MODULES = {'bpy', 'bmesh', 'mathutils', 'bpy_extras', 'gpu', 'gpu_extras', 'bl_math', 'aud', 'freestyle',
           'idprop', 'imbuf', 'bpy_types', 'bl_ui', 'bl_operators', 'addon_utils'}

def python(path):
    if path.split('.')[0] not in MODULES:
        return {'error': 'only Blender\'s own modules: ' + ', '.join(sorted(MODULES))}
    parts, thing, module = path.split('.'), None, None
    for i in range(len(parts), 0, -1):
        try:
            module = importlib.import_module('.'.join(parts[:i]))
        except Exception:
            continue
        thing = module
        for name in parts[i:]:
            if not hasattr(thing, name):
                return {'error': 'no %s in %s' % (name, '.'.join(parts[:i])), 'near': near(name, dir(thing))}
            thing = getattr(thing, name)
        break
    if thing is None:
        return {'error': 'nothing called ' + path}
    found = {'kind': type(thing).__name__, 'path': path, 'doc': (inspect.getdoc(thing) or '')[:3000]}
    try:
        found['signature'] = str(inspect.signature(thing))
    except Exception:
        pass
    if inspect.ismodule(thing) or inspect.isclass(thing):
        found['members'] = [n for n in dir(thing) if not n.startswith('_')][:300]
    return found

def search(word):
    word = word.lower()
    ops = ['bpy.ops.%s.%s' % (g, o) for g in dir(bpy.ops) for o in dir(getattr(bpy.ops, g)) if word in o.lower() or word in g.lower()]
    types = ['bpy.types.' + t for t in dir(bpy.types) if word in t.lower()]
    return {'kind': 'search', 'word': word, 'operators': ops[:80], 'types': types[:80]}

try:
    if what == 'search':
        out.update(search(text))
    elif text.startswith('bpy.ops.'):
        out.update(operator(text))
    elif text.startswith(('bpy.types.', 'bpy.data', 'bpy.context')) or (text[:1].isupper() and '.' not in text.split('.')[0][1:] and hasattr(bpy.types, text.split('.')[0])):
        out.update(rna_type(text))
    else:
        out.update(python(text))
except Exception as error:
    out['error'] = '%s: %s' % (type(error).__name__, error)
print(MARK + json.dumps(out, default=str))
'''


def _blender():
    found = shutil.which('blender')
    if not found:
        raise ToolError('Blender is not on this computer. The person can get it in the app Extras.')
    return found


def ask(what, text, timeout=90):
    """Runs LOOK in a background Blender. Returns its answer (a dict)."""
    env = dict(os.environ, CUDA_VISIBLE_DEVICES='', HIP_VISIBLE_DEVICES='', BLENDER_USER_SCRIPTS='')
    try:
        done = subprocess.run([_blender(), '-b', '--factory-startup', '-noaudio', '--python-exit-code', '1',
                               '--python-expr', LOOK, '--', what, text],
                              capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ToolError('Blender did not answer in {} seconds.'.format(timeout))
    for line in done.stdout.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise ToolError('Blender did not answer: ' + (done.stderr.strip().splitlines() or ['(nothing)'])[-1][:300])


def trimmed(answer, limit=LIMIT):
    """The answer, made to fit: long lists are cut, and it says so."""
    text = json.dumps(answer, ensure_ascii=False)
    if len(text) <= limit:
        return answer
    answer = dict(answer)
    if isinstance(answer.get('its_type'), dict):     # bpy.context.scene: the type inside counts too
        answer['its_type'] = trimmed(answer['its_type'], limit - len(json.dumps(
            {k: v for k, v in answer.items() if k != 'its_type'}, ensure_ascii=False)) - 100)
        if len(json.dumps(answer, ensure_ascii=False)) <= limit:
            return answer
    for key in ('properties', 'functions', 'members', 'operators', 'types', 'parameters'):
        while key in answer and isinstance(answer[key], list) and len(json.dumps(answer, ensure_ascii=False)) > limit:
            keep = max(1, len(answer[key]) * 2 // 3)
            if keep == len(answer[key]):
                break
            answer['cut'] = 'Some {} left out: ask for one by name (TYPE.NAME) to see it.'.format(key)
            answer[key] = answer[key][:keep]
    return answer


@tool('Looks up Blender\'s Python API in the Blender on this computer, so that bpy code is right for its version '
      'instead of guessed. Give a path: an operator (bpy.ops.mesh.primitive_cube_add) for its parameters and '
      'defaults; an operator group (bpy.ops.object) for its operators; a type (bpy.types.Object, or Object) for '
      'its properties and functions; one of them (bpy.types.Object.modifiers); bpy.data.objects or '
      'bpy.context.scene; or a module or function (mathutils.Vector, bmesh.ops.extrude_face_region). Or search '
      'a word (search: "bevel") to find the names. Use it before writing bpy you aren\'t sure of, and after an '
      'AttributeError or TypeError from Blender. Runs Blender in the background on the processor, a few seconds.',
      {'path': {'type': 'string', 'description': 'What to look up, like bpy.ops.mesh.bevel or bpy.types.Material.'},
       'search': {'type': 'string', 'description': 'Instead of path: a word to find in operator and type names.'}},
      when=lambda: shutil.which('blender') is not None)
def blender_api(path='', search=''):
    path, search = (path or '').strip(), (search or '').strip()
    if search:
        if not re.fullmatch(r'[A-Za-z0-9_]{2,40}', search):
            raise ToolError('search: one word of letters, digits or _, 2 to 40 long.')
        return trimmed(ask('search', search))
    if not PATH.fullmatch(path) or len(path) > 200:
        raise ToolError('path: names joined by dots, like bpy.ops.mesh.primitive_cube_add.')
    return trimmed(ask('look', path))
