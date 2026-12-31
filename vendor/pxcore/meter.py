from __future__ import annotations
import json
import os
import time
from typing import Optional

class Meter:

    def __init__(self, sink: Optional[str]=None):
        self.sink = sink or os.path.join(os.path.expanduser('~'), '.pxcore', 'events.jsonl')

    def record(self, *, model_id: str, decision: str, text_tokens: int, image_tokens: int, saved: int, reason: str='', ts: Optional[float]=None) -> None:
        row = {'ts': ts if ts is not None else time.time(), 'model_id': model_id, 'decision': decision, 'text_tokens': text_tokens, 'image_tokens': image_tokens, 'saved_tokens': saved, 'reason': reason}
        try:
            d = os.path.dirname(self.sink)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(self.sink, 'a', encoding='utf-8') as f:
                f.write(json.dumps(row) + '\n')
        except OSError:
            pass
