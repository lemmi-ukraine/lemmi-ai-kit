"""The Mermaid subset the multi-service checks read, and nothing else (design 4.3).

A spec's tables are the master and its Mermaid blocks are views checked against them (Q1),
so a block is read only as far as its ids and names go: a flowchart's nodes and labelled
edges, a sequence diagram's participants and messages. The subset is named and exact. Any
line outside it is `CouldNotMeasure` naming the file and the line, never skipped: a line
this reader cannot read could be an edge or a message the checks would otherwise miss
(AC-22 row 4; R7). Whitespace around an arrow and its label is ignored, as Mermaid ignores it
(CL-12).

Rejected on purpose: edge chains and `&` lists, other arrow styles, `click` and `href`
(Mermaid runs them only in its loose security mode), `@{...}` metadata, `box`, `create` and
`destroy`, and every form the design does not list. Standard library only (NFR-07).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit.spec_tables import CouldNotMeasure, Fence, SourceLine

# A node or participant id: letters, digits and underscores, with dots and hyphens inside it,
# so a folder name such as `order-events` is one id and `orders-->` is an id and an arrow.
ID = r"[A-Za-z0-9_](?:[A-Za-z0-9_.-]*[A-Za-z0-9_])?"
ID_RE = re.compile(ID)

FLOWCHART_RE = re.compile(r"(?:flowchart|graph)(?:\s+(?P<direction>TB|TD|BT|RL|LR))?")
NODE_RE = re.compile(rf"(?P<id>{ID})(?:\[(?P<text>[^\[\]]*)\])?")
EDGE_RE = re.compile(
    rf"(?P<source>{ID})\s*(?P<arrow>-->|-\.->)\s*\|(?P<label>[^|]*)\|\s*(?P<target>{ID})"
)
SUBGRAPH_RE = re.compile(r"subgraph(?:\s.*)?")
STYLING_RE = re.compile(r"(?:classDef|class|style|linkStyle)\s+\S.*")

SEQUENCE_HEADER = "sequenceDiagram"
PARTICIPANT_RE = re.compile(
    rf"(?P<kind>participant|actor)\s+(?P<id>{ID})(?:\s+as\s+(?P<alias>\S.*))?"
)
NOTE_RE = re.compile(r"Note\s.*:.*")
ACTIVATION_RE = re.compile(rf"(?:activate|deactivate)\s+{ID}")
AUTONUMBER_RE = re.compile(r"autonumber(?:\s.*)?")
STRUCTURE_RE = re.compile(
    r"(?:loop|alt|else|opt|par|and|critical|option|break|rect)(?:\s.*)?|end"
)
# Longest first, so `-->>` is never read as `-->` followed by a stray `>`.
ARROWS = ("-->>", "->>", "--x", "-x", "--)", "-)", "-->", "->")
TARGET_RE = re.compile(rf"\s*[+-]?\s*(?P<target>{ID})\s*")


@dataclass(frozen=True)
class Node:
    id: str
    name: str  # the service name: the node's text when it has one, else its id
    line: int  # where the node first appears, declared or as an edge's end


@dataclass(frozen=True)
class Edge:
    source: str  # the service names, through the nodes' text
    target: str
    source_id: str
    target_id: str
    solid: bool  # `-->`: the contract changes; `-.->`: it does not
    label: str
    contract_id: str  # the label's first word
    line: int


@dataclass(frozen=True)
class Flowchart:
    path: Path
    line: int  # the `flowchart` or `graph` line
    direction: str  # "" when the header names none
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]


@dataclass(frozen=True)
class Participant:
    """A sequence diagram's participant. One a message names without declaring it is listed
    at that message's line, with no alias, as Mermaid creates it."""

    id: str
    alias: str | None  # the text after `as`
    actor: bool
    line: int


@dataclass(frozen=True)
class Message:
    source: str  # participant ids
    target: str
    arrow: str  # one of ARROWS; an activation sign after it is not part of it
    label: str
    contract_id: str | None  # the label's first word; None for an empty label
    line: int


@dataclass(frozen=True)
class SequenceDiagram:
    path: Path
    line: int  # the `sequenceDiagram` line
    participants: tuple[Participant, ...]
    messages: tuple[Message, ...]


def _outside(fence: Fence, line: SourceLine, kind: str) -> CouldNotMeasure:
    return CouldNotMeasure(
        fence.path, line.number, f"a line outside the Mermaid subset of a {kind}"
    )


def _header(fence: Fence, kind: str) -> tuple[SourceLine, list[SourceLine]]:
    """The block's first line that is not blank or a comment, and the lines after it."""
    if fence.info != "mermaid":
        raise CouldNotMeasure(
            fence.path, fence.open_line, f"expected a Mermaid {kind} block"
        )
    if fence.close_line is None:
        raise CouldNotMeasure(
            fence.path, fence.open_line, "a Mermaid block that is never closed"
        )
    for index, line in enumerate(fence.body):
        text = line.text.strip()
        if text and not text.startswith("%%"):
            return line, list(fence.body[index + 1 :])
    raise CouldNotMeasure(
        fence.path, fence.open_line, f"an empty Mermaid block, not a {kind}"
    )


