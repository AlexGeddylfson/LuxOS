"""comfy_graph: workflows as ComfyUI saves them, made into what /prompt runs, and what Settings says of them.
Small hand-made workflows with each thing the page adds: reroutes, primitives, notes, bypassed and muted
nodes, seed controls, subgraphs, rgthree's LoRA rows."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from luxos_mcp import comfy_graph as g, pictures  # noqa: E402

INFO = {
    'CheckpointLoaderSimple': {'input': {'required': {'ckpt_name': [['real.safetensors'], {}]}}},
    'CLIPTextEncode': {'input': {'required': {'text': ['STRING', {'multiline': True}], 'clip': ['CLIP', {}]}}},
    'KSampler': {'input': {'required': {'model': ['MODEL', {}], 'seed': ['INT', {'default': 0, 'control_after_generate': True}],
                                        'steps': ['INT', {'default': 20}], 'cfg': ['FLOAT', {'default': 8.0}],
                                        'sampler_name': [['euler'], {}], 'scheduler': [['normal'], {}], 'positive': ['CONDITIONING', {}],
                                        'negative': ['CONDITIONING', {}], 'latent_image': ['LATENT', {}], 'denoise': ['FLOAT', {'default': 1.0}]}}},
    'EmptyLatentImage': {'input': {'required': {'width': ['INT', {}], 'height': ['INT', {}], 'batch_size': ['INT', {}]}}},
    'VAEDecode': {'input': {'required': {'samples': ['LATENT', {}], 'vae': ['VAE', {}]}}},
    'SaveImage': {'input': {'required': {'images': ['IMAGE', {}], 'filename_prefix': ['STRING', {'default': 'ComfyUI'}]}}, 'output_node': True},
    'LoadImage': {'input': {'required': {'image': [['a.png'], {'image_upload': True}]}}},
    'SaveVideo': {'input': {'required': {'video': ['VIDEO', {}], 'filename_prefix': ['STRING', {}]}}, 'output_node': True},
    'LoraLoaderModelOnly': {'input': {'required': {'model': ['MODEL', {}], 'lora_name': [['l.safetensors'], {}], 'strength_model': ['FLOAT', {}]}}},
    'Power Lora Loader (rgthree)': {'input': {'required': {'model': ['MODEL', {}]}, 'optional': {}}},
}


def node(ident, kind, inputs=(), values=None, mode=0, outputs=None):
    return {'id': ident, 'type': kind, 'mode': mode, 'inputs': list(inputs), 'widgets_values': values, 'outputs': outputs or []}


def socket(name, link=None, kind='*'):
    return {'name': name, 'type': kind, 'link': link}


def widget(name, link=None):
    return {'name': name, 'type': 'INT', 'link': link, 'widget': {'name': name}}


def picture_flow():
    """Checkpoint → reroute → (bypassed LoRA) → KSampler, with a primitive for steps, a subgraph around the
    prompt, a note, and a muted Save Image."""
    nodes = [
        node(1, 'CheckpointLoaderSimple', [widget('ckpt_name')], ['real.safetensors']),
        node(2, 'Reroute', [socket('', 1, 'MODEL')]),
        node(3, 'LoraLoaderModelOnly', [socket('model', 2, 'MODEL'), widget('lora_name'), widget('strength_model')], ['l.safetensors', 1], mode=4),
        node(4, 'sub-1', [socket('clip', 4, 'CLIP'), widget('text')], ['a lighthouse at dusk']),
        node(5, 'CLIPTextEncode', [socket('clip', 5, 'CLIP'), widget('text')], ['blurry']),
        node(6, 'EmptyLatentImage', [widget('width'), widget('height'), widget('batch_size')], [512, 512, 1]),
        node(7, 'KSampler', [socket('model', 7, 'MODEL'), socket('positive', 8, 'CONDITIONING'), socket('negative', 9, 'CONDITIONING'),
                             socket('latent_image', 10), widget('seed'), widget('steps', 11), widget('cfg'), widget('sampler_name'),
                             widget('scheduler'), widget('denoise')], [42, 'randomize', 20, 7.5, 'euler', 'normal', 1.0]),
        node(8, 'PrimitiveNode', [], [6, 'fixed']),
        node(9, 'VAEDecode', [socket('samples', 12), socket('vae', 13)]),
        node(10, 'SaveImage', [socket('images', 14), widget('filename_prefix')], ['mine']),
        node(11, 'SaveImage', [socket('images', 15), widget('filename_prefix')], ['muted'], mode=2),
        node(12, 'MarkdownNote', [], ['# notes']),
    ]
    links = [[1, 1, 0, 2, 0, 'MODEL'], [2, 2, 0, 3, 0, 'MODEL'], [4, 1, 1, 4, 0, 'CLIP'], [5, 1, 1, 5, 0, 'CLIP'],
             [7, 3, 0, 7, 0, 'MODEL'], [8, 4, 0, 7, 1, 'CONDITIONING'], [9, 5, 0, 7, 2, 'CONDITIONING'], [10, 6, 0, 7, 3, 'LATENT'],
             [11, 8, 0, 7, 5, 'INT'], [12, 7, 0, 9, 0, 'LATENT'], [13, 1, 2, 9, 1, 'VAE'], [14, 9, 0, 10, 0, 'IMAGE'], [15, 9, 0, 11, 0, 'IMAGE']]
    inner = {'id': 'sub-1', 'name': 'Prompt', 'inputs': [{'name': 'clip', 'linkIds': [101]}, {'name': 'text', 'linkIds': [102]}],
             'outputs': [{'name': 'CONDITIONING', 'linkIds': [103]}],
             'nodes': [node(50, 'CLIPTextEncode', [socket('clip', 101, 'CLIP'), widget('text', 102)], ['an old prompt inside'])],
             'links': [{'id': 101, 'origin_id': -10, 'origin_slot': 0, 'target_id': 50, 'target_slot': 0, 'type': 'CLIP'},
                       {'id': 102, 'origin_id': -10, 'origin_slot': 1, 'target_id': 50, 'target_slot': 1, 'type': 'STRING'},
                       {'id': 103, 'origin_id': 50, 'origin_slot': 0, 'target_id': -20, 'target_slot': 0, 'type': 'CONDITIONING'}]}
    return {'nodes': nodes, 'links': links, 'definitions': {'subgraphs': [inner]}, 'version': 0.4}


class ToApi(unittest.TestCase):
    def setUp(self):
        self.api = g.to_api(picture_flow(), INFO)

    def test_only_what_runs(self):
        self.assertEqual(sorted((k, v['class_type']) for k, v in self.api.items()), [
            ('1', 'CheckpointLoaderSimple'), ('10', 'SaveImage'), ('4:50', 'CLIPTextEncode'), ('5', 'CLIPTextEncode'),
            ('6', 'EmptyLatentImage'), ('7', 'KSampler'), ('9', 'VAEDecode')])

    def test_reroute_and_bypassed_node_pass_through(self):
        self.assertEqual(self.api['7']['inputs']['model'], ['1', 0])

    def test_seed_control_is_skipped_and_the_primitive_is_a_value(self):
        inputs = self.api['7']['inputs']
        self.assertEqual((inputs['seed'], inputs['steps'], inputs['cfg'], inputs['sampler_name'], inputs['denoise']), (42, 6, 7.5, 'euler', 1.0))

    def test_into_and_out_of_the_subgraph(self):
        self.assertEqual(self.api['4:50']['inputs'], {'text': 'a lighthouse at dusk', 'clip': ['1', 1]})
        self.assertEqual(self.api['7']['inputs']['positive'], ['4:50', 0])

    def test_exported_ones_pass_as_they_are(self):
        self.assertIs(g.to_api(self.api, INFO), self.api)

    def test_a_node_that_is_not_installed(self):
        flow = picture_flow()
        flow['nodes'][5]['type'] = 'FancyLatent'
        with self.assertRaisesRegex(g.Unusable, 'FancyLatent'):
            g.to_api(flow, INFO)

    def test_rgthree_lora_rows(self):
        values = g.widget_values(node(1, 'Power Lora Loader (rgthree)', [], [{}, {'type': 'PowerLoraLoaderHeaderWidget'},
                                 {'on': True, 'lora': 'a.safetensors', 'strength': 1}, {'on': False, 'lora': 'b.safetensors', 'strength': 0.5}, {}, '']), {})
        self.assertEqual(values, {'lora_1': {'on': True, 'lora': 'a.safetensors', 'strength': 1},
                                  'lora_2': {'on': False, 'lora': 'b.safetensors', 'strength': 0.5}})

    def test_settings_saved_by_name(self):
        spec = {'required': {'frame_rate': ['FLOAT', {}], 'format': [['video/h264-mp4'], {}]}}
        self.assertEqual(g.widget_values({'widgets_values': {'frame_rate': 16, 'format': 'video/h264-mp4', 'videopreview': {}}}, spec),
                         {'frame_rate': 16, 'format': 'video/h264-mp4'})


class Survey(unittest.TestCase):
    def test_a_picture_workflow(self):
        self.assertEqual(g.survey(picture_flow(), INFO), {'makes': 'picture', 'needs_picture': False, 'problems': []})

    def test_what_is_missing_here(self):
        flow = picture_flow()
        flow['nodes'][0]['widgets_values'] = ['gone.safetensors']
        flow['nodes'][5]['type'] = 'FancyLatent'
        told = g.survey(flow, INFO)
        self.assertIn('nodes not installed: FancyLatent', told['problems'])
        flow['nodes'][5]['type'] = 'EmptyLatentImage'
        self.assertIn('model files missing: gone.safetensors', g.survey(flow, INFO)['problems'])

    def test_a_video_from_a_picture(self):
        flow = {'nodes': [node(1, 'LoadImage', [widget('image')], ['x.png']), node(2, 'SaveVideo', [socket('video')])], 'links': []}
        self.assertEqual(g.survey(flow)['makes'], 'video')
        self.assertTrue(g.survey(flow)['needs_picture'])
        flow['nodes'].append(node(3, 'LoadVideo', []))
        self.assertIn('it starts from a video', g.survey(flow)['problems'])


class Own(unittest.TestCase):
    def test_the_prompt_goes_through_the_subgraph_and_the_picture_into_load_image(self):
        flow = picture_flow()
        flow['nodes'].append(node(20, 'LoadImage', [widget('image')], ['old.png']))
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as out:
            json.dump(flow, out)
        self.addCleanup(os.remove, out.name)
        name, graph = pictures.own(out.name, 'a red fox', 'fog', 1024, 1024, 7, info=INFO, picture='first.png')
        self.assertEqual(graph['4:50']['inputs']['text'], 'a red fox')
        self.assertEqual(graph['5']['inputs']['text'], 'fog')
        self.assertEqual((graph['7']['inputs']['seed'], graph['6']['inputs']['width']), (7, 1024))
        self.assertEqual(graph['20']['inputs']['image'], 'first.png')


if __name__ == '__main__':
    unittest.main()
