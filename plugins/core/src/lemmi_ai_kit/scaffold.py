"""Scaffold the project-owned AI configuration files into a target project.

Skills are NOT copied here — they ship with the Claude Code plugin and load from
the plugin cache. This module places only the files a project owns and edits:

- **managed** — owned by the kit and safe to update on upgrade. Overwritten only
  with `force`. Defined by rule rather than by a path list: everything placed under
  `.ai/` that is neither one of the seeds below (the stateful logs and the
  registers) nor the one adaptable file named after them. Today that is the spec
  templates in `.ai/templates/`,
  `.ai/git-stacked-pr-workflow.md` **and** the self-ignoring `.gitignore` in each
  local-only folder (`_LOCAL_ONLY_FOLDERS`) — which is why naming the templates
  directory alone was wrong, and why a downstream document repeated it as
  "`--force` refreshes the templates only".
- **adaptable** — the hand-off template, `.ai/templates/handoff.md`
  (`_ADAPTABLE_FILES`). The kit supplies a copy and a project writes its hand-offs
  from its own, and which hand-off contract version that copy pins is the project's
  choice, so a copy that differs from the kit's may differ on purpose, even by being
  an older kit version. Written when absent. With `force` an edited copy is kept byte
  for byte and the kit's current copy is written beside it as `<name>.kit-new`
  (replacing an earlier one); `reseed`, the destructive flag, overwrites it; with
  neither it is skipped. A copy that equals the kit's once CRLF is read as LF is
  unchanged in every mode. No attempt is made to recognise an unedited old kit
  version, because an old version can be the project's choice.
- **seeds** — written once, then owned by the project: `AGENTS.md`, `CLAUDE.md`,
  the stateful `.ai/*.md` logs (learnings, changelog, hypotheses) and the
  registers a project fills in (`_SEED_REGISTER_FILES`). Never touched on
  re-scaffold unless `reseed` is passed explicitly.

No counts here on purpose. `plan()` is the authority: a number in this docstring
goes stale the moment a template ships, which is how a downstream document came to
promise nine files when eleven were planned.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import metadata as _pkg_metadata
from pathlib import Path
from typing import Any, Literal, cast

from lemmi_ai_kit import pyproject_fallback
from lemmi_ai_kit.manifest import Manifest, SkillEntry, assets_root

_DIST_NAME = "lemmi-ai-kit"

Action = Literal[
    "written",
    "overwritten",
    "unchanged",
    "skipped-exists",
    "kept-kit-new",
    "seeded",
    "skipped-seed",
]

Kind = Literal["managed", "adaptable", "seed"]

_SEED_STATE_FILES: tuple[str, ...] = (
    "learnings.md",
    "ai-changelog.md",
    "improvement-hypotheses.md",
)

# Relative to `assets/ai/`. Project-owned registers: the kit ships the structure and the
# project fills in the rows, so they are seeds. As managed files, `force` would replace a
# filled register with the kit's empty copy and the project's rows would be lost.
_SEED_REGISTER_FILES: tuple[str, ...] = (
    "critical-journeys.md",
    "review-rules.md",
)

# Relative to `assets/ai/`, like `_SEED_STATE_FILES`. The kind is described in the
# module docstring: a file a project may keep edited, or pinned to an older kit
# version on purpose.
_ADAPTABLE_FILES: tuple[str, ...] = ("templates/handoff.md",)

# The kit's current copy of an edited adaptable file is written beside it under this
# suffix, so the project can compare the two and merge or replace.
KIT_NEW_SUFFIX = ".kit-new"

# The local-only folders the skills call gitignored. Each gets ONE self-ignoring
# `.gitignore` -- a star, then an exception for the file itself -- so git ignores every
# note in the folder but not the rule, and the rule travels with the folder. Where the
# project's own ignore rules already cover the folder, git ignores the rule too, which
# is harmless: the notes stay ignored. Generated here rather than shipped under
# `assets/ai/`: a star in a payload folder would also ignore every other file put there
# in the kit's own tree. No other ignore file is ever written; the project's root
# `.gitignore` is not touched.
_LOCAL_ONLY_FOLDERS: tuple[str, ...] = ("tmp", "handoffs", "retrospectives")
_SELF_IGNORING = b"*\n!.gitignore\n"

_CLAUDE_PLACEHOLDERS: dict[str, Literal["user", "auto", "internal"]] = {
    "{{SKILLS_USER}}": "user",
    "{{SKILLS_AUTO}}": "auto",
    "{{SKILLS_INTERNAL}}": "internal",
}


@dataclass(frozen=True)
class PlannedFile:
    """One file the scaffolder wants to place into the target project."""

    relative: str
    content: bytes
    kind: Kind


@dataclass(frozen=True)
class FileResult:
    relative: str
    action: Action
    kind: Kind


@dataclass
class Report:
    results: list[FileResult] = field(default_factory=list)

    def count(self, *actions: Action) -> int:
        return sum(1 for r in self.results if r.action in actions)

    def by_action(self, action: Action, kind: Kind | None = None) -> list[str]:
        return [
            r.relative
            for r in self.results
            if r.action == action and (kind is None or r.kind == kind)
        ]


def _repo_url() -> str | None:
    """Repository URL from package metadata ([project.urls] in pyproject).

    Falls back to reading pyproject.toml directly — the case when running
    uninstalled out of the plugin cache or a source checkout.
    """
    try:
        meta = _pkg_metadata.metadata(_DIST_NAME)
    except _pkg_metadata.PackageNotFoundError:
        urls = pyproject_fallback().get("urls")
        if isinstance(urls, dict):
            for label in ("Repository", "Homepage", "Source"):
                url = cast("dict[str, Any]", urls).get(label)
                if isinstance(url, str):
                    return url
        return None
    for entry in meta.get_all("Project-URL") or []:
        label, _, url = entry.partition(",")
        if label.strip().lower() in {"repository", "homepage", "source"}:
            return url.strip()
    return None


def attribution_line() -> str:
    """One-line provenance footer stamped into the generated AGENTS.md."""
    url = _repo_url()
    kit = f"[lemmi-ai-kit]({url})" if url else "lemmi-ai-kit"
    return f"*Generated by {kit}.*"


def _with_attribution(content: bytes) -> bytes:
    text = content.decode("utf-8").rstrip("\n")
    return f"{text}\n\n---\n\n{attribution_line()}\n".encode()


def _skill_line(entry: SkillEntry) -> str:
    if entry.invocation == "user":
        return f"- `/{entry.plugin_name}:{entry.name}` — {entry.summary}"
    return f"- {entry.name} — {entry.summary}"


def render_claude_md(manifest: Manifest) -> str:
    """Render the supplied catalog with each skill's native plugin namespace.

    A checkout catalog covers all packs; an installed core payload covers core.
    Rendering this index never installs or enables any plugin.
    """
    template = (assets_root() / "templates" / "CLAUDE.md").read_text(encoding="utf-8")
    for placeholder, invocation in _CLAUDE_PLACEHOLDERS.items():
        lines = [_skill_line(e) for e in manifest.skills if e.invocation == invocation]
        block = "\n".join(lines) if lines else "- (none)"
        template = template.replace(placeholder, block)
    return template


def _walk_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file())


def kit_new_relative(relative: str) -> str:
    """Where the kit's current copy of an edited adaptable file is written beside it."""
    return f"{relative}{KIT_NEW_SUFFIX}"


