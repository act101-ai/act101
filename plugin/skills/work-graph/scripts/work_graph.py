#!/usr/bin/env python3
"""Check, schedule, report, archive and close a work graph.

Bundled with the work-graph companion of the plan-work and execute-work
skills. Standard library only.

    work_graph.py check   <graph.md>   refuse a malformed graph; exit 1 with one line per defect
    work_graph.py ready   <graph.md>   the nodes to run now
    work_graph.py status  <graph.md>   counts per state, the ready set, the schedule, stuck nodes
    work_graph.py archive <graph.md> [--dry-run]
                                       move closed rows and old Log entries to history.md
    work_graph.py close   <graph.md> [--dry-run] [--approval "<words>"] [--sweep [--repo <dir>]]
                                       carry unfinished nodes to backlog.md, move its open lines to the
                                       product backlog (`backlog` in docs/agents/profile.md), then delete
                                       graph.md, history.md, nodes/ (and a backlog.md with no open line)

    --rows <file|->  read the nodes from a custom ledger's JSON export instead of
                     the node table (check, ready, status; archive then moves only
                     old Log entries)

    work_graph.py start|keep|drop|log|decide|approve|brief|report <graph.md> ...
                                       run the nodes and keep the decisions ledger: these
                                       commands, and the citation check of `check`, are in
                                       work_graph_run.py
    work_graph.py check|decide|approve <decisions.md> ...
                                       validate or edit a standalone decisions.md before
                                       graph.md exists or after close removes it

A graph directory holds graph.md (header, node table, Log), nodes/<id>.md (one
contract per node), history.md (closed rows and old Log entries) and
decisions.md (the decisions ledger: one table row per decision, with the ids
D1, D2, ...). `check` validates decisions.md when it exists. When the module
work_graph_full.py is beside this file or at plugin/extensions/work_graph_full.py,
it adds the backlog and the findings machinery. The adjacent file takes precedence;
this file is the same in every repo that ships the skill.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ID_RE = re.compile(r"^[A-Z]+-?\d+$")
LEDGER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
STATE_RE = re.compile(r"^(TODO|PLANNED|IN-PROGRESS|DONE|DROPPED\(.+\))$")
CAPABILITIES = ("lookup", "mechanical", "implementation", "judgment")
NONE = "—"
NODE_HEADER = ("ID", "Node", "Depends", "State", "Capability", "Refs")
# Backward compatibility: a node table or ledger export with the older Tier
# column loads, its values mapped to capabilities.
TIER_HEADER = ("ID", "Node", "Depends", "State", "Tier", "Refs")
TIER_CAPABILITY = {"simple": "mechanical", "normal": "implementation", "demanding": "judgment"}
HEADER_ALIASES = {NODE_HEADER: (NODE_HEADER, TIER_HEADER), TIER_HEADER: (NODE_HEADER, TIER_HEADER)}
LOG_HEADER = ("Date", "Event")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SETTING_RE = re.compile(r"^\*\*([A-Za-z ]+):\*\*\s*(.*)$")
CONFLICT_RE = re.compile(r"^(<<<<<<< |=======$|>>>>>>> )")
RUN_TOKEN_RE = re.compile(r"([a-z][a-z-]*)\s*=\s*([^\s·;,]+)")
CONTRACT_FIELDS = ("Spec", "Files", "Consumes", "Produces", "Acceptance")
ALL_CONTRACT_FIELDS = ("Spec", "Files", "Consumes", "Produces", "Seams", "Acceptance", "Premises")
TICKED_RE = re.compile(r"`([^`]+)`")
PRODUCER_RE = re.compile(r"\s*\(([A-Za-z0-9][A-Za-z0-9._-]*)\)")
QUALIFIED_RE = re.compile(r"[A-Za-z_]\w*(?:(?:::|\.)[A-Za-z_]\w*)*")

ROW_CAP = 600  # operator decision 2026-09-22
LOG_ENTRY_CAP = 300  # operator decision 2026-09-22
CLOSED_CAP = 25  # operator direction 2026-09-21
LOG_WINDOW_DAYS = 14  # operator direction 2026-09-21
DEFAULT_PARALLEL = 3  # operator decision 2026-10-21

GRAPH = "graph.md"
HISTORY = "history.md"
DECISIONS = "decisions.md"
BACKLOG = "backlog.md"
MARKER = "<!-- work-graph -->"
SIZE_RE = re.compile(r"\bsize\s*=\s*(\d+)\b", re.IGNORECASE)
LEGACY_SIZE_RE = re.compile(r"(\d+)\s*🥟")
NODES = "nodes"
BACKLOG_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
DECISION_HEADER = ("ID", "Date", "Decision", "By", "Reason", "State")
DECISION_ID_RE = re.compile(r"^D[1-9]\d*$")
DECISION_BY = ("operator", "author")
DECISION_STATE_RE = re.compile(r'^(?:proposed|open|approved \d{4}-\d{2}-\d{2} ".+"|replaced by (D[1-9]\d*))$')

USAGE = """\
graph commands (this file):
  check   <graph.md>     refuse a malformed graph or decisions ledger; one line per defect
  ready   <graph.md>     the nodes to run now
  status  <graph.md>     counts per state, the ready set, the schedule, stuck nodes
  archive <graph.md> [--dry-run]
                         move closed rows and old Log entries to history.md
  close   <graph.md> [--dry-run] [--approval "<words>"] [--sweep [--repo <dir>]]
                         carry each node that is not DONE or DROPPED to backlog.md (and when any
                         are carried, record a closeout row: approved in --approval words, else
                         proposed), move the open lines of backlog.md to the product backlog (the
                         `backlog` key of docs/agents/profile.md, else a backlog.md beside the
                         program directory; `none` turns it off), then delete graph.md, history.md,
                         nodes/ and a backlog.md with no open line; --sweep also closes each other finished program of the
                         repository, unless an open program's files name its graph.md, history.md
                         or nodes/
