"""Deacon Desktop: the web app.

Run with:
    streamlit run src/gradplanner/ui/app.py

Flow: home page → "Make my plan" page (profile form) → plan, career picks, and degree audit tabs.
Fictional students only; advisory only.
"""

from __future__ import annotations

import re
import sys
from html import escape
from pathlib import Path

# Make `gradplanner` importable when the package isn't installed (e.g. on Streamlit Community Cloud).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yaml

from gradplanner import auth, config
from gradplanner.db.store import default_db_path, load_catalog
from gradplanner.planner import load_profile
from gradplanner.planner.ap import ap_awards, exam_names
from gradplanner.planner.student import ApExam
from gradplanner.planner.requirements import LANGUAGE_DONE, load_settings, program_problems, rule_or
from gradplanner.planner.terms import Term
from gradplanner.recommender import Recommender, load_careers
from gradplanner.recommender.tfidf import WEAK_SCORE
from gradplanner.export import plan_to_csv, plan_to_ics
from gradplanner.planner.replan import OUTCOMES, item_key
from gradplanner.planner.student import profile_to_dict
from gradplanner.ui.workday import parse_workday
from gradplanner.ui.style import CSS, hero_html, home_html, steps_html, student_html
from gradplanner.ui.helpers import (CHANGE_ICON, STATUS_ICON, STATUS_TEXT, SUPPORT_TEXT, build_profile, course_label,
                                    profile_to_form, program_ids, program_label, record_and_replan, run_all,
                                    term_options)

SAMPLES_DIR = config.PROJECT_ROOT / "samples"
ADVISORY = ("**Advisory only.** This planner reads the 2026-27 Undergraduate Bulletin. Confirm every plan "
            "with your academic advisor and the current Bulletin. Use fictional student data only.")
TERM_COLUMNS = {"Course": st.column_config.TextColumn(width="small"),
                "Title": st.column_config.TextColumn(width="medium"),
                "Hours": st.column_config.NumberColumn(width=50, format="%g"),
                "Counts toward": st.column_config.TextColumn(width="medium")}
PLAN_STATUS = {"optimal": "Best plan found", "feasible": "Good plan (time ran out before proving it's the best)"}

st.set_page_config(page_title="Deacon Desktop", page_icon="🎓", layout="wide", initial_sidebar_state="collapsed")
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_resource(show_spinner="Loading the Bulletin database...")
def catalog():
    return load_catalog()


@st.cache_resource
def settings():
    return load_settings(catalog())


@st.cache_resource(show_spinner="Reading course descriptions...")
def recommender():
    return Recommender(catalog())


# ---------------------------------------------------------------- form state

BLANK = {"name": "New Student (fictional)", "majors": ["CSC-BS"], "minors": [], "entry": "Fall 2026", "next_term": "Fall 2026",
         "graduation": "Spring 2030", "max_hours": 17.0, "summer": False, "language_needed": 1,
         "language": "", "language_placement": "",
         "completed": [], "ap_credit": [], "in_progress": [], "outside": [], "interests": [], "ap_exams": [],
         "registered": {}, "waived": [], "core_done": [], "career": "", "career_text": "", "abroad": False, "abroad_done": False, "abroad_terms": [], "abroad_program": "wfu",
         "abroad_location": "", "overload": False, "overload_hours": 19.0, "overload_terms": 2}
ABROAD_PROGRAMS = {"wfu": "Wake Forest program (e.g. Worrell House, Casa Artom, Flow House)",
                   "affiliate": "Affiliate (non-Wake Forest) program: transfer credit"}


def load_form(values: dict, keep_result: bool = False) -> None:
    for k, v in values.items():
        st.session_state[f"f_{k}"] = v
    st.session_state.outside_df = pd.DataFrame(values["outside"] or [], columns=["name", "hours", "counts_for"])
    st.session_state.pop("outside_editor", None)      # old table edits would apply to the new rows
    st.session_state.ap_df = pd.DataFrame(values.get("ap_exams") or [], columns=["exam", "score"])
    st.session_state.pop("ap_editor", None)
    st.session_state._outside_rows = values["outside"] or []
    st.session_state._ap_rows = values.get("ap_exams") or []
    if not keep_result:
        st.session_state.pop("result", None)
        st.session_state.pop("needs_room", None)


def sample_files() -> dict[str, str]:
    return {load_profile(p).name: str(p) for p in sorted(SAMPLES_DIR.glob("*.yaml"))}


STEPS = ["Your program", "Courses taken", "AP, language & abroad", "Career goal"]


