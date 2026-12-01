"""Look and feel for the web app: deep navy page, ivory serif type, gold accents.

Colors are set in .streamlit/config.toml; this adds fonts, cards, and the sidebar.
Only styling lives here; nothing in it changes what the app does.
"""

GOLD = "#D4AF5F"          # gold accent (readable on navy)
GOLD_SOFT = "rgba(212, 175, 95, 0.28)"   # thin gold borders
INK = "#EDE6D3"           # main text (warm ivory)
MUTED = "#A9B3C9"         # secondary text (cool grey-blue)
LINE = "rgba(212, 175, 95, 0.18)"
CARD = "#112244"          # card surface
NAVY = "#0B1730"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Crimson+Pro:ital,wght@0,400;0,500;0,600;1,400&display=swap');

html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select, p, li, label {{
    font-family: 'Crimson Pro', 'Times New Roman', Georgia, serif;
}}
html, body, .stMarkdown p, .stMarkdown li, label, input, textarea {{ font-size: 1.06rem; }}
h1, h2, h3, h4, .gp-title {{ font-family: 'Cormorant Garamond', 'Times New Roman', Georgia, serif !important; }}

/* Page: deep navy with a soft glow at the top */
.stApp {{
    background:
        radial-gradient(1100px 520px at 78% -8%, rgba(212,175,95,0.10), transparent 60%),
        radial-gradient(900px 600px at -10% 10%, rgba(58,96,170,0.28), transparent 60%),
        {NAVY};
}}
header[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 3.2rem; max-width: 1280px; }}
h1, h2, h3, h4 {{ color: {INK}; letter-spacing: 0.005em; font-weight: 700; }}
h3 {{ font-size: 1.7rem !important; margin-top: 1.6rem; }}
h3::after {{ content: ""; display: block; width: 44px; height: 2px; background: {GOLD}; margin-top: 6px; opacity: 0.8; }}