"""


@dataclass
class Row:
    id: str
    node: str
    depends: list[str]
    state: str
    capability: str
    refs: str
    line: str  # normalized: "| " + " | ".join(cells) + " |"
    file: str
    index: int = -1  # line index in its file; -1 for a custom-ledger row

    @property
    def closed(self) -> bool:
        return self.state == "DONE" or self.state.startswith("DROPPED(")


@dataclass
class Decision:
    id: str
    date: str
    decision: str
    by: str
    reason: str
    state: str
    index: int  # line index in decisions.md

    @property
    def kind(self) -> str:
        """proposed, open, approved or replaced."""
        return self.state.split(" ", 1)[0]


@dataclass
class Graph:
    path: Path
    docs: dict[str, list[str]]  # file name -> raw lines, as on disk
    newlines: dict[str, str]
    settings: dict[str, str]
    rows: list[Row]
    history: list[Row]
    log: list[tuple[str, str]]
    extra: list[Row] = field(default_factory=list)
    malformed: list[str] = field(default_factory=list)
    ledger: bool = False  # rows came from a custom ledger's export
    missing: bool = False

    @property
    def root(self) -> Path:
        return self.path.parent

    def all_rows(self) -> list[Row]:
        return self.rows + self.extra + self.history

    def run(self) -> dict[str, str]:
        return dict(RUN_TOKEN_RE.findall(self.settings.get("Run", "")))

    def parallel(self) -> int:
        value = self.run().get("parallel", str(DEFAULT_PARALLEL))
        if value == "off":
            return 1
        return max(1, int(value)) if value.isdigit() else 1


def split_cells(line: str) -> list[str]:
    """The cells of a table row. A `|` inside a code span (any backtick run) or
    escaped as `\\|` is text."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    cells, current, fence = [], [], 0
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body) and body[i + 1] == "|":
            current.append("\\|")
            i += 2
            continue
        if ch == "`":
            run = len(body[i:]) - len(body[i:].lstrip("`"))
            if fence == 0:
                fence = run
            elif run == fence:
                fence = 0
            current.append("`" * run)
            i += run
            continue
        if ch == "|" and fence == 0:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        i += 1
    cells.append("".join(current).strip())
    return cells


