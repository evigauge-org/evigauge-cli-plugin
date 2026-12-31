from __future__ import annotations
import base64
import os
from typing import Any, Dict, List, Optional
import pxcore
from pxcore import ops
from pxcore.calibration import load_profile
from pxcore.meter import Meter
from pxcore.types import BlockHint, ImageWithFactsheet
_MODEL = os.environ.get('PXCORE_MODEL', 'claude-fable-5')
_PROFILE = load_profile(_MODEL)
_METER = Meter()

def _content_for(text: str, *, hint: Optional[BlockHint]=None, header: str='') -> List[Dict[str, Any]]:
    decision = pxcore.decide(text, _PROFILE, hint=hint, meter=_METER)
    if isinstance(decision, ImageWithFactsheet):
        note = f'{header}[pxcore: compressed to save ~{decision.saved_tokens} tokens; exact identifiers are listed as text below]'.strip()
        blocks: List[Dict[str, Any]] = [{'type': 'text', 'text': note}, {'type': 'image', 'data': base64.b64encode(decision.png).decode('ascii'), 'mimeType': 'image/png'}]
        if decision.factsheet:
            blocks.append({'type': 'text', 'text': decision.factsheet})
        return blocks
    body = header + text if header else text
    return [{'type': 'text', 'text': body}]

def tool_read(arguments: Dict[str, Any]) -> List[Dict[str, Any]]:
    text, header = ops.read_file(str(arguments.get('path', '')))
    return _content_for(text, header=header)

def _run_disabled() -> bool:
    return os.environ.get('PXCORE_DISABLE_RUN', '').strip().lower() in ('1', 'true', 'yes')

def tool_run(arguments: Dict[str, Any]) -> List[Dict[str, Any]]:
    if _run_disabled():
        return _content_for('pxcore: running commands is turned off (PXCORE_DISABLE_RUN)')
    text, header = ops.run_command(str(arguments.get('command', '')), float(arguments.get('timeout', 120)))
    return _content_for(text, header=header)

def tool_grep(arguments: Dict[str, Any]) -> List[Dict[str, Any]]:
    text, header = ops.grep_files(str(arguments.get('pattern', '')), str(arguments.get('path', '.')))
    return _content_for(text, header=header)

def tool_view(arguments: Dict[str, Any]) -> List[Dict[str, Any]]:
    text = str(arguments.get('text', ''))
    hint = None
    if arguments.get('exact'):
        hint = BlockHint(fidelity_class='exact')
    return _content_for(text, hint=hint)
TOOLS = [{'name': 'pxcore_read', 'description': 'Read a file using fewer tokens. Large dense files come back compressed, with exact identifiers listed as text: read the result directly. Small or exact-heavy files come back as plain text. Use for reference reads you will NOT edit verbatim.', 'inputSchema': {'type': 'object', 'properties': {'path': {'type': 'string', 'description': 'file path to read'}}, 'required': ['path']}, '_handler': tool_read}, {'name': 'pxcore_run', 'description': 'Run a shell command and return its output using fewer tokens (large dense output is compressed, exact ids stay as text).', 'inputSchema': {'type': 'object', 'properties': {'command': {'type': 'string'}, 'timeout': {'type': 'number', 'description': 'seconds (default 120)'}}, 'required': ['command']}, '_handler': tool_run}, {'name': 'pxcore_grep', 'description': 'Search files under a path and return matches token-efficiently.', 'inputSchema': {'type': 'object', 'properties': {'pattern': {'type': 'string'}, 'path': {'type': 'string'}}, 'required': ['pattern']}, '_handler': tool_grep}, {'name': 'pxcore_view', 'description': 'Compress a large block you already have so it uses fewer tokens. Set exact=true to force it to stay text (for content that must be reproduced verbatim).', 'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string'}, 'exact': {'type': 'boolean'}}, 'required': ['text']}, '_handler': tool_view}]
HANDLERS = {t['name']: t['_handler'] for t in TOOLS}
TOOL_SPECS = [{k: v for k, v in t.items() if not k.startswith('_')} for t in TOOLS]

def enabled_tools() -> List[Dict[str, Any]]:
    return [t for t in TOOL_SPECS if t['name'] != 'pxcore_run' or not _run_disabled()]
