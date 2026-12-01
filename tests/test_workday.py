from datetime import date

from gradplanner.ui.workday import current_term, parse_workday

KNOWN = {"CSC 111", "CSC 112", "MTH 111", "ENG 111", "SPA 212", "BIO 113", "AAS 106", "HST 110", "REL 101", "CSC 251"}

# Workday's real layout: one record per course, repeated under each requirement heading
WORKDAY = """Division I. Humanities
In Progress
AAS 106/ HST 110 - Atlantic World since 1500 (In Progress)
2027 Spring Term
3
REL 101 - Introduction to Religion (Transfer Credit)
3
Transfer Credit
Division IV. Social Sciences
Satisfied
CSC 111 - Introduction to Comp. Science (Repeat)
2024 Summer Second Half of Term (07/08/2024-08/12/2024)
4
A
MTH 111 - Calculus/ Analytic Geom I
2023 Fall Term (08/28/2023-12/16/2023)
4
B-
Total Hours Required - 120
In Progress
CSC 111 - Introduction to Comp. Science (Repeat)
2024 Summer Second Half of Term (07/08/2024-08/12/2024)
4
A
CSC 112 - Fundamentals of Computer Science
2024 Fall Term (08/26/2024-12/06/2024)
4
F
CSC 251 - Computer Systems II (In Progress)
2026 Fall Term
3
BIO 150L - Biology I Lab
2023 Fall Term
1
A
"""


NOV_2026 = date(2026, 11, 30)


def test_real_workday_layout():
    r = parse_workday(WORKDAY, KNOWN, NOV_2026)
    assert r.completed == ["CSC 111", "MTH 111"]            # duplicates under other headings merged
    assert r.in_progress == ["CSC 251"]                     # Fall 2026 is the current semester...
    assert r.registered == {"AAS 106": "Spring 2027"}       # ...Spring 2027 is already registered (cross-listed: first known code)
    assert r.transfer == ["REL 101"]
    assert r.skipped == ["CSC 112"]                         # failed
    assert r.unknown == ["BIO 150L"]
    # a section's "In Progress" heading does not make the course before it in progress
    assert "MTH 111" not in r.in_progress


def test_single_line_rows():
    text = ("CSC 111 - Introduction to Computer Science\t4\tA\tFall 2023\n"
            "MTH111 Calculus I   4.00   B+   Fall 2023\n"
            "ENG 111-02  Writing   3   A-\n"
            "Not a course line\n")
    assert parse_workday(text, KNOWN).completed == ["CSC 111", "MTH 111", "ENG 111"]


def test_failed_withdrawn_in_progress_and_unknown_single_line():
    text = ("CSC 112 - Data Structures\t4\tF\tSpring 2024\n"
            "BIO 113 - Biology\t4\tW\tSpring 2024\n"
            "SPA 212 - Spanish   3   In Progress   Fall 2026\n"
            "XYZ 999 - Retired course\t3\tA\n")
    r = parse_workday(text, KNOWN, NOV_2026)
    assert r.completed == [] and r.skipped == ["CSC 112", "BIO 113"]
    assert r.in_progress == ["SPA 212"] and r.unknown == ["XYZ 999"]


def test_retake_counts_as_passed():
    r = parse_workday("CSC 112 - Data Structures\t4\tF\nCSC 112 - Data Structures\t4\tB\n", KNOWN)
    assert r.completed == ["CSC 112"] and r.skipped == []


def test_title_words_are_not_grades():
    assert parse_workday("CSC 111 - A Survey of I and W topics   4   A", KNOWN).completed == ["CSC 111"]


def test_before_and_after_registering():
    """Same course list: during Fall it is "registered" for Spring; once Spring starts it is in progress."""
    text = "CSC 251 - Computer Systems II (In Progress)\n2027 Spring Term\n3\n"
    assert parse_workday(text, KNOWN, date(2026, 11, 30)).registered == {"CSC 251": "Spring 2027"}
    r = parse_workday(text, KNOWN, date(2027, 2, 1))
    assert r.in_progress == ["CSC 251"] and r.registered == {}
    # a course with no term (single-line rows) is treated as current
    assert parse_workday("SPA 212 - Spanish   3   In Progress", KNOWN, NOV_2026).in_progress == ["SPA 212"]


def test_current_term():
    assert str(current_term(date(2026, 11, 30))) == "Fall 2026"
    assert str(current_term(date(2027, 1, 20))) == "Spring 2027"
    assert str(current_term(date(2027, 7, 1))) == "Spring 2027"     # summer: next to plan is Fall


def test_requirement_headings():
    text = ("Basic: Writing Seminar\nSatisfied\nENG 111 - Writing\n2023 Fall Term\n3\nA\n"
            "Division I. Humanities\nIn Progress\nAAS 106/ HST 110 - Atlantic World (In Progress)\n2027 Spring Term\n3\n"
            "Division II. Literatures\nNot Satisfied\n"
            "Division III. Fine Arts\nSatisfied\nREL 101 - Religion (Transfer Credit)\n3\nTransfer Credit\n"
            "Cultural Diversity Requirement\nSatisfied\n")
    r = parse_workday(text, KNOWN, NOV_2026)
    assert r.core_done == ["BASIC-WRI", "DIV-I", "DIV-III"]       # "Not Satisfied" is not met
    assert r.older_catalog
    assert not parse_workday("Division I. Humanities\nSatisfied\n", KNOWN).older_catalog
