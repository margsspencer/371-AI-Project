"""Plain-Python helpers for the Streamlit app (kept separate so they can be unit-tested)."""

from __future__ import annotations

from dataclasses import dataclass, field

from gradplanner.audit import Audit, run_audit
from gradplanner.models import Catalog
from gradplanner.planner import StudentProfile, plan_for_student, validate_plan
from gradplanner.planner.plan import Plan
from gradplanner.planner.replan import PlanDiff, diff_plans, record_term
from gradplanner.planner.requirements import PlannerSettings
from gradplanner.planner.ap import apply_ap
from gradplanner.planner.student import AbroadTerm, ApExam, CompletedCourse, OutsideCourse
from gradplanner.planner.terms import Term
from gradplanner.recommender import Recommender, career_query
from gradplanner.recommender.tfidf import Recommendation, business_skip

SUPPORT_TEXT = {
    "full": "All requirements are planned automatically.",
    "partial": "Some requirements need an advisor; they show as 'advisor review' in the audit.",
    "none": "Requirements are written as paragraphs in the Bulletin; only the core curriculum is planned.",
}
STATUS_ICON = {"done": "✅", "in_progress": "🔄", "planned": "🗓️", "remaining": "⬜", "review": "❓"}
STATUS_TEXT = {"done": "done", "in_progress": "in progress", "planned": "planned",
               "remaining": "remaining", "review": "advisor review"}


def program_label(catalog: Catalog, pid: str) -> str:
    p = catalog.programs[pid]
    mark = {"full": "", "partial": " · some advisor review", "none": " · core only"}[p.support]
    return f"{p.name}{mark}"


def program_ids(catalog: Catalog, kind: str | None = None) -> list[str]:
    """Program ids alphabetical by name; only majors or only minors if `kind` is given."""
    return sorted((pid for pid, p in catalog.programs.items() if kind is None or p.type == kind),
                  key=lambda pid: catalog.programs[pid].name.lower())


def term_options(first: Term, years: int = 6) -> list[str]:
    """Fall and Spring terms for `years` school years starting at `first`."""
    out, t = [], first
    while len(out) < years * 2:
        out.append(str(t))
        t = t.next()
    return out


def course_label(catalog: Catalog, cid: str) -> str:
    c = catalog.courses.get(cid)
    return f"{cid} – {c.title}" if c else cid


def build_profile(*, name: str, majors: list[str], minors: list[str], entry: str, next_term: str, graduation: str,
                  max_hours: float, summer: bool, language_needed: int, completed: list[str],
                  ap_credit: list[str], in_progress: list[str], outside: list[dict],
                  interests: list[str], career: str | None, career_text: str, abroad: bool = False,
                  abroad_terms: list[str] = (), abroad_program: str = "wfu",
                  abroad_location: str = "", overload: bool = False, overload_hours: float = 19,
                  overload_terms: int = 2, language: str = "", language_placement: str = "",
                  ap_exams: list[dict] = (), registered: dict[str, str] | None = None,
                  abroad_done: bool = False, waived: list[str] = (),
                  core_done: list[str] = ()) -> StudentProfile:   # abroad_done is only remembered by the form
    """A profile from the sidebar form. Raises ValueError with a readable message on bad input."""
    if not majors:
        raise ValueError("Choose at least one major.")
    if abroad and not abroad_terms:
        raise ValueError("Choose the semester(s) you'll study abroad.")
    entry_t, next_t, grad_t = Term.parse(entry), Term.parse(next_term), Term.parse(graduation)
    if next_t < entry_t:
        raise ValueError("The first semester to plan can't be before your first semester at Wake Forest.")
    if grad_t < next_t:
        raise ValueError("The graduation semester can't be before the first semester to plan.")
    overlap = set(completed + ap_credit) & set(in_progress)
    if overlap:
        raise ValueError(f"Listed as both completed and in progress: {', '.join(sorted(overlap))}.")
    done = [CompletedCourse(c) for c in completed] + [CompletedCourse(c, "ap") for c in ap_credit
                                                       if c not in completed]
    rows = []
    for r in outside:
        nm = str(r.get("name") or "").strip()
        hours = r.get("hours")
        if not nm or hours in (None, "") or hours != hours:     # skip empty / NaN rows
            continue
        rows.append(OutsideCourse(nm, float(hours), r.get("counts_for") or None, r.get("source") or "wfu"))
    exams = []
    for r in ap_exams:
        score = r.get("score")
        if r.get("exam") and score is not None and score == score:      # skip empty / NaN rows
            exams.append(ApExam(str(r["exam"]), int(score)))
    return apply_ap(StudentProfile(
        name=name.strip() or "Student (fictional)", program=majors[0],
        other_programs=list(majors[1:]) + list(minors), entry_term=entry_t, next_term=next_t,
        graduation_term=grad_t, max_hours_per_term=max_hours, include_summer=summer,
        language_courses_needed=language_needed, language=language or None,
        language_placement=(language_placement or None) if language else None, completed=done, in_progress=list(in_progress),
        outside_courses=rows, interests=list(interests),
        waived=list(waived), core_done=list(core_done),
        registered={c: Term.parse(t) for c, t in (registered or {}).items()
                    if c not in completed and Term.parse(t) >= next_t}, career=career or None, career_text=career_text.strip(),
        abroad=[AbroadTerm(Term.parse(t), abroad_program, abroad_location.strip())
                for t in (abroad_terms if abroad else [])],
        overload_hours=float(overload_hours) if overload else 0, overload_terms=int(overload_terms),
        ap_exams=exams))


