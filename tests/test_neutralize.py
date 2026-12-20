from neutralize import neutralize_body, render_skill


def test_strips_claude_tokens_for_codex():
    md = "Use /evigauge:log in Claude Code with ${CLAUDE_PLUGIN_ROOT}/vendor"
    out = neutralize_body(md, "codex")
    assert "Claude Code" not in out
    assert "/evigauge:" not in out
    assert "${CLAUDE_PLUGIN_ROOT}" not in out
    assert "$evigauge-log" in out


def test_claude_target_keeps_namespace():
    assert "/evigauge:compress" in neutralize_body("Run /evigauge:compress calibrate", "claude")


def test_antigravity_invocation_form():
    assert "/evigauge-log" in neutralize_body("/evigauge:log query", "antigravity")


def test_render_skill_codex_frontmatter_name_desc_only():
    md = ("---\nname: compress\ndescription: d\nwhen_to_use: x\n"
          "argument-hint: y\nuser-invocable: true\n---\nbody /evigauge:compress")
    out = render_skill(md, "codex", "evigauge-compress")
    assert "name: evigauge-compress" in out
    assert "description: d" in out
    assert "when_to_use" not in out
    assert "argument-hint" not in out
    assert "user-invocable" not in out
    assert "$evigauge-compress" in out  # body neutralized too


def test_render_skill_claude_keeps_all_frontmatter_and_bare_name():
    md = ("---\nname: compress\ndescription: d\nargument-hint: y\n---\nbody /evigauge:compress")
    out = render_skill(md, "claude", "compress")
    assert "name: compress" in out
    assert "argument-hint: y" in out


import pytest


@pytest.mark.parametrize("target", ["codex", "antigravity"])
@pytest.mark.parametrize("phrase", [
    "dispatches to Claude Code, Codex or Antigravity",
    "dispatches to Claude Code / Codex / Antigravity",
])
def test_dispatch_triple_preserved(target, phrase):
    out = neutralize_body(phrase, target)
    assert out == phrase
    for name in ("Claude Code", "Codex", "Antigravity"):
        assert name in out


def test_host_reference_still_rewritten_next_to_triple():
    out = neutralize_body("Run this in Claude Code. Targets: Claude Code, Codex or Antigravity", "codex")
    assert out.startswith("Run this in Codex.")
    assert out.endswith("Claude Code, Codex or Antigravity")
