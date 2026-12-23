"""Every skill has valid frontmatter, English-only text and code blocks that parse."""
import re

import pytest

from conftest import SKILLS

SKILL_DIRS = sorted(p for p in SKILLS.iterdir() if p.is_dir())
FM_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)
CODE_RE = re.compile(r"```python\n(.*?)```", re.S)
NON_LATIN_LETTER = re.compile("[\\u0400-\\u04FF\\u0600-\\u06FF\\u4E00-\\u9FFF]")


def test_there_are_skills():
    assert len(SKILL_DIRS) >= 2


@pytest.mark.parametrize("skill", SKILL_DIRS, ids=lambda p: p.name)
def test_frontmatter(skill):
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    m = FM_RE.match(text)
    assert m, "SKILL.md must start with a frontmatter block"
    fm = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
    assert fm["name"].strip() == skill.name
    desc = fm["description"].strip().strip('"')
    assert 40 <= len(desc) <= 1024


@pytest.mark.parametrize("skill", SKILL_DIRS, ids=lambda p: p.name)
def test_english_only(skill):
    for f in skill.iterdir():
        if f.suffix in (".md", ".py"):
            assert not NON_LATIN_LETTER.search(f.read_text(encoding="utf-8")), f.name


@pytest.mark.parametrize("skill", SKILL_DIRS, ids=lambda p: p.name)
def test_python_blocks_compile(skill):
    for block in CODE_RE.findall((skill / "SKILL.md").read_text(encoding="utf-8")):
        compile(block, f"{skill.name}/SKILL.md", "exec")  # unlike ast.parse, rejects a stray return
