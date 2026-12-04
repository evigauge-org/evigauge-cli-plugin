# pxcore/integrations.py — last-mile glue: pxcore decisions -> provider message formats.
#
# The core's decide() returns KeepText | ImageWithFactsheet. Real code needs those as
# Anthropic / OpenAI message blocks. These helpers are that conversion, plus a whole-request
# compressor (Pattern A). This module lives in the CORE, so the proxy imports it — not the
# reverse — keeping the dependency direction right (proxy -> core).
#
# Every helper still obeys calibration: imaging happens only if the model's profile earned it.
from __future__ import annotations

import base64
from typing import Any, Dict, List, Optional, Tuple

import pxcore
from pxcore.calibration import load_profile
from pxcore.renderer import paginate
from pxcore.types import BlockHint, ImageWithFactsheet, ModelProfile


# --- single-block helpers ---------------------------------------------------

def to_anthropic(text: str, profile: ModelProfile, *,
                 hint: Optional[BlockHint] = None) -> List[Dict[str, Any]]:
    """One block -> Anthropic content blocks. Image (+ factsheet text) if imaged, else text."""
    d = pxcore.decide(text, profile, hint=hint)
    if isinstance(d, ImageWithFactsheet):
        blocks: List[Dict[str, Any]] = [{
            "type": "image",
            "source": {"type": "base64", "media_type": "image/png",
                       "data": base64.b64encode(d.png).decode("ascii")}}]
        if d.factsheet:
            blocks.append({"type": "text", "text": d.factsheet})
        return blocks
    return [{"type": "text", "text": text}]


def to_openai(text: str, profile: ModelProfile, *,
              hint: Optional[BlockHint] = None) -> List[Dict[str, Any]]:
    """One block -> OpenAI content parts (image as a data: URI, or text)."""
    d = pxcore.decide(text, profile, hint=hint)
    if isinstance(d, ImageWithFactsheet):
        uri = "data:image/png;base64," + base64.b64encode(d.png).decode("ascii")
        parts: List[Dict[str, Any]] = [{"type": "image_url", "image_url": {"url": uri}}]
        if d.factsheet:
            parts.append({"type": "text", "text": d.factsheet})
        return parts
    return [{"type": "text", "text": text}]


def to_gemini(text: str, profile: ModelProfile, *,
              hint: Optional[BlockHint] = None) -> List[Dict[str, Any]]:
    """One block -> Gemini parts (inlineData base64 PNG, or text)."""
    d = pxcore.decide(text, profile, hint=hint)
    if isinstance(d, ImageWithFactsheet):
        parts: List[Dict[str, Any]] = [{"inlineData": {
            "mimeType": "image/png",
            "data": base64.b64encode(d.png).decode("ascii")}}]
        if d.factsheet:
            parts.append({"text": d.factsheet})
        return parts
    return [{"text": text}]


# --- whole-request compression (Pattern A / the proxy) ----------------------
#
# Walks an Anthropic /v1/messages body and images eligible reference bulk: the system prompt +
# tool docs, and historical tool_result / large text — never the final (active) turn. Splices
# images back cache-friendly (deterministic render -> byte-identical prefix -> cache still
# hits) and carries cache_control markers onto the spliced blocks. Never mutates the input.

def _image_block(png_b64: str, cache_control: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    b = {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                     "data": png_b64}}
    if cache_control:
        b["cache_control"] = cache_control
    return b