def apply_pending(cat) -> None:
    """Load the blank profile the first time, and any profile waiting from a re-plan or sign-in."""
    if "pending_form" in st.session_state:
        load_form(st.session_state.pop("pending_form"), keep_result=True)
    elif "f_name" not in st.session_state:
        load_form(BLANK)
    # Streamlit forgets a widget's value when its step isn't on screen; re-assigning keeps it.
    for k in [k for k in st.session_state if k.startswith("f_")]:
        st.session_state[k] = st.session_state[k]


def current_form() -> dict:
    """The profile as the form currently holds it (works even when no step is on screen)."""
    form = {**BLANK, **{k[2:]: st.session_state[k] for k in st.session_state if k.startswith("f_")}}
    form["outside"] = st.session_state.get("_outside_rows", [])
    form["ap_exams"] = st.session_state.get("_ap_rows", [])
    return form


def step_header(step: int) -> None:
    dots = "".join(f'<div class="gp-dot{" on" if i == step else " done" if i < step else ""}">'
                   f'<b>{i + 1}</b><span>{name}</span></div>' for i, name in enumerate(STEPS))
    st.markdown(f'<div class="gp-stepper">{dots}</div>', unsafe_allow_html=True)


def profile_step(cat, step: int) -> None:
    """Draw one step of the profile form. Answers live in st.session_state["f_*"]."""
    careers = load_careers()
    terms = term_options(Term("fall", 2022), years=9)
    courses = sorted(cat.courses)
    fmt = lambda c: course_label(cat, c)          # noqa: E731
    plabel = lambda p: program_label(cat, p)       # noqa: E731
    step_header(step)

    if step == 0:
        samples = sample_files()
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        choice = c1.selectbox("Start from", ["Blank profile"] + list(samples), key="start_from")
        if c2.button("Load", use_container_width=True):
            load_form(BLANK if choice == "Blank profile" else profile_to_form(load_profile(samples[choice]), cat))
            st.rerun()
        st.text_input("Name (fictional)", key="f_name")
        c1, c2 = st.columns(2)
        c1.multiselect("Major(s)", program_ids(cat, "major"), format_func=plabel, key="f_majors", max_selections=2,
                       help="Up to two majors. The first one is your main major.")
        c2.multiselect("Minor(s)", program_ids(cat, "minor"), format_func=plabel, key="f_minors", max_selections=2,
                       help="Optional. A course may count toward a major and a minor at the same time.")
        waivable = sorted({o for pid in st.session_state.get("f_majors", []) + st.session_state.get("f_minors", [])
                           for g in cat.programs[pid].groups for it in g.items if it.kind == "course"
                           for o in it.options})
        st.session_state.f_waived = [c for c in st.session_state.get("f_waived", []) if c in waivable]
        c1, c2, c3, c4 = st.columns(4)
        c1.selectbox("First semester at WFU", terms, key="f_entry")
        c2.selectbox("First semester to plan", terms, key="f_next_term")
        c3.selectbox("Graduate by", terms, key="f_graduation")
        c4.number_input("Max hours / semester", 12.0, 17.0, step=1.0, format="%.0f", key="f_max_hours",
                        help="The Bulletin allows up to 17 hours without special permission.")
        st.multiselect("Required courses my degree doesn't require", waivable, format_func=fmt, key="f_waived",
                       help="This planner uses the 2026-27 Bulletin. If you started earlier, your catalog year may "
                            "require different courses (for example, CSC 270 and CSC 280 are newer requirements). "
                            "Choose any required course your own degree audit does not ask for.")
        st.multiselect("Core requirements already met in my degree audit", [c.id for c in cat.core], key="f_core_done",
                       format_func=lambda cid: next(c.name for c in cat.core if c.id == cid),
                       help="Filled in automatically when you paste from Workday on the next step. Anything listed "
                            "here is treated as done and is not planned.")
        if Term.parse(st.session_state.get("f_entry", "Fall 2026")) < Term("fall", 2026):
            st.caption("You started before Fall 2026, so your degree may follow an older Bulletin than this planner "
                       "(2026-27). Use the two boxes above to remove requirements your own degree audit doesn't have.")
        # Summer courses and overloads only appear when a plan didn't fit (or the profile already uses them).
        if st.session_state.get("needs_room") or st.session_state.get("f_summer") or st.session_state.get("f_overload"):
            st.caption("Your plan didn't fit in regular semesters. These can make room:")
            st.checkbox("Allow summer courses", key="f_summer")
            if st.checkbox("Allow overloads if needed", key="f_overload",
                           help="More than 17 hours in a semester needs permission (Bulletin). The planner "
                                "overloads only when the plan can't fit otherwise, and never in summer or abroad."):
                c1, c2, _ = st.columns(3)
                c1.number_input("Up to (hours)", 18.0, 21.0, step=1.0, format="%.0f", key="f_overload_hours")
                c2.number_input("In at most (semesters)", 1, 4, key="f_overload_terms")

    elif step == 1:
        workday_import(cat)
        st.multiselect("Completed at Wake Forest", courses, format_func=fmt, key="f_completed")
        st.multiselect("In progress this semester", courses, format_func=fmt, key="f_in_progress",
                       help="This semester's courses. The plan assumes you pass these.")
        reg = st.session_state.get("f_registered") or {}
        if reg:
            by_term: dict[str, list[str]] = {}
            for c, t in reg.items():
                by_term.setdefault(t, []).append(c)
            st.info("**Already registered for a later semester** (kept in that semester of your plan): "
                    + "; ".join(f"{t}: {', '.join(sorted(cs))}" for t, cs in sorted(by_term.items(),
                                key=lambda kv: Term.parse(kv[0]).sort_key)), icon="🗓️")
            st.button("Clear registered courses", on_click=clear_registered)
        st.multiselect("Other AP / transfer credit (by course)", courses, format_func=fmt, key="f_ap_credit",
                       help="Course credit not covered by the AP exams table (next step), e.g. transfer courses. "
                            "AP and transfer credit can't count for divisional or 21st-century core requirements.")
        st.caption("Other finished courses (core classes, electives) and what they count for:")
        core_ids = [""] + [c.id for c in cat.core]
        if "outside_editor" not in st.session_state:           # coming back to this step: start from what was saved
            st.session_state.outside_df = pd.DataFrame(st.session_state.get("_outside_rows") or [],
                                                       columns=["name", "hours", "counts_for"])
        outside = st.data_editor(
            st.session_state.outside_df, num_rows="dynamic", use_container_width=True, key="outside_editor",
            column_config={"name": st.column_config.TextColumn("Course"),
                           "hours": st.column_config.NumberColumn("Hours", min_value=0, max_value=20, step=0.5),
                           "counts_for": st.column_config.SelectboxColumn("Counts for", options=core_ids)})
        st.session_state._outside_rows = outside.to_dict("records")

    elif step == 2:
        left, right = st.columns(2, gap="large")
        with left:
            ap = ap_section(st)
        with right:
            language_section(st, cat, ap)
            abroad_section(terms)

    else:
        st.subheader("Career goal")
        left, right = st.columns(2, gap="large")
        with left:
            st.selectbox("Career", [""] + list(careers), key="f_career",
                         format_func=lambda c: careers[c].label if c else "(none)")
            st.text_input("In your own words (optional)", key="f_career_text", placeholder="e.g. AI for healthcare")
        with right:
            st.multiselect("Electives I definitely want", courses, format_func=fmt, key="f_interests")


