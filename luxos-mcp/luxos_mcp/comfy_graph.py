"""The person's own ComfyUI workflows, as ComfyUI saves them (its "workflows" folder), made into what its
/prompt runs: the same work ComfyUI's page does when Run is pressed.

  to_api(saved, info)     the graph to queue. info: ComfyUI's /object_info (what each node takes)
  survey(saved, info)     what a workflow makes, whether it needs a picture, what it lacks here

A saved workflow is drawn for people: notes, reroutes, primitive nodes, bypassed and muted nodes, and
subgraphs (nodes that hold nodes, kept in "definitions") are only on the page. A node's settings
(widgets_values) are in the order of its widget inputs, with one more value after a seed ("fixed",
"randomize"…). Exported (API) workflows need none of this and pass through as they are.
"""

import json
import os

CONTROL = {'fixed', 'increment', 'decrement', 'randomize'}
DRAWN_ONLY = {'Note', 'MarkdownNote', 'Label (rgthree)', 'Fast Groups Bypasser (rgthree)', 'Fast Groups Muter (rgthree)',
              'Bookmark (rgthree)', 'Image Comparer (rgthree)'}
MUTED, BYPASSED = 2, 4
VIDEO_OUT = {'SaveVideo', 'VHS_VideoCombine', 'SaveAnimatedWEBP', 'SaveAnimatedPNG', 'SaveWEBM', 'SaveAnimatedWebp'}
PICTURE_OUT = {'SaveImage', 'Image Saver', 'Save Image w/Metadata', 'ImageSaver'}
PICTURE_IN = {'LoadImage', 'LoadImageMask', 'LoadImageOutput'}
VIDEO_IN = {'LoadVideo', 'VHS_LoadVideo', 'VHS_LoadVideoPath', 'VHS_LoadVideoFFmpeg'}
WIDGET_TYPES = {'INT', 'FLOAT', 'STRING', 'BOOLEAN', 'COMBO'}
MODEL_FILE = ('.safetensors', '.gguf', '.ckpt', '.pt', '.pth', '.bin', '.sft')


class Unusable(ValueError):
    """Why a workflow can't be run here, in words for the person."""


def is_api(graph):
    return isinstance(graph, dict) and 'nodes' not in graph and bool(graph) and \
        all(isinstance(node, dict) and 'class_type' in node for node in graph.values())


def _links(raw):
    """id -> (origin, origin_slot, target, target_slot, type), from either way links are saved."""
    found = {}
    for link in raw or ():
        if isinstance(link, dict):
            found[link['id']] = (link['origin_id'], link['origin_slot'], link['target_id'], link['target_slot'], link.get('type'))
        elif isinstance(link, list) and len(link) >= 5:
            found[link[0]] = (link[1], link[2], link[3], link[4], link[5] if len(link) > 5 else None)
    return found


class Level:
    """One graph: the top, or a subgraph inside the instance `holder` (a node of `parent`)."""

    def __init__(self, nodes, links, definitions, prefix='', parent=None, holder=None, shape=None):
        self.nodes = {node['id']: node for node in nodes or () if isinstance(node, dict) and 'id' in node}
        self.links = _links(links)
        self.definitions, self.prefix, self.parent, self.holder, self.shape = definitions, prefix, parent, holder, shape or {}
        self.inside = {}

    def name(self, ident):
        return '{}{}'.format(self.prefix, ident)

    def child(self, node):
        if node['id'] not in self.inside:
            shape = self.definitions[node['type']]
            self.inside[node['id']] = Level(shape.get('nodes'), shape.get('links'), self.definitions,
                                            '{}{}:'.format(self.prefix, node['id']), self, node, shape)
        return self.inside[node['id']]


def _widget_names(node, spec):
    """The names of a node's widget inputs, in the order its widgets_values are in."""
    listed = [one.get('widget', {}).get('name') or one.get('name') for one in node.get('inputs') or () if one.get('widget')]
    if listed:
        return listed
    names = []
    for part in ('required', 'optional'):
        for name, given in (spec.get(part) or {}).items():
            kind = given[0] if isinstance(given, list) and given else None
            options = given[1] if isinstance(given, list) and len(given) > 1 and isinstance(given[1], dict) else {}
            if (isinstance(kind, list) or kind in WIDGET_TYPES or 'options' in options) and not options.get('forceInput'):
                names.append(name)
    return names


def _spec_of(spec, name):
    for part in ('required', 'optional'):
        given = (spec.get(part) or {}).get(name)
        if given is not None:
            return given
    return None


