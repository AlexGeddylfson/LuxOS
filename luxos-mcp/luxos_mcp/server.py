#!/usr/bin/env python3

# luxos-mcp: MCP server exposing LuxOS system information to AI agents
# Copyright (C) 2024-2025 LuxOS, Inc.
#
# This file is part of `luxos-mcp`.
#
# `luxos-mcp` is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# `luxos-mcp` is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with `luxos-mcp`; if not, write to the Free Software Foundation, Inc.,
# 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.

"""
`luxos_mcp.server`: stdio JSON-RPC MCP server for LuxOS system information.

Implements the Model Context Protocol (MCP) over stdin/stdout using plain
JSON-RPC 2.0 — no external dependencies beyond `luxosdriver`. All tools are
read-only: they report what machine this is and which driver actions apply.

Protocol notes:
- Transport: newline-delimited JSON-RPC messages on stdio (MCP's default).
- Supported methods: initialize, notifications/initialized, ping,
  tools/list, tools/call. Unknown requests get a JSON-RPC error; unknown
  notifications are ignored per the spec.
"""

import json
import sys
from typing import Any, Dict, List, Optional

try:
    from luxosdriver.model import determine_model_new, get_all_dmi_info
    from luxosdriver.products import PRODUCTS
except ImportError as exc:  # pragma: no cover - environment dependent
    print('ERROR: cannot import `luxosdriver`: {}'.format(exc), file=sys.stderr)
    raise

PROTOCOL_VERSION = '2024-11-05'
SERVER_NAME = 'luxos-mcp'
from . import __version__ as SERVER_VERSION


def _model_id() -> str:
    """Return the LuxOS model id (e.g. 'addw1') or 'nonluxos'."""
    return determine_model_new()


def get_model() -> Dict[str, Any]:
    """Tool: identify this machine's LuxOS model and product name."""
    model = _model_id()
    info: Dict[str, Any] = {'model': model}
    if model in PRODUCTS:
        info['name'] = PRODUCTS[model]['name']
        info['supported'] = True
    else:
        info['name'] = None
        info['supported'] = False
    return info


def get_product_info() -> Dict[str, Any]:
    """Tool: raw DMI/product details for this machine (read-only)."""
    dmi = get_all_dmi_info()
    # Drop empty values to keep the payload small.
    return {key: value for key, value in sorted(dmi.items()) if value}


def get_driver_status() -> Dict[str, Any]:
    """Tool: which driver actions apply to this machine's model."""
    model = _model_id()
    info: Dict[str, Any] = {'model': model}
    product = PRODUCTS.get(model)
    if product is None:
        info['supported'] = False
        info['actions'] = []
        return info
    actions = [action.__name__ for action in product.get('drivers', [])]
    info['supported'] = True
    info['name'] = product['name']
    info['actions'] = actions
    return info


TOOLS: List[Dict[str, Any]] = [
    {
        'name': 'get_model',
        'description': (
            'Identify the LuxOS machine model. Returns the model id '
            '(e.g. "addw1"), the product name if known, and whether the '
            'machine is a supported LuxOS product.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {},
            'additionalProperties': False,
        },
    },
    {
        'name': 'get_product_info',
        'description': (
            'Return raw DMI/product identification details for this machine '
            '(system UUID, board and product names/versions, etc.). Read-only.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {},
            'additionalProperties': False,
        },
    },
    {
        'name': 'get_driver_status',
        'description': (
            'Report which LuxOS driver actions apply to this machine based on '
            'its model. Read-only: lists applicable actions without running them.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {},
            'additionalProperties': False,
        },
    },
]

TOOL_HANDLERS = {
    'get_model': get_model,
    'get_product_info': get_product_info,
    'get_driver_status': get_driver_status,
}


def _result(payload: Any) -> Dict[str, Any]:
    return {'content': [{'type': 'text', 'text': json.dumps(payload, indent=2)}]}


def handle_request(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Process one JSON-RPC message; return a response dict or None."""
    method = msg.get('method')
    params = msg.get('params') or {}

    if method == 'initialize':
        result = {
            'protocolVersion': PROTOCOL_VERSION,
            'serverInfo': {'name': SERVER_NAME, 'version': SERVER_VERSION},
            'capabilities': {'tools': {}},
            'instructions': (
                'Read-only LuxOS system information: machine model, DMI '
                'product details, and applicable driver actions.'
            ),
        }
    elif method == 'ping':
        result = None
    elif method == 'tools/list':
        result = {'tools': TOOLS}
    elif method == 'tools/call':
        name = params.get('name')
        handler = TOOL_HANDLERS.get(name)
        if handler is None:
            return _error(msg, -32602, 'Unknown tool: {!r}'.format(name))
        try:
            result = _result(handler())
        except Exception as exc:  # report tool errors in-band per MCP
            return {
                'jsonrpc': '2.0',
                'id': msg.get('id'),
                'result': {
                    'content': [{'type': 'text', 'text': str(exc)}],
                    'isError': True,
                },
            }
    else:
        # Notifications (e.g. notifications/initialized) carry no id and
        # expect no response; unknown requests get a method error.
        if 'id' in msg:
            return _error(msg, -32601, 'Method not found: {!r}'.format(method))
        return None

    if 'id' not in msg:  # notification form of a known method
        return None
    return {'jsonrpc': '2.0', 'id': msg['id'], 'result': result}


def _error(msg: Dict[str, Any], code: int, message: str) -> Dict[str, Any]:
    return {
        'jsonrpc': '2.0',
        'id': msg.get('id'),
        'error': {'code': code, 'message': message},
    }


def main() -> None:
    """Run the stdio MCP server loop."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError as exc:
            response = _error({}, -32700, 'Parse error: {}'.format(exc))
        else:
            response = handle_request(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response) + '\n')
            sys.stdout.flush()


if __name__ == '__main__':
    main()