def _text_block(text: str, cache_control: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    b = {"type": "text", "text": text}
    if cache_control:
        b["cache_control"] = cache_control
    return b


def _rewrite_text(text: str, profile: ModelProfile, *, hint: Optional[BlockHint],
                  cache_control: Optional[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    # Paginate first so a block bigger than one page images across MULTIPLE pages instead of
    # falling to keep-text. A block that fits one page returns [text] → the original single
    # path, byte-identical (cache-safe). Only the FIRST spliced block carries cache_control, so
    # a deterministic render keeps the cached prefix intact.
    pages = paginate(text, profile.geometry)
    out: List[Dict[str, Any]] = []
    saved = 0
    imaged = False
    for idx, pg in enumerate(pages):
        cc = cache_control if idx == 0 else None
        d = pxcore.decide(pg, profile, hint=hint)
        if isinstance(d, ImageWithFactsheet):
            imaged = True
            b64 = base64.b64encode(d.png).decode("ascii")
            out.append(_image_block(b64, cc))
            if d.factsheet:
                out.append(_text_block(d.factsheet))
            saved += d.saved_tokens
        else:
            out.append(_text_block(pg, cc))
    # If nothing imaged, emit the ORIGINAL undivided text (don't fragment a block for zero gain
    # — keeps the message identical to the no-op case and the cache prefix intact).
    if not imaged:
        return [_text_block(text, cache_control)], 0
    return out, saved


def _rewrite_system(system: Any, profile: ModelProfile) -> Tuple[Any, int]:
    if isinstance(system, str):
        blocks, s = _rewrite_text(system, profile, hint=None, cache_control=None)
        return (blocks if s else system), s
    if isinstance(system, list):
        out, saved = [], 0
        for blk in system:
            if isinstance(blk, dict) and blk.get("type") == "text" and blk.get("text"):
                new, s = _rewrite_text(blk["text"], profile, hint=None,
                                       cache_control=blk.get("cache_control"))
                out.extend(new)
                saved += s
            else:
                out.append(blk)
        return out, saved
    return system, 0


def _rewrite_content_list(content: Any, profile: ModelProfile) -> Tuple[Any, int]:
    if isinstance(content, str):
        blocks, s = _rewrite_text(content, profile, hint=BlockHint(role="read_only"),
                                  cache_control=None)
        return (blocks if s else content), s
    if isinstance(content, list):
        out, saved = [], 0
        for blk in content:
            if isinstance(blk, dict) and blk.get("type") == "text" and blk.get("text"):
                new, s = _rewrite_text(blk["text"], profile, hint=BlockHint(role="read_only"),
                                       cache_control=blk.get("cache_control"))
                out.extend(new)
                saved += s
            elif isinstance(blk, dict) and blk.get("type") == "tool_result":
                rc, s = _rewrite_content_list(blk.get("content"), profile)
                nb = dict(blk)
                nb["content"] = rc
                out.append(nb)
                saved += s
            else:
                out.append(blk)
        return out, saved
    return content, 0


def compress_anthropic(body: Dict[str, Any], *, model: Optional[str] = None,
                       profile: Optional[ModelProfile] = None,
                       image_system: bool = True,
                       image_history: bool = True) -> Tuple[Dict[str, Any], int]:
    """Compress a full Anthropic /v1/messages body. Returns (new_body, tokens_saved).
    Pattern A as a pure library call — no proxy server, no network.
    `profile` overrides model-based calibration lookup (used by the proxy and tests)."""
    profile = profile or load_profile(str(model or body.get("model", "")))
    new = dict(body)
    saved = 0

    if image_system and "system" in new:
        new["system"], s = _rewrite_system(new["system"], profile)
        saved += s

    messages = new.get("messages")
    if image_history and isinstance(messages, list) and messages:
        last = len(messages) - 1
        out_msgs = []
        for i, msg in enumerate(messages):
            if i == last or not isinstance(msg, dict) or not isinstance(msg.get("content"), list):
                out_msgs.append(msg)
                continue
            nc, s = _rewrite_content_list(msg["content"], profile)
            nm = dict(msg)
            nm["content"] = nc
            out_msgs.append(nm)
            saved += s
        new["messages"] = out_msgs

    return new, saved


# --- OpenAI whole-request compression ---------------------------------------
#
# Same Pattern A as compress_anthropic, in OpenAI's chat/completions shape. OpenAI has no
# per-block cache_control; prompt caching is automatic on a stable prefix, so the rule is the
# same: a block that does not image is left byte-identical (string stays a string), and imaging
# is deterministic, so the cached prefix is preserved.

def _rewrite_openai_text(text: str, profile: ModelProfile, *,
                         hint: Optional[BlockHint]) -> Tuple[Optional[List[Dict[str, Any]]], int]:
    """Text -> OpenAI content parts if any page images, else (None, 0) meaning 'keep original'."""
    pages = paginate(text, profile.geometry)
    out: List[Dict[str, Any]] = []
    saved = 0
    imaged = False
    for pg in pages:
        d = pxcore.decide(pg, profile, hint=hint)
        if isinstance(d, ImageWithFactsheet):
            imaged = True
            uri = "data:image/png;base64," + base64.b64encode(d.png).decode("ascii")
            out.append({"type": "image_url", "image_url": {"url": uri}})
            if d.factsheet:
                out.append({"type": "text", "text": d.factsheet})
            saved += d.saved_tokens
        else:
            out.append({"type": "text", "text": pg})
    if not imaged:
        return None, 0
    return out, saved


def _rewrite_openai_content(content: Any, profile: ModelProfile, *,
                            hint: Optional[BlockHint]) -> Tuple[Any, int]:
    if isinstance(content, str):
        parts, s = _rewrite_openai_text(content, profile, hint=hint)
        return (parts if s else content), s
    if isinstance(content, list):
        out, saved = [], 0
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                parts, s = _rewrite_openai_text(part["text"], profile, hint=hint)
                if s:
                    out.extend(parts)
                    saved += s
                else:
                    out.append(part)
            else:
                out.append(part)
        return out, saved
    return content, 0


def compress_openai(body: Dict[str, Any], *, model: Optional[str] = None,
                    profile: Optional[ModelProfile] = None,
                    image_system: bool = True,
                    image_history: bool = True) -> Tuple[Dict[str, Any], int]:
    """Compress a full OpenAI chat/completions body. Returns (new_body, tokens_saved).

    Images the historical turns; never the final (active) turn, and NEVER a system/developer
    message — the OpenAI Chat Completions API only accepts image_url content parts in user
    messages, so imaging a system message yields a 400. `image_system` is accepted for
    signature parity with the other compressors but is a no-op here (system stays text).
    `profile` overrides model-based calibration lookup (used by the proxy and tests)."""
    profile = profile or load_profile(str(model or body.get("model", "")))
    new = dict(body)
    messages = new.get("messages")
    if not isinstance(messages, list) or not messages:
        return new, 0

    saved = 0
    last = len(messages) - 1
    out_msgs = []
    for i, msg in enumerate(messages):
        if i == last or not isinstance(msg, dict):
            out_msgs.append(msg)
            continue
        role = msg.get("role")
        # System/developer content is text-only on OpenAI; never image it. Only image history.
        if role in ("system", "developer") or not image_history:
            out_msgs.append(msg)
            continue
        nc, s = _rewrite_openai_content(msg.get("content"), profile,
                                        hint=BlockHint(role="read_only"))
        if s:
            nm = dict(msg)
            nm["content"] = nc
            out_msgs.append(nm)
            saved += s
        else:
            out_msgs.append(msg)
    new["messages"] = out_msgs
    return new, saved


# --- OpenAI Responses API compression ---------------------------------------
#
# The Responses API (/v1/responses) uses `instructions` (the system prompt, text-only) plus
# `input` — a string (the active turn) or a list of items. Input *message* items carry content
# as a string or a list of parts whose TEXT type is "input_text" and IMAGE type is
# "input_image" (image_url is a plain string/data-URI) — NOT the Chat Completions
# "text"/"image_url" shapes. Images are user-role only, same constraint as chat completions.

def _rewrite_responses_text(text: str, profile: ModelProfile, *,
                            hint: Optional[BlockHint]) -> Tuple[Optional[List[Dict[str, Any]]], int]:
    """Text -> Responses input parts if any page images, else (None, 0) meaning 'keep original'."""
    pages = paginate(text, profile.geometry)
    out: List[Dict[str, Any]] = []
    saved = 0
    imaged = False
    for pg in pages:
        d = pxcore.decide(pg, profile, hint=hint)
        if isinstance(d, ImageWithFactsheet):
            imaged = True
            uri = "data:image/png;base64," + base64.b64encode(d.png).decode("ascii")
            out.append({"type": "input_image", "image_url": uri})
            if d.factsheet:
                out.append({"type": "input_text", "text": d.factsheet})
            saved += d.saved_tokens
        else:
            out.append({"type": "input_text", "text": pg})
    if not imaged:
        return None, 0
    return out, saved


def _rewrite_responses_content(content: Any, profile: ModelProfile, *,
                               hint: Optional[BlockHint]) -> Tuple[Any, int]:
    if isinstance(content, str):
        parts, s = _rewrite_responses_text(content, profile, hint=hint)
        return (parts if s else content), s
    if isinstance(content, list):
        out, saved = [], 0
        for part in content:
            if isinstance(part, dict) and part.get("type") == "input_text" and part.get("text"):
                parts, s = _rewrite_responses_text(part["text"], profile, hint=hint)
                if s:
                    out.extend(parts)
                    saved += s
                else:
                    out.append(part)
            else:
                out.append(part)
        return out, saved
    return content, 0


def compress_openai_responses(body: Dict[str, Any], *, model: Optional[str] = None,
                              profile: Optional[ModelProfile] = None,
                              image_system: bool = True,
                              image_history: bool = True) -> Tuple[Dict[str, Any], int]:
    """Compress an OpenAI Responses API body. Returns (new_body, tokens_saved).

    `instructions` (the system prompt) stays text. A string `input` is the active turn and is
    never imaged. A list `input` has its historical message items imaged (input_image/
    input_text parts), never the final item, and never a system/developer-role item.
    `image_system` is accepted for signature parity but is a no-op (instructions stay text).
    `profile` overrides model-based calibration lookup (used by the proxy and tests)."""
    profile = profile or load_profile(str(model or body.get("model", "")))
    new = dict(body)
    inp = new.get("input")
    if not isinstance(inp, list) or not inp or not image_history:
        return new, 0  # a bare string input is the active turn — nothing to compress

    saved = 0
    last = len(inp) - 1
    out = []
    for i, item in enumerate(inp):
        if i == last or not isinstance(item, dict) or "content" not in item:
            out.append(item)
            continue
        if item.get("role") in ("system", "developer"):
            out.append(item)  # system content is text-only
            continue
        nc, s = _rewrite_responses_content(item.get("content"), profile,
                                           hint=BlockHint(role="read_only"))
        if s:
            ni = dict(item)
            ni["content"] = nc
            out.append(ni)
            saved += s
        else:
            out.append(item)
    new["input"] = out
    return new, saved


# --- Gemini whole-request compression ---------------------------------------
#
# Same Pattern A in Gemini's generateContent shape: systemInstruction.parts + contents[].parts.
# Gemini context caching keys on a stable prefix, so a block that does not image is left
# byte-identical ({"text": ...} stays), and imaging is deterministic.

def _rewrite_gemini_parts(parts: Any, profile: ModelProfile, *,
                          hint: Optional[BlockHint]) -> Tuple[Any, int]:
    if not isinstance(parts, list):
        return parts, 0
    out, saved = [], 0
    for part in parts:
        if isinstance(part, dict) and isinstance(part.get("text"), str) and part["text"]:
            new_parts, s = _rewrite_openai_text(part["text"], profile, hint=hint)
            if s:
                for np in new_parts:
                    if np.get("type") == "image_url":
                        b64 = np["image_url"]["url"].split(",", 1)[1]
                        out.append({"inlineData": {"mimeType": "image/png", "data": b64}})
                    else:
                        out.append({"text": np["text"]})
                saved += s
            else:
                out.append(part)
        else:
            out.append(part)
    return out, saved


def compress_gemini(body: Dict[str, Any], *, model: Optional[str] = None,
                    profile: Optional[ModelProfile] = None,
                    image_system: bool = True,
                    image_history: bool = True) -> Tuple[Dict[str, Any], int]:
    """Compress a full Gemini generateContent body. Returns (new_body, tokens_saved).

    Images the historical contents; never the final (active) turn, and NEVER the
    systemInstruction — Gemini's systemInstruction accepts text parts only, so an inlineData
    (image) part there is rejected or silently dropped. `image_system` is accepted for
    signature parity with the other compressors but is a no-op here (systemInstruction stays
    text). `profile` overrides model-based calibration lookup (used by the proxy and tests)."""
    profile = profile or load_profile(str(model or body.get("model", "")))
    new = dict(body)
    saved = 0

    contents = new.get("contents")
    if image_history and isinstance(contents, list) and contents:
        last = len(contents) - 1
        out = []
        for i, c in enumerate(contents):
            if i == last or not isinstance(c, dict):
                out.append(c)
                continue
            np, s = _rewrite_gemini_parts(c.get("parts"), profile,
                                          hint=BlockHint(role="read_only"))
            if s:
                nc = dict(c)
                nc["parts"] = np
                out.append(nc)
                saved += s
            else:
                out.append(c)
        new["contents"] = out

    return new, saved