def _controlled(given, name):
    """Whether a seed-like setting has a "fixed"/"randomize" value saved after it."""
    if not isinstance(given, list) or not given or given[0] != 'INT':
        return name in ('seed', 'noise_seed')
    options = given[1] if len(given) > 1 and isinstance(given[1], dict) else {}
    return bool(options.get('control_after_generate')) or name in ('seed', 'noise_seed')


def widget_values(node, spec):
    """{name: value} from a node's saved settings."""
    saved = node.get('widgets_values')
    if node.get('type') == 'Power Lora Loader (rgthree)' and isinstance(saved, list):     # one setting per LoRA row
        rows = [one for one in saved if isinstance(one, dict) and 'lora' in one]
        return {'lora_{}'.format(n): row for n, row in enumerate(rows, 1)}
    if isinstance(saved, dict):      # some add-ons (Video Helper Suite) save them by name
        return {name: value for name, value in saved.items() if _spec_of(spec, name) is not None or '.' in name}
    if not isinstance(saved, list):
        return {}
    out, at = {}, 0
    for name in _widget_names(node, spec):
        if at >= len(saved):
            break
        out[name] = saved[at]
        at += 1
        if at < len(saved) and isinstance(saved[at], str) and saved[at] in CONTROL and _controlled(_spec_of(spec, name), name):
            at += 1
    return out


def to_api(saved, info):
    """The graph to queue, from a saved workflow. Raises Unusable with why it can't be."""
    if is_api(saved):
        return saved
    if not isinstance(saved, dict) or not isinstance(saved.get('nodes'), list):
        raise Unusable('it is not a ComfyUI workflow')
    definitions = {shape['id']: shape for shape in (saved.get('definitions') or {}).get('subgraphs') or () if 'id' in shape}
    top = Level(saved['nodes'], saved.get('links'), definitions)
    graph, missing = {}, set()

    def source(level, link_id, seen=()):
        """Where a link's value comes from: ('node', id, slot), ('value', v) or None."""
        if link_id is None or link_id not in level.links or (id(level), link_id) in seen:
            return None
        seen = (*seen, (id(level), link_id))
        origin, slot = level.links[link_id][0], level.links[link_id][1]
        kind = level.links[link_id][4]
        if origin == -10:                           # the subgraph's own input: from the instance outside
            holder, parent = level.holder, level.parent
            if holder is None:
                return None
            name = ((level.shape.get('inputs') or [])[slot] or {}).get('name') if slot < len(level.shape.get('inputs') or []) else None
            given = next((one for one in holder.get('inputs') or () if one.get('name') == name), None)
            if given is None and slot < len(holder.get('inputs') or []):
                given = holder['inputs'][slot]
            if given is None:
                return None
            if given.get('link') is not None:
                return source(parent, given['link'], seen)
            if given.get('widget'):
                values = widget_values(holder, {})
                key = given['widget'].get('name') or given.get('name')
                if key in values:
                    return ('value', values[key])
            return None
        node = level.nodes.get(origin)
        if node is None:
            return None
        mode, kind_of = node.get('mode', 0), node.get('type')
        if mode == MUTED:
            return None
        if kind_of in definitions:                  # out of a subgraph: what reaches its output inside
            inner = level.child(node)
            for ident, link in inner.links.items():
                if link[2] == -20 and link[3] == slot:
                    return source(inner, ident, seen)
            return None
        if kind_of == 'Reroute' or mode == BYPASSED:
            inputs = node.get('inputs') or []
            same = [one for one in inputs if one.get('link') is not None and (kind is None or one.get('type') in (kind, '*'))]
            pick = same[0] if same else next((one for one in inputs if one.get('link') is not None), None)
            return source(level, pick['link'], seen) if pick else None
        if kind_of == 'PrimitiveNode':              # the page's own primitive: a plain value
            values = node.get('widgets_values') or []
            return ('value', values[0]) if values else None
        if kind_of == 'GetNode':                    # KJNodes' set/get pairs
            label = (node.get('widgets_values') or [None])[0]
            setter = next((one for one in level.nodes.values() if one.get('type') == 'SetNode' and
                           (one.get('widgets_values') or [None])[0] == label), None)
            inputs = (setter or {}).get('inputs') or []
            return source(level, inputs[0].get('link'), seen) if inputs else None
        if kind_of not in info:
            missing.add(kind_of)
            return None
        return ('node', level.name(origin), slot)

    def emit(level):
        for ident, node in level.nodes.items():
            kind, mode = node.get('type'), node.get('mode', 0)
            if mode in (MUTED, BYPASSED) or kind in DRAWN_ONLY or kind in ('Reroute', 'PrimitiveNode', 'SetNode', 'GetNode'):
                continue
            if kind in definitions:
                emit(level.child(node))
                continue
            if kind not in info:
                missing.add(kind)
                continue
            spec = info[kind].get('input') or {}
            inputs = {}
            for name, value in widget_values(node, spec).items():
                inputs[name] = value
            for given in node.get('inputs') or ():
                name = (given.get('widget') or {}).get('name') or given.get('name')
                if given.get('link') is None:
                    continue
                found = source(level, given['link'])
                if found is None:
                    if not given.get('widget'):
                        inputs.pop(name, None)
                elif found[0] == 'value':
                    inputs[name] = found[1]
                else:
                    inputs[name] = [found[1], found[2]]
            for name, given in (spec.get('required') or {}).items():      # what was never saved: its default
                if name not in inputs and isinstance(given, list) and len(given) > 1 and isinstance(given[1], dict) and 'default' in given[1]:
                    inputs[name] = given[1]['default']
            graph[level.name(ident)] = {'class_type': kind, 'inputs': inputs,
                                        '_meta': {'title': node.get('title') or info[kind].get('display_name') or kind}}

    emit(top)
    lost = sorted(kind for kind in missing if kind)
    if lost:
        raise Unusable('it needs nodes this ComfyUI does not have: {}'.format(', '.join(lost)))
    for node in graph.values():       # links to nodes that were left out (muted) go
        for name in [n for n, v in node['inputs'].items() if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] not in graph]:
            del node['inputs'][name]
    if not graph:
        raise Unusable('it has no nodes to run')
    return graph