def _ignored(text: str) -> bool:
    return not text or text.startswith("%%")


def read_flowchart(fence: Fence) -> Flowchart:
    """The nodes and edges of a `flowchart` or `graph` block of design 4.3's subset."""
    header, lines = _header(fence, "flowchart")
    match = FLOWCHART_RE.fullmatch(header.text.strip())
    if match is None:
        raise CouldNotMeasure(
            fence.path, header.number, "expected `flowchart` or `graph`"
        )
    texts: dict[str, tuple[str, int]] = {}  # id -> (its declared text, the line)
    first_seen: dict[str, int] = {}
    raw_edges: list[tuple[re.Match[str], int]] = []
    for line in lines:
        text = line.text.strip()
        if (
            _ignored(text)
            or text == "end"
            or SUBGRAPH_RE.fullmatch(text)
            or STYLING_RE.fullmatch(text)
        ):
            continue
        edge = EDGE_RE.fullmatch(text)
        if edge is not None:
            if not edge["label"].strip():
                raise CouldNotMeasure(
                    fence.path, line.number, "an edge label with no contract id"
                )
            for end in (edge["source"], edge["target"]):
                first_seen.setdefault(end, line.number)
            raw_edges.append((edge, line.number))
            continue
        node = NODE_RE.fullmatch(text)
        if node is None:
            raise _outside(fence, line, "flowchart")
        first_seen.setdefault(node["id"], line.number)
        if node["text"] is not None:
            name = _unquoted(node["text"].strip())
            declared = texts.get(node["id"])
            if declared is not None and declared[0] != name:
                raise CouldNotMeasure(
                    fence.path,
                    line.number,
                    f"node {node['id']} is given a second text; the first is at line {declared[1]}",
                )
            texts[node["id"]] = (name, line.number)

    def name_of(node_id: str) -> str:
        declared = texts.get(node_id)
        return node_id if declared is None else declared[0]

    nodes = tuple(
        Node(node_id, name_of(node_id), number)
        for node_id, number in first_seen.items()
    )
    edges = tuple(
        Edge(
            name_of(edge["source"]),
            name_of(edge["target"]),
            edge["source"],
            edge["target"],
            edge["arrow"] == "-->",
            edge["label"].strip(),
            edge["label"].split()[0],
            number,
        )
        for edge, number in raw_edges
    )
    return Flowchart(fence.path, header.number, match["direction"] or "", nodes, edges)


def _unquoted(text: str) -> str:
    """A node's text without the one pair of double quotes Mermaid reads as string marks."""
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    return text


def read_sequence(fence: Fence) -> SequenceDiagram:
    """The participants and messages of a `sequenceDiagram` block of design 4.3's subset."""
    header, lines = _header(fence, "sequenceDiagram")
    if header.text.strip() != SEQUENCE_HEADER:
        raise CouldNotMeasure(fence.path, header.number, "expected `sequenceDiagram`")
    participants: dict[str, Participant] = {}
    declared_ids: set[str] = set()
    messages: list[Message] = []
    for line in lines:
        text = line.text.strip()
        if _ignored(text):
            continue
        declared = PARTICIPANT_RE.fullmatch(text)
        if declared is not None:
            if declared["id"] in declared_ids:
                raise CouldNotMeasure(
                    fence.path,
                    line.number,
                    f"participant {declared['id']} is declared twice",
                )
            declared_ids.add(declared["id"])
            alias = declared["alias"].strip() if declared["alias"] else None
            participants[declared["id"]] = Participant(
                declared["id"], alias, declared["kind"] == "actor", line.number
            )
            continue
        if any(
            pattern.fullmatch(text)
            for pattern in (NOTE_RE, ACTIVATION_RE, AUTONUMBER_RE, STRUCTURE_RE)
        ):
            continue
        message = _message(fence, line)
        for end in (message.source, message.target):
            participants.setdefault(end, Participant(end, None, False, line.number))
        messages.append(message)
    return SequenceDiagram(
        fence.path, header.number, tuple(participants.values()), tuple(messages)
    )


def _message(fence: Fence, line: SourceLine) -> Message:
    """`A<arrow>B: label`, with an optional `+` or `-` after the arrow.

    Ids may hold hyphens, so every place an arrow could start is tried, and the line reads
    only when exactly one split leaves an id on each side.
    """
    head, colon, label = line.text.strip().partition(":")
    splits: set[tuple[str, str, str]] = set()
    if colon:
        for index in range(len(head)):
            for arrow in ARROWS:
                if not head.startswith(arrow, index):
                    continue
                source = head[:index].strip()
                target = TARGET_RE.fullmatch(head[index + len(arrow) :])
                if ID_RE.fullmatch(source) and target is not None:
                    splits.add((source, arrow, target["target"]))
    if len(splits) != 1:
        raise _outside(fence, line, "sequenceDiagram")
    ((source, arrow, target),) = splits
    words = label.split()
    return Message(
        source, target, arrow, label.strip(), words[0] if words else None, line.number
    )