ABROAD_CHOICES = {"none": "No, I don't plan to study abroad", "done": "I already studied abroad",
                  "plan": "Yes, I plan to study abroad"}


def abroad_section(terms: list[str]) -> None:
    """Study abroad: not going, already went (its courses are in the course list), or going."""
    st.subheader("Study abroad")
    current = "plan" if st.session_state.get("f_abroad") else "done" if st.session_state.get("f_abroad_done") else "none"
    choice = st.radio("Study abroad", list(ABROAD_CHOICES), format_func=ABROAD_CHOICES.get, key="abroad_choice",
                      index=list(ABROAD_CHOICES).index(current), label_visibility="collapsed",
                      help="Most Wake Forest students go during junior year.")
    st.session_state.f_abroad, st.session_state.f_abroad_done = choice == "plan", choice == "done"
    if choice == "done":
        st.caption("Nothing more to enter: courses you took abroad belong in your completed or transfer courses "
                   "(step 2), and the plan won't schedule another abroad semester.")
    if choice != "plan":
        st.session_state.pop("_abroad_defaulted", None)
        return
    plan_terms = [t for t in terms if Term.parse(st.session_state.f_next_term)
                  <= Term.parse(t) <= Term.parse(st.session_state.f_graduation)]
    if not st.session_state.get("_abroad_defaulted"):        # suggest junior spring once, then leave the choice alone
        st.session_state._abroad_defaulted = True
        junior_spring = f"Spring {Term.parse(st.session_state.f_entry).year + 3}"
        st.session_state.f_abroad_terms = [junior_spring] if junior_spring in plan_terms else []
    st.session_state.f_abroad_terms = [t for t in st.session_state.f_abroad_terms if t in plan_terms]
    st.multiselect("Semester(s) abroad", plan_terms, key="f_abroad_terms", max_selections=2)
    st.radio("Program", list(ABROAD_PROGRAMS), format_func=ABROAD_PROGRAMS.get, key="f_abroad_program")
    st.text_input("Where (optional)", key="f_abroad_location", placeholder="e.g. London")
    st.caption("Abroad courses are planned toward divisionals, the language requirement, and up to 6 hours "
               "of your major/minor (department limits apply). Get courses approved before you go.")