def _kind_inside_ai(rel_inside: str) -> Kind:
    if rel_inside in _SEED_STATE_FILES or rel_inside in _SEED_REGISTER_FILES:
        return "seed"
    if rel_inside in _ADAPTABLE_FILES:
        return "adaptable"
    return "managed"


def plan(manifest: Manifest) -> list[PlannedFile]:
    """Compute every project-owned file a scaffold would place."""
    root = assets_root()
    planned: list[PlannedFile] = []

    ai_root = root / "ai"
    for path in _walk_files(ai_root):
        rel_inside = path.relative_to(ai_root).as_posix()
        kind = _kind_inside_ai(rel_inside)
        planned.append(PlannedFile(f".ai/{rel_inside}", path.read_bytes(), kind))

    for folder in _LOCAL_ONLY_FOLDERS:
        planned.append(
            PlannedFile(f".ai/{folder}/.gitignore", _SELF_IGNORING, "managed")
        )

    agents = _with_attribution((root / "templates" / "AGENTS.md").read_bytes())
    planned.append(PlannedFile("AGENTS.md", agents, "seed"))

    claude = render_claude_md(manifest).encode("utf-8")
    planned.append(PlannedFile("CLAUDE.md", claude, "seed"))

    return planned


def _same_once_lf(existing: bytes, kit: bytes) -> bool:
    """Equal once CRLF is read as LF: a checkout that converts line endings is no edit."""
    return existing.replace(b"\r\n", b"\n") == kit.replace(b"\r\n", b"\n")


def _decide_adaptable(
    existing: bytes, item: PlannedFile, *, force: bool, reseed: bool
) -> Action:
    if _same_once_lf(existing, item.content):
        return "unchanged"
    if reseed:
        return "overwritten"
    return "kept-kit-new" if force else "skipped-exists"


def _decide(target: Path, item: PlannedFile, *, force: bool, reseed: bool) -> Action:
    dest = target / item.relative
    if not dest.exists():
        return "seeded" if item.kind == "seed" else "written"
    existing = dest.read_bytes()
    if existing == item.content:
        return "unchanged"
    if item.kind == "seed":
        return "seeded" if reseed else "skipped-seed"
    if item.kind == "adaptable":
        return _decide_adaptable(existing, item, force=force, reseed=reseed)
    return "overwritten" if force else "skipped-exists"


def _write(target: Path, item: PlannedFile, action: Action) -> None:
    """Carry out what `_decide` chose. A kept project file is never touched."""
    if action in ("written", "overwritten", "seeded"):
        dest = target / item.relative
    elif action == "kept-kit-new":
        dest = target / kit_new_relative(item.relative)
    else:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(item.content)


def scaffold(
    target: Path,
    manifest: Manifest,
    *,
    force: bool = False,
    reseed: bool = False,
    dry_run: bool = False,
) -> Report:
    """Place the project-owned files into `target`. Returns a per-file report."""
    report = Report()
    for item in plan(manifest):
        action = _decide(target, item, force=force, reseed=reseed)
        if not dry_run:
            _write(target, item, action)
        report.results.append(FileResult(item.relative, action, item.kind))
    return report