def profile_to_form(st: StudentProfile, catalog: Catalog) -> dict:
    """Form defaults from a loaded (sample) profile."""
    kinds = {p: catalog.programs[p].type if p in catalog.programs else "major" for p in st.programs}
    return {
        "name": st.name, "majors": [p for p in st.programs if kinds[p] == "major"],
        "minors": [p for p in st.programs if kinds[p] == "minor"], "entry": str(st.entry_term), "next_term": str(st.next_term),
        "graduation": str(st.graduation_term), "max_hours": float(st.max_hours_per_term),
        "summer": st.include_summer, "language_needed": st.language_courses_needed,
        "language": st.language or "", "language_placement": st.language_placement or "",
        "completed": [c.course for c in st.completed if c.source == "wfu"],
        "ap_credit": [c.course for c in st.completed if c.source != "wfu" and not c.from_exam],
        "ap_exams": [{"exam": a.exam, "score": a.score} for a in st.ap_exams],
        "in_progress": list(st.in_progress),
        "outside": [{"name": o.name, "hours": o.hours, "counts_for": o.counts_for or ""}
                    for o in st.outside_courses if not o.from_exam],
        "interests": list(st.interests), "registered": {c: str(t) for c, t in st.registered.items()},
        "waived": list(st.waived), "core_done": list(st.core_done), "career": st.career or "", "career_text": st.career_text,
        "abroad": bool(st.abroad), "abroad_done": False, "abroad_terms": [str(a.term) for a in st.abroad],
        "abroad_program": st.abroad[0].program if st.abroad else "wfu",
        "abroad_location": st.abroad[0].location if st.abroad else "",
        "overload": st.overload_hours > 0, "overload_hours": float(st.overload_hours or 19),
        "overload_terms": int(st.overload_terms),
    }


@dataclass
class Result:
    student: StudentProfile
    plan: Plan
    problems: list[str]                       # independent checker findings (empty = valid)
    audit: Audit
    recommendations: list[Recommendation] = field(default_factory=list)
    goal_label: str = ""
    diff: PlanDiff | None = None              # compared with the previous plan (re-planning)
    diff_title: str = ""


CHANGE_ICON = {"done": "✅", "failed": "❌", "retake": "🔁", "moved": "↔️", "added": "➕", "removed": "➖"}


def run_all(catalog: Catalog, student: StudentProfile, recommender: Recommender | None = None,
            time_limit: float = 10, top_n: int = 5, settings: PlannerSettings | None = None,
            previous: Plan | None = None, outcomes: dict[str, str] | None = None,
            recorded: Term | None = None) -> Result:
    """Recommend, plan, check, and audit: the whole flow behind the 'Make my plan' button.
    With `previous`, the new plan keeps that plan's choices where it can and the result
    lists what changed (`recorded` + `outcomes`: the semester that was just finished)."""
    recs, relevance, label = [], None, ""
    query, label = career_query(student.career, student.career_text)
    if query:
        rec = recommender or Recommender(catalog)
        recs = rec.recommend(query, student.programs, student.completed_ids, top_n, label,
                             skip=business_skip(catalog, student))
        relevance = rec.scores(query)
    usable = previous if previous is not None and previous.ok else None
    plan = plan_for_student(catalog, student, settings, time_limit=time_limit, relevance=relevance, previous=usable)
    problems = validate_plan(plan, catalog, student, settings) if plan.ok else []
    audit = run_audit(catalog, student, plan if plan.ok else None, settings)
    res = Result(student, plan, problems, audit, recs, label)
    if usable and plan.ok:
        res.diff = diff_plans(usable, plan, outcomes, recorded)
        res.diff_title = (f"After {recorded}" if recorded else "Compared with your previous plan")
    return res


def record_and_replan(catalog: Catalog, previous: Result, outcomes: dict[str, str],
                      recommender: Recommender | None = None, **kw) -> Result:
    """Mark the plan's first semester (passed / failed / dropped per item), then re-plan."""
    after = record_term(previous.student, previous.plan, outcomes)
    return run_all(catalog, after, recommender, previous=previous.plan, outcomes=outcomes,
                   recorded=previous.plan.terms[0].term, **kw)