def add_workday_courses(known: set[str], stewardship: list[str]) -> None:
    """Button callback (runs before the page redraws, so it may change the form's widgets)."""
    n = st.session_state.get("workday_n", 0)
    r = parse_workday(st.session_state.get(f"workday_text_{n}", ""), known)
    merge = lambda key, new: sorted(set(st.session_state.get(key, [])) | set(new))   # noqa: E731
    st.session_state.f_completed = merge("f_completed", r.completed)
    st.session_state.f_ap_credit = [c for c in merge("f_ap_credit", r.transfer)
                                    if c not in st.session_state.f_completed]
    taken = set(st.session_state.f_completed) | set(st.session_state.f_ap_credit)
    st.session_state.f_in_progress = [c for c in merge("f_in_progress", r.in_progress) if c not in taken]
    # Courses for a later semester are "registered": the plan keeps them in that semester.
    st.session_state.f_registered = {c: t for c, t in {**st.session_state.get("f_registered", {}),
                                                       **r.registered}.items() if c not in taken}
    st.session_state.f_in_progress = [c for c in st.session_state.f_in_progress
                                      if c not in st.session_state.f_registered]
    if r.in_progress or r.registered:                        # the plan starts after the current semester
        st.session_state.f_next_term = str(Term.parse(r.current).next())
    st.session_state.f_core_done = sorted(set(st.session_state.get("f_core_done", [])) | set(r.core_done)
                                          | (set(stewardship) if r.older_catalog else set()))
    st.session_state.workday_report = r
    st.session_state.workday_n = n + 1                       # a new key gives an empty text box


def clear_registered() -> None:
    st.session_state.f_registered = {}


def workday_import(cat) -> None:
    """Paste the course list from Workday instead of picking every course by hand."""
    with st.container(border=True):
        st.markdown("**Paste from Workday**")
        st.caption("In Workday, open your academic record, select your course list, copy it, and paste it here. "
                   "Courses with a failing or withdrawn grade are left out; this semester's courses go to "
                   "\"In progress\", courses you have already registered for in a later semester stay in that "
                   "semester of your plan, and transfer credit goes to \"Other AP / transfer credit\".")
        text = st.text_area("Workday course list", height=140, key=f"workday_text_{st.session_state.get('workday_n', 0)}",
                            label_visibility="collapsed",
                            placeholder="CSC 111 - Introduction to Computer Science    4    A    Fall 2023\n...")
        st.button("Add these courses", disabled=not text.strip(), on_click=add_workday_courses,
                  args=(set(cat.courses), [c.id for c in cat.core if c.family == "21CS"]))
        r = st.session_state.get("workday_report")
        if r:
            st.success(f"Added {len(r.completed)} completed, {len(r.in_progress)} in-progress, "
                       f"{len(r.registered)} registered-for-later, and {len(r.transfer)} transfer-credit courses. "
                       f"Today counts as {r.current}, so the first semester to plan is now "
                       f"{st.session_state.get('f_next_term')} (change it on step 1 if that's wrong).")
            if r.core_done:
                st.caption(f"Core requirements your Workday audit marks met: {len(r.core_done)}"
                           + (" (plus the 21st-Century Stewardship categories, which your catalog year doesn't "
                              "have)" if r.older_catalog else "") + ". See step 1 to review.")
            if r.skipped:
                st.caption("Left out (no credit earned): " + ", ".join(r.skipped))
            if r.unknown:
                st.warning("Not in the 2026-27 Bulletin, so not added (renumbered or retired courses; add them in "
                           "the table below if they count toward a requirement): " + ", ".join(r.unknown))


