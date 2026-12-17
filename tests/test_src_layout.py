import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "src", "skills")


def test_skill_dirs_prefixed_and_have_skillmd():
    names = sorted(d for d in os.listdir(SKILLS) if os.path.isdir(os.path.join(SKILLS, d)))
    assert names == [
        "evigauge-compress", "evigauge-cowork", "evigauge-instrument", "evigauge-investigate",
        "evigauge-log", "evigauge-secure",
    ]
    for n in names:
        assert os.path.isfile(os.path.join(SKILLS, n, "SKILL.md")), n
