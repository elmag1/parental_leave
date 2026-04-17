"""
Browser UI for parental leave calculations. Run: streamlit run app.py
"""

import altair as alt
import pandas as pd
import streamlit as st

from parental_leave import (
    AMANDA_LEAVE_WEEKS_DEFAULT,
    SGI_DAYS_AMANDA,
    WEEKS_IN_FIRST_YEAR,
    WEEKS_PER_MONTH,
    aggregate_timeline_monthly,
    amanda_days_per_week_from_sgi_days,
    compute_parental_leave,
    leave_end_month_from_timeline,
)

st.set_page_config(
    page_title="Parental leave calculator",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_STYLES = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Inter:wght@400;500;600;700&display=swap');

    :root {
        --pl-red: #DC3E26;
        --pl-blue: #81CAD6;
        --pl-yellow: #EDCD44;
        --pl-ink: #1a1a1a;
        --pl-cream: #FFF8E8;
    }

    html, body, [data-testid="stAppViewContainer"] {
        background: var(--pl-cream);
    }

    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1200px;
        font-family: 'Inter', system-ui, -apple-system, sans-serif;
    }

    h1 {
        font-family: 'DM Serif Display', Georgia, serif !important;
        font-weight: 400 !important;
        font-size: 3.2rem !important;
        line-height: 1.02 !important;
        letter-spacing: -0.015em !important;
        color: var(--pl-ink) !important;
        margin-bottom: 0.2rem !important;
    }
    h1::after {
        content: "";
        display: block;
        width: 72px;
        height: 6px;
        margin-top: 0.55rem;
        background: linear-gradient(90deg, var(--pl-red) 0 33%, var(--pl-yellow) 33% 66%, var(--pl-blue) 66% 100%);
        border-radius: 2px;
    }
    h2, h3 {
        font-family: 'DM Serif Display', Georgia, serif !important;
        font-weight: 400 !important;
        color: var(--pl-ink) !important;
        letter-spacing: -0.01em !important;
    }

    [data-testid="stMainBlockContainer"] > div:first-child h1 {
        margin-bottom: 0.35rem;
    }

    /* Card sections */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: #ffffff;
        border-radius: 14px !important;
        padding: 0.5rem 1rem 1rem 1.1rem !important;
        border: 1px solid rgba(26, 26, 26, 0.10) !important;
        box-shadow: 0 8px 22px -18px rgba(26, 26, 26, 0.25);
        position: relative;
        overflow: hidden;
        transition: transform 120ms ease, box-shadow 140ms ease;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]::before {
        content: "";
        position: absolute;
        left: 0; top: 0; bottom: 0;
        width: 5px;
        background: linear-gradient(180deg,
            var(--pl-red) 0%,
            var(--pl-red) 40%,
            var(--pl-yellow) 40%,
            var(--pl-yellow) 70%,
            var(--pl-blue) 70%,
            var(--pl-blue) 100%);
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:hover {
        transform: translateY(-1px);
        box-shadow: 0 12px 26px -18px rgba(220, 62, 38, 0.35);
    }

    /* Section title — clean graphic label */
    .section-title {
        display: inline-flex;
        align-items: center;
        gap: 0.55rem;
        font-family: 'Inter', sans-serif;
        font-weight: 700;
        font-size: 0.78rem;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: var(--pl-ink);
        margin: 0.35rem 0 0.45rem 0;
    }
    .section-title .marker {
        width: 10px;
        height: 10px;
        border-radius: 2px;
        background: var(--pl-red);
        box-shadow: 0 0 0 3px rgba(220, 62, 38, 0.12);
    }
    .section-title .title-text { color: var(--pl-ink); }

    /* Metrics */
    [data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid rgba(26, 26, 26, 0.10);
        border-radius: 12px;
        padding: 0.65rem 0.95rem;
        box-shadow: 0 6px 18px -16px rgba(26, 26, 26, 0.35);
    }
    [data-testid="stMetricValue"] {
        font-variant-numeric: tabular-nums;
        font-family: 'DM Serif Display', Georgia, serif !important;
        font-weight: 400 !important;
        color: var(--pl-ink) !important;
    }
    [data-testid="stMetricLabel"] p {
        color: var(--pl-red) !important;
        font-weight: 700 !important;
        font-size: 0.72rem !important;
        letter-spacing: 0.12em !important;
        text-transform: uppercase !important;
    }

    [data-testid="stCaption"] { color: #5a5a5a !important; }

    input, textarea, .stNumberInput input, .stTextInput input {
        border-radius: 8px !important;
    }
    .stNumberInput [data-baseweb="input"], .stTextInput [data-baseweb="input"] {
        border-radius: 8px !important;
    }

    [data-testid="stSegmentedControl"] button {
        border-radius: 8px !important;
        font-weight: 600 !important;
    }

    hr { border-color: rgba(26, 26, 26, 0.10) !important; }

    [data-testid="stDataFrame"] thead tr th {
        background: var(--pl-cream) !important;
        color: var(--pl-ink) !important;
        font-weight: 700 !important;
    }
</style>
"""
st.markdown(_STYLES, unsafe_allow_html=True)

def section_heading(title: str, subtitle: str | None = None) -> None:
    st.markdown(
        f'<div class="section-title"><span class="marker"></span>'
        f'<span class="title-text">{title}</span></div>',
        unsafe_allow_html=True,
    )
    if subtitle:
        st.caption(subtitle)


PAGE_TITLE = "Parental leave calculator"
st.title(PAGE_TITLE)
_caption_slot = st.empty()

with st.container(border=True):
    section_heading(
        "Couple",
        "Set the names — everything below adapts to these.",
    )
    c_a, c_b = st.columns(2, gap="large")
    with c_a:
        name_adam = st.text_input(
            "Name — Parent Taking Second Leave",
            value="Adam",
            help=(
                "The parent who takes the post–month-13 full-rate leave in this model "
                "(typically the higher earner)."
            ),
        )
    with c_b:
        name_amanda = st.text_input(
            "Name — Parent Taking First Leave",
            value="Amanda",
            help="The parent on leave in year 1 (typically the birth parent).",
        )

name_adam = (name_adam or "Adam").strip() or "Adam"
name_amanda = (name_amanda or "Amanda").strip() or "Amanda"

_caption_slot.caption(
    "Estimate weekly parental benefit and household cash flow. "
    f"{name_amanda}’s intensity is easiest to set as average parental-benefit days per week."
)

default_amanda_dpw = round(
    amanda_days_per_week_from_sgi_days(SGI_DAYS_AMANDA, AMANDA_LEAVE_WEEKS_DEFAULT), 2
)


with st.container(border=True):
    section_heading(
        "Salaries & shared days",
        "Household income and total SGI days pool.",
    )
    c1, c2 = st.columns(2, gap="large")
    with c1:
        salary_adam = st.number_input(f"{name_adam} — monthly salary (SEK)", min_value=0, value=50000, step=1000)
        salary_amanda = st.number_input(f"{name_amanda} — monthly salary (SEK)", min_value=0, value=40000, step=1000)
        sgi_days_total = st.number_input("SGI days total (both parents)", min_value=0, value=390, step=1)
    with c2:
        amanda_leave_weeks = st.number_input(
            f"{name_amanda} — total weeks on leave",
            min_value=1,
            max_value=104,
            value=AMANDA_LEAVE_WEEKS_DEFAULT,
            step=1,
            help=(
                f"Can extend past month 12. Up to {WEEKS_IN_FIRST_YEAR} weeks fall in baby’s first year — "
                f"{name_adam}’s pre–month-13 weeks are {WEEKS_IN_FIRST_YEAR} minus this value (floored at 0). "
                f"Any weeks beyond {WEEKS_IN_FIRST_YEAR} simply consume more of the shared SGI pool, "
                f"shrinking {name_adam}’s post–month-13 days."
            ),
        )
        double_days = st.number_input("Double days (shared)", min_value=0, value=20, step=1)
        low_level_days_total = st.number_input("Low-level days (info only)", min_value=0, value=90, step=1)

with st.container(border=True):
    section_heading(
        "Leave already in progress (optional)",
        "If parental leave has already started, set the baby’s age in weeks during **year 1** (0–52). "
        f"The timeline and chart are **forward-looking** from now. Elapsed time shortens {name_amanda}’s and {name_adam}’s "
        "remaining windows in year 1. Use the expander if you also want to subtract exact SGI days already used.",
    )
    weeks_elapsed_first_year = st.number_input(
        "Weeks elapsed (baby in year 1)",
        min_value=0,
        max_value=WEEKS_IN_FIRST_YEAR,
        value=0,
        step=1,
        help=(
            f"Roughly how many weeks since birth you are modelling from. {name_amanda}’s remaining leave weeks "
            f"= planned leave weeks − this (floored at 0). {name_adam}’s remaining pre–month-13 weeks in year 1 "
            f"= ({WEEKS_IN_FIRST_YEAR} − planned {name_amanda} weeks) minus any of that segment already passed."
        ),
    )
    with st.expander("Fine-tune: SGI days already taken"):
        amanda_parental_days_already_used = st.number_input(
            f"{name_amanda} — extra parental days to subtract",
            min_value=0,
            value=0,
            step=1,
            help="On top of the elapsed-weeks shrink; use if you track exact days used.",
        )
        adam_parental_days_already_used = st.number_input(
            f"{name_adam} — days already taken (year-1 pre–month-13 segment)",
            min_value=0,
            value=0,
            step=1,
        )
        sgi_pool_days_already_used = st.number_input(
            f"Shared pool — days already used (reduces {name_adam}’s post–month-13 remainder)",
            min_value=0,
            value=0,
            step=1,
        )

with st.container(border=True):
    section_heading(
        f"{name_adam} before month 13",
        f"Set how intensively {name_adam} draws parental benefit in the year-1 segment "
        f"(up to a full 5 days/week — same rate the post–month-13 segment uses). "
        f"How long {name_adam} uses this rate in year 1 is **{WEEKS_IN_FIRST_YEAR} − {name_amanda}’s leave weeks** "
        f"(shown below after you set inputs).",
    )
    adam_dpw_pre_m13 = st.number_input(
        f"{name_adam} — parental benefit days per week (before month 13)",
        min_value=0,
        max_value=5,
        value=4,
        step=1,
        help=(
            f"SGI days for this segment = days/week × weeks remaining in year 1 after {name_amanda}’s leave "
            f"(max {WEEKS_IN_FIRST_YEAR} − {name_amanda} weeks). "
            f"Set to 5 to take a full week, matching the post–month-13 rate."
        ),
    )
    _adam_pre13_weeks_preview = max(0, WEEKS_IN_FIRST_YEAR - amanda_leave_weeks)
    if _adam_pre13_weeks_preview == 0 and amanda_leave_weeks >= WEEKS_IN_FIRST_YEAR:
        st.caption(
            f"{name_amanda}’s {amanda_leave_weeks} leave weeks already cover all of year 1, so "
            f"{name_adam} has **0** weeks at the pre–month-13 rate. This setting has no effect; "
            f"{name_adam}’s remaining SGI days (if any) are taken at 5 d/wk from month 13."
        )
    else:
        st.caption(
            f"Year 1: {name_adam} at this rate for **{_adam_pre13_weeks_preview}** weeks "
            f"({WEEKS_IN_FIRST_YEAR} weeks − **{amanda_leave_weeks}** {name_amanda} weeks)."
        )

with st.container(border=True):
    section_heading(
        f"{name_amanda}’s parental benefit intensity",
        f"Sets the rate during {name_amanda}’s **pre–month-13** weeks. "
        f"Any leave weeks past week {WEEKS_IN_FIRST_YEAR} are automatically at 5 d/wk "
        f"(same rule as {name_adam}’s post–month-13 segment) and draw from the shared SGI pool.",
    )
    amanda_input_mode = st.segmented_control(
        f"How should {name_amanda}’s pre–month-13 days be set?",
        options=(
            "Average days per week",
            "Total SGI days",
        ),
        default="Average days per week",
    )
    _amanda_pre13_weeks_preview = min(amanda_leave_weeks, WEEKS_IN_FIRST_YEAR)
    _amanda_post13_weeks_preview = max(0, amanda_leave_weeks - WEEKS_IN_FIRST_YEAR)
    if amanda_input_mode == "Average days per week":
        amanda_parental_days_per_week = st.number_input(
            f"Parental benefit days per week (avg over {name_amanda}’s pre–month-13 weeks)",
            min_value=0.0,
            max_value=7.0,
            value=float(default_amanda_dpw),
            step=0.25,
            help=(
                "e.g. 5 = full weekdays on benefit, 2.5 ≈ half. "
                f"Pre–month-13 SGI days = this × pre-13 weeks. "
                f"Post–month-13 weeks add 5 × post-13 weeks automatically."
            ),
        )
        sgi_days_amanda = SGI_DAYS_AMANDA
        amanda_dpw_param = amanda_parental_days_per_week
        if _amanda_post13_weeks_preview > 0:
            _auto_post13_days = 5 * _amanda_post13_weeks_preview
            st.caption(
                f"Pre–month-13: ~{amanda_parental_days_per_week:.2f} d/wk × "
                f"**{_amanda_pre13_weeks_preview}** weeks. "
                f"Post–month-13 (auto 5 d/wk): **{_amanda_post13_weeks_preview}** weeks "
                f"= **{_auto_post13_days}** SGI days drawn from the shared pool."
            )
        else:
            st.caption(f"Total {name_amanda} SGI days follow from the formula above — see the summary table.")
    else:
        sgi_days_amanda = st.number_input(
            f"{name_amanda} — SGI days used (pre–month 13)",
            min_value=0,
            value=SGI_DAYS_AMANDA,
            step=1,
            help=(
                f"SGI days for {name_amanda}’s pre–month-13 segment only. "
                f"Any post–month-13 weeks add 5 d/wk on top automatically."
            ),
        )
        amanda_dpw_param = None
        implied_pre13 = amanda_days_per_week_from_sgi_days(
            sgi_days_amanda, _amanda_pre13_weeks_preview
        )
        if _amanda_post13_weeks_preview > 0:
            _auto_post13_days = 5 * _amanda_post13_weeks_preview
            st.caption(
                f"Pre–month-13 implied avg: **{implied_pre13:.2f}** d/wk over "
                f"{_amanda_pre13_weeks_preview} weeks. "
                f"Post–month-13 (auto 5 d/wk): **{_amanda_post13_weeks_preview}** weeks "
                f"= **{_auto_post13_days}** SGI days drawn from the shared pool."
            )
        else:
            st.caption(
                f"Implied average: **{implied_pre13:.2f}** parental-benefit days/week "
                f"over {_amanda_pre13_weeks_preview} weeks."
            )

with st.container(border=True):
    section_heading(
        "Replacement rates on leave days",
        "Daily parental-leave income is **monthly salary × (FK rate + employer top-up) / 30**. "
        "FK pays ~80% of SGI; many employers add a *föräldralön* top-up (~10%) on top.",
    )
    c_fk, c_ta, c_tm = st.columns(3, gap="large")
    with c_fk:
        fk_benefit_pct = st.number_input(
            "FK benefit (% of salary)",
            min_value=0.0,
            max_value=100.0,
            value=80.0,
            step=1.0,
            help="Försäkringskassan föräldrapenning as a % of monthly salary (approx, ignoring the SGI cap).",
        )
    with c_ta:
        adam_topup_pct = st.number_input(
            f"{name_adam} — employer top-up (%)",
            min_value=0.0,
            max_value=100.0,
            value=10.0,
            step=1.0,
            help=f"Föräldralön from {name_adam}'s employer on parental-leave days, as a % of monthly salary.",
        )
    with c_tm:
        amanda_topup_pct = st.number_input(
            f"{name_amanda} — employer top-up (%)",
            min_value=0.0,
            max_value=100.0,
            value=10.0,
            step=1.0,
            help=f"Föräldralön from {name_amanda}'s employer on parental-leave days, as a % of monthly salary.",
        )
    st.caption(
        f"Effective replacement on parental-leave days — "
        f"{name_adam}: **{fk_benefit_pct + adam_topup_pct:.0f}%** · "
        f"{name_amanda}: **{fk_benefit_pct + amanda_topup_pct:.0f}%** of monthly salary."
    )

with st.container(border=True):
    section_heading(
        f"{name_adam} — optional cap / saved SGI days",
        f"Limit {name_adam}'s post–month-13 leave. Any SGI days not used are reported as saved "
        "for later (they stay in the pool). Choose how to specify the cap.",
    )
    adam_cap_mode = st.segmented_control(
        f"Cap {name_adam} by…",
        options=("No cap", "Full-rate weeks", "Saved SGI days"),
        default="No cap",
    )
    adam_capping_param: int | None = None
    adam_saved_sgi_days_param: int | None = None
    if adam_cap_mode == "Full-rate weeks":
        adam_capping = st.number_input(
            "Cap full-rate weeks",
            min_value=1,
            value=10,
            step=1,
            help=f"{name_adam} takes exactly 5 days/week for this many weeks. Remaining SGI days are saved.",
        )
        adam_capping_param = int(adam_capping)
    elif adam_cap_mode == "Saved SGI days":
        adam_saved = st.number_input(
            "Target saved SGI days (kept for later)",
            min_value=1,
            value=50,
            step=1,
            help=f"{name_adam}'s post–month-13 leave shrinks so at least this many SGI days remain unused.",
        )
        adam_saved_sgi_days_param = int(adam_saved)

with st.container(border=True):
    section_heading(
        "Fair split (optional)",
        "The **combined pool** is salary earned in the simulation period plus all parental-benefit cash "
        "(including double days). Choose how to set each person’s **fair percentage** of that pool.",
    )
    fair_split_choice = st.segmented_control(
        "Fair share of combined pool (earned income + parental)",
        options=(
            "By share of regular salary",
            "50 / 50",
        ),
        default="By share of regular salary",
        help=(
            f"**By regular salary:** each person’s share of regular monthly salary "
            f"({name_adam} vs {name_amanda}) sets the % applied to the fair-split pool "
            "(salary while working + parental benefit, **excluding double days**). "
            "Independent of how many weeks each is on leave. "
            "**50/50:** split the pool equally."
        ),
    )
fair_split_mode = "equal" if fair_split_choice == "50 / 50" else "earnings"

data = compute_parental_leave(
    salary_adam=salary_adam,
    salary_amanda=salary_amanda,
    sgi_days_total=sgi_days_total,
    low_level_days_total=low_level_days_total,
    adam_parental_days_per_week_before_month_13=adam_dpw_pre_m13,
    sgi_days_amanda=sgi_days_amanda,
    amanda_leave_weeks=amanda_leave_weeks,
    amanda_parental_days_per_week=amanda_dpw_param,
    double_days=double_days,
    adam_capping_weeks=adam_capping_param,
    adam_saved_sgi_days=adam_saved_sgi_days_param,
    weeks_elapsed_first_year=weeks_elapsed_first_year,
    amanda_parental_days_already_used=amanda_parental_days_already_used,
    adam_parental_days_already_used=adam_parental_days_already_used,
    sgi_pool_days_already_used=sgi_pool_days_already_used,
    fair_split_mode=fair_split_mode,
    fk_benefit_fraction=fk_benefit_pct / 100.0,
    adam_employer_topup_fraction=adam_topup_pct / 100.0,
    amanda_employer_topup_fraction=amanda_topup_pct / 100.0,
    name_adam=name_adam,
    name_amanda=name_amanda,
)

st.divider()
st.markdown("### Results")

summary = data["summary"]
fs = data["fair_split"]

with st.container(border=True):
    section_heading(
        "Fair split results",
        fs.get("fair_split_label", "")
        + " Combined pool = each person’s attributed cash (salary while working + parental benefit, excluding double days); "
        "targets apply the chosen % to that pool.",
    )
    p1, p2, p3 = st.columns(3, gap="small")
    with p1:
        st.metric(
            f"{name_adam}’s fair %",
            f"{100 * fs['adam_share_normal']:.1f}%",
            help=(
                "Share of **regular monthly salary** when mode is “By share of regular salary”; "
                "otherwise 50%. Applied to the fair-split pool (earnings + parental, excluding double days)."
            ),
        )
    with p2:
        st.metric(
            f"{name_amanda}’s fair %",
            f"{100 * fs['amanda_share_normal']:.1f}%",
            help=f"Complements {name_adam}’s % (sums to 100%).",
        )
    with p3:
        amt = fs["transfer_from_adam_to_amanda"]
        st.metric(
            f"Net transfer {name_adam} → {name_amanda}",
            f"{amt:,.0f} SEK",
            help=(
                f"Positive: {name_adam} pays {name_amanda}. Negative: {name_amanda} pays {name_adam}. "
                "Balances actual attributed cash vs fair target."
            ),
        )
    st.caption(fs["settlement_note"])
    st.caption(
        f"**Weekly salary** — {name_adam}: {fs['adam_weekly_salary']:,.0f} SEK/wk, "
        f"{name_amanda}: {fs['amanda_weekly_salary']:,.0f} SEK/wk."
    )
    st.caption(
        f"**Earned in period** (salary while working) — "
        f"{name_adam}: {fs['adam_salary_period']:,.0f} SEK, "
        f"{name_amanda}: {fs['amanda_salary_period']:,.0f} SEK."
    )
    st.caption(
        f"**Parental benefit received** (excluding double days) — "
        f"{name_adam}: {fs['adam_parental_received']:,.0f} SEK, "
        f"{name_amanda}: {fs['amanda_parental_received']:,.0f} SEK · "
        f"Household total incl. double days: {fs['total_parental_household']:,.0f} SEK "
        f"(double days: {fs['double_benefit_household']:,.0f} SEK)."
    )
    st.caption(
        f"**Attributed cash** (= earned + parental received) — "
        f"{name_adam}: {fs['adam_total_cash']:,.0f} SEK (fair {fs['adam_target']:,.0f}) · "
        f"{name_amanda}: {fs['amanda_total_cash']:,.0f} SEK (fair {fs['amanda_target']:,.0f}). "
        f"Reference total for fair split: **{fs['reference_earned_plus_parental']:,.0f} SEK**. "
        "Double days are shown for household context but excluded from the transfer calculation."
    )

m1, m2, m3, m4 = st.columns(4, gap="small")
_avg_weekly_total = summary.get("Average Weekly total income")
_avg_monthly_total = (
    float(_avg_weekly_total) * WEEKS_PER_MONTH
    if isinstance(_avg_weekly_total, (int, float))
    else None
)
metric_specs = [
    (m1, "Usual monthly income", summary.get("Usual monthly income"), "SEK/month baseline"),
    (m2, "Avg. household / month (period)", _avg_monthly_total, "SEK/month including salaries"),
    (m3, "Total household (period)", summary.get("Total Household Income in total"), "Sum over weeks"),
    (m4, f"{name_amanda} days/week", summary.get(f"{name_amanda} avg. parental days/week"), "Implied average"),
]
for col, label, val, hint in metric_specs:
    if isinstance(val, float):
        disp = f"{val:,.0f}" if val == int(val) else f"{val:,.2f}"
    elif isinstance(val, int):
        disp = f"{val:,}"
    else:
        disp = str(val) if val is not None else "—"
    with col:
        st.metric(label, disp, help=hint)

st.subheader("Full summary")
_FAIR_FIRST_KEYS = (
    "Fair split mode",
    f"{name_adam} fair share (%)",
    f"{name_amanda} fair share (%)",
    f"{name_adam} weekly salary (SEK)",
    f"{name_amanda} weekly salary (SEK)",
    f"Earned income (period, SEK) — {name_adam}",
    f"Earned income (period, SEK) — {name_amanda}",
    f"Parental benefit received (period, SEK) — {name_adam}",
    f"Parental benefit received (period, SEK) — {name_amanda}",
    "Parental benefit (period, SEK) — household",
    "Double-day benefit (household, SEK; excluded from fair split)",
    "Reference total for fair split (earned + parental excl. double days, SEK)",
    f"{name_adam} total cash (model period)",
    f"{name_amanda} total cash (model period)",
    f"Fair share for {name_adam} (SEK)",
    f"Fair share for {name_amanda} (SEK)",
    f"Net transfer {name_adam} → {name_amanda} (SEK; negative = the other way)",
    "Settlement",
)
rows = []
for k, v in summary.items():
    if k in set(_FAIR_FIRST_KEYS):
        continue
    if isinstance(v, bool):
        rows.append({"Metric": k, "Value": str(v)})
    elif isinstance(v, int):
        rows.append({"Metric": k, "Value": f"{v:,}"})
    elif isinstance(v, float):
        rows.append({"Metric": k, "Value": f"{v:,.2f}"})
    else:
        rows.append({"Metric": k, "Value": str(v)})
def _fmt_summary_val(v: object) -> str:
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


fair_rows = [{"Metric": k, "Value": _fmt_summary_val(summary[k])} for k in _FAIR_FIRST_KEYS if k in summary]
st.dataframe(
    pd.DataFrame(fair_rows + rows),
    width="stretch",
    hide_index=True,
    height=520,
)

st.subheader("Income over time (monthly)")
if weeks_elapsed_first_year > 0:
    st.caption("Month 1 on the chart is the **first month ahead** from your “already in progress” point.")
_months, _parental_month, _household_month = aggregate_timeline_monthly(data["timeline"])
_leave_end_month = leave_end_month_from_timeline(data["timeline"])
chart_df = pd.DataFrame(
    {
        "Month": _months,
        "Parental benefit (household)": _parental_month,
        "Household total": _household_month,
    }
)
long_df = chart_df.melt(id_vars=["Month"], var_name="Series", value_name="SEK / month")
_base = alt.Chart(long_df).encode(
    x=alt.X("Month:Q", title="Month", scale=alt.Scale(nice=False)),
    y=alt.Y("SEK / month:Q", title="SEK / month", axis=alt.Axis(format="~s")),
    color=alt.Color(
        "Series:N",
        legend=alt.Legend(title=None, orient="top"),
        scale=alt.Scale(range=["#81CAD6", "#DC3E26"]),
    ),
    tooltip=[
        alt.Tooltip("Month:Q", title="Month"),
        alt.Tooltip("Series:N", title="Series"),
        alt.Tooltip("SEK / month:Q", title="SEK / mo", format=",.0f"),
    ],
)
_income_chart = (
    _base.mark_line(interpolate="monotone", strokeWidth=2.5)
    + _base.mark_point(filled=True, size=56, stroke="white", strokeWidth=2)
)
if _leave_end_month is not None and _months and _leave_end_month < _months[-1]:
    _rule_df = pd.DataFrame({"x": [_leave_end_month + 0.5]})
    _rule = (
        alt.Chart(_rule_df)
        .mark_rule(color="#1a1a1a", strokeDash=[4, 4], opacity=0.5)
        .encode(x="x:Q")
    )
    _income_chart = _income_chart + _rule
_income_chart = (
    _income_chart.properties(height=400, width="container").configure_view(strokeWidth=0).interactive()
)
st.altair_chart(_income_chart, width="stretch")
if _leave_end_month is not None and _months and _leave_end_month < _months[-1]:
    st.caption(
        f"Dashed line marks the end of leave (month {_leave_end_month}); weeks after that show "
        "both parents back on full salary for visual context."
    )

st.subheader("Week by week")
tl = pd.DataFrame(data["timeline"])
rename = {
    "week": "Week",
    "approx_month": "~Month",
    "leave_focus": "Who is on leave",
    "phase": "Model assumption",
    "parental_benefit_weekly": "Parental benefit (SEK/wk)",
    "household_total": "Household total (SEK/wk)",
    "adam_cash_weekly": f"{name_adam} cash (SEK/wk)",
    "amanda_cash_weekly": f"{name_amanda} cash (SEK/wk)",
    "salary_note": "Salary in the mix",
}
display_cols = [
    "week",
    "approx_month",
    "leave_focus",
    "phase",
    "adam_cash_weekly",
    "amanda_cash_weekly",
    "parental_benefit_weekly",
    "household_total",
    "salary_note",
]
pretty = tl[display_cols].rename(columns=rename)
st.dataframe(pretty, width="stretch", hide_index=True, height=420)

with st.expander("SGI day accounting (internals)"):
    st.json(data["internals"])
