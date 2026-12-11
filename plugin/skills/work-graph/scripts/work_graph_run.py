#!/usr/bin/env python3
"""Run the nodes of a work graph: the node state machine, the decisions ledger, briefs and the report.

Bundled with the work-graph companion, beside work_graph.py, which dispatches
these commands here. Standard library only. Git through subprocess. This file
is the same in every repo that ships the skill.

    work_graph.py start   <graph.md> <id> [--resume]
    work_graph.py keep    <graph.md> <id>
    work_graph.py drop    <graph.md> <id> --reason "<evidence>"
    work_graph.py log     <graph.md> "<entry>"
    work_graph.py decide  <graph.md|decisions.md> "<decision>" --by operator|author --reason "<text>"
                                     [--open] [--replaces D<n>] [--words "<operator's words>"]
    work_graph.py approve <graph.md|decisions.md> <ids...|all> --words "<operator's words>"
    work_graph.py brief   <graph.md> <id> --kind implement
    work_graph.py brief   <graph.md> <id> --kind triage
    work_graph.py brief   <graph.md> --kind review
    work_graph.py report  <graph.md>

Every command checks the graph first and refuses an invalid graph. Every
command takes --dry-run: it prints the actions and changes nothing. A command
that commits checks its result first: when `check` refuses the result, it
writes nothing and commits nothing. When the commit fails, the files are put
back as they were and unstaged, and no attempt is counted.

The work branch is the current branch of the checkout that holds the graph.
A node runs in its own git worktree, `<worktrees of the Run line>/<id>`, on
the branch `<work branch>--<id>`. A node branch never changes graph.md,
history.md, backlog.md or decisions.md: those change only on the work branch,
in commits this tool makes.

The decisions ledger is decisions.md, beside graph.md: one table row per
decision, with the ids D1, D2, ... in order. A row is `proposed`, `open`,
`approved YYYY-MM-DD "<operator's words>"` or `replaced by D<n>`. decide
appends a row; approve records the operator's words on rows that wait. A
new file gets the standard row D1 first, proposed. A command that edits the
ledger refuses while decisions.md has uncommitted changes. D1,
the design and the graph, is never replaced: the design is corrected, then
D1 is approved.

Gate 1: start refuses unless decisions.md exists and its row D1 is approved;
the operator reviews the ledger first. approve refuses to approve D1 while
another row stays proposed: D1 is approved in the same call as, or after,
every other proposed row. Rows that are recorded later, proposed or open, do
not stop start. start runs no check.

A node is never blocked and has no attempt cap. A failed Acceptance or
keep-check at keep counts one attempt in Refs, adds a Log entry, leaves the
node IN-PROGRESS with its branch and checkout, and exits 1. The controller
then runs `brief <id> --kind triage`, sends the brief and the failure output
to a fresh triage subagent, and continues on the same branch from its
proposed solution. A merge conflict at keep counts no attempt: keep refuses,
and the controller merges the work branch into the node branch in the
checkout and runs keep again.

start and keep refuse when the work branch is the default branch of the
repository. Each command that commits (start, keep, log, decide,
approve) pushes the work branch after its commit, to the upstream of the
branch, else to origin; --no-push turns that off. When the upstream is a
default branch, the push goes to the branch of the same name as the work
branch on origin. A push that fails is reported as `push: FAILED <reason>`
and is never an error exit and never an attempt. No command pushes to the
default branch.

The repo profile is optional; an absent file turns its feature off:

    docs/agents/profile.md       lines of the form "- **<key>:** `<value>`":
                                 keep-check (a command, run as written at keep),
                                 floor (a command, shown by report and by the
                                 review brief), test-count (a regex with one
                                 capture group: the sum of its integer captures
                                 in a check's output is the number of executed
                                 tests).

This module also holds the citation check that `work_graph.py check` runs on
the header rules of a graph.
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


def _core():
    """The sibling work_graph module: the running script when it is the entry
    point (one copy of its state), else the imported module."""
    sibling = Path(__file__).resolve().parent / "work_graph.py"
    entry = sys.modules.get("__main__")
    entry_file = getattr(entry, "__file__", None)
    if entry_file and Path(entry_file).resolve() == sibling:
        return entry
    if "work_graph" not in sys.modules and str(sibling.parent) not in sys.path:
        sys.path.insert(0, str(sibling.parent))
    import work_graph
    return work_graph


wg = _core()

BACKLOG = "backlog.md"
GRAPH_FILES = (wg.GRAPH, wg.HISTORY, BACKLOG, wg.DECISIONS)
NODE_FORBIDDEN = GRAPH_FILES + ("design.md",)
PROFILE_FILE = "docs/agents/profile.md"
REVIEW_FILE = "REVIEW.md"
DESIGN_DECISION = "The design and the graph as pushed"  # the standard row D1
CONSTRAINTS = "Global constraints"
CITED_SETTINGS = ("Workflows", "Hygiene", "Findings", "Ledger")
STATES = ("TODO", "PLANNED", "IN-PROGRESS", "DONE", "DROPPED")
PR_FIELDS = "number,url,state,isDraft,mergeable,mergeStateStatus,statusCheckRollup"
GH_TIMEOUT = 10  # seconds: avoid hanging report when gh cannot reach the network or prompt

ITEM_RE = re.compile(r"^(?:[-*]|\d+\.)\s+(.*)$")
INSTRUCTION_NAMES = ("CLAUDE.md", "AGENTS.md", "REVIEW.md")
INSTRUCTION_PREFIX = "CONTRIBUTING"
INSTRUCTION_DIRS = (".github/", ".claude/", "docs/agents/")
DEFAULT_NAMES = ("main", "master")
REMOTE_HEAD_TIMEOUT = 5  # seconds: the one question to the remote about its default branch
GITHUB_RE = re.compile(r"^(?:https?://(?:[^@/]+@)?github\.com/|(?:ssh://)?git@github\.com[:/])"
                       r"([^/\s]+)/([^/\s]+?)(?:\.git)?/?$")
LEDGER_CITE_RE = re.compile(r"(?<![\w-])D[1-9]\d*(?![\w-])")
QUOTE_RE = re.compile(r'"[^"]+"|“[^”]+”')
DATED_RE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
PROFILE_RE = re.compile(r"^\s*[-*]\s+\*\*([A-Za-z-]+):\*\*\s+(`+)(.+?)\2\s*$")
WT_RE = re.compile(r"(?:^|;\s*)wt\s+([^;]+)")
ATTEMPTS_RE = re.compile(r"attempts=(\d+)")
REVIEWED_RE = re.compile(r"completion review:\s*([0-9a-f]{7,40})\b")
GIT_LOCAL_ENV = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR")

IMPLEMENT_RULES = (
    "- Check the contract's Premises against the live code first.",
    "- Work test-first. Keep the failing output and the passing output.",
    "- Run the node's Acceptance yourself before you report.",
    "- Run only the checks that cover the files you touched, not the full floor.",
    "- No stubs, no TODOs, no fake implementations.",
    "- Do not edit graph.md, history.md, backlog.md, decisions.md or the node's contract.",
    "- Change no dependency and no lockfile unless the contract names it.",
    "- Start no agent.",
    "- A defect that does not stop the Acceptance is reported, not fixed: no new scope.",
)
IMPLEMENT_REPORT = (
    "- status",
    "- commits",
    "- the Acceptance output",
    "- each finding with its file and line",
)
TRIAGE_RULES = (
    "- Examine the failure from four perspectives: as a mechanical problem, an implementation problem, "
    "a judgment problem and a design problem.",
    "- Find the root cause, not the symptom.",
    "- Edit no file. Start no agent.",
    "- Propose the correct solution. The next attempt implements it on the same node branch.",
    "- Do not repeat a solution already tried in the Log without new evidence that changes its outcome.",
    "- When the solution needs a choice, say so: the author decides it and records a `proposed` row "
    "with `decide`. When it requires an operator action outside the work branch, recommend an `open` row.",
    "- A premise of the contract that is gone is a failure: triage it the same way.",
)
TRIAGE_REPORT = (
    "- root cause:",
    "- proposed solution:",
)
SEVERITY = (
    "- high: a wrong result; lost data; a leaked secret or leaked data; a blocked rollback; "
    "a behaviour the approved design requires that is missing or wrong.",
    "- medium: a real defect that is none of these.",
    "- low: text, names, style, test strength, spec wording.",
)
REVIEW_RULES = (
    "- Find defects. Do not approve.",
    "- Give each finding its location (file:line), the failure it causes, the evidence and a proposed severity.",
    "- Start no agent.",
    "- Run no mutation test.",
    "- Do not attack the test harness.",
    "- The design and the contracts are frozen: report a mismatch, do not propose a rewrite of them.",
)
PROBES = (
    "- Every entry point that reaches the changed code.",
    "- The state left when a write fails partway.",
    "- Which component owns each piece of state the change touches.",
    "- Malformed input at each boundary the change adds.",
    "- The seams with recently merged work.",
)

USAGE = """\
run commands (work_graph_run.py; each checks the graph first, takes --dry-run,
and has its own --help; each one that commits pushes the work branch after
its commit unless --no-push is given, and a failed push is not an error):
  start   <graph.md> <id> [--resume]
                         open a ready node (or re-attach a missing checkout with --resume);
                         refused until D1 and cited ledger rules are approved (Gate 1); runs no check
  keep    <graph.md> <id>
                         grade the merged tree and land the node, or log a failed attempt
                         (exit 1; the node stays IN-PROGRESS; run the triage brief)
  drop    <graph.md> <id> --reason "<evidence>"
                         set an open node DROPPED(<evidence>), remove its checkout/branch if started
  log     <graph.md> "<entry>"
                         append a dated Log entry
  decide  <graph.md|decisions.md> "<decision>" --by operator|author --reason "<text>"
          [--open] [--replaces D<n>] [--words "<operator's words>"]
                         append a row to decisions.md; print its id
  approve <graph.md|decisions.md> <ids...|all> --words "<operator's words>"
                         set proposed or open rows of decisions.md approved; D1 only
                         with or after every other proposed row (Gate 1)
  brief   <graph.md> <id> --kind implement
  brief   <graph.md> <id> --kind triage
  brief   <graph.md> --kind review
                         print a subagent brief made of pointers: one node, or the whole branch
  report  <graph.md>     states, closed nodes, decisions, backlog, branch and pull request