def ap_section(sb) -> list[dict]:
    """AP exams and scores; shows the credit they earn under the Wake Forest AP policy."""
    sb.subheader("AP exams")
    if "ap_df" not in st.session_state:
        st.session_state.ap_df = pd.DataFrame([], columns=["exam", "score"])
    if "ap_editor" not in st.session_state:                  # coming back to this step: start from what was saved
        st.session_state.ap_df = pd.DataFrame(st.session_state.get("_ap_rows") or [], columns=["exam", "score"])
    table = sb.data_editor(
        st.session_state.ap_df, num_rows="dynamic", use_container_width=True, key="ap_editor",
        column_config={"exam": st.column_config.SelectboxColumn("Exam", options=exam_names(), width="medium"),
                       "score": st.column_config.SelectboxColumn("Score", options=[1, 2, 3, 4, 5], width="small")})
    rows = [{"exam": r["exam"], "score": int(r["score"])} for r in table.to_dict("records")
            if r.get("exam") and r.get("score") == r.get("score") and r.get("score") is not None]
    st.session_state._ap_rows = rows
    awards, notes = ap_awards([ApExam(r["exam"], r["score"]) for r in rows])
    for a in awards:
        credit = ", ".join(f"{c} ({h:g} h)" for c, h in a.courses) or "placement only"
        sb.caption(f"✓ AP {a.exam} ({a.score}): {credit}")
    for n in notes:
        sb.caption(f"• {n}")
    if rows:
        sb.caption("Wake Forest AP policy 2025-26: AP credit counts toward the 120 hours and prerequisites, "
                   "but not divisional requirements.")
    return rows


def language_section(sb, cat, ap: list[dict]) -> None:
    """Foreign language: the language and the placement test result decide which courses are planned."""
    langs = settings().languages
    sb.subheader("Language")
    lang = sb.selectbox("Language", [""] + sorted(langs, key=lambda s: langs[s].name), key="f_language",
                        format_func=lambda s: langs[s].name if s else "Not chosen yet / other",
                        help="Wake Forest requires one 200-level foreign language course. The placement test "
                             "you take before your first semester decides where you start (1–4 semesters).")
    awards, _ = ap_awards([ApExam(r["exam"], r["score"]) for r in ap])
    for a in awards:
        for subj, start in a.language.items():
            if subj in langs and lang in ("", subj):
                where = "requirement done" if start == LANGUAGE_DONE else f"start at {start} or later"
                sb.caption(f"From AP {a.exam}: {langs[subj].name}, {where}.")
    if not lang:
        sb.number_input("Language courses left", 0, 4, key="f_language_needed",
                        help="Courses still needed to finish one 200-level course (0 = done or exempt). "
                             "Planned as 'Foreign language (choose a course)'.")
        return
    seq = langs[lang]
    options = seq.courses + [LANGUAGE_DONE]
    if st.session_state.get("f_language_placement") not in options:
        st.session_state.f_language_placement = seq.courses[0]

    def label(c: str) -> str:
        if c == LANGUAGE_DONE:
            return "Placed out / exempt (requirement done)"
        n = len(seq.courses) - seq.courses.index(c)
        return f"{c} · {n} semester{'s' if n > 1 else ''}"
    sb.selectbox("Placement test result: start in", options, format_func=label, key="f_language_placement",
                 help="The planner schedules every course from here to the one that completes the "
                      "requirement, one per semester: " + " → ".join(course_label(cat, c) for c in seq.courses)
                      + ". Completed language courses are skipped.")


# ---------------------------------------------------------------- result views

def show_plan(cat, res) -> None:
    plan = res.plan
    if not plan.ok:
        st.error("No plan fits these settings.")
        for why in plan.explanations:
            st.markdown(f"- {why}")
        st.info("Try a later graduation semester or a higher hour limit. Options for summer courses and "
                "overloads are now under **Your program**, next to the hour limit.")
        return
    total = sum(tp.hours for tp in plan.terms)
    c1, c2, c3 = st.columns(3)
    c1.metric("Semesters", len(plan.terms))
    c2.metric("Planned hours", f"{total:g}")
    c3.metric("Plan check", "Valid ✅" if not res.problems else f"{len(res.problems)} problem(s)")
    st.caption(PLAN_STATUS.get(plan.status, plan.status) + ". The plan check is a separate program that "
               "re-checks prerequisites, hour limits, offerings, and requirements.")
    for p in res.problems:
        st.error(p)
    if res.diff:
        show_diff(res)

    picks = {r.course_id for r in res.recommendations}
    for i in range(0, len(plan.terms), 2):
        cols = st.columns(2)
        for col, tp in zip(cols, plan.terms[i:i + 2]):
            with col.container(border=True):
                where = f" · 🌍 Study abroad: {tp.abroad}" if tp.abroad else ""
                over = (" · ⚠️ overload (needs permission)"
                        if tp.hours > res.student.max_hours(tp.term, rule_or(cat, "max_hours_per_semester", 17))
                        else "")
                st.markdown(f"**{tp.term}** · {tp.hours:g} hours{over}{where}")
                rows = [{"Course": ("⭐ " if it.id in picks else "") + (it.id if it.kind == "course" else
                                                                         "🌍" if it.kind == "abroad" else ""),
                         "Title": it.title, "Hours": it.hours,
                         "Counts toward": ", ".join(plan.labels.get(k, k) for k in it.counts_toward)}
                        for it in tp.items]
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                             column_config=TERM_COLUMNS)
    if picks:
        st.caption("⭐ = recommended for your career goal")
    if plan.notes:
        with st.expander(f"Things to check with your advisor ({len(plan.notes)})"):
            for n in plan.notes:
                st.markdown(f"- {n}")
    downloads(cat, res, picks)
    record_form(cat, res)