/* Header: navy panel with gold hairline frame */
.gp-hero {{ position: relative; overflow: hidden;
            background: linear-gradient(135deg, #16295144 0%, #0E1F3F 55%, #1A2F5C 100%), {CARD};
            border: 1px solid {GOLD_SOFT}; border-radius: 4px;
            padding: 34px 38px; margin-bottom: 22px; box-shadow: 0 18px 48px rgba(0,0,0,0.35); }}
.gp-hero::before {{ content: ""; position: absolute; inset: 7px; border: 1px solid rgba(212,175,95,0.14);
                    border-radius: 2px; pointer-events: none; }}
.gp-hero::after {{ content: ""; position: absolute; right: -80px; top: -80px; width: 280px; height: 280px;
                   background: radial-gradient(circle, rgba(212,175,95,0.22), transparent 65%); }}
.gp-eyebrow {{ color: {GOLD}; font-size: 0.82rem; font-weight: 600; letter-spacing: 0.28em;
               text-transform: uppercase; margin-bottom: 10px; }}
.gp-title {{ font-size: 3.4rem; font-weight: 600; line-height: 1.05; color: {INK}; margin: 0; letter-spacing: 0.01em; }}
.gp-sub {{ color: {MUTED}; margin-top: 12px; font-size: 1.12rem; font-style: italic; max-width: 46rem; }}
.gp-student {{ font-family: 'Cormorant Garamond', serif; font-size: 1.7rem; font-weight: 600; margin: 6px 0 2px; color: {INK}; }}
.gp-student span {{ color: {GOLD}; }}

/* Sidebar */
section[data-testid="stSidebar"] {{ background: linear-gradient(180deg, #0F1F40, #0A1428); border-right: 1px solid {LINE}; }}
section[data-testid="stSidebar"] h1, section[data-testid="stSidebar"] h2 {{ color: {INK}; font-size: 1.9rem; }}
section[data-testid="stSidebar"] h3 {{ color: {GOLD}; font-size: 0.95rem !important; text-transform: uppercase;
                                      letter-spacing: 0.2em; margin-top: 1.3rem; font-family: 'Crimson Pro', serif !important; font-weight: 600; }}
section[data-testid="stSidebar"] h3::after {{ display: none; }}
section[data-testid="stSidebar"] input, section[data-testid="stSidebar"] [data-baseweb="select"] > div,
section[data-testid="stSidebar"] textarea {{ background: #14284F; border-color: {LINE}; }}

/* Buttons */
.stButton button, .stFormSubmitButton button {{ border-radius: 3px; font-weight: 600; letter-spacing: 0.04em;
                                               border: 1px solid {GOLD_SOFT}; transition: all .18s ease; }}
.stButton button:hover {{ border-color: {GOLD}; color: {GOLD}; transform: translateY(-1px); }}
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primaryFormSubmit"] {{
    background: linear-gradient(180deg, #E3C078, #C79B3E); color: #0B1730; border: none;
    box-shadow: 0 6px 20px rgba(212,175,95,0.28);
}}
.stButton button[kind="primary"]:hover, .stFormSubmitButton button[kind="primaryFormSubmit"]:hover {{
    background: linear-gradient(180deg, #EBCB8A, #D4AA4C); color: #0B1730; box-shadow: 0 8px 26px rgba(212,175,95,0.4);
}}

/* Cards: bordered containers, metrics, expanders */
div[data-testid="stVerticalBlockBorderWrapper"] {{ border-color: {LINE} !important; border-radius: 6px; }}
div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div[data-testid="stVerticalBlock"]) {{ background: {CARD}; }}
section[data-testid="stSidebar"] div[data-testid="stVerticalBlockBorderWrapper"] {{ background: transparent !important; }}
div[data-testid="stMetric"] {{ background: {CARD}; border: 1px solid {LINE}; border-top: 2px solid {GOLD};
                              border-radius: 4px; padding: 14px 18px; box-shadow: 0 8px 22px rgba(0,0,0,0.22); }}
div[data-testid="stMetricValue"] {{ color: {INK}; font-family: 'Cormorant Garamond', serif; font-weight: 700; font-size: 2.3rem; }}
div[data-testid="stMetricLabel"] {{ color: {MUTED}; letter-spacing: 0.08em; text-transform: uppercase; font-size: 0.85rem; }}
div[data-testid="stExpander"] details {{ border-color: {LINE}; border-radius: 4px; background: {CARD}; }}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; border-bottom: 1px solid {LINE}; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 600; padding: 10px 18px; font-size: 1.1rem; letter-spacing: 0.03em; }}

/* Notices: gold edge for the advisory note, amber for "advisor review" */
div[data-testid="stAlert"] > div {{ border-radius: 4px; }}
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) > div {{
    background: rgba(212,175,95,0.08); border: 1px solid {GOLD_SOFT}; border-left: 4px solid {GOLD};
}}
div[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) > div {{
    background: rgba(224,150,60,0.10); border: 1px solid rgba(224,150,60,0.35); border-left: 4px solid #E0963C;
}}
div[data-testid="stAlertContentInfo"], div[data-testid="stAlertContentWarning"] {{ color: {INK}; }}

div[data-testid="stDecoration"] {{ display: none; }}
div[data-testid="stDataFrame"] {{ border-radius: 4px; overflow: hidden; }}

/* No sidebar: the profile form lives on the "Make my plan" page */
section[data-testid="stSidebar"], div[data-testid="stSidebarCollapsedControl"], div[data-testid="collapsedControl"] {{ display: none; }}

/* Home page */
.gp-hero.big {{ padding: 64px 48px 56px; text-align: center; }}
.gp-hero.big .gp-title {{ font-size: 5rem; }}
.gp-hero.big .gp-sub {{ margin: 18px auto 0; font-size: 1.3rem; }}
.gp-orn {{ color: {GOLD}; letter-spacing: 0.6em; margin-top: 22px; opacity: 0.8; }}
.gp-stats {{ display: flex; justify-content: center; gap: 56px; margin: 26px 0 22px; flex-wrap: wrap; }}
.gp-stat b {{ display: block; font-family: 'Cormorant Garamond', serif; font-size: 2.8rem; color: {GOLD}; line-height: 1; text-align: center; }}
.gp-stat span {{ color: {MUTED}; text-transform: uppercase; letter-spacing: 0.16em; font-size: 0.8rem; }}
.gp-steps {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 18px; margin: 34px 0 26px; }}
.gp-step {{ background: {CARD}; border: 1px solid {LINE}; border-top: 2px solid {GOLD}; padding: 24px 24px 20px;
            border-radius: 4px; box-shadow: 0 10px 28px rgba(0,0,0,0.25); }}
.gp-step i {{ font-family: 'Cormorant Garamond', serif; font-style: normal; font-size: 2.6rem; color: {GOLD}; opacity: 0.9; }}
.gp-step h4 {{ margin: 4px 0 6px; font-size: 1.5rem; }}
.gp-step p {{ color: {MUTED}; margin: 0; }}

/* Step indicator on the "Make my plan" page */
.gp-stepper {{ display: flex; gap: 10px; margin: 2px 0 18px; flex-wrap: wrap; }}
.gp-dot {{ flex: 1; min-width: 150px; display: flex; align-items: center; gap: 10px; padding: 8px 12px;
           border-bottom: 2px solid {LINE}; color: {MUTED}; }}
.gp-dot b {{ font-family: 'Cormorant Garamond', serif; font-size: 1.3rem; width: 30px; height: 30px; border-radius: 50%;
             border: 1px solid {GOLD_SOFT}; display: inline-flex; align-items: center; justify-content: center; }}
.gp-dot.on {{ color: {INK}; border-bottom-color: {GOLD}; }}
.gp-dot.on b {{ background: {GOLD}; color: {NAVY}; border-color: {GOLD}; }}
.gp-dot.done b {{ color: {GOLD}; }}
</style>
"""


def hero_html(bulletin_year: str, compact: bool = False) -> str:
    return (
        f'<div class="gp-hero{"" if compact else " big"}">'
        f'<div class="gp-eyebrow">Wake Forest · {bulletin_year} Undergraduate Bulletin</div>'
        '<p class="gp-title">Deacon Desktop</p>'
        '<div class="gp-sub">Semester-by-semester plans, career-matched electives, and a degree audit. '
        'An unofficial class project.</div>'
        + ('' if compact else '<div class="gp-orn">◆ ◆ ◆</div>') +
        '</div>'
    )


def home_html(programs: int, courses: int) -> str:
    return ('<div class="gp-stats">'
            f'<div class="gp-stat"><b>{programs}</b><span>Majors &amp; minors</span></div>'
            f'<div class="gp-stat"><b>{courses:,}</b><span>Courses</span></div>'
            '<div class="gp-stat"><b>8</b><span>Semesters, planned</span></div></div>')


def steps_html() -> str:
    steps = [("I", "Tell us about you", "Majors, minors, AP credit, language placement, study abroad, and the courses you have already taken."),
             ("II", "Get your plan", "A semester-by-semester path to graduation that respects prerequisites, offerings, and hour limits."),
             ("III", "Check and save", "A degree audit, career-matched electives, and downloads for your spreadsheet or calendar.")]
    return '<div class="gp-steps">' + "".join(
        f'<div class="gp-step"><i>{n}</i><h4>{t}</h4><p>{d}</p></div>' for n, t, d in steps) + '</div>'


def student_html(name: str, programs: str) -> str:
    from html import escape
    return f'<div class="gp-student">{escape(name)} <span>·</span> {escape(programs)}</div>'