"""


class Refusal(Exception):
    """The command does not run, or stops. The message is the output line."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


# --- The citation check (called from work_graph.check) ---------------------------------------


def repo_root(start: Path) -> Path | None:
    """The nearest directory at or above `start` that holds `.git`."""
    for directory in (start, *start.parents):
        if (directory / ".git").exists():
            return directory
    return None


def header_rules(lines: list[str], labels: tuple[str, ...] = CITED_SETTINGS) -> list[tuple[str, str]]:
    """(label, text) of each header line that states a rule: the Workflows,
    Hygiene, Findings and Ledger settings (or the settings `labels` names),
    each with its continuation lines. A setting whose value is empty or —
    states no rule."""
    out: list[tuple[str, list[str]]] = []
    open_item = False
    for raw in lines:
        line = raw.rstrip()
        if line.startswith("## "):
            break
        match = wg.SETTING_RE.match(line)
        if match:
            open_item = match.group(1) in labels
            if open_item:
                out.append((match.group(1), [match.group(2).strip()]))
        elif not line.strip() or line.startswith(("#", "<!--")):
            open_item = False
        elif open_item:
            out[-1][1].append(line.strip())
    return [(label, " ".join(parts).strip()) for label, parts in out if " ".join(parts).strip() not in ("", wg.NONE)]


def section_items(lines: list[str], section: str) -> list[str]:
    """The list items under `## section`, each with its continuation lines."""
    out: list[list[str]] = []
    in_section = open_item = False
    for raw in lines:
        line = raw.rstrip()
        if line.startswith("## "):
            in_section, open_item = line[3:].strip() == section, False
            continue
        if not in_section:
            continue
        match = ITEM_RE.match(line)
        if match:
            out.append([match.group(1).strip()])
            open_item = True
        elif not line.strip():
            open_item = False
        elif open_item:
            out[-1].append(line.strip())
    return [" ".join(parts) for parts in out]


def named_files(text: str, graph) -> list[Path]:
    """The files of the repo that `text` names and that exist. A path is read
    from the repo root, or from the graph's directory."""
    own = graph.root.resolve()
    root = repo_root(own)
    out: list[Path] = []
    if root is None:
        return out
    for token in re.split(r"[\s`]+", text):
        token = token.strip("()[]{}<>,;:'\"“”").rstrip(".")
        token = re.sub(r"(?::\d+(?:-\d+)?|#[^/]*)$", "", token)
        if not token or set(token) <= set("./"):
            continue
        for base in (root, own):
            try:
                path = (base / token).resolve()
                found = path.is_file()
            except (OSError, ValueError):
                continue
            if found and path.is_relative_to(root) and path not in out:
                out.append(path)
    return out


def instruction_file(path: str) -> bool:
    """True when `path` (from the repo root, `/` separators) is an instruction
    file of the project: CLAUDE.md, AGENTS.md, REVIEW.md or CONTRIBUTING* in
    any directory, or a file under .github/, .claude/ or docs/agents/."""
    name = path.rsplit("/", 1)[-1]
    return name in INSTRUCTION_NAMES or name.startswith(INSTRUCTION_PREFIX) or path.startswith(INSTRUCTION_DIRS)


def cites_file(text: str, graph) -> bool:
    """True when `text` names a file that counts as a citation: a file that the
    header's Authority line names, or an instruction file of the project
    outside the graph's own directory. Any other file is not a citation."""
    own = graph.root.resolve()
    root = repo_root(own)
    if root is None:
        return False
    lines = graph.docs.get(wg.GRAPH, [])
    authority = [path for _, value in header_rules(lines, ("Authority",)) for path in named_files(value, graph)]
    for path in named_files(text, graph):
        if path in authority:
            return True
        if not path.is_relative_to(own) and instruction_file(path.relative_to(root).as_posix()):
            return True
    return False


def short(text: str, limit: int = 80) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip("\\") + "…"


def header_cited_decisions(graph) -> set[str]:
    """Decision row ids cited by header rule lines or Global constraints."""
    lines = graph.docs.get(wg.GRAPH, [])
    rules = header_rules(lines) + [(CONSTRAINTS, text) for text in section_items(lines, CONSTRAINTS)]
    cited: set[str] = set()
    for _, text in rules:
        if not cites_file(text, graph) and not (QUOTE_RE.search(text) and DATED_RE.search(text)):
            cited.update(LEDGER_CITE_RE.findall(text))
    return cited


def citation_defects(graph) -> list[str]:
    """One line per header rule without a citation. A citation is the path of
    an instruction file of the project or of a file that the Authority line
    names (see cites_file), the id of an approved or proposed row of
    decisions.md (D<n>; Gate 1 requires approval before start), or a quotation
    in double quotes together with a YYYY-MM-DD date. Session memory is never a
    citation."""
    lines = graph.docs.get(wg.GRAPH, [])
    ledger = {row.id for row in wg.decisions(graph) if row.kind in ("approved", "proposed")}
    rules = header_rules(lines) + [(CONSTRAINTS, text) for text in section_items(lines, CONSTRAINTS)]
    out = []
    for label, text in rules:
        if "session memory" in text.lower():
            out.append(f"{label}: session memory is not a citation: {short(text)}")
        elif not (cites_file(text, graph) or ledger & set(LEDGER_CITE_RE.findall(text))
                  or (QUOTE_RE.search(text) and DATED_RE.search(text))):
            out.append(f"{label}: rule without a citation: {short(text)} — cite an instruction file of the "
                       "project (CLAUDE.md, AGENTS.md, REVIEW.md, CONTRIBUTING*, a file under .github/, .claude/ "
                       "or docs/agents/), a file that the Authority line names, an active row of decisions.md (D<n>), "
                       "or a quotation in double quotes with its YYYY-MM-DD date")
    return out


# --- Git and the repo profile ------------------------------------------------------------------


def clean_env() -> dict[str, str]:
    """The environment without the variables that bind git to another checkout."""
    return {k: v for k, v in os.environ.items() if k not in GIT_LOCAL_ENV}


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, errors="replace", env=clean_env())
    if check and done.returncode != 0:
        detail = (done.stderr.strip() or done.stdout.strip()).splitlines()
        raise Refusal(f"git {' '.join(args)} failed: {detail[-1] if detail else 'exit ' + str(done.returncode)}")
    return done


def git_out(cwd: Path, *args: str) -> str:
    return git(cwd, *args).stdout.strip()


def git_ok(cwd: Path, *args: str) -> bool:
    return git(cwd, *args, check=False).returncode == 0


def why(done: subprocess.CompletedProcess) -> str:
    """The last output line of a git command that failed."""
    detail = (done.stderr.strip() or done.stdout.strip()).splitlines()
    return detail[-1].strip() if detail else f"exit {done.returncode}"


@dataclass
class Context:
    graph: object
    top: Path  # the checkout that holds the graph
    work: str  # the work branch: the current branch of that checkout
    dir: str  # the graph's directory, from `top`, with `/` separators
    dry: bool

    def rel(self, name: str) -> str:
        """The path of a graph file, from the repo root."""
        return name if self.dir == "." else f"{self.dir}/{name}"

    def node_branch(self, node_id: str) -> str:
        return f"{self.work}--{node_id}"


def context(graph, dry: bool) -> Context:
    root = graph.root.resolve()
    probe = root
    while not probe.is_dir() and probe.parent != probe:
        probe = probe.parent
    found = git(probe, "rev-parse", "--show-toplevel", check=False)
    if found.returncode != 0:
        raise Refusal(f"{graph.path}: not in a git repository")
    top = Path(found.stdout.strip()).resolve()
    work = git_out(top, "branch", "--show-current")
    if not work:
        raise Refusal(f"{top}: no current branch (detached HEAD); switch to the work branch")
    remote_head.cache_clear()  # one command asks the remote at most once
    return Context(graph, top, work, root.relative_to(top).as_posix(), dry)