def downloads(cat, res, picks) -> None:
    stem = re.sub(r"[^a-z0-9]+", "_", res.student.name.lower()).strip("_") or "plan"
    st.markdown("**Save your plan**")
    c1, c2, c3 = st.columns(3)
    c1.download_button("📊 Spreadsheet (.csv)", plan_to_csv(res.plan, picks), f"{stem}_plan.csv", "text/csv",
                       use_container_width=True)
    c2.download_button("📅 Calendar (.ics)", plan_to_ics(res.plan, cat), f"{stem}_plan.ics", "text/calendar",
                       use_container_width=True,
                       help="Import into Google Calendar, Apple Calendar, or Outlook. Dates after 2026-27 "
                            "are estimated from this year's Bulletin calendar.")
    c3.download_button("🎓 Profile (.yaml)", yaml.safe_dump(profile_to_dict(res.student), sort_keys=False),
                       f"{stem}_profile.yaml", "text/yaml", use_container_width=True,
                       help="Your profile as a file; load it with the command-line tools to re-plan later.")


def show_diff(res) -> None:
    d = res.diff
    with st.container(border=True):
        st.markdown(f"**🔄 What changed · {res.diff_title}**")
        st.markdown(d.summary[0].upper() + d.summary[1:])
        main = [c for c in d.changes if "elective" not in c.what.lower() or c.kind in ("done", "failed", "retake")]
        electives = [c for c in d.changes if c not in main]
        for c in main:
            st.markdown(f"{CHANGE_ICON[c.kind]} {c.sentence}")
        if electives:
            with st.expander(f"Free-elective slots that moved ({len(electives)})"):
                for c in electives:
                    st.markdown(f"{CHANGE_ICON[c.kind]} {c.sentence}")
        if not d.changes:
            st.markdown("Nothing changed.")


def record_form(cat, res) -> None:
    """Mark how the first planned semester went, then re-plan from the next one."""
    first = res.plan.terms[0]
    with st.expander(f"📝 Finished {first.term}? Record how it went and re-plan"):
        st.caption("Everything is marked passed unless you change it. Failed or dropped courses that are still "
                   "needed are planned again; the rest of the plan stays as it is where possible.")
        with st.form("record_term"):
            outcomes = {}
            for i, item in enumerate(first.items):
                label = f"{item.id} – {item.title}" if item.kind == "course" else item.title
                outcomes[item_key(item, i)] = st.selectbox(label, OUTCOMES, key=f"outcome_{i}_{item.id}")
            submitted = st.form_submit_button(f"Record {first.term} and re-plan", type="primary")
        if submitted:
            outcomes = {k: v for k, v in outcomes.items() if v != "passed"}
            with st.spinner("Re-planning..."):
                new = record_and_replan(cat, res, outcomes, recommender())
            st.session_state.result = new
            st.session_state.pending_form = profile_to_form(new.student, cat)
            st.session_state.replanned = True
            st.rerun()


def show_recommendations(cat, res) -> None:
    if not res.recommendations:
        st.info("Pick a career or describe your goal under **Career goal** to get course suggestions.")
        return
    st.markdown(f"Courses that match **{res.goal_label}**. The score (0-100) is how strongly the course "
                "description matches your goal's words.")
    if res.recommendations[0].score < WEAK_SCORE:
        st.warning("These are weak matches: this year's catalog has few courses on this topic. "
                   "Talk to your advisor.")
    for r in res.recommendations:
        where = res.plan.term_of(r.course_id) if res.plan.ok else None
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{r.course_id} – {r.title}**")
            c2.metric("Score", r.score, label_visibility="collapsed")
            st.markdown(r.reason)
            bits = [f"In your plan: **{where}**" if where else "Not in your plan (no room or not needed)"]
            bits.append("Counts toward: " + "; ".join(r.counts_toward) if r.counts_toward else "Free elective")
            st.caption(" · ".join(bits))


