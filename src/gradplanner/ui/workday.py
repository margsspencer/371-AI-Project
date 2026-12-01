"""Read a pasted Workday academic-record course list into course ids.

Workday lists each course as a small record, and repeats it under every requirement it satisfies:

    CSC 111 - Introduction to Comp. Science (Repeat)     <- course line, with optional tags
    2024 Summer Second Half of Term (07/08/2024-...)     <- term
    4                                                    <- hours
    A                                                    <- grade ("Transfer Credit" for transfers)

Section headings ("Division I. Humanities", "Satisfied", "In Progress") are ignored: a course is
in progress only if its own line says "(In Progress)". Single-line rows (course, hours, grade on one
line, separated by tabs or spaces) work too.

  * grade F / WF / W / NC / U / I → no credit, skipped
  * "(In Progress)"               → in progress this semester, or "registered" if its term is later
                                    than the current semester (Workday lists both as "In Progress")
  * "(Transfer Credit)"           → transfer credit
  * cross-listed "AAS 106/ HST 110" → the first code found in the Bulletin
  * codes not in this year's Bulletin → returned in `unknown`
  * requirement headings ("Division III. Fine Arts" + "Satisfied" / "In Progress") → `core_done`:
    Workday is the student's own degree audit, so what it marks met is taken as met
  * a "Cultural Diversity Requirement" heading means the student follows a pre-2026 catalog (no
    21st-Century Stewardship requirements) → `older_catalog`
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from gradplanner.planner.terms import Term

ONE = r"[A-Z]{2,4}\s?\d{3}[A-Z]?"
COURSE_LINE = re.compile(rf"^\s*({ONE}(?:\s*/\s*{ONE})*)(?![\w])(.*)$")
CODE = re.compile(r"([A-Z]{2,4})\s?(\d{3}[A-Z]?)")
NO_CREDIT = {"F", "WF", "W", "NC", "U", "I", "WD"}
PASS = re.compile(r"^(?:[A-D][+-]?|P|S|CR)$")
CELL_SPLIT = re.compile(r"\t|\s{2,}|\|")
IN_PROGRESS = re.compile(r"in[\s-]*progress|registered|enrolled", re.IGNORECASE)
TRANSFER = re.compile(r"transfer", re.IGNORECASE)
DETAIL_LINE = re.compile(r"\bTerm\b|^\d+(\.\d+)?$|^(?:[A-D][+-]?|P|S|CR|F|WF|W|NC|U|I|WD)$|^Transfer Credit", re.IGNORECASE)


HEADINGS = [(re.compile(rx, re.IGNORECASE), cid) for rx, cid in [
    (r"^Basic:\s*First Year Seminar", "BASIC-FYS"), (r"^Basic:\s*Writing", "BASIC-WRI"),
    (r"^Basic:\s*Foreign Language", "BASIC-LANG"), (r"^Basic:\s*Lifestyles", "BASIC-HES"),
    (r"^Division I\.", "DIV-I"), (r"^Division II\.", "DIV-II"), (r"^Division III\.", "DIV-III"),
    (r"^Division IV\.", "DIV-IV"), (r"^Division V\.", "DIV-V"), (r"^Quantitative Reasoning Requirement", "QR")]]
OLD_CATALOG = re.compile(r"^Cultural Diversity Requirement", re.IGNORECASE)
MET = {"satisfied", "in progress"}

TERM = re.compile(r"\b(\d{4})\s+(Fall|Spring|Summer)\b", re.IGNORECASE)


def current_term(today: date | None = None) -> Term:
    """The semester happening now: August-December is Fall, January-July is Spring (summer counts as
    the spring just ended, so the next semester to plan is Fall)."""
    today = today or date.today()
    return Term("fall", today.year) if today.month >= 8 else Term("spring", today.year)


@dataclass
class WorkdayResult:
    completed: list[str] = field(default_factory=list)
    in_progress: list[str] = field(default_factory=list)      # this semester
    registered: dict[str, str] = field(default_factory=dict)  # course -> later semester ("Spring 2027")
    core_done: list[str] = field(default_factory=list)        # core requirements Workday marks met / in progress
    older_catalog: bool = False                                # follows a pre-2026 catalog (Cultural Diversity heading)
    current: str = ""                                          # the current semester used to tell them apart
    transfer: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)       # failed / withdrawn (and never passed later)
    unknown: list[str] = field(default_factory=list)       # not in this year's Bulletin


def _codes(text: str) -> list[str]:
    return [f"{m.group(1)} {m.group(2)}" for m in CODE.finditer(text)]


def parse_workday(text: str, known: set[str], today: date | None = None) -> WorkdayResult:
    lines = [ln.rstrip() for ln in text.splitlines()]
    passed, current, transfer, failed, unknown = {}, {}, {}, {}, {}
    i = 0
    while i < len(lines):
        m = COURSE_LINE.match(lines[i])
        i += 1
        if not m:
            continue
        codes = _codes(m.group(1))
        rest = m.group(2)
        # the record's detail lines follow the course line (term, hours, grade)
        detail = []
        while i < len(lines) and len(detail) < 5 and lines[i].strip() and DETAIL_LINE.search(lines[i].strip()) \
                and not COURSE_LINE.match(lines[i]):
            detail.append(lines[i].strip())
            i += 1
        cid = next((c for c in codes if c in known), None)
        if cid is None:
            unknown[codes[0]] = None
            continue
        cells = [c.strip() for c in CELL_SPLIT.split(rest)] + detail
        if IN_PROGRESS.search(rest):
            found = TERM.search(" ".join([rest] + detail))
            current[cid] = Term.parse(f"{found.group(2).capitalize()} {found.group(1)}") if found else None
        elif TRANSFER.search(rest) or any(TRANSFER.search(d) for d in detail):
            transfer[cid] = None
        elif any(c.upper() in NO_CREDIT for c in cells) or re.search(r"withdr[ae]w|\bfailed\b", rest, re.I):
            failed[cid] = None
        else:
            passed[cid] = None
    res = WorkdayResult()
    res.completed = list(passed)
    res.transfer = [c for c in transfer if c not in passed]
    core_done, older = [], False
    for i, line in enumerate(lines):
        heading = line.strip()
        nxt = next((x.strip() for x in lines[i + 1:i + 3] if x.strip()), "").lower()
        if OLD_CATALOG.match(heading):
            older = True
        for rx, cid in HEADINGS:
            if rx.match(heading) and nxt in MET and cid not in core_done:
                core_done.append(cid)
    res.core_done, res.older_catalog = core_done, older
    now = current_term(today)
    res.current = str(now)
    for cid, term in current.items():
        if cid in passed or cid in transfer:
            continue
        if term is not None and now < term:
            res.registered[cid] = str(term)             # signed up for a later semester
        else:
            res.in_progress.append(cid)
    res.skipped = [c for c in failed if c not in passed and c not in transfer and c not in current]
    res.unknown = list(unknown)
    return res