def profile(top: Path) -> dict[str, str]:
    lines = wg.read_lines(top / PROFILE_FILE) or []
    out = {m.group(1): m.group(3).strip() for m in map(PROFILE_RE.match, lines) if m}
    pattern = out.get("test-count")
    if pattern is not None:
        try:
            groups = re.compile(pattern).groups
        except re.error as err:
            raise Refusal(f"{PROFILE_FILE}: test-count is not a regex ({err})") from err
        if groups != 1:
            raise Refusal(f"{PROFILE_FILE}: test-count needs one capture group, found {groups}")
    return out


@functools.lru_cache(maxsize=None)
def remote_head(top: Path) -> str:
    """The name of the branch that HEAD of the remote `origin` names, asked
    from the remote. "" when there is no origin, the remote does not answer in
    time, or the question fails: a failure is never an error."""
    if not git_ok(top, "remote", "get-url", "origin"):
        return ""
    try:
        done = subprocess.run(["git", "ls-remote", "--symref", "origin", "HEAD"], cwd=top, capture_output=True,
                              text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=REMOTE_HEAD_TIMEOUT,
                              env={**clean_env(), "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.SubprocessError):
        return ""
    if done.returncode != 0:
        return ""
    for line in done.stdout.splitlines():
        found = re.match(r"ref:\s+refs/heads/(\S+)\s+HEAD$", line)
        if found:
            return found.group(1)
    return ""


def default_name(top: Path) -> str:
    """The name of the default branch of `origin`: the branch that origin/HEAD
    names; when origin/HEAD is not set in this repository, the branch that the
    remote names. "" when neither answers."""
    head = git(top, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", check=False)
    name = head.stdout.strip().removeprefix("origin/") if head.returncode == 0 else ""
    return name or remote_head(top)


def default_ref(top: Path) -> str | None:
    """The default branch of `origin` as a remote-tracking ref, or None."""
    name = default_name(top)
    for ref in ((f"origin/{name}",) if name else ()) + tuple(f"origin/{fallback}" for fallback in DEFAULT_NAMES):
        if git_ok(top, "rev-parse", "--verify", "--quiet", f"refs/remotes/{ref}"):
            return ref
    return None


def default_branches(top: Path) -> tuple[str, ...]:
    """The name of the default branch of the repository: the branch that
    origin/HEAD names, else the branch that the remote names. When neither
    answers, `main` and `master`."""
    name = default_name(top)
    return (name,) if name else DEFAULT_NAMES


def refuse_default_branch(ctx: Context) -> None:
    """start and keep run on a work branch, never on the default branch."""
    if ctx.work in default_branches(ctx.top):
        raise Refusal(f"{ctx.work} is the default branch of the repository; create a work branch first")


def run_check(command: str, cwd: Path) -> tuple[int, str]:
    done = subprocess.run(command, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", env=clean_env())
    return done.returncode, done.stdout


def executed_tests(prof: dict[str, str], output: str) -> int | None:
    """The number of executed tests in a check's output; None when the profile
    sets no test-count."""
    pattern = prof.get("test-count")
    if pattern is None:
        return None
    return sum(int(m.group(1)) for m in re.finditer(pattern, output, re.MULTILINE)
               if m.group(1) and m.group(1).isdigit())


def acceptance_command(graph, node_id: str) -> tuple[str, str]:
    """(the Acceptance line, its command) from the node's contract."""
    fields = wg.contract(graph, node_id) or {}
    line = fields.get("Acceptance", "")
    match = wg.TICKED_RE.search(line)
    if not match:
        raise Refusal(f"{node_id}: the contract has no Acceptance command")
    return line, match.group(1)


def tail(output: str, count: int = 15) -> None:
    for line in output.rstrip().splitlines()[-count:]:
        print(f"  {line}")


# --- Edits of graph.md ---------------------------------------------------------------------------


def today() -> str:
    return dt.date.today().isoformat()


def balanced(text: str) -> str:
    """`text` with no code span left open. The table reader takes a `|` inside
    a code span as text, so an open span would swallow the cells after it:
    when a backtick run has no closing run of the same length, every backtick
    becomes an apostrophe."""
    fence = 0
    for run in re.findall(r"`+", text):
        fence = len(run) if fence == 0 else 0 if len(run) == fence else fence
    return text.replace("`", "'") if fence else text


def cell(text: str) -> str:
    """Text made safe for one table cell: one line, `|` escaped, no code span
    left open. Parentheses need no change."""
    return balanced(" ".join(text.split()).replace("\\|", "|").replace("|", "\\|"))


def cut(text: str, limit: int) -> str:
    """Cell text cut to at most `limit` characters, the last one `…`; still safe for a cell."""
    return text if len(text) <= limit else balanced(text[: max(limit, 1) - 1].rstrip("\\") + "…")


def find_row(graph, node_id: str):
    for row in graph.rows:
        if row.id == node_id:
            return row
    raise Refusal(f"{node_id}: no such node in {graph.path.name}")


def row_line(line: str, state: str | None, refs: str | None, fit: bool = False) -> str:
    """The row with a new state or Refs. An over-long row is refused; with `fit`,
    the node text is cut so that the row fits (a failed attempt is always recorded)."""
    cells = wg.split_cells(line)
    if state is not None:
        cells[3] = state
    if refs is not None:
        cells[5] = refs
    new = wg.normal(cells)
    if fit and len(new) > wg.ROW_CAP:
        cells[1] = cut(cells[1], max(len(cells[1]) - (len(new) - wg.ROW_CAP), 1))
        new = wg.normal(cells)
    if len(new) > wg.ROW_CAP:
        raise Refusal(f"{cells[0]}: the row would exceed {wg.ROW_CAP} characters ({len(new)}); shorten the text")
    return new


def log_line(entry: str, fit: bool = False) -> str:
    """A Log row dated today. An entry over the cap is refused; with `fit`, it
    is cut to the cap (entries this tool writes about a failure)."""
    text = cell(entry)
    over = len(wg.normal([today(), text])) - wg.LOG_ENTRY_CAP
    if over > 0:
        if not fit:
            raise Refusal(f"the Log entry exceeds {wg.LOG_ENTRY_CAP} characters ({wg.LOG_ENTRY_CAP + over}); "
                          "move detail to the node file or the commit message")
        text = cut(text, len(text) - over)
    return wg.normal([today(), text])


def add_log(lines: list[str], row: str) -> None:
    wg.insert_table_lines(lines, "Log", wg.LOG_HEADER, [row])


def ledger_lines(graph) -> list[str]:
    """The lines of decisions.md to edit: a copy. When the file is absent, the
    title, the table header and the standard row D1 (the design and the graph,
    proposed): D1 is the design in every ledger, so a new row is D2 or later."""
    lines = graph.docs.get(wg.DECISIONS)
    if lines is not None:
        return list(lines)
    return ["# Decisions", "", *wg.table_skeleton("", wg.DECISION_HEADER)[2:],
            wg.normal(["D1", today(), DESIGN_DECISION, "author", wg.NONE, "proposed"])]


def refuse_dirty_ledger(ctx: Context) -> None:
    """A command that edits decisions.md starts from the committed file: an
    uncommitted change (staged, unstaged, or an untracked file) would go into
    the command's commit unseen."""
    if git_out(ctx.top, "status", "--porcelain", "--untracked-files=all", "--", ctx.rel(wg.DECISIONS)):
        raise Refusal(f"{wg.DECISIONS} has uncommitted changes; commit or discard them first")


def refuse_dirty_graph(ctx: Context) -> None:
    """A command that edits graph.md starts from the committed file: an
    uncommitted change would go into the command's commit unseen."""
    if git_out(ctx.top, "status", "--porcelain", "--untracked-files=all", "--", ctx.rel(wg.GRAPH)):
        raise Refusal(f"{wg.GRAPH} has uncommitted changes; commit or discard them first")


def add_decision(lines: list[str], decision: str, by: str, reason: str, state: str) -> str:
    """Append a row dated today to the ledger table in `lines`. Returns its id:
    the highest id of the table plus one, so an id is never used twice."""
    head, rows = wg.decision_table(lines)
    if head is None:
        raise Refusal(f"{wg.DECISIONS}: no table with the header {wg.normal(list(wg.DECISION_HEADER))}")
    numbers = [int(cells[0][1:]) for _, cells in rows if wg.DECISION_ID_RE.match(cells[0])]
    new_id = f"D{max(numbers, default=0) + 1}"
    end = head + 1
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    lines.insert(end, wg.normal([new_id, today(), cell(decision), by, cell(reason), state]))
    return new_id


def set_decision_state(lines: list[str], row, state: str) -> None:
    cells = wg.split_cells(lines[row.index].rstrip())
    cells[5] = state
    lines[row.index] = wg.normal(cells)


def approved_state(words: str) -> str:
    """The State of an approved row. `words` are the operator's words."""
    text = cell(words)
    if not text:
        raise Refusal("--words needs the operator's words")
    return f'approved {today()} "{text}"'


def save(ctx: Context, docs: dict[str, list[str]], message: str, paths: list[str] | None = None) -> str:
    """Write the graph files in `docs` (file name -> lines) and commit them, or
    `paths`, and only them, as one commit on the work branch. Returns the
    short id of the commit. The result is checked first: when `check` refuses
    it, nothing is written and nothing is committed. A defect that the archive
    pass corrects is not a refusal. When the commit fails, each file in `docs`
    gets the content it had before the call and is unstaged."""
    if ctx.graph.missing:
        result = wg.Graph(path=ctx.graph.path, docs={name: list(lines) for name, lines in docs.items()},
                          newlines=dict(ctx.graph.newlines), settings={}, rows=[], history=[], log=[], missing=True)
        defects = wg.decision_defects(result)
    else:
        result = wg.load(ctx.graph.path, {name: list(lines) for name, lines in docs.items()})
        defects = [defect for defect in wg.check(result) if not defect.endswith("(run archive)")]
    if defects:
        command = re.match(r"work(?:\([^)]*\))?: (\w+)", message).group(1)
        raise Refusal("\n".join(defects + [f"{command}: the result is not a valid graph; nothing is written and "
                                           "nothing is committed"]))
    written = [ctx.graph.path if name == wg.GRAPH else ctx.graph.root / name for name in docs]
    before = {path: path.read_bytes() if path.is_file() else None for path in written}
    paths = paths or [ctx.rel(name) for name in docs]
    try:
        wg.write_docs(ctx.graph, docs)
        git(ctx.top, "add", "--", *paths)
        git(ctx.top, "commit", "-q", "-m", message, "--only", "--", *paths)
    except BaseException as err:
        git(ctx.top, "reset", "-q", "--", *paths, check=False)
        for path, content in before.items():
            if content is None:
                path.unlink(missing_ok=True)
            elif not path.is_file() or path.read_bytes() != content:
                path.write_bytes(content)
        if not isinstance(err, Exception):
            raise
        command = re.match(r"work(?:\([^)]*\))?: (\w+)", message).group(1)
        raise Refusal(f"{command}: the commit failed: {err}\n{command}: the files are as they were before the "
                      "command; nothing is staged and nothing is committed") from err
    if not ctx.graph.missing and wg.old_log_dates(wg.load(ctx.graph.path)):
        print(f"note: the Log now holds entries older than {wg.LOG_WINDOW_DAYS} days; run archive and commit it")
    return git_out(ctx.top, "rev-parse", "--short", "HEAD")


def graph_changes(ctx: Context) -> list[str]:
    """The graph files with uncommitted changes: graph.md, history.md,
    backlog.md, decisions.md and the findings evidence the archive pass writes."""
    listed = git(ctx.top, "status", "--porcelain", "-z", "--untracked-files=all", "--", ctx.dir).stdout
    prefix = "" if ctx.dir == "." else ctx.dir + "/"
    out = []
    for entry in listed.split("\0"):
        path = entry[3:]
        name = path[len(prefix):] if path.startswith(prefix) else None
        if name and (name in GRAPH_FILES or name.startswith("findings/")):
            out.append(path)
    return sorted(out)


def planned(actions: list[str]) -> int:
    for action in actions:
        print(f"would: {action}")
    return 0


# --- Commands ------------------------------------------------------------------------------------


def gate_1(ctx: Context) -> None:
    """start runs only after the operator approved the design: decisions.md
    exists, its row D1 is approved, and every ledger row cited by a header rule
    is approved. Rows recorded later, proposed or open, wait for the operator
    without stopping the run."""
    path = ctx.rel(wg.DECISIONS)
    if wg.DECISIONS not in ctx.graph.docs:
        raise Refusal(f"Gate 1: {path} does not exist; record the design and the graph as D1 with decide. "
                      "the operator reviews the ledger first, then approve records the approval")
    by_id = {row.id: row for row in wg.decisions(ctx.graph)}
    first = by_id.get("D1")
    if first is None or first.kind != "approved":
        raise Refusal(f"Gate 1: D1 is {first.kind if first else 'absent'} in {path}, not approved; "
                      "the operator reviews the ledger first, then approve records the approval")
    unapproved = sorted(row_id for row_id in header_cited_decisions(ctx.graph)
                        if row_id in by_id and by_id[row_id].kind != "approved")
    if unapproved:
        raise Refusal(f"Gate 1: header rules cite {', '.join(unapproved)} in {path}, not approved; "
                      "the operator reviews the ledger first, then approve records the approval")


def refuse_unignored_worktree(ctx: Context, setting: str, wt_ref: str, wt: Path) -> None:
    """Refuse to create a worktree inside the repository if git does not ignore it."""
    try:
        inside = wt.resolve().is_relative_to(ctx.top)
    except ValueError:
        inside = False
    if inside and not git_ok(ctx.top, "check-ignore", "-q", "--", wt_ref):
        raise Refusal(f"Run: worktrees={setting} is not gitignored; add it to .gitignore first")


def cmd_start(ctx: Context, args) -> int:
    graph, node_id = ctx.graph, args.id
    refuse_default_branch(ctx)
    refuse_dirty_graph(ctx)
    row = find_row(graph, node_id)
    setting = graph.run().get("worktrees")
    if not setting:
        raise Refusal("Run: no worktrees=<dir> setting; start needs it")
    wt_ref = f"{setting.rstrip('/')}/{node_id}"
    wt = ctx.top / wt_ref
    branch = ctx.node_branch(node_id)
    if args.resume:
        if row.state != "IN-PROGRESS":
            raise Refusal(f"{node_id} is {row.state}, not IN-PROGRESS; --resume re-attaches an IN-PROGRESS node")
        gate_1(ctx)
        if wt.exists():
            raise Refusal(f"{node_id}: {wt_ref} exists already")
        refuse_unignored_worktree(ctx, setting, wt_ref, wt)
        has_local = git_ok(ctx.top, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
        has_remote = not has_local and git_ok(ctx.top, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}")
        if not has_local and not has_remote:
            raise Refusal(f"{node_id}: branch {branch} does not exist locally or on origin")
        counted = ATTEMPTS_RE.search(row.refs)
        attempts = int(counted.group(1)) if counted else 0
        refs = f"wt {wt_ref}; attempts={attempts}"
        old_wt = WT_RE.search(row.refs)
        needs_commit = not old_wt or old_wt.group(1).strip() != wt_ref
        add_cmd = (f"git worktree add {wt_ref} {branch}" if has_local
                   else f"git worktree add -b {branch} {wt_ref} origin/{branch}")
        if ctx.dry:
            actions = [add_cmd]
            if needs_commit:
                actions += [f"update {node_id} Refs to `{refs}`",
                            f"commit {ctx.rel(wg.GRAPH)} on {ctx.work}: work({node_id}): resume",
                            push_plan(ctx, args.no_push)]
            return planned(actions)
        if has_local:
            git(ctx.top, "worktree", "add", "-q", str(wt), branch)
        else:
            git(ctx.top, "worktree", "add", "-q", "-b", branch, str(wt), f"origin/{branch}")
        commit = pushed = None
        if needs_commit:
            lines = list(graph.docs[wg.GRAPH])
            lines[row.index] = row_line(lines[row.index], "IN-PROGRESS", refs)
            commit = save(ctx, {wg.GRAPH: lines}, f"work({node_id}): resume")
            pushed = push(ctx, args.no_push)
        print(f"node: {node_id}")
        print(f"branch: {branch}")
        print(f"worktree: {wt_ref}")
        print("resumed: yes")
        if commit:
            print(f"commit: {commit}")
            print(f"push: {pushed}")
        return 0
    ready = wg.ready_set(graph)
    if node_id not in ready:
        raise Refusal(f"{node_id} is not in the ready set (state {row.state}; ready: {', '.join(ready) or wg.NONE})")
    gate_1(ctx)
    if wt.exists():
        raise Refusal(f"{node_id}: {wt_ref} exists already")
    refuse_unignored_worktree(ctx, setting, wt_ref, wt)
    if git_ok(ctx.top, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"):
        raise Refusal(f"{node_id}: the branch {branch} exists already")
    acceptance_command(graph, node_id)  # a node without an Acceptance command does not start
    counted = ATTEMPTS_RE.search(row.refs)
    attempts = int(counted.group(1)) if counted else 0
    refs = f"wt {wt_ref}; attempts={attempts}"
    lines = list(graph.docs[wg.GRAPH])
    lines[row.index] = row_line(lines[row.index], "IN-PROGRESS", refs)
    if ctx.dry:
        return planned([
            f"git worktree add -b {branch} {wt_ref} {ctx.work}",
            f"set {node_id} IN-PROGRESS with Refs `{refs}`",
            f"commit {ctx.rel(wg.GRAPH)} on {ctx.work}: work({node_id}): start",
            push_plan(ctx, args.no_push),
        ])
    original = graph.path.read_bytes()
    git(ctx.top, "worktree", "add", "-q", "-b", branch, str(wt), ctx.work)
    try:
        commit = save(ctx, {wg.GRAPH: lines}, f"work({node_id}): start")
    except BaseException:
        # Undo the start: the new branch holds no commit of its own.
        if graph.path.read_bytes() != original:
            graph.path.write_bytes(original)
            git(ctx.top, "reset", "-q", "--", ctx.rel(wg.GRAPH), check=False)
        git(ctx.top, "worktree", "remove", "--force", str(wt), check=False)
        git(ctx.top, "branch", "-D", branch, check=False)
        raise
    # The node checkout starts at the start commit: it reads its own row as IN-PROGRESS.
    git(wt, "merge", "-q", "--ff-only", ctx.work, check=False)
    pushed = push(ctx, args.no_push)
    print(f"node: {node_id}")
    print(f"branch: {branch}")
    print(f"worktree: {wt_ref}")
    print(f"commit: {commit}")
    print(f"push: {pushed}")
    return 0


def fail_attempt(ctx: Context, node_id: str, failure: str, output: str = "", no_push: bool = False) -> int:
    """Count a failed attempt in Refs, add a Log entry, commit it and push the
    work branch. The node stays IN-PROGRESS; the branch and the checkout stay."""
    ctx.graph = graph = wg.load(ctx.graph.path)
    row = find_row(graph, node_id)
    found = ATTEMPTS_RE.search(row.refs)
    count = (int(found.group(1)) if found else 0) + 1
    refs = ATTEMPTS_RE.sub(f"attempts={count}", row.refs) if found else f"{row.refs}; attempts={count}"
    lines = list(graph.docs[wg.GRAPH])
    lines[row.index] = row_line(lines[row.index], None, refs, fit=True)
    add_log(lines, log_line(f"{node_id} attempt {count}: keep failed: {failure}", fit=True))
    try:
        save(ctx, {wg.GRAPH: lines}, f"work({node_id}): attempt {count} failed")
    except Refusal as err:
        raise Refusal(f"{err}\n{node_id}: {failure}; no attempt is counted. Correct the cause and run keep "
                      "again.", err.code) from err
    pushed = push(ctx, no_push)
    if output:
        tail(output)
    print(f"{node_id}: attempt {count} failed: {failure}")
    print(f"{node_id}: stays IN-PROGRESS; run `brief <graph.md> {node_id} --kind triage` and send the brief "
          "and the failure output above to a fresh triage subagent")
    print(f"push: {pushed}")
    return 1


def push_target(ctx: Context) -> tuple[str, str] | None:
    """(remote, branch) the work branch is pushed to: its upstream, else the
    branch of the same name on origin. An upstream that is a default branch
    (the work branch tracks `origin/main`) is not a push target: the branch of
    the same name on origin is. None without a target."""
    remote = git(ctx.top, "config", "--get", f"branch.{ctx.work}.remote", check=False).stdout.strip()
    merge = git(ctx.top, "config", "--get", f"branch.{ctx.work}.merge", check=False).stdout.strip()
    target = merge.removeprefix("refs/heads/")
    if remote and remote != "." and merge and target not in default_branches(ctx.top):
        return remote, target
    if git_ok(ctx.top, "remote", "get-url", "origin"):
        return "origin", ctx.work
    return None


def push(ctx: Context, skip: bool) -> str:
    """Push the work branch and return the result line. A push that fails or is
    rejected is a `FAILED <reason>` line, never an error: the commit is made,
    and a later push carries it. No command pushes to the default branch."""
    if skip:
        return "skipped (--no-push)"
    if ctx.work in default_branches(ctx.top):
        return f"skipped ({ctx.work} is the default branch; no command pushes to it)"
    found = push_target(ctx)
    if found is None:
        return "skipped (no upstream and no remote origin)"
    remote, target = found
    done = git(ctx.top, "push", "-q", remote, f"{ctx.work}:refs/heads/{target}", check=False)
    if done.returncode != 0:
        return f"FAILED to {remote} {target}: {why(done)}"
    return f"{remote} {target}"


def push_plan(ctx: Context, skip: bool) -> str:
    """The push, as a --dry-run action line."""
    return "skip the push (--no-push)" if skip else f"push {ctx.work} to its upstream, else to origin"


def graph_files(ctx: Context) -> dict[Path, bytes]:
    """The content of each graph file on disk: graph.md, history.md, backlog.md,
    decisions.md and the findings evidence."""
    base = ctx.top / ctx.dir
    paths = [base / name for name in GRAPH_FILES]
    if (base / "findings").is_dir():
        paths += sorted((base / "findings").rglob("*"))
    return {path: path.read_bytes() for path in paths if path.is_file()}


def undo_keep(ctx: Context, sha: str, files: dict[Path, bytes]) -> str | None:
    """Put back the state before keep moved the work branch: unstage the graph
    files, move the work branch back to `sha`, and write the graph files as
    they were. The node branch holds every commit: nothing is lost. Returns
    None, or why the work branch did not move back."""
    prefix = "" if ctx.dir == "." else ctx.dir + "/"
    staged = [name for name in git(ctx.top, "diff", "--cached", "--name-only", "--", ctx.dir, check=False)
              .stdout.splitlines()
              if name.startswith(prefix) and (name[len(prefix):] in GRAPH_FILES
                                              or name[len(prefix):].startswith("findings/"))]
    if staged:
        git(ctx.top, "reset", "-q", "--", *staged, check=False)
    # --keep moves the branch and the files the node changed; it leaves the graph files as they are.
    moved = git(ctx.top, "reset", "-q", "--keep", sha, check=False)
    for path in graph_files(ctx):
        if path not in files:
            path.unlink()
    for path, content in files.items():
        if not path.is_file() or path.read_bytes() != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    return None if moved.returncode == 0 else why(moved)


def cmd_keep(ctx: Context, args) -> int:
    graph, node_id = ctx.graph, args.id
    refuse_default_branch(ctx)
    refuse_dirty_graph(ctx)
    row = find_row(graph, node_id)
    if row.state != "IN-PROGRESS":
        raise Refusal(f"{node_id} is {row.state}, not IN-PROGRESS")
    match = WT_RE.search(row.refs)
    if not match:
        raise Refusal(f"{node_id}: Refs names no `wt <path>`; open the node with start")
    wt_ref = match.group(1).strip()
    wt = ctx.top / wt_ref
    branch = ctx.node_branch(node_id)
    if not wt.is_dir():
        raise Refusal(f"{node_id}: the checkout {wt_ref} does not exist")
    current = git_out(wt, "branch", "--show-current")
    if current != branch:
        raise Refusal(f"{node_id}: the checkout {wt_ref} is on {current or 'a detached HEAD'}, not on {branch}")
    if git_out(wt, "status", "--porcelain"):
        raise Refusal(f"{node_id}: the checkout {wt_ref} is dirty; commit the work, then keep")
    names = git_out(wt, "diff", "--name-only", f"{ctx.work}...{branch}").splitlines()
    prefix = "" if ctx.dir == "." else ctx.dir + "/"
    forbidden = {ctx.rel(name) for name in NODE_FORBIDDEN}
    nodes_prefix = f"{prefix}nodes/"
    touched = sorted(n for n in set(names) if n in forbidden or n.startswith(nodes_prefix))
    if touched:
        raise Refusal(f"{node_id}: the node branch changes {', '.join(touched)}; "
                      "graph files change only on the work branch")
    _, command = acceptance_command(graph, node_id)
    prof = profile(ctx.top)
    keep_check = prof.get("keep-check")
    tests = " 999999 tests" if "test-count" in prof else ""
    row_line(graph.docs[wg.GRAPH][row.index], "DONE", f"{'0' * 12}; acceptance pass{tests}")
    if ctx.dry:
        return planned([
            f"git merge {ctx.work} into {branch} in {wt_ref} (a conflict is a refusal that counts no attempt)",
            f"run `{command}` in {wt_ref}; it must exit 0"
            + (" and execute at least 1 test" if "test-count" in prof else ""),
            *([f"run `{keep_check}` in {wt_ref}; it must exit 0"] if keep_check else []),
            f"git merge --ff-only {branch} on {ctx.work}",
            f"set {node_id} DONE, run the archive pass, commit the graph files: work({node_id}): keep",
            push_plan(ctx, args.no_push),
            f"git worktree remove {wt_ref}; git branch -d {branch}",
        ])

    merged = git(wt, "merge", "--no-edit", "-q", ctx.work, check=False)
    if merged.returncode != 0:
        if not git_ok(wt, "rev-parse", "--verify", "--quiet", "MERGE_HEAD"):
            raise Refusal(f"{node_id}: git merge {ctx.work} failed: {why(merged)}")
        conflicts = git_out(wt, "diff", "--name-only", "--diff-filter=U").split()
        git(wt, "merge", "--abort")  # the node branch and its checkout are as they were
        raise Refusal(f"{node_id}: merge conflict with {ctx.work} in {', '.join(conflicts) or '?'}; no attempt is "
                      f"counted. Merge {ctx.work} into {branch} in the checkout {wt_ref}, resolve the conflict, "
                      "commit, and run keep again.")
    code, output = run_check(command, wt)
    count = executed_tests(prof, output)
    if code != 0:
        return fail_attempt(ctx, node_id, f"acceptance exit {code}", output, args.no_push)
    if count == 0:
        return fail_attempt(ctx, node_id, "acceptance executed 0 tests", output, args.no_push)
    if keep_check:
        code, output = run_check(keep_check, wt)
        if code != 0:
            return fail_attempt(ctx, node_id, f"keep-check exit {code}", output, args.no_push)

    # From the fast-forward to the graph commit, keep is one step: a failure puts the state back.
    before, files = git_out(ctx.top, "rev-parse", ctx.work), graph_files(ctx)
    moves: list[str] = []
    notes: list[str] = []
    try:
        git(ctx.top, "merge", "-q", "--ff-only", branch)
        sha = git_out(ctx.top, "rev-parse", "--short", branch)
        ctx.graph = graph = wg.load(graph.path)
        row = find_row(graph, node_id)
        refs = f"{sha}; acceptance pass" + (f" {count} tests" if count is not None else "")
        lines = list(graph.docs[wg.GRAPH])
        lines[row.index] = row_line(lines[row.index], "DONE", refs)
        wg.write_docs(graph, {wg.GRAPH: lines})
        try:
            moves = wg.archive(wg.load(graph.path))
        except ValueError as err:
            notes.append(f"archive: refused ({str(err).splitlines()[0]}); run archive when it is fixed")
        ctx.graph = wg.load(graph.path)
        commit = save(ctx, {wg.GRAPH: ctx.graph.docs[wg.GRAPH]}, f"work({node_id}): keep", graph_changes(ctx))
    except BaseException as err:
        stuck = undo_keep(ctx, before, files)
        ctx.graph = wg.load(graph.path)
        if not isinstance(err, Exception):
            raise
        state = (f"the work branch {ctx.work} is back at {before[:12]}" if stuck is None
                 else f"the work branch {ctx.work} did not move back to {before[:12]} ({stuck})")
        raise Refusal(f"{node_id}: keep failed after the fast-forward: {err}\n"
                      f"{node_id}: {state}; the graph files are as they were; the checkout {wt_ref} and the branch "
                      f"{branch} are kept with every commit; no attempt is counted. Correct the cause and run keep "
                      "again.") from err
    for note in notes:
        print(note)
    pushed = push(ctx, args.no_push)
    removal = git(ctx.top, "worktree", "remove", "--force", str(wt), check=False)
    deletion = git(ctx.top, "branch", "-d", branch, check=False) if removal.returncode == 0 else None
    print(f"node: {node_id}")
    print("state: DONE")
    print(f"commit: {sha}")
    print(f"refs: {refs}")
    for move in moves:
        print(f"archive: {move}")
    print(f"graph commit: {commit}")
    print(f"push: {pushed}")
    if removal.returncode != 0:
        print(f"not removed: {wt_ref} and {branch} ({why(removal)}); the node is DONE; remove them by hand")
    elif deletion.returncode != 0:
        print(f"removed: {wt_ref}")
        print(f"not removed: {branch} ({why(deletion)}); the node is DONE; delete the branch by hand")
    else:
        print(f"removed: {wt_ref}, {branch}")
    return 0


def cmd_drop(ctx: Context, args) -> int:
    graph, node_id = ctx.graph, args.id
    refuse_default_branch(ctx)
    refuse_dirty_graph(ctx)
    row = find_row(graph, node_id)
    if row.closed:
        raise Refusal(f"{node_id} is {row.state} already")
    reason = cell(args.reason)
    if not reason:
        raise Refusal("--reason needs an evidence text")
    state = f"DROPPED({reason})"
    match = WT_RE.search(row.refs)
    wt_ref = match.group(1).strip() if match else None
    wt = ctx.top / wt_ref if wt_ref else None
    branch = ctx.node_branch(node_id)
    parts = [p.strip() for p in row.refs.split(";") if p.strip() and not p.strip().startswith("wt ")]
    refs = "; ".join(parts) if parts else wg.NONE
    lines = list(graph.docs[wg.GRAPH])
    lines[row.index] = row_line(lines[row.index], state, refs)
    if ctx.dry:
        actions = [f"set {node_id} {state} with Refs `{refs}`",
                   f"commit {ctx.rel(wg.GRAPH)} on {ctx.work}: work({node_id}): drop",
                   push_plan(ctx, args.no_push)]
        if wt_ref:
            actions.append(f"git worktree remove --force {wt_ref}; git branch -D {branch}")
        return planned(actions)
    files = graph_files(ctx)
    moves: list[str] = []
    notes: list[str] = []
    try:
        wg.write_docs(graph, {wg.GRAPH: lines})
        try:
            moves = wg.archive(wg.load(graph.path))
        except ValueError as err:
            notes.append(f"archive: refused ({str(err).splitlines()[0]}); run archive when it is fixed")
        ctx.graph = wg.load(graph.path)
        commit = save(ctx, {wg.GRAPH: ctx.graph.docs[wg.GRAPH]}, f"work({node_id}): drop", graph_changes(ctx))
    except BaseException as err:
        for path in graph_files(ctx):
            if path not in files:
                path.unlink()
        for path, content in files.items():
            if not path.is_file() or path.read_bytes() != content:
                path.write_bytes(content)
        if not isinstance(err, Exception):
            raise
        raise
    for note in notes:
        print(note)
    pushed = push(ctx, args.no_push)
    print(f"node: {node_id}")
    print(f"state: {state}")
    for move in moves:
        print(f"archive: {move}")
    print(f"commit: {commit}")
    print(f"push: {pushed}")
    if wt is not None and wt.exists():
        removal = git(ctx.top, "worktree", "remove", "--force", str(wt), check=False)
        if removal.returncode != 0:
            print(f"not removed: {wt_ref} and {branch} ({why(removal)}); remove them by hand")
        elif git_ok(ctx.top, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"):
            deletion = git(ctx.top, "branch", "-D", branch, check=False)
            if deletion.returncode != 0:
                print(f"removed: {wt_ref}")
                print(f"not removed: {branch} ({why(deletion)}); delete the branch by hand")
            else:
                print(f"removed: {wt_ref}, {branch}")
        else:
            print(f"removed: {wt_ref}")
    elif git_ok(ctx.top, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"):
        deletion = git(ctx.top, "branch", "-D", branch, check=False)
        if deletion.returncode == 0:
            print(f"removed: {branch}")
        else:
            print(f"not removed: {branch} ({why(deletion)}); delete the branch by hand")
    stuck_nodes = wg.stuck(wg.load(graph.path))
    if stuck_nodes:
        print(f"stuck: {', '.join(stuck_nodes)}")
    return 0


def cmd_log(ctx: Context, args) -> int:
    refuse_dirty_graph(ctx)
    if not args.entry.strip():
        raise Refusal("log needs an entry")
    row = log_line(args.entry)
    lines = list(ctx.graph.docs[wg.GRAPH])
    add_log(lines, row)
    if ctx.dry:
        return planned([f"append the Log row `{row}`", f"commit {ctx.rel(wg.GRAPH)} on {ctx.work}: work: log",
                        push_plan(ctx, args.no_push)])
    commit = save(ctx, {wg.GRAPH: lines}, "work: log")
    pushed = push(ctx, args.no_push)
    print(f"log: {row}")
    print(f"commit: {commit}")
    print(f"push: {pushed}")
    return 0


def cmd_decide(ctx: Context, args) -> int:
    """Append a row to decisions.md: proposed, open (--open) or approved in the
    operator's words (--words). --replaces sets an older row replaced."""
    graph = ctx.graph
    decision, reason = cell(args.decision), cell(args.reason)
    if not decision:
        raise Refusal("decide needs a decision")
    if not reason:
        raise Refusal("--reason needs a text")
    if args.open and args.words is not None:
        raise Refusal("--open and --words exclude each other")
    if args.words is not None and args.by != "operator":
        raise Refusal("--words needs --by operator: only the operator's words approve a decision")
    state = "open" if args.open else "proposed" if args.words is None else approved_state(args.words)
    refuse_dirty_ledger(ctx)
    lines = ledger_lines(graph)
    old = None
    if args.replaces == "D1":
        raise Refusal("D1 is never replaced: correct the design, then approve D1")
    if args.replaces is not None:
        old = next((row for row in wg.decisions(graph) if row.id == args.replaces), None)
        if old is None:
            raise Refusal(f"{args.replaces}: no such row in {ctx.rel(wg.DECISIONS)}")
        if old.kind == "replaced":
            raise Refusal(f"{old.id} is replaced already ({old.state})")
    new_id = add_decision(lines, decision, args.by, reason, state)
    if old is not None:
        set_decision_state(lines, old, f"replaced by {new_id}")
    if ctx.dry:
        return planned([f"append the row {new_id} to {ctx.rel(wg.DECISIONS)}: {decision} ({state})",
                        *([f"set {old.id} `replaced by {new_id}`"] if old else []),
                        f"commit {ctx.rel(wg.DECISIONS)} on {ctx.work}: work: decide {new_id}",
                        push_plan(ctx, args.no_push)])
    commit = save(ctx, {wg.DECISIONS: lines}, f"work: decide {new_id}")
    pushed = push(ctx, args.no_push)
    print(f"decision: {new_id}")
    print(f"state: {state}")
    if old is not None:
        print(f"replaces: {old.id}")
    print(f"commit: {commit}")
    print(f"push: {pushed}")
    return 0


def cmd_approve(ctx: Context, args) -> int:
    """Set the named rows of decisions.md, each proposed or open, approved in
    the operator's words. `all` is every proposed row."""
    graph = ctx.graph
    state = approved_state(args.words)
    if wg.DECISIONS not in graph.docs:
        raise Refusal(f"{ctx.rel(wg.DECISIONS)} does not exist; there is no decision to approve")
    refuse_dirty_ledger(ctx)
    rows = wg.decisions(graph)
    if "all" in args.ids:
        if len(args.ids) > 1:
            raise Refusal("approve: `all` stands alone; name ids, or all")
        chosen = [row for row in rows if row.kind == "proposed"]
        if not chosen:
            raise Refusal(f"approve: no proposed row in {ctx.rel(wg.DECISIONS)}")
    else:
        by_id = {row.id: row for row in rows}
        chosen = []
        for row_id in dict.fromkeys(args.ids):
            row = by_id.get(row_id)
            if row is None:
                raise Refusal(f"{row_id}: no such row in {ctx.rel(wg.DECISIONS)}")
            if row.kind == "approved":
                raise Refusal(f"{row_id} is approved already ({row.state})")
            if row.kind == "replaced":
                raise Refusal(f"{row_id} is {row.state}; a replaced row is not approved")
            chosen.append(row)
    if any(row.id == "D1" for row in chosen):
        waiting = [row.id for row in rows if row.kind == "proposed" and row not in chosen]
        if waiting:
            raise Refusal(f"Gate 1: D1 is approved with or after every proposed row; {', '.join(waiting)} wait "
                          f"(proposed) in {ctx.rel(wg.DECISIONS)}. Name them in the same call, or use all")
    lines = ledger_lines(graph)
    for row in chosen:
        set_decision_state(lines, row, state)
    names = ", ".join(row.id for row in chosen)
    if ctx.dry:
        return planned([f"set {names} `{state}` in {ctx.rel(wg.DECISIONS)}",
                        f"commit {ctx.rel(wg.DECISIONS)} on {ctx.work}: work: approve {names}",
                        push_plan(ctx, args.no_push)])
    commit = save(ctx, {wg.DECISIONS: lines}, f"work: approve {names}")
    pushed = push(ctx, args.no_push)
    print(f"approved: {names}")
    print(f"state: {state}")
    print(f"commit: {commit}")
    print(f"push: {pushed}")
    return 0


def review_base(ctx: Context) -> str:
    """The merge base of the work branch and the default branch: the start of
    the range a branch review reads."""
    refs = [default_ref(ctx.top)] + list(default_branches(ctx.top))
    for ref in refs:
        if ref and git_ok(ctx.top, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"):
            base = git(ctx.top, "merge-base", ref, "HEAD", check=False)
            if base.returncode == 0 and base.stdout.strip():
                return git_out(ctx.top, "rev-parse", "--short", base.stdout.strip())
    raise Refusal("brief: no default branch found (origin/HEAD, origin/main, origin/master, main, master); "
                  "the review range starts at its merge base with the work branch")


def authority_specs(ctx: Context) -> list[str]:
    """Spec paths from the graph header's Authority line, relative to repo root."""
    authority = [value for _, value in header_rules(ctx.graph.docs[wg.GRAPH], ("Authority",))]
    specs = [path.relative_to(ctx.top).as_posix() for value in authority for path in named_files(value, ctx.graph)]
    return specs or ([" ".join(authority)] if authority else [wg.NONE])


def floor_lines(ctx: Context) -> list[str]:
    """Floor checks from docs/agents/profile.md, else graph.md's Verification floor section."""
    floor = profile(ctx.top).get("floor")
    if floor:
        return [f"floor: `{floor}`"]
    return [f"floor: {item}" for item in section_items(ctx.graph.docs.get(wg.GRAPH, []), "Verification floor")]


def brief_review(ctx: Context) -> int:
    """The brief of the branch review: pointers, the severity scale, the rules
    and the probe list."""
    graph = ctx.graph
    base = review_base(ctx)
    print(f"brief: review — the branch {ctx.work}")
    print(f"repo: {ctx.top}")
    print(f"graph: {ctx.rel(wg.GRAPH)} (read the header)")
    for spec in authority_specs(ctx):
        print(f"spec: {spec}")
    print(f"decisions: {ctx.rel(wg.DECISIONS)}" if wg.DECISIONS in graph.docs
          else f"decisions: none (no {wg.DECISIONS})")
    if (ctx.top / REVIEW_FILE).is_file():
        print(f"review rules: {REVIEW_FILE}")
    print(f"diff: git -C {ctx.top} diff {base}..HEAD")
    for line in floor_lines(ctx):
        print(line)
    for title, block in (("severity:", SEVERITY), ("rules:", REVIEW_RULES), ("probe:", PROBES)):
        print(title)
        for line in block:
            print(line)
    return 0


def cmd_brief(ctx: Context, args) -> int:
    graph, node_id = ctx.graph, args.id
    if args.kind == "review":
        if node_id is not None:
            raise Refusal("brief: review takes no node id: it covers the whole branch")
        return brief_review(ctx)
    if node_id is None:
        raise Refusal(f"brief: {args.kind} needs a node id")
    row = find_row(graph, node_id)
    fields = wg.contract(graph, node_id)
    if fields is None:
        raise Refusal(f"{node_id}: no contract file {ctx.rel('nodes/' + node_id + '.md')}")
    match = WT_RE.search(row.refs)
    wt = ctx.top / match.group(1).strip() if match else None
    if wt is not None and wt.is_dir():
        checkout, branch = wt, ctx.node_branch(node_id)
    elif row.state in ("TODO", "PLANNED"):
        checkout, branch = None, None
    else:
        checkout, branch = ctx.top, ctx.work
    prof = profile(ctx.top)
    print(f"brief: {args.kind} {node_id} — {row.node}")
    print(f"repo: {ctx.top}")
    print(f"node: {ctx.rel('nodes/' + node_id + '.md')}")
    print(f"graph: {ctx.rel(wg.GRAPH)} (read the header)")
    for spec in authority_specs(ctx):
        print(f"spec: {spec}")
    print(f"decisions: {ctx.rel(wg.DECISIONS)}" if wg.DECISIONS in graph.docs
          else f"decisions: none (no {wg.DECISIONS})")
    producers: list[str] = []
    for _, producer in wg.consumed_items(fields.get("Consumes", wg.NONE))[0]:
        if producer not in producers:
            producers.append(producer)
    for producer in producers:
        print(f"consumes from {producer}: {ctx.rel('nodes/' + producer + '.md')}")
    if checkout is None:
        print(f"checkout: not started (run start {node_id})")
    else:
        print(f"checkout: {checkout}")
        print(f"branch: {branch}")
    if (ctx.top / REVIEW_FILE).is_file():
        print(f"review rules: {REVIEW_FILE}")
    print(f"acceptance: {fields.get('Acceptance', wg.NONE)}")
    if prof.get("keep-check"):
        print(f"keep-check: `{prof['keep-check']}`")
    if args.kind == "triage":
        return brief_triage(ctx, graph, node_id, row)
    for title, block in (("rules:", IMPLEMENT_RULES), ("probe:", PROBES), ("report:", IMPLEMENT_REPORT)):
        print(title)
        for line in block:
            print(line)
    return 0


def brief_triage(ctx: Context, graph, node_id: str, row) -> int:
    """The tail of the triage brief: the attempts, the failure, the rules and
    the required report. Prints pointers and the Log; edits no file."""
    archived = [(day, event) for _, day, event in wg.log_entries(graph.docs.get(wg.HISTORY, []))]
    attempts = [(day, event) for day, event in archived + list(graph.log) if event.startswith(f"{node_id} attempt")]
    print("attempts (what has been tried):")
    for day, event in attempts:
        print(f"- {day} {event}")
    if not attempts:
        print(f"- none in the Log of {ctx.rel(wg.GRAPH)} or in {wg.HISTORY}")
    print("failure: the controller appends the failed keep output here; the tool keeps only the Log line above")
    for title, block in (("rules:", TRIAGE_RULES), ("report:", TRIAGE_REPORT)):
        print(title)
        for line in block:
            print(line)
    return 0


def pushed_state(ctx: Context) -> str:
    upstream = git(ctx.top, "rev-parse", "--abbrev-ref", "--symbolic-full-name", f"{ctx.work}@{{upstream}}",
                   check=False)
    if upstream.returncode == 0 and upstream.stdout.strip():
        ref = upstream.stdout.strip()
    elif git_ok(ctx.top, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{ctx.work}"):
        ref = f"origin/{ctx.work}"
    else:
        return "no (no upstream and no origin branch)"
    ahead = int(git_out(ctx.top, "rev-list", "--count", f"{ref}..{ctx.work}"))
    return f"yes ({ref})" if ahead == 0 else f"no ({ahead} ahead of {ref})"


def reviewed_state(ctx: Context) -> str:
    """The head the last `completion review: <sha>` Log entry names, and whether
    it is HEAD of the work branch."""
    shas = [m.group(1) for _, event in ctx.graph.log for m in [REVIEWED_RE.search(event)] if m]
    if not shas:
        return "none"
    sha = shas[-1]
    full = git(ctx.top, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}", check=False)
    if full.returncode != 0:
        return f"{sha} (not a commit of this repo)"
    reviewed, head = full.stdout.strip(), git_out(ctx.top, "rev-parse", ctx.work)
    if reviewed == head:
        return f"{sha} (HEAD)"
    count = int(git_out(ctx.top, "rev-list", "--count", f"{reviewed}..{ctx.work}"))
    names = git_out(ctx.top, "diff", "--name-only", reviewed, ctx.work).splitlines()
    prefix = "" if ctx.dir == "." else ctx.dir + "/"
    only_graph = bool(names) and all(name.startswith(prefix) for name in names)
    since = f"{count} commit{'' if count == 1 else 's'} since"
    return (f"{sha} (not HEAD {head[:len(sha)]}; {since}, "
            + ("graph files only" if only_graph else "files outside the graph changed") + ")")


def branch_link(ctx: Context) -> str | None:
    """The web address of the work branch when the origin URL is a GitHub URL."""
    url = git(ctx.top, "remote", "get-url", "origin", check=False)
    match = GITHUB_RE.match(url.stdout.strip()) if url.returncode == 0 else None
    return f"https://github.com/{match.group(1)}/{match.group(2)}/tree/{ctx.work}" if match else None


def pull_request(ctx: Context) -> tuple[str, str | None]:
    """(the pull request state, a note). Never fails: no gh, no login, no pull
    request and unreadable output all read as no pull request."""
    if not shutil.which("gh"):
        return "no pull request", "gh is not installed; the pull request state was not read"
    try:
        done = subprocess.run(["gh", "pr", "view", "--json", PR_FIELDS], cwd=ctx.top, capture_output=True,
                              text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=GH_TIMEOUT,
                              env=clean_env())
        data = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        data = None
    if not isinstance(data, dict):
        return "no pull request", None
    tally: dict[str, int] = {}
    for item in data.get("statusCheckRollup") or []:
        key = str(item.get("conclusion") or item.get("state") or item.get("status") or "UNKNOWN")
        tally[key] = tally.get(key, 0) + 1
    checks = ", ".join(f"{k} {tally[k]}" for k in sorted(tally)) or "none"
    return (f"#{data.get('number')} {data.get('state')} · draft {'yes' if data.get('isDraft') else 'no'} · "
            f"mergeable {data.get('mergeable')} · merge state {data.get('mergeStateStatus')} · "
            f"checks {checks} · {data.get('url')}"), None


def cmd_report(ctx: Context, args) -> int:
    graph = ctx.graph
    tally = {name: 0 for name in STATES}
    for row in graph.rows:
        key = row.state.split("(")[0]
        tally[key] = tally.get(key, 0) + 1
    shown = ("TODO", *(("PLANNED",) if tally["PLANNED"] else ()), "IN-PROGRESS", "DONE", "DROPPED")
    print("states: " + " · ".join(f"{name} {tally[name]}" for name in shown))
    closed = [(r, "") for r in graph.rows if r.state == "DONE"]
    closed += [(r, " (history.md)") for r in graph.history if r.state == "DONE"]
    for row, where in closed:
        print(f"closed: {row.id} {row.refs.split(';')[0].strip() or wg.NONE}{where}")
    if not closed:
        print(f"closed: {wg.NONE}")
    if wg.DECISIONS in graph.docs:
        tally = {"approved": 0, "proposed": 0, "open": 0, "replaced": 0}
        for decision in wg.decisions(graph):
            if decision.kind in ("proposed", "open"):
                print(f"decision {decision.kind}: {decision.id} {decision.decision}")
            if decision.kind in tally:
                tally[decision.kind] += 1
        print("decisions: " + " · ".join(f"{name} {count}" for name, count in tally.items()))
    else:
        print(f"decisions: none (no {wg.DECISIONS})")
    backlog = wg.read_lines(graph.root / BACKLOG)
    for line in backlog or []:
        if line.strip():
            print(f"backlog: {line.rstrip()}")
    entries = [(date, event) for date, event in graph.log if "not run" in event.lower()]
    for date, event in entries:
        print(f"not run: {date} {event}")
    if not entries:
        print(f"not run: {wg.NONE}")
    print(f"graph: {ctx.rel(wg.GRAPH)}")
    print(f"work branch: {ctx.work}")
    link = branch_link(ctx)
    if link:
        print(f"branch link: {link}")
    print(f"pushed: {pushed_state(ctx)}")
    print(f"last reviewed head: {reviewed_state(ctx)}")
    for line in floor_lines(ctx):
        print(line)
    state, note = pull_request(ctx)
    print(f"pull request: {state}")
    if note:
        print(f"note: {note}")
    return 0


COMMANDS = {"start": cmd_start, "keep": cmd_keep, "drop": cmd_drop, "log": cmd_log, "decide": cmd_decide,
            "approve": cmd_approve, "brief": cmd_brief, "report": cmd_report}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="work_graph.py", description=__doc__.splitlines()[0],
        epilog="Every command checks the graph first and refuses an invalid graph.")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    def add(name: str, text: str, node: bool = False, pushes: bool = True) -> argparse.ArgumentParser:
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("graph", type=Path, help="the path of graph.md (or decisions.md for decide/approve)")
        if node:
            command.add_argument("id", help="the node id")
        command.add_argument("--dry-run", action="store_true", help="print the actions, change nothing")
        if pushes:
            command.add_argument("--no-push", action="store_true",
                                 help="do not push the work branch after the commit")
        return command

    start = add("start", "open a ready node: checkout and branch; refused until D1 of decisions.md is approved "
                "(Gate 1); runs no check", node=True)
    start.add_argument("--resume", action="store_true",
                       help="re-attach a missing checkout for an IN-PROGRESS node from its branch")
    add("keep", "grade the merged tree and land the node, or log a failed attempt (exit 1; the node stays "
        "IN-PROGRESS; run the triage brief); a merge conflict is a refusal that counts no attempt", node=True)
    drop = add("drop", "set an open node DROPPED(<evidence>) and remove its checkout/branch if started", node=True)
    drop.add_argument("--reason", required=True, help="evidence for dropping the node (e.g. `see D5`)")
    log = add("log", "append a dated Log entry")
    log.add_argument("entry", help=f"the entry; the row is at most {wg.LOG_ENTRY_CAP} characters")
    decide = add("decide", f"append a row to {wg.DECISIONS} and print its id; the row is proposed unless --open "
                 "or --words is given; a new file gets the standard row D1 first")
    decide.add_argument("decision", help="the decision, in one line")
    decide.add_argument("--by", required=True, choices=list(wg.DECISION_BY), help="who made the decision")
    decide.add_argument("--reason", required=True, help="why")
    decide.add_argument("--open", action="store_true", help="the row is open: the operator decides it later")
    decide.add_argument("--replaces", metavar="D<n>", help="the row this decision replaces (never D1)")
    decide.add_argument("--words", metavar="WORDS",
                        help="the operator's words: the row is approved today (with --by operator)")
    approve = add("approve", f"set rows of {wg.DECISIONS} that are proposed or open approved, in one commit; D1 "
                  "only in the same call as, or after, every other proposed row (Gate 1)")
    approve.add_argument("ids", nargs="+", metavar="id", help="the row ids (D<n> ...), or `all`: every proposed row")
    approve.add_argument("--words", required=True, metavar="WORDS", help="the operator's words of approval")
    brief = add("brief", "print a subagent brief made of pointers: implement or triage for one node, review for the "
                "whole branch", pushes=False)
    brief.add_argument("id", nargs="?", help="the node id (implement and triage)")
    brief.add_argument("--kind", required=True, choices=["implement", "triage", "review"])
    add("report", "states, closed nodes, decisions, backlog, branch and pull request", pushes=False)
    return parser


def load_standalone_ledger(path: Path):
    """Load decisions.md directly without graph.md, for decide/approve before plan-work or after close."""
    doc = wg.read_doc(path)
    docs = {wg.DECISIONS: doc[0]} if doc is not None else {}
    newlines = {wg.DECISIONS: doc[1]} if doc is not None else {}
    graph = wg.Graph(path=path.parent / wg.GRAPH, docs=docs, newlines=newlines,
                     settings={}, rows=[], history=[], log=[], missing=True)
    defects: list[str] = []
    if doc is not None:
        for i, line in enumerate(doc[0], 1):
            if wg.CONFLICT_RE.match(line.rstrip()):
                defects.append(f"{wg.DECISIONS}:{i}: conflict marker; resolve the merge first")
                break
        if not defects:
            defects = wg.decision_defects(graph)
    return graph, defects


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command in ("decide", "approve") and args.graph.name == wg.DECISIONS:
        graph, defects = load_standalone_ledger(args.graph)
        if defects:
            for defect in defects:
                print(defect)
            print(f"{args.graph}: the ledger is not valid; {args.command} refused")
            return 1
    else:
        graph = wg.load(args.graph)
        defects = wg.check(graph)
        if defects:
            for defect in defects:
                print(defect)
            print(f"{args.graph}: the graph is not valid; {args.command} refused")
            return 1
    try:
        return COMMANDS[args.command](context(graph, args.dry_run), args)
    except Refusal as err:
        print(err)
        return err.code


if __name__ == "__main__":
    sys.exit(main())