def show_audit(res) -> None:
    audit = res.audit
    cols = st.columns(5)
    for col, s in zip(cols, STATUS_ICON):
        col.metric(f"{STATUS_ICON[s]} {STATUS_TEXT[s]}", audit.count(s))
    st.caption("Counts completed and in-progress courses" + (" plus the plan." if res.plan.ok else "."))
    sections: dict[str, list] = {}
    for line in audit.lines:
        sections.setdefault(line.section, []).append(line)
    for name, lines in sections.items():
        st.subheader(name)
        rows = [{"": STATUS_ICON[l.status], "Requirement": l.label, "Status": STATUS_TEXT[l.status],
                 "Details": l.detail} for l in lines]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                     column_config={"": st.column_config.TextColumn(width=40),
                                    "Status": st.column_config.TextColumn(width="small")})
    for n in audit.notes:
        st.caption(f"Note: {n}")


def show_about(cat) -> None:
    progs = cat.programs.values()
    st.markdown(f"Data: Wake Forest Undergraduate Bulletin **{cat.bulletin_year}** "
                f"({len(cat.courses)} courses, {len(cat.programs)} majors and minors).")
    counts = {s: sum(p.support == s for p in progs) for s in ("full", "partial", "none")}
    for s, n in counts.items():
        st.markdown(f"- **{n}** programs: {SUPPORT_TEXT[s]}")
    st.markdown("- Students who entered before 2026 may follow an older Bulletin; this planner uses "
                "the 2026-27 rules for everyone.")
    st.markdown("- Certificates, concentrations, and self-designed majors aren't included.")


# ---------------------------------------------------------------- page

def go(page: str) -> None:
    st.session_state.page = page
    st.rerun()


def home_page(cat) -> None:
    st.markdown(hero_html(cat.bulletin_year), unsafe_allow_html=True)
    st.markdown(home_html(len(cat.programs), len(cat.courses)), unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1, 1])
    if mid.button("Make my plan  →", type="primary", use_container_width=True):
        go("plan" if st.session_state.get("user") or st.session_state.get("guest") else "account")
    st.markdown(steps_html(), unsafe_allow_html=True)
    st.info(ADVISORY, icon="⚖️")
    with st.expander("About the data"):
        show_about(cat)


COOKIE = "dd_session"


def browser_cookie() -> str | None:
    try:
        return st.context.cookies.get(COOKIE)
    except Exception:                    # no browser context (e.g. headless tests)
        return None


def enter_as(user: str | None) -> None:
    st.session_state.user = user
    st.session_state.guest = user is None
    if user and (saved := auth.load_saved_profile(user)):
        st.session_state.pending_form = {**BLANK, **saved}


def start_session(user: str | None) -> None:
    """Enter the planner as a signed-in user (their saved profile loads) or as a guest."""
    enter_as(user)
    if user:
        st.session_state.set_cookie = auth.create_session(user)      # written to the browser on the next draw
    go("plan")


def restore_login() -> None:
    """A refreshed tab or restarted server starts a new session; the cookie signs the person back in."""
    if st.session_state.get("user") or st.session_state.get("restore_tried"):
        return
    st.session_state.restore_tried = True
    if user := auth.user_for_token(browser_cookie()):
        enter_as(user)


def write_cookie() -> None:
    """Set or clear the browser cookie (a tiny script on the page; sent back with the next page load)."""
    token = st.session_state.pop("set_cookie", None)
    if token is None and not st.session_state.pop("clear_cookie", False):
        return
    attrs = f"max-age={auth.SESSION_DAYS * 86400}" if token else "max-age=0"
    components.html(f"<script>document.cookie='{COOKIE}={token or ''}; {attrs}; path=/; SameSite=Lax';</script>",
                    height=0)


def sign_out() -> None:
    auth.end_session(browser_cookie())
    st.session_state.clear_cookie = True
    for k in [k for k in st.session_state if k.startswith("f_")] + [
            "user", "guest", "result", "result_form", "needs_room", "pending_form", "outside_df", "ap_df"]:
        st.session_state.pop(k, None)
    go("home")


