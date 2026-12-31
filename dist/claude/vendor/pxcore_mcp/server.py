from __future__ import annotations
from typing import Any, Dict, Optional
from pxcore_mcp.tools import HANDLERS, enabled_tools
PROTOCOL_VERSION = '2025-06-18'
SERVER_INFO = {'name': 'pxcore', 'version': '0.1.0'}

def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {'jsonrpc': '2.0', 'id': req_id, 'result': result}

def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {'jsonrpc': '2.0', 'id': req_id, 'error': {'code': code, 'message': message}}

def handle(request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    method = request.get('method')
    req_id = request.get('id')
    params = request.get('params') or {}
    if req_id is None and isinstance(method, str) and method.startswith('notifications/'):
        return None
    if method == 'initialize':
        client_ver = params.get('protocolVersion')
        return _result(req_id, {'protocolVersion': client_ver or PROTOCOL_VERSION, 'capabilities': {'tools': {'listChanged': False}}, 'serverInfo': SERVER_INFO})
    if method == 'ping':
        return _result(req_id, {})
    if method == 'tools/list':
        return _result(req_id, {'tools': enabled_tools()})
    if method == 'tools/call':
        name = params.get('name')
        args = params.get('arguments') or {}
        handler = HANDLERS.get(name)
        if handler is None:
            return _error(req_id, -32602, f'unknown tool: {name}')
        try:
            content = handler(args)
        except Exception as e:
            return _result(req_id, {'content': [{'type': 'text', 'text': f'{name} failed: {e}'}], 'isError': True})
        return _result(req_id, {'content': content, 'isError': False})
    if req_id is None:
        return None
    return _error(req_id, -32601, f'method not found: {method}')
