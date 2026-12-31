"""No pack leads a reader into another pack's folder, and each page it names is there.

Every pack is installed in a folder of its own, and any pack but Core can be missing. So a skill names a page of another pack,
"`references/x.md` in the `y` skill", and never links it; and what two packs need lives in Core, reached through
`KIT_CORE_PLUGIN_ROOT`.
"""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from lemmi_ai_kit.manifest import PACKS, load_manifest

pytestmark = pytest.mark.whole_surface

_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
_LINK = re.compile(r"\]\(((?:\.\./)[^()\s#]+)")
_PAGE = re.compile(r"`?(references/[\w./-]+\.md)`?,? in the `?([a-z-]+)`? skill")
_JOINED = re.compile(r'/\s*"([a-z-]+)(?:/[^"]*)?"')
_BESIDE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/\.\./([a-z-]+)")
_ROOT = re.compile(r"\$\{(CLAUDE|KIT_CORE)_PLUGIN_ROOT\}/([\w./-]*\w)")


def _found(pack: Path, homes: dict[str, Path]) -> Iterator[str]:
    """What is wrong in the pages and scripts of one pack folder."""
    for path in sorted(pack.rglob("*")):
        if path.suffix not in {".md", ".py"} or path.name.startswith("test_"):
            continue
        if "vendor" in path.relative_to(pack).parts:
            continue
        text = path.read_text(encoding="utf-8")
        name = path.relative_to(pack.parent).as_posix()
        if path.suffix == ".md":
            for to in _LINK.findall(text):
                target = (path.parent / to).resolve()
                if target.is_relative_to(_PLUGINS) and not target.is_relative_to(pack):
                    yield f"{name}: a link into another pack: {to}"
            for page, skill in _PAGE.findall(re.sub(r"\n[ >#-]*", " ", text)):
                if skill not in homes:
                    yield f"{name}: names {page} in {skill}, a skill that no plugin has"
                elif not (homes[skill] / page).is_file():
                    yield f"{name}: {skill} has no {page}"
        else:
            for skill in _JOINED.findall(text):
                if skill in homes and not homes[skill].is_relative_to(pack):
                    yield f"{name}: builds a path to {skill}, which is in another pack"
        for skill in _BESIDE.findall(text):
            if skill in homes and not homes[skill].is_relative_to(pack):
                yield f"{name}: a path to {skill}, which is in another pack"
        for root, rest in _ROOT.findall(text):
            home = _PLUGINS / "core" if root == "KIT_CORE" else pack
            if not (home / rest).exists():
                yield f"{name}: {root}_PLUGIN_ROOT holds no {rest}"


def _homes() -> dict[str, Path]:
    return {
        skill.name: _PLUGINS / skill.pack / "skills" / skill.name
        for skill in load_manifest().skills
    }


@pytest.mark.parametrize("pack", PACKS)
def test_a_pack_names_the_pages_of_another_and_never_links_them(pack: str) -> None:
    assert not list(_found(_PLUGINS / pack, _homes()))


@pytest.mark.parametrize(
    ("page", "line", "says"),
    [
        ("scripts/a.py", '_HERE / "plan-critic/scripts/b.py"', "builds a path to"),
        (
            "references/page.md",
            '"${CLAUDE_SKILL_DIR}/../plan-critic/scripts/b.py"',
            "a path to plan-critic",
        ),
        (
            "references/page.md",
            "[x](../../../../core/README.md)",
            "a link into another pack",
        ),
        (
            "references/page.md",
            "`references/none.md` in the `plan-critic` skill",
            "plan-critic has no",
        ),
        (
            "references/page.md",
            "`references/x.md` in the `plan-critics` skill",
            "a skill that no plugin has",
        ),
        (
            "references/page.md",
            '"${KIT_CORE_PLUGIN_ROOT}/src/none.py"',
            "KIT_CORE_PLUGIN_ROOT holds no",
        ),
        (
            "references/page.md",
            '"${CLAUDE_PLUGIN_ROOT}/src/lemmi_ai_kit"',
            "CLAUDE_PLUGIN_ROOT holds no",
        ),
    ],
    ids=["script", "beside", "link", "page", "unknown-skill", "core-root", "own-root"],
)
def test_a_planted_fault_is_found(
    page: str, line: str, says: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "planted" / "skills" / "one" / page
    path.parent.mkdir(parents=True)
    path.write_text(line + "\n", encoding="utf-8")
    (tmp_path / "core" / "src").mkdir(parents=True)
    (tmp_path / "core" / "README.md").write_text("core\n", encoding="utf-8")
    monkeypatch.setattr(f"{__name__}._PLUGINS", tmp_path)
    (found,) = _found(tmp_path / "planted", {"plan-critic": tmp_path / "none"})
    assert says in found