def account_page(cat) -> None:
    if st.button("← Home"):
        go("home")
    st.markdown(hero_html(cat.bulletin_year, compact=True), unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        st.markdown("### Before you begin")
        t_in, t_new, t_guest = st.tabs(["Sign in", "Create account", "Continue as guest"])
        with t_in:
            with st.form("sign_in"):
                email = st.text_input("Wake Forest email", placeholder="you@wfu.edu")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                    try:
                        start_session(auth.sign_in(email, password))
                    except auth.AuthError as exc:
                        st.error(str(exc))
        with t_new:
            with st.form("create_account"):
                email = st.text_input("Wake Forest email", placeholder="you@wfu.edu", key="new_email")
                password = st.text_input(f"Password (at least {auth.MIN_PASSWORD} characters)", type="password",
                                         key="new_pw")
                again = st.text_input("Confirm password", type="password")
                if st.form_submit_button("Create account", type="primary", use_container_width=True):
                    try:
                        if password != again:
                            raise auth.AuthError("The two passwords don't match.")
                        start_session(auth.create_account(email, password))
                    except auth.AuthError as exc:
                        st.error(str(exc))
            st.caption("An account saves your profile so it is here the next time you sign in. Your email is "
                       "not verified, and you should still use fictional student data only.")
        with t_guest:
            st.markdown("Try the planner right away. Nothing is saved when you leave.")
            if st.button("Continue as guest", type="primary", use_container_width=True):
                start_session(None)


def plan_page(cat) -> None:
    c1, _, c3 = st.columns([1, 3, 2], vertical_alignment="center")
    if c1.button("← Home"):
        go("home")
    who = st.session_state.get("user")
    c3.markdown(f"<div style='text-align:right'>{'Signed in as <b>' + escape(who) + '</b>' if who else 'Guest'}</div>",
                unsafe_allow_html=True)
    if c3.button("Sign out" if who else "Sign in / create account", use_container_width=True):
        sign_out() if who else go("account")
    st.markdown(hero_html(cat.bulletin_year, compact=True), unsafe_allow_html=True)
    st.info(ADVISORY, icon="⚖️")
    apply_pending(cat)
    res = st.session_state.get("result")
    editing = st.session_state.setdefault("editing", True)
    step = min(st.session_state.setdefault("step", 0), len(STEPS) - 1)

    if editing:
        with st.container(border=True):
            profile_step(cat, step)
        form = current_form()
        for pid in form["majors"] + form["minors"]:
            prog = cat.programs[pid]
            if prog.support != "full":
                st.warning(f"**{prog.name}:** {SUPPORT_TEXT[prog.support]}")
        keep = False
        if step == len(STEPS) - 1 and res is not None and res.plan.ok:
            keep = st.checkbox("Keep my previous plan where possible", value=True,
                               help="The new plan changes only what it has to, and lists what changed.")
        back, _, nxt = st.columns([1, 3, 2])
        if step > 0 and back.button("← Back", use_container_width=True):
            st.session_state.step = step - 1
            st.rerun()
        if step < len(STEPS) - 1:
            if nxt.button(f"Next: {STEPS[step + 1]} →", type="primary", use_container_width=True):
                st.session_state.step = step + 1
                st.rerun()
        elif nxt.button("Make my plan", type="primary", use_container_width=True):
            try:
                student = build_profile(**form)
                conflicts = program_problems(cat, student, settings())
                if conflicts:
                    raise ValueError(" ".join(conflicts))
            except ValueError as exc:
                st.error(str(exc))
            else:
                with st.spinner("Planning your semesters (up to about 10 seconds)..."):
                    st.session_state.result = run_all(cat, student, recommender(),
                                                      previous=res.plan if keep and res else None)
                    st.session_state.result_form = repr(form)
                if who:
                    auth.save_profile(who, form)
                if st.session_state.result.plan.ok:
                    st.session_state.editing = False
                elif not st.session_state.get("needs_room"):
                    st.session_state.needs_room = True
                    st.session_state.step = 0              # the summer / overload options are on step 1
                st.rerun()
    else:
        form = current_form()
        if st.button("✏️ Edit my profile"):
            st.session_state.editing, st.session_state.step = True, 0
            st.rerun()

    res = st.session_state.get("result")
    if res is None:
        st.markdown("Work through the four steps above, then press **Make my plan**.")
        return
    if st.session_state.pop("replanned", False):
        st.session_state.result_form = repr(form)          # the form now shows the updated profile
    if st.session_state.get("result_form") != repr(form):
        st.warning("The profile changed since this plan was made. Press **Make my plan** to update it.")
    st.markdown(student_html(res.student.name, " + ".join(cat.programs[p].name for p in res.student.programs)),
                unsafe_allow_html=True)
    tab_plan, tab_recs, tab_audit, tab_about = st.tabs(["📅 Plan", "⭐ Career picks", "✅ Degree audit", "ℹ️ About"])
    with tab_plan:
        show_plan(cat, res)
    with tab_recs:
        show_recommendations(cat, res)
    with tab_audit:
        show_audit(res)
    with tab_about:
        show_about(cat)


def main() -> None:
    if not default_db_path().exists():
        st.error("No database yet. Run `python scripts/build_db.py` first.")
        st.stop()
    cat = catalog()
    restore_login()
    write_cookie()
    page = st.session_state.get("page", "home")
    if page == "plan" and not (st.session_state.get("user") or st.session_state.get("guest")):
        page = "account"                                  # the planner needs an account or guest session
    {"plan": plan_page, "account": account_page}.get(page, home_page)(cat)


main()