def _all_nodes(saved):
    """Every node, subgraphs' too, that does anything (not muted or bypassed), as (type, node)."""
    shapes = [saved] + list((saved.get('definitions') or {}).get('subgraphs') or ())
    for shape in shapes:
        for node in shape.get('nodes') or ():
            if isinstance(node, dict) and node.get('mode', 0) not in (MUTED, BYPASSED):
                yield node.get('type'), node


def survey(saved, info=None):
    """{'makes': 'picture'|'video'|None, 'needs_picture': bool, 'problems': [words]}. With info, also what this
    ComfyUI lacks: nodes, and model files (a choice its lists don't have)."""
    problems = []
    if is_api(saved):
        types = [(node.get('class_type'), {'inputs': node.get('inputs')}) for node in saved.values()]
    elif isinstance(saved, dict) and isinstance(saved.get('nodes'), list):
        types = list(_all_nodes(saved))
    else:
        return {'makes': None, 'needs_picture': False, 'problems': ['it is not a ComfyUI workflow']}
    kinds = {kind for kind, _ in types}
    makes = 'video' if kinds & VIDEO_OUT else 'picture' if kinds & PICTURE_OUT else None
    if makes is None:
        problems.append('it saves nothing (no Save Image or Save Video node)')
    if kinds & VIDEO_IN:
        problems.append('it starts from a video')
    if info is not None:
        try:        # the values as they are run: a subgraph's own are often old
            types = [(node['class_type'], node) for node in to_api(saved, info).values()]
            converted = True
        except Unusable:
            converted = False
        definitions = {shape.get('id') for shape in (saved.get('definitions') or {}).get('subgraphs') or ()} if not is_api(saved) else set()
        lost = sorted(kind for kind in kinds if kind and kind not in info and kind not in definitions and kind not in DRAWN_ONLY
                      and kind not in ('Reroute', 'PrimitiveNode', 'SetNode', 'GetNode'))
        if lost:
            problems.append('nodes not installed: ' + ', '.join(lost[:6]) + ('…' if len(lost) > 6 else ''))
        files = set()
        for kind, node in types:
            spec = (info.get(kind) or {}).get('input') or {}
            values = node['inputs'] if converted or is_api(saved) else widget_values(node, spec)
            for name, value in (values or {}).items():
                given = _spec_of(spec, name)
                if isinstance(value, str) and value.lower().endswith(MODEL_FILE) and isinstance(given, list) and given:
                    options = given[0] if isinstance(given[0], list) else (given[1].get('options') if len(given) > 1 and isinstance(given[1], dict) else None)
                    if isinstance(options, list) and value not in options:
                        files.add(os.path.basename(value))
        if files:
            problems.append('model files missing: ' + ', '.join(sorted(files)[:4]) + ('…' if len(files) > 4 else ''))
    return {'makes': makes, 'needs_picture': bool(kinds & PICTURE_IN), 'problems': problems}


def load(path):
    with open(path, encoding='utf-8') as file:
        return json.load(file)