def normal(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def read_doc(path: Path) -> tuple[list[str], str] | None:
    """The file's raw lines and its newline style, or None when it is absent."""
    if not path.is_file():
        return None
    data = path.read_bytes().decode("utf-8")
    return data.splitlines(), ("\r\n" if "\r\n" in data else "\n")


def read_lines(path: Path) -> list[str] | None:
    doc = read_doc(path)
    return None if doc is None else [line.rstrip() for line in doc[0]]


def is_separator(line: str) -> bool:
    return set(line.replace("|", "").strip()) <= set("-: ")


def find_table(lines: list[str], section: str, header: tuple[str, ...]) -> int | None:
    """The line index of the `header` row under `## section`, or None."""
    in_section = False
    for i, raw in enumerate(lines):
        line = raw.rstrip()
        if line.startswith("## "):
            in_section = line[3:].strip() == section
            continue
        if in_section and line.startswith("|") and tuple(split_cells(line)) in HEADER_ALIASES.get(header, (header,)):
            return i
    return None


def node_header(lines: list[str]) -> tuple[str, ...]:
    """The header of the node table in `lines`; NODE_HEADER when there is none."""
    head = find_table(lines, "Nodes", NODE_HEADER)
    return tuple(split_cells(lines[head].rstrip())) if head is not None else NODE_HEADER


def section_tables(lines: list[str], section: str, header: tuple[str, ...]) -> list[tuple[int, list[str]]]:
    """(line index, cells) of every data row of the table with `header` under `## section`."""
    return [(i, cells) for i, cells, _ in table_rows(lines, section, header)]


def table_rows(lines: list[str], section: str, header: tuple[str, ...]) -> list[tuple[int, list[str], tuple[str, ...]]]:
    """(line index, cells, the header of its table) of every data row of the table
    with `header`, or one of its aliases, under `## section`."""
    headers = HEADER_ALIASES.get(header, (header,))
    out: list[tuple[int, list[str], tuple[str, ...]]] = []
    current: tuple[str, ...] = header
    in_section = in_table = False
    for i, raw in enumerate(lines):
        line = raw.rstrip()
        if line.startswith("## "):
            in_section = line[3:].strip() == section
            in_table = False
            continue
        if not in_section:
            continue
        if not line.startswith("|"):
            in_table = False
            continue
        cells = split_cells(line)
        if tuple(cells) in headers:
            in_table, current = True, tuple(cells)
            continue
        if in_table and not is_separator(line):
            out.append((i, cells, current))
    return out


def parse_rows(lines: list[str], file: str, malformed: list[str]) -> list[Row]:
    rows = []
    for index, cells, header in table_rows(lines, "Nodes", NODE_HEADER):
        if len(cells) != len(NODE_HEADER) or not ID_RE.match(cells[0]):
            malformed.append(f"{file}: malformed node row: {normal(cells)}")
            continue
        depends = [] if cells[2] in (NONE, "") else [d.strip() for d in cells[2].split(",")]
        capability = TIER_CAPABILITY.get(cells[4], cells[4]) if header == TIER_HEADER else cells[4]
        rows.append(Row(cells[0], cells[1], depends, cells[3], capability, cells[5], normal(cells), file, index))
    return rows


def ledger_rows(data: object, malformed: list[str]) -> list[Row]:
    """Rows from a custom ledger's normalized JSON export."""
    if not isinstance(data, list):
        malformed.append("rows: the export must be a JSON list of node objects")
        return []
    rows = []
    for n, item in enumerate(data, 1):
        if not isinstance(item, dict):
            malformed.append(f"row {n}: not an object")
            continue
        key = "tier" if "capability" not in item and "tier" in item else "capability"
        missing = [k for k in ("id", "depends", "state", key) if k not in item]
        if missing:
            malformed.append(f"row {n}: missing {', '.join(missing)}")
            continue
        node_id = str(item["id"])
        if not LEDGER_ID_RE.match(node_id) or not isinstance(item["depends"], list):
            malformed.append(f"row {n}: id {node_id!r} or depends is malformed")
            continue
        depends = [str(d) for d in item["depends"]]
        node, refs = str(item.get("node", "")), str(item.get("refs", ""))
        value = str(item[key])
        capability = TIER_CAPABILITY.get(value, value) if key == "tier" else value
        line = normal([node_id, node, ", ".join(depends) or NONE, str(item["state"]), value, refs])
        rows.append(Row(node_id, node, depends, str(item["state"]), capability, refs, line, "ledger"))
    return rows


def log_entries(lines: list[str]) -> list[tuple[int, str, str]]:
    return [(i, c[0], c[1]) for i, c in section_tables(lines, "Log", LOG_HEADER) if len(c) == 2]


def load(path: Path | str, docs: dict[str, list[str]] | None = None, rows: object = None) -> Graph:
    """Parse the graph at `path`. `docs` (file name -> raw lines) overrides what is
    on disk. `rows` is a custom ledger's JSON export; it replaces the node table."""
    path = Path(path)
    docs = dict(docs or {})
    newlines: dict[str, str] = {}
    ext = EXT if rows is None else None
    for name in (GRAPH, HISTORY, DECISIONS) + (tuple(ext.FILES) if ext else ()):
        doc = read_doc(path if name == GRAPH else path.parent / name)
        if doc is not None:
            newlines[name] = doc[1]
            docs.setdefault(name, doc[0])
    graph_lines = docs.get(GRAPH, [])
    settings = {}
    for raw in graph_lines:
        line = raw.rstrip()
        if line.startswith("## "):
            break
        match = SETTING_RE.match(line)
        if match:
            settings[match.group(1)] = match.group(2).strip()
    malformed: list[str] = []
    graph = Graph(
        path=path,
        docs=docs,
        newlines=newlines,
        settings=settings,
        rows=parse_rows(graph_lines, GRAPH, malformed) if rows is None else ledger_rows(rows, malformed),
        history=parse_rows(docs.get(HISTORY, []), HISTORY, malformed) if rows is None else [],
        log=[(d, e) for _, d, e in log_entries(graph_lines)],
        malformed=malformed,
        ledger=rows is not None,
        missing=GRAPH not in docs,
    )
    if ext:
        graph.extra = ext.extra_rows(graph, sys.modules[__name__])
    return graph


def decision_table(lines: list[str]) -> tuple[int | None, list[tuple[int, list[str]]]]:
    """(the line index of the ledger's table header, (line index, cells) of each
    row under it). The header index is None when the table is absent."""
    head = next((i for i, raw in enumerate(lines)
                 if raw.lstrip().startswith("|") and tuple(split_cells(raw.rstrip())) == DECISION_HEADER), None)
    rows: list[tuple[int, list[str]]] = []
    if head is not None:
        for i in range(head + 1, len(lines)):
            line = lines[i].rstrip()
            if not line.lstrip().startswith("|"):
                break
            if not is_separator(line):
                rows.append((i, split_cells(line)))
    return head, rows


def decisions(graph: Graph) -> list[Decision]:
    """The well-formed rows of decisions.md; none when the file is absent."""
    _, rows = decision_table(graph.docs.get(DECISIONS, []))
    return [Decision(*cells, index=i) for i, cells in rows if len(cells) == len(DECISION_HEADER)]


def decision_defects(graph: Graph) -> list[str]:
    """One line per defect of decisions.md. A graph without the file is valid."""
    if DECISIONS not in graph.docs:
        return []
    head, rows = decision_table(graph.docs[DECISIONS])
    if head is None:
        return [f"{DECISIONS}: no table with the header {normal(list(DECISION_HEADER))}"]
    out = []
    ids = {cells[0] for _, cells in rows if len(cells) == len(DECISION_HEADER)}
    seen: set[str] = set()
    for _, cells in rows:
        if len(cells) != len(DECISION_HEADER):
            out.append(f"{DECISIONS}: malformed row: {normal(cells)}")
            continue
        row_id, _, _, by, _, state = cells
        if not DECISION_ID_RE.match(row_id):
            out.append(f"{DECISIONS}: id {row_id} is not of the form D<n>")
        elif row_id in seen:
            out.append(f"{DECISIONS}: duplicate id {row_id}")
        seen.add(row_id)
        if by not in DECISION_BY:
            out.append(f"{DECISIONS}: {row_id}: By {by} is not operator or author")
        match = DECISION_STATE_RE.match(state)
        if not match:
            out.append(f"{DECISIONS}: {row_id}: State {state} is not proposed, open, "
                       'approved YYYY-MM-DD "<operator\'s words>" or replaced by D<n>')
        elif match.group(1) and match.group(1) not in ids:
            out.append(f"{DECISIONS}: {row_id}: replaced by {match.group(1)} names no row")
    return out


def ext_for(graph: Graph):
    """The full machinery for this graph: none for a custom ledger."""
    return None if graph.ledger else EXT


def contract(graph: Graph, node_id: str) -> dict[str, str] | None:
    lines = read_lines(graph.root / "nodes" / f"{node_id}.md")
    if lines is None:
        return None
    fields = {}
    for line in lines:
        match = SETTING_RE.match(line)
        if match and match.group(1) in ALL_CONTRACT_FIELDS:
            fields[match.group(1)] = match.group(2).strip()
    return fields


def ticked(value: str) -> list[str]:
    return [] if value in (NONE, "") else TICKED_RE.findall(value)


def item_name(text: str) -> str:
    """The name a Produces or Consumes item declares: the identifier, with its path
    (`config::load`, `Config.load`), before `(`; a leading keyword (`fn load(`) is
    dropped. Without `(`, the leading qualified identifier (`MAX: usize` → MAX)."""
    text = text.strip()
    if "(" in text:
        head = text.split("(", 1)[0].strip()
        head = re.sub(r"<[^<>]*>$", "", head).strip()
        return head.split()[-1] if head.split() else head
    match = QUALIFIED_RE.match(text)
    return match.group(0) if match else text


def names_match(consumed: str, produced: str) -> bool:
    """A consumed name matches a produced name exactly, or names its last segment."""
    return consumed == produced or produced.endswith("::" + consumed) or produced.endswith("." + consumed)


def consumed_items(value: str) -> tuple[list[tuple[str, str]], list[str]]:
    """(name, producer id) for each `name` (ID) item, and the items without an id."""
    found, orphans = [], []
    for match in TICKED_RE.finditer(value):
        producer = PRODUCER_RE.match(value, match.end())
        if producer:
            found.append((item_name(match.group(1)), producer.group(1)))
        else:
            orphans.append(match.group(1))
    return found, orphans


def ancestors(graph: Graph) -> dict[str, set[str]]:
    deps = {r.id: set(r.depends) for r in graph.all_rows()}
    out: dict[str, set[str]] = {}
    for start in deps:
        seen: set[str] = set()
        stack = list(deps[start])
        while stack:
            dep = stack.pop()
            if dep == start or dep in seen:
                continue
            seen.add(dep)
            stack.extend(deps.get(dep, ()))
        out[start] = seen
    return out


def find_cycles(graph: Graph) -> list[list[str]]:
    deps = {r.id: list(r.depends) for r in graph.all_rows()}
    color: dict[str, int] = {}
    cycles: list[list[str]] = []

    def visit(node: str, stack: list[str]) -> None:
        color[node] = 1
        stack.append(node)
        for dep in deps.get(node, []):
            if dep not in deps:
                continue
            if color.get(dep) == 1:
                cycles.append(stack[stack.index(dep):] + [dep])
            elif dep not in color:
                visit(dep, stack)
        stack.pop()
        color[node] = 2

    for node in deps:
        if node not in color:
            visit(node, [])
    return cycles


def conflict_markers(graph: Graph) -> list[str]:
    """The first conflict marker in each graph file, node file and (full) inbox file."""
    sources: list[tuple[str, list[str]]] = list(graph.docs.items())
    for path in sorted((graph.root / "nodes").glob("*.md")):
        sources.append((f"nodes/{path.name}", read_lines(path) or []))
    if ext_for(graph):
        for label, path in EXT.marker_files(graph):
            sources.append((label, read_lines(path) or []))
    out = []
    for name, lines in sources:
        for i, line in enumerate(lines, 1):
            if CONFLICT_RE.match(line.rstrip()):
                out.append(f"{name}:{i}: conflict marker; resolve the merge first")
                break
    return out


def contract_rows(graph: Graph) -> list[Row]:
    """The open rows that must carry a contract."""
    rows = [r for r in graph.rows if not r.closed]
    if ext_for(graph):
        rows += EXT.contract_rows(graph, sys.modules[__name__])
    return rows


def check(graph: Graph) -> list[str]:
    """Every defect in the graph, one line each. An empty list means it passes."""
    if graph.missing:
        return [f"{graph.path}: not found"]
    markers = conflict_markers(graph)
    if markers:
        return markers
    defects = list(graph.malformed)
    if not graph.ledger and find_table(graph.docs[GRAPH], "Nodes", NODE_HEADER) is None:
        defects.append("graph.md: no node table; `## Nodes` must hold a table with the header " + normal(list(NODE_HEADER)))
    for name in (HISTORY,) + (tuple(EXT.FILES) if ext_for(graph) else ()):
        if name in graph.docs and find_table(graph.docs[name], "Nodes", NODE_HEADER) is None:
            defects.append(f"{name}: no node table under `## Nodes`")
    value = graph.run().get("parallel")
    if value is not None and value != "off" and not (value.isdigit() and int(value) >= 1):
        defects.append(f"Run: parallel={value} is not a whole number or off")

    rows = graph.all_rows()
    ids = {r.id for r in rows}
    seen: set[str] = set()
    for r in rows:
        if r.id in seen:
            defects.append(f"duplicate id {r.id} ({r.file})")
        seen.add(r.id)
        if r.state.startswith("BLOCKED("):
            defects.append(f"{r.id}: state {r.state} is not a state: a node is never blocked. Hand-edit the row: "
                           "State IN-PROGRESS when its Refs hold a `wt`, else TODO. Set its open BLOCKED row in "
                           "decisions.md to `replaced by D<n>` (a new decision row). Then continue the node "
                           "through triage (brief <id> --kind triage)")
        elif not STATE_RE.match(r.state):
            defects.append(f"{r.id}: state {r.state} is not TODO, PLANNED, IN-PROGRESS, DONE or DROPPED(evidence)")
        if r.capability not in CAPABILITIES and not (
                r.capability == NONE and (r.closed or (ext_for(graph) and EXT.model_optional(r)))):
            defects.append(f"{r.id}: capability {r.capability} is not lookup, mechanical, implementation or judgment")
        if len(r.line) > ROW_CAP and not graph.ledger:
            defects.append(f"{r.id}: row exceeds {ROW_CAP} characters ({len(r.line)}); move detail to nodes/{r.id}.md")
        for dep in r.depends:
            if dep not in ids:
                defects.append(f"{r.id} depends on unknown node {dep}")
    for r in graph.history:
        if not r.closed:
            defects.append(f"history: {r.id} is {r.state}; history holds only DONE or DROPPED")
    for cycle in find_cycles(graph):
        defects.append("cycle: " + " → ".join(cycle))

    anc = ancestors(graph)
    contracts: dict[str, dict[str, str]] = {}
    for r in contract_rows(graph):
        fields = contract(graph, r.id)
        if fields is None:
            defects.append(f"{r.id}: no contract file nodes/{r.id}.md")
            continue
        contracts[r.id] = fields
        for name in CONTRACT_FIELDS:
            if not fields.get(name):
                defects.append(f"{r.id}: contract missing {name}")
        acceptance = fields.get("Acceptance", "")
        if acceptance and not (TICKED_RE.search(acceptance) and "→" in acceptance):
            defects.append(f"{r.id}: Acceptance needs a `command` and → expected output")
        consumes = fields.get("Consumes", NONE)
        items, orphans = consumed_items(consumes)
        if consumes not in (NONE, "") and not items and not orphans:
            defects.append(f"{r.id}: Consumes lists `name` (ID) items, or —")
        for text in orphans:
            defects.append(f"{r.id}: Consumes item `{text}` names no producer (ID)")
        for name, producer in items:
            if producer not in anc.get(r.id, set()):
                defects.append(f"{r.id} consumes from {producer} but does not depend on it")
                continue
            producer_fields = contracts.get(producer) or contract(graph, producer)
            if producer_fields is None:
                defects.append(f"{r.id} consumes {name} from {producer}, which has no contract file")
            elif not any(names_match(name, item_name(p)) for p in ticked(producer_fields.get("Produces", NONE))):
                defects.append(f"{r.id} consumes {name} from {producer}, which does not produce it")

    open_ids = list(contracts)
    for i, a in enumerate(open_ids):
        for b in open_ids[i + 1:]:
            if a in anc.get(b, set()) or b in anc.get(a, set()):
                continue
            shared = overlapping(set(ticked(contracts[a].get("Files", NONE))), set(ticked(contracts[b].get("Files", NONE))))
            for path in shared:
                defects.append(f"{a} and {b} both change {path} but neither depends on the other")

    closed = sum(1 for r in graph.rows if r.closed)
    if closed > CLOSED_CAP and not graph.ledger:
        defects.append(f"graph.md: {closed} closed rows; cap is {CLOSED_CAP} (run archive)")
    for date, event in graph.log:
        if len(normal([date, event])) > LOG_ENTRY_CAP:
            defects.append(f"Log entry {date} exceeds {LOG_ENTRY_CAP} characters")
    for date in old_log_dates(graph):
        defects.append(f"Log entry {date} is older than {LOG_WINDOW_DAYS} days before the newest entry (run archive)")
    defects += decision_defects(graph)
    if ext_for(graph):
        defects += EXT.extra_checks(graph, sys.modules[__name__])
    run = load_run()
    if run:
        defects += run.citation_defects(graph)
    return defects


def old_log_dates(graph: Graph) -> list[str]:
    dates = [d for d, _ in graph.log if DATE_RE.match(d)]
    if not dates:
        return []
    newest = max(dt.date.fromisoformat(d) for d in dates)
    cutoff = newest - dt.timedelta(days=LOG_WINDOW_DAYS)
    return [d for d in dates if dt.date.fromisoformat(d) < cutoff]


def overlapping(a: set[str], b: set[str]) -> list[str]:
    """Paths two Files lists both change. Equal entries overlap; an entry
    ending in `/` names a directory and overlaps every entry under it. Each
    overlap is reported by its more specific path."""
    out = set()
    for x in a:
        for y in b:
            if x == y or (x.endswith("/") and y.startswith(x)):
                out.add(y)
            elif y.endswith("/") and x.startswith(y):
                out.add(x)
    return sorted(out)


def files_of(graph: Graph, node_id: str) -> set[str]:
    fields = contract(graph, node_id)
    return set(ticked(fields.get("Files", NONE))) if fields else set()


def ready_set(graph: Graph) -> list[str]:
    """Every node in graph.md in state TODO or PLANNED whose dependencies are all DONE."""
    done = {r.id for r in graph.all_rows() if r.state == "DONE"}
    skip = EXT.skip_ids(graph, sys.modules[__name__]) if ext_for(graph) else set()
    return [r.id for r in graph.rows
            if r.state in ("TODO", "PLANNED") and r.id not in skip and set(r.depends) <= done]


def schedule(graph: Graph) -> list[tuple[str, str]]:
    """The nodes to run now: IN-PROGRESS nodes, then ready nodes in table order,
    up to the parallel setting, skipping a node whose Files overlap a node
    already in the schedule."""
    out = [(r.id, "IN-PROGRESS") for r in graph.rows if r.state == "IN-PROGRESS"]
    used: set[str] = set()
    for node_id, _ in out:
        used |= files_of(graph, node_id)
    for node_id in ready_set(graph):
        if len(out) >= graph.parallel():
            break
        files = files_of(graph, node_id)
        if overlapping(files, used):
            continue
        out.append((node_id, "ready"))
        used |= files
    return out


def stuck(graph: Graph) -> list[str]:
    """Open nodes that can never become ready: nodes that depend on a DROPPED node."""
    states = {r.id: r.state for r in graph.all_rows()}
    out = []
    for r in graph.rows + graph.extra:
        if r.closed:
            continue
        for dep in r.depends:
            state = states.get(dep, "")
            if state.startswith("DROPPED("):
                out.append(f"{r.id} (depends on {state.split('(')[0]} {dep})")
                break
    return out


def status(graph: Graph) -> str:
    def counts(rows: list[Row]) -> str:
        tally = {"TODO": 0, "PLANNED": 0, "IN-PROGRESS": 0, "DONE": 0, "DROPPED": 0}
        for r in rows:
            key = r.state.split("(")[0]
            tally[key] = tally.get(key, 0) + 1
        names = ("TODO", *(("PLANNED",) if tally["PLANNED"] else ()), "IN-PROGRESS", "DONE", "DROPPED")
        return " · ".join(f"{n} {tally[n]}" for n in names)

    ready = ready_set(graph)
    planned = [f"{i}" for i, _ in schedule(graph)]
    lines = [
        f"graph: {counts(graph.rows)}",
        f"ready: {', '.join(ready) if ready else NONE}",
        f"schedule: {', '.join(planned) if planned else NONE}",
        f"stuck: {', '.join(stuck(graph)) or NONE}",
        f"history: {len(graph.history)}",
    ]
    if ext_for(graph):
        lines += EXT.extra_status(graph, sys.modules[__name__])
    return "\n".join(lines)


def table_skeleton(section: str, header: tuple[str, ...]) -> list[str]:
    sep = "|" + "|".join("-" * (len(c) + 2) for c in header) + "|"
    return [f"## {section}", "", normal(list(header)), sep]


def insert_table_lines(lines: list[str], section: str, header: tuple[str, ...], new: list[str]) -> None:
    """Append `new` after the last row of the `header` table under `## section`;
    add the section and the table at the end of the file when they are absent."""
    if not new:
        return
    head = find_table(lines, section, header)
    if head is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(table_skeleton(section, header))
        head = len(lines) - 2
    end = head + 1
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    lines[end:end] = new


def history_skeleton(graph: Graph) -> list[str]:
    title = next((line[2:].strip() for line in graph.docs.get(GRAPH, []) if line.startswith("# ")), "Work Graph")
    return ([f"# {title} — History", "",
             "Closed node rows and Log entries moved from graph.md, verbatim. Append-only.", ""]
            + table_skeleton("Nodes", node_header(graph.docs.get(GRAPH, []))) + [""] + table_skeleton("Log", LOG_HEADER))


def write_docs(graph: Graph, docs: dict[str, list[str]]) -> None:
    for name, lines in docs.items():
        if graph.docs.get(name) != lines:
            target = graph.path if name == GRAPH else graph.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            newline = graph.newlines.get(name, graph.newlines.get(GRAPH, "\n"))
            target.write_bytes((newline.join(lines) + newline).encode("utf-8"))


def trim(graph: Graph, docs: dict[str, list[str]]) -> list[str]:
    """Move closed rows of graph.md beyond the cap (oldest first, unless a ledger
    holds the rows) and Log entries beyond the window to history.md, verbatim,
    except that a Tier row moved into a Capability table takes the mapped value."""
    lines = docs[GRAPH]
    closed = [] if graph.ledger else [r for r in graph.rows if r.closed]
    excess = closed[: max(0, len(closed) - CLOSED_CAP)]
    old = set(old_log_dates(graph))
    old_log = [(i, d) for i, d, _ in log_entries(lines) if d in old]
    if not excess and not old_log:
        return []
    history = docs.setdefault(HISTORY, history_skeleton(graph))
    moved = [lines[r.index] for r in excess]
    if node_header(lines) == TIER_HEADER and node_header(history) == NODE_HEADER:
        # A Capability destination takes each Tier value in its own vocabulary.
        moved = [normal([TIER_CAPABILITY.get(c, c) if k == 4 else c for k, c in enumerate(split_cells(line))])
                 for line in moved]
    insert_table_lines(history, "Nodes", node_header(lines), moved)
    insert_table_lines(history, "Log", LOG_HEADER, [lines[i] for i, _ in old_log])
    for i in sorted([r.index for r in excess] + [i for i, _ in old_log], reverse=True):
        del lines[i]
    return [f"{r.id} {r.state} → history.md" for r in excess] + [f"Log {d} → history.md" for _, d in old_log]


def archive(graph: Graph, dry_run: bool = False) -> list[str]:
    """Move closed rows beyond the cap and Log entries beyond the window from
    graph.md to history.md, verbatim; with the full machinery, close members,
    ingest findings, create heads, and refill from the backlog. Returns one line
    per move. A second run moves nothing."""
    docs = {name: list(lines) for name, lines in graph.docs.items()}
    moves: list[str] = []
    core = sys.modules[__name__]
    ext = ext_for(graph)
    if ext:
        moves += ext.pre_archive(graph, docs, core)
    current = load(graph.path, docs) if not graph.ledger else graph
    moves += trim(current, docs)
    if ext:
        moves += ext.post_archive(load(graph.path, docs), docs, core)
    if not dry_run and moves:
        write_docs(graph, docs)
    return moves


def open_backlog_lines(path: Path) -> list[str]:
    """The open lines of backlog.md: list items that are not struck through (~~text~~)
    and not checked ([x])."""
    lines = read_lines(path) or []
    items = [m.group(1).strip() for m in map(BACKLOG_ITEM_RE.match, lines) if m]
    return [i for i in items if not (i.startswith("~~") and i.endswith("~~")) and not i.lower().startswith("[x]")]


def backlog_line(graph: Graph, row: Row) -> str:
    """One open backlog line for an unfinished node: its id, title, state and
    dependencies, and the contract fields of its node file (the file is deleted)."""
    head = f"- {row.id} {row.node} (state: {row.state}; depends: {', '.join(row.depends) or NONE})."
    fields = contract(graph, row.id) or {}
    return " ".join([head] + [f"{k}: {fields[k]}." for k in ALL_CONTRACT_FIELDS if k in fields])


def row_size(row: Row) -> int | None:
    """Read a neutral size tag, or the legacy size tag, from Node or Refs."""
    match = (SIZE_RE.search(row.node) or SIZE_RE.search(row.refs)
             or LEGACY_SIZE_RE.search(row.node) or LEGACY_SIZE_RE.search(row.refs))
    return int(match.group(1)) if match else None


def size_symbol() -> str | None:
    """Get an optional display symbol without requiring zygo."""
    def symbol(raw: str) -> str | None:
        try:
            value = json.loads(raw)
            result = value.get("symbol") if isinstance(value, dict) else None
            return result.strip() if isinstance(result, str) and result.strip() else None
        except (ValueError, TypeError):
            return None

    session = os.environ.get("ZYGO_SESSION_DIR")
    if session:
        try:
            result = symbol((Path(session) / "work-size.json").read_text(encoding="utf-8"))
            if result:
                return result
        except (OSError, UnicodeError):
            pass
    try:
        result = subprocess.run(["zygo", "work-size", "--json"], capture_output=True,
                                text=True, timeout=2, check=True)
        return symbol(result.stdout)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def ledger_summary(graph: Graph, unfinished: list[Row], decision_lines: list[str] | None, backlog_before: int) -> list[str]:
    """Report node sizes, decision states, and backlog counts."""
    display = size_symbol()

    def group(name: str, rows: list[Row]) -> str:
        sizes = [n for n in map(row_size, rows) if n is not None]
        unit = f" {display}" if display else ""
        return f"{name} {len(rows)}" + (f" ({sum(sizes)}{unit})" if sizes else "")

    rows = graph.all_rows()
    nodes = [("DONE", [r for r in rows if r.state == "DONE"]),
             ("DROPPED", [r for r in rows if r.state.startswith("DROPPED(")]),
             ("carried to backlog", unfinished)]
    tally = {"approved": 0, "proposed": 0, "open": 0, "replaced": 0}
    other = 0
    for _, cells in decision_table(decision_lines)[1] if decision_lines is not None else []:
        kind = cells[-1].split(" ", 1)[0]
        if kind in tally:
            tally[kind] += 1
        else:
            other += 1
    if other:
        tally["other"] = other
    decisions_text = " · ".join(f"{k} {v}" for k, v in tally.items()) if decision_lines is not None else "none"
    return ["ledger: nodes " + " · ".join(group(n, r) for n, r in nodes),
            f"ledger: decisions {decisions_text}",
            f"ledger: backlog open lines before {backlog_before} · after {backlog_before + len(unfinished)}"]


def product_backlog(graph: Graph, run) -> Path | None:
    """The product backlog that `close` hands open lines to, or None. The `backlog` key of
    docs/agents/profile.md names it (relative to the repository top; `none`, `-`, `—` or empty
    turns the handoff off); without the key, the backlog.md beside the program directory, when
    it exists. None too without a git work tree, or when it is the program's own backlog.md."""
    try:
        top = repo_root(graph.root)
    except ValueError:
        return None
    lines = read_lines(top / run.PROFILE_FILE) or []
    keys = {m.group(1): m.group(3).strip() for m in map(run.PROFILE_RE.match, lines) if m}
    if "backlog" in keys:
        if keys["backlog"].lower().strip() in ("none", "—", "-", ""):
            return None
        path = top / keys["backlog"]
    else:
        path = graph.root.parent / BACKLOG
        if not path.is_file():
            return None
    return None if path.resolve() == (graph.root / BACKLOG).resolve() else path


def hand_off(source: Path, product: Path, program: str, dry_run: bool,
             pending: list[str] | None = None) -> tuple[list[str], int, int]:
    """Move the open lines of `source`, and the `pending` lines a dry run would carry into it,
    to the end of `product` under `## <program> — <date>` (local date), skipping a line that is
    already open there. Returns the report lines (moved, skipped, and the closed lines that go
    away with `source`), the number moved and the number skipped."""
    open_here = open_backlog_lines(source)
    wanted = open_here + (pending or [])
    if not wanted:
        return [], 0, 0
    items = [m for m in map(BACKLOG_ITEM_RE.match, read_lines(source) or []) if m]
    present = set(open_backlog_lines(product))
    kept: list[str] = []
    for text in wanted:
        if text not in present and text not in kept:
            kept.append(text)
    skipped = len(wanted) - len(kept)
    if kept and not dry_run:
        old = read_lines(product)
        body = old if old is not None else ["# Backlog", ""]
        while body and not body[-1].strip():
            body.pop()
        heading = f"## {program} — {dt.date.today().isoformat()}"
        last = next((ln for ln in reversed(body) if ln.startswith("#")), None)
        body += [] if last == heading else ["", heading]
        product.parent.mkdir(parents=True, exist_ok=True)
        product.write_text("\n".join(body + [f"- {t}" for t in kept]) + "\n", encoding="utf-8")
    out = [f"{'would move' if dry_run else 'moved'} {len(kept)} open lines to {product}"]
    if skipped:
        out.append(f"skipped {skipped} lines already in {product}")
    if closed := len(items) - len(open_here):
        out.append(f"{'would drop' if dry_run else 'dropped'} {closed} closed lines with {source}")
    return out, len(kept), skipped


def close(graph: Graph, dry_run: bool = False, approval: str | None = None) -> list[str]:
    """Close the program: carry each node that is not DONE or DROPPED to backlog.md
    as an open line, record the closeout in decisions.md, move the open lines of
    backlog.md to the product backlog (see product_backlog) when there is one, then
    delete graph.md, history.md and nodes/, and backlog.md when it has no open line.
    decisions.md, design.md and every other file stay. Returns one line per change."""
    run = load_run()
    if run is None:
        raise ValueError("close needs work_graph_run.py beside work_graph.py")
    root = graph.root
    unfinished = [r for r in graph.all_rows() if not r.closed]
    before = len(open_backlog_lines(root / BACKLOG))
    lines = run.ledger_lines(graph) if unfinished else graph.docs.get(DECISIONS)
    out: list[str] = []
    added: list[str] = []
    if unfinished:
        added = [backlog_line(graph, r) for r in unfinished]
        out += [f"{'would add' if dry_run else 'added'} {r.id} {r.state} to {root / BACKLOG}" for r in unfinished]
        ids = ", ".join(r.id for r in unfinished)
        text = f"Closeout of the program: {ids} not finished; carried to {BACKLOG}, graph files deleted"
        if approval is None:
            new_id = run.add_decision(
                lines, f"{text}. Rule: graph-format.md, life cycle (unfinished rows go to the backlog at closeout)",
                "author", "the delivery closes the program; no operator words were given", "proposed")
        else:
            new_id = run.add_decision(lines, text, "operator", "the operator authorized the delivery",
                                      run.approved_state(approval))
        out.append(f"{'would add' if dry_run else 'added'} {new_id} to {root / DECISIONS}")
        if not dry_run:
            write_docs(graph, {DECISIONS: lines})
            old = read_lines(root / BACKLOG)
            body = old if old is not None else ["# Backlog", ""]
            while body and not body[-1].strip():
                body.pop()
            (root / BACKLOG).write_text("\n".join(body + [""] * (old is None) + added) + "\n", encoding="utf-8")
    pending = [m.group(1).strip() for m in map(BACKLOG_ITEM_RE.match, added) if m] if dry_run else []
    product = product_backlog(graph, run)
    handed_off = product is not None and bool(open_backlog_lines(root / BACKLOG) or pending)
    summary = ledger_summary(graph, unfinished, lines, before)
    if handed_off:
        moved, n, skipped = hand_off(root / BACKLOG, product, root.name, dry_run, pending)
        summary.append(f"ledger: product backlog {product} · moved {n} · skipped {skipped}")
        out += moved
    out = summary + out
    targets = [root / GRAPH, root / HISTORY, root / NODES]
    open_after = 0 if handed_off else len(open_backlog_lines(root / BACKLOG)) + (len(unfinished) if dry_run else 0)
    if (root / BACKLOG).is_file() and not open_after:
        targets.append(root / BACKLOG)
    found = [t for t in targets if t.exists()]
    if not dry_run:
        for target in found:
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
    return out + [f"{'would delete' if dry_run else 'deleted'} {t}" for t in found]


def repo_root(start: Path) -> Path:
    """The top of the git work tree that holds `start`."""
    done = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if done.returncode != 0:
        raise ValueError(f"{start}: not in a git work tree; name the repository with --repo")
    return Path(done.stdout.strip())


def program_references(program: Path, name: str) -> str | None:
    """The first file of `program` that names `<name>/graph.md`, `<name>/history.md` or
    `<name>/nodes/`, or None."""
    pattern = re.compile(r"(?<![A-Za-z0-9._-])" + re.escape(name) + r"/(?:graph\.md|history\.md|nodes/)")
    for path in sorted(p for p in program.rglob("*") if p.is_file()):
        try:
            if pattern.search(path.read_text(encoding="utf-8")):
                return str(path)
        except (UnicodeDecodeError, OSError):
            continue
    return None


def sweep(graph: Graph, repo: Path, dry_run: bool = False, approval: str | None = None) -> list[str]:
    """Close every other program of the repository (`docs/*/<program>/graph.md` or
    siblings of `graph.root` with the work-graph marker) whose nodes are all DONE or
    DROPPED. A program that an open program's files reference stays, and the line
    names the reference. A program that cannot be read stays, and the line says why.
    Returns one line per change, each prefixed with the program's name."""
    candidates: dict[Path, Path] = {}
    for pattern_root, pattern in ((repo, "docs/*/*/graph.md"), (graph.root.parent, "*/graph.md")):
        if pattern_root.is_dir():
            for path in pattern_root.glob(pattern):
                candidates.setdefault(path.resolve(), path)
    found = []
    for resolved, path in sorted(candidates.items()):
        if resolved.parent != graph.root.resolve() and MARKER in path.read_text(encoding="utf-8", errors="replace"):
            found.append(load(path))
    broken = {g.root: (conflict_markers(g) or g.malformed) for g in found}
    open_programs = [g for g in found if not broken[g.root] and any(not r.closed for r in g.all_rows())]
    out: list[str] = []
    for other in found:
        name = other.root.name
        if broken[other.root]:
            out += [f"{name}: kept, {line}" for line in broken[other.root]]
        elif other in open_programs:
            continue
        elif ref := next(filter(None, (program_references(o.root, name) for o in open_programs)), None):
            out.append(f"{name}: kept, referenced by {ref}")
        else:
            out += [f"{name}: {line}" for line in close(other, dry_run, approval)]
    return out


def build_parser() -> argparse.ArgumentParser:
    """The parser of the graph commands. The run commands have their own (work_graph_run.py)."""
    run = load_run()
    parser = argparse.ArgumentParser(prog="work_graph.py", description=__doc__.splitlines()[0],
                                     epilog=USAGE + ("\n" + run.USAGE if run else ""),
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["check", "ready", "status", "archive", "close"])
    parser.add_argument("graph", type=Path, help="the path of graph.md")
    parser.add_argument("--rows", help="a custom ledger's JSON export (file, or - for stdin)")
    parser.add_argument("--dry-run", action="store_true", help="archive, close: report the moves, change nothing")
    parser.add_argument("--sweep", action="store_true",
                        help="close: also close each other program of the repository whose nodes are all closed")
    parser.add_argument("--approval", metavar="WORDS",
                        help="close: the operator's own words; the closeout row is approved in them (else proposed)")
    parser.add_argument("--repo", type=Path, help="close --sweep: the repository (default: the git top level)")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    run = load_run()
    if run and argv and argv[0] in run.COMMANDS:
        return run.main(argv)
    args = build_parser().parse_args(argv)
    rows = None
    if args.rows is not None:
        text = sys.stdin.read() if args.rows == "-" else Path(args.rows).read_text(encoding="utf-8")
        try:
            rows = json.loads(text)
        except json.JSONDecodeError as err:
            print(f"rows: not valid JSON ({err})")
            return 1
    if args.command == "check" and args.graph.name == DECISIONS:
        doc = read_doc(args.graph)
        if doc is None:
            print(f"{args.graph}: not found")
            return 1
        standalone = Graph(path=args.graph.parent / GRAPH, docs={DECISIONS: doc[0]}, newlines={DECISIONS: doc[1]},
                           settings={}, rows=[], history=[], log=[], missing=True)
        markers = [f"{DECISIONS}:{i}: conflict marker; resolve the merge first"
                   for i, line in enumerate(doc[0], 1) if CONFLICT_RE.match(line.rstrip())][:1]
        defects = markers or decision_defects(standalone)
        for defect in defects:
            print(defect)
        if not defects:
            print(f"{args.graph}: ok")
        return 1 if defects else 0
    graph = load(args.graph, rows=rows)
    if args.command != "close" and (args.sweep or args.approval is not None):
        print("--sweep and --approval belong to close")
        return 1
    if args.approval is not None and not args.approval.strip():
        print("--approval needs the operator's words")
        return 1
    if args.command in ("archive", "close"):
        closed_already = args.command == "close" and graph.missing
        refusals = [] if closed_already else ([f"{graph.path}: not found"] if graph.missing else []) \
            or conflict_markers(graph) or graph.malformed
        if refusals:
            for line in refusals:
                print(line)
            return 1
        errors = (ValueError, run.Refusal) if run else (ValueError,)
        try:
            moves = [f"{graph.path}: already closed"] if closed_already else \
                close(graph, args.dry_run, args.approval) if args.command == "close" else archive(graph, dry_run=args.dry_run)
            if args.sweep:
                moves += sweep(graph, args.repo or repo_root(graph.root), args.dry_run, args.approval)
        except errors as err:
            print(err)
            return 1
        for move in moves:
            print(move)
        return 0
    defects = check(graph)
    if args.command == "check" or defects:
        for defect in defects:
            print(defect)
        if not defects:
            print(f"{args.graph}: ok")
        return 1 if defects else 0
    if args.command == "ready":
        for node_id, kind in schedule(graph):
            print(f"{node_id} {kind}")
    else:
        print(status(graph))
    return 0


def load_full():
    """Load the adjacent extension first, then the installed plugin extension."""
    script = Path(__file__).resolve()
    paths = (script.parent / "work_graph_full.py",
             script.parent.parent.parent.parent / "extensions" / "work_graph_full.py")
    path = next((candidate for candidate in paths if candidate.is_file()), None)
    if path is None:
        return None
    spec = importlib.util.spec_from_file_location("work_graph_full", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["work_graph_full"] = module
    spec.loader.exec_module(module)
    return module


def load_run():
    """work_graph_run.py from this file's directory: the run commands (start, keep,
    log, decide, approve, brief, report) and the citation check. None when it is absent."""
    if "work_graph_run" in sys.modules:
        return sys.modules["work_graph_run"]
    path = Path(__file__).resolve().parent / "work_graph_run.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("work_graph_run", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["work_graph_run"] = module
    spec.loader.exec_module(module)
    return module


EXT = load_full()


if __name__ == "__main__":
    sys.exit(main())
