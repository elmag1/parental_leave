import logging
from typing import Any, Literal

import matplotlib.pyplot as plt

FairSplitMode = Literal["earnings", "equal"]

AMANDA_MONTHS_LEAVE = 9
WEEKS_PER_MONTH = 4.33
AMANDA_LEAVE_WEEKS_DEFAULT = int(round(AMANDA_MONTHS_LEAVE * WEEKS_PER_MONTH))
SGI_DAYS_AMANDA = 175
DOUBLE_DAYS_TO_TAKE = 20
WEEKS_IN_FIRST_YEAR = 52
WEEKS_PER_YEAR = 52
DAYS_PER_WEEK_FULL_TIME = 5


def sgi_days_amanda_from_days_per_week(
    amanda_parental_days_per_week: float,
    amanda_leave_weeks: int,
) -> int:
    """Total SGI days over Amanda's leave: days/week × weeks on leave."""
    return max(0, round(amanda_parental_days_per_week * amanda_leave_weeks))


def amanda_days_per_week_from_sgi_days(
    sgi_days_amanda: float,
    amanda_leave_weeks: int,
) -> float:
    """Implied average days/week from total SGI days (inverse of the model above)."""
    return (sgi_days_amanda / amanda_leave_weeks) if amanda_leave_weeks else 0.0


def aggregate_timeline_monthly(
    timeline: list[dict[str, Any]],
    weeks_per_month: float = WEEKS_PER_MONTH,
) -> tuple[list[int], list[float], list[float]]:
    """Group a weekly timeline by ``approx_month`` and return monthly-equivalent income.

    Each monthly value is ``mean(weekly values in that bucket) * weeks_per_month`` so months
    with 4 or 5 weeks produce consistent monthly-income numbers rather than bucket totals that
    fluctuate with bucket width.

    Returns ``(months, parental_benefit_monthly, household_total_monthly)``.
    """
    buckets: dict[int, dict[str, list[float]]] = {}
    for row in timeline:
        m = int(row["approx_month"])
        bucket = buckets.setdefault(m, {"parental": [], "household": []})
        bucket["parental"].append(float(row["parental_benefit_weekly"]))
        bucket["household"].append(float(row["household_total"]))
    months = sorted(buckets.keys())
    parental = [
        (sum(buckets[m]["parental"]) / len(buckets[m]["parental"])) * weeks_per_month
        for m in months
    ]
    household = [
        (sum(buckets[m]["household"]) / len(buckets[m]["household"])) * weeks_per_month
        for m in months
    ]
    return months, parental, household


def leave_end_month_from_timeline(timeline: list[dict[str, Any]]) -> int | None:
    """Return the last ``approx_month`` that still contains leave weeks (or ``None``)."""
    last_leave_month: int | None = None
    for row in timeline:
        if row.get("phase_kind", "leave") == "leave":
            last_leave_month = int(row["approx_month"])
    return last_leave_month


def compute_parental_leave(
    salary_adam=50000,
    salary_amanda=40000,
    sgi_days_total=390,
    low_level_days_total=90,
    adam_parental_days_per_week_before_month_13=4,
    sgi_days_amanda=SGI_DAYS_AMANDA,
    amanda_leave_weeks=AMANDA_LEAVE_WEEKS_DEFAULT,
    amanda_parental_days_per_week: float | None = None,
    double_days=DOUBLE_DAYS_TO_TAKE,
    adam_capping_weeks: int | None = None,
    adam_saved_sgi_days: int | None = None,
    post_leave_weeks: int = int(round(WEEKS_PER_MONTH)),
    weeks_elapsed_first_year: int = 0,
    amanda_parental_days_already_used: int = 0,
    adam_parental_days_already_used: int = 0,
    sgi_pool_days_already_used: int = 0,
    fair_split_mode: FairSplitMode = "earnings",
    fk_benefit_fraction: float = 0.80,
    adam_employer_topup_fraction: float = 0.10,
    amanda_employer_topup_fraction: float = 0.10,
    name_adam: str = "Adam",
    name_amanda: str = "Amanda",
) -> dict[str, Any]:
    """
    Compute weekly parental benefit and household income, with a clear per-week timeline.

    Each timeline row explains who receives parental benefit (SGI-based), who is assumed to
    draw a normal salary that week, and the household total. Salaries are prorated as
    ``monthly_salary * 12 / 52`` on non-leave weeks.

    If ``amanda_parental_days_per_week`` is set, it overrides ``sgi_days_amanda`` by deriving
    total days as: days/week × remaining Amanda leave weeks (then cap).

    Adam's SGI days in the first year at the pre–month-13 rate use the **remaining** weeks in
    that window after ``weeks_elapsed_first_year`` (baby's age in weeks during year 1).

    Optional ``*_parental_days_already_used`` subtract SGI days already drawn (on top of the
    elapsed-weeks shrink), for fine-tuning. ``sgi_pool_days_already_used`` reduces the shared
    pool before Adam's post–month-13 weeks.

    ``adam_capping_weeks`` caps how many weeks Adam spends at the post–month-13 full-rate
    segment. He then takes exactly 5 days/week for that many weeks and the rest of his SGI days
    are reported as saved for later. Alternatively, pass ``adam_saved_sgi_days`` to *target* a
    number of saved days and have the capping weeks derived.

    ``post_leave_weeks`` appends N "back to normal" weeks after the leave ends (both parents on
    full salary, no parental benefit). These weeks appear in the timeline and in plots but are
    **excluded** from averages, totals, and the fair-split calculation — they're a visual
    bookend only.

    Fair split: ``fair_split_mode`` ``"earnings"`` applies each partner's share of **period earned
    income** to the **full** combined pool (earned + parental cash). ``"equal"`` splits that pool
    50/50.

    Daily parental-leave income is modelled as
    ``monthly_salary * (fk_benefit_fraction + <parent>_employer_topup_fraction) / 30``.
    ``fk_benefit_fraction`` approximates Försäkringskassan's SGI replacement rate (~0.80); each
    parent's ``*_employer_topup_fraction`` represents any *föräldralön* top-up their employer pays
    on top of FK on parental-leave days (commonly ~0.10).
    """
    adam_replacement_rate = fk_benefit_fraction + adam_employer_topup_fraction
    amanda_replacement_rate = fk_benefit_fraction + amanda_employer_topup_fraction
    adam_daily = (salary_adam * adam_replacement_rate) / 30
    amanda_daily = (salary_amanda * amanda_replacement_rate) / 30

    adam_weekly_salary = salary_adam * 12 / WEEKS_PER_YEAR
    amanda_weekly_salary = salary_amanda * 12 / WEEKS_PER_YEAR

    amanda_sgi_planned_input = sgi_days_amanda

    weeks_elapsed_first_year = max(0, min(weeks_elapsed_first_year, WEEKS_IN_FIRST_YEAR))

    amanda_pre13_weeks_total = min(amanda_leave_weeks, WEEKS_IN_FIRST_YEAR)
    amanda_post13_weeks_total = max(0, amanda_leave_weeks - WEEKS_IN_FIRST_YEAR)
    amanda_pre13_weeks_remaining = max(0, amanda_pre13_weeks_total - weeks_elapsed_first_year)
    amanda_post13_weeks_remaining = amanda_post13_weeks_total
    amanda_leave_weeks_remaining = amanda_pre13_weeks_remaining + amanda_post13_weeks_remaining

    adam_year1_weeks_total = max(0, WEEKS_IN_FIRST_YEAR - amanda_leave_weeks)
    adam_pre13_weeks_elapsed = max(0, weeks_elapsed_first_year - amanda_leave_weeks)
    weeks_adam_parental_before_month_13 = max(0, adam_year1_weeks_total - adam_pre13_weeks_elapsed)

    sgi_days_source = "direct"
    if amanda_parental_days_per_week is not None:
        amanda_pre13_sgi_days = sgi_days_amanda_from_days_per_week(
            amanda_parental_days_per_week, amanda_pre13_weeks_remaining
        )
        sgi_days_source = "from_days_per_week"
    else:
        if amanda_pre13_weeks_total > 0:
            amanda_pre13_sgi_days = int(
                round(amanda_sgi_planned_input * (amanda_pre13_weeks_remaining / amanda_pre13_weeks_total))
            )
        else:
            amanda_pre13_sgi_days = 0

    amanda_pre13_sgi_days = max(0, amanda_pre13_sgi_days - amanda_parental_days_already_used)

    am_pre13_max_days = amanda_pre13_weeks_remaining * 7
    if amanda_pre13_weeks_remaining > 0 and amanda_pre13_sgi_days > am_pre13_max_days:
        logging.warning(
            "Nr of SGI days more than 7/week across %s's pre–month-13 leave; capping to %s",
            name_amanda,
            am_pre13_max_days,
        )
        amanda_pre13_sgi_days = am_pre13_max_days

    amanda_post13_sgi_days = DAYS_PER_WEEK_FULL_TIME * amanda_post13_weeks_remaining

    sgi_days_amanda = amanda_pre13_sgi_days + amanda_post13_sgi_days

    if amanda_pre13_weeks_remaining > 0:
        amanda_pre13_dpw = amanda_pre13_sgi_days / amanda_pre13_weeks_remaining
        amanda_pre13_weekly_income: list[float] = (
            [amanda_daily * amanda_pre13_dpw] * amanda_pre13_weeks_remaining
        )
    else:
        amanda_pre13_dpw = 0.0
        amanda_pre13_weekly_income = []

    amanda_post13_weekly_income: list[float] = (
        [amanda_daily * DAYS_PER_WEEK_FULL_TIME] * amanda_post13_weeks_remaining
    )
    amanda_weekly_income: list[float] = amanda_pre13_weekly_income + amanda_post13_weekly_income

    if amanda_leave_weeks_remaining > 0:
        amanda_days_per_week_avg = sgi_days_amanda / amanda_leave_weeks_remaining
    else:
        amanda_days_per_week_avg = 0.0

    implied_days_per_week = amanda_days_per_week_avg

    adam_weekly_income_part = [
        adam_daily * adam_parental_days_per_week_before_month_13
    ] * weeks_adam_parental_before_month_13

    adam_sgi_days_pre_month_13 = (
        adam_parental_days_per_week_before_month_13 * weeks_adam_parental_before_month_13
    )
    adam_sgi_days_pre_month_13 = max(0, adam_sgi_days_pre_month_13 - adam_parental_days_already_used)

    adam_remaining_days = max(
        0,
        sgi_days_total
        - sgi_days_amanda
        - adam_sgi_days_pre_month_13
        - double_days
        - sgi_pool_days_already_used,
    )

    remaining_days_last_week = 0.0
    saved_sgi_days = 0
    max_full_weeks_available = int(adam_remaining_days / DAYS_PER_WEEK_FULL_TIME)
    # Ceiling of weeks if we also used the partial last week (= "no cap" natural length).
    natural_weeks_ceiling = -(-int(adam_remaining_days) // DAYS_PER_WEEK_FULL_TIME)

    if adam_capping_weeks is not None and int(adam_capping_weeks) < natural_weeks_ceiling:
        capping_weeks_effective: int | None = max(0, min(int(adam_capping_weeks), max_full_weeks_available))
    elif adam_saved_sgi_days is not None and int(adam_saved_sgi_days) > 0:
        target_used_days = max(0, adam_remaining_days - int(adam_saved_sgi_days))
        capping_weeks_effective = int(target_used_days / DAYS_PER_WEEK_FULL_TIME)
    else:
        capping_weeks_effective = None

    if capping_weeks_effective is not None:
        adam_weekly_income_full = [adam_daily * DAYS_PER_WEEK_FULL_TIME] * capping_weeks_effective
        saved_sgi_days = int(adam_remaining_days - DAYS_PER_WEEK_FULL_TIME * capping_weeks_effective)
    else:
        full_weeks = max_full_weeks_available
        adam_weekly_income_full = [adam_daily * DAYS_PER_WEEK_FULL_TIME] * full_weeks
        remaining_days_last_week = adam_remaining_days - full_weeks * DAYS_PER_WEEK_FULL_TIME
        if remaining_days_last_week > 0:
            adam_weekly_income_full.append(adam_daily * remaining_days_last_week)

    complete_household_income: list[float] = []
    complete_household_income += [x + adam_weekly_salary for x in amanda_weekly_income]
    complete_household_income += [x + amanda_weekly_salary for x in adam_weekly_income_part]
    complete_household_income += [x + amanda_weekly_salary for x in adam_weekly_income_full]

    weekly_income: list[float] = []
    weekly_income += amanda_weekly_income
    weekly_income += adam_weekly_income_part
    weekly_income += adam_weekly_income_full

    amanda_weeks = len(amanda_weekly_income)
    adam_pre13_weeks = len(adam_weekly_income_part)
    adam_full_weeks = len(adam_weekly_income_full)

    adam_cash_weekly: list[float] = (
        [adam_weekly_salary] * amanda_weeks
        + list(adam_weekly_income_part)
        + list(adam_weekly_income_full)
    )
    amanda_cash_weekly: list[float] = (
        list(amanda_weekly_income)
        + [amanda_weekly_salary] * adam_pre13_weeks
        + [amanda_weekly_salary] * adam_full_weeks
    )

    double_benefit_value = adam_daily * double_days
    total_parental_household = sum(weekly_income) + double_benefit_value

    adam_parental_received_excl_double = sum(adam_weekly_income_part) + sum(adam_weekly_income_full)
    amanda_parental_received_excl_double = sum(amanda_weekly_income)

    adam_salary_period = adam_weekly_salary * amanda_weeks
    amanda_salary_period = amanda_weekly_salary * (adam_pre13_weeks + adam_full_weeks)
    total_labor_period = adam_salary_period + amanda_salary_period

    total_regular_salary = salary_adam + salary_amanda
    if fair_split_mode == "equal":
        adam_share_normal = 0.5
        amanda_share_normal = 0.5
        fair_split_label = "50 / 50 (equal split of earned + parental, excluding double days)"
    elif total_regular_salary > 0:
        adam_share_normal = salary_adam / total_regular_salary
        amanda_share_normal = salary_amanda / total_regular_salary
        fair_split_label = "By share of regular monthly salary (applied to earned + parental, excluding double days)"
    else:
        adam_share_normal = 0.5
        amanda_share_normal = 0.5
        fair_split_label = "50 / 50 (no salary set — fallback)"

    adam_parental_received_total = adam_parental_received_excl_double
    amanda_parental_received_total = amanda_parental_received_excl_double

    adam_total_cash = sum(adam_cash_weekly)
    amanda_total_cash = sum(amanda_cash_weekly)

    pool_total = adam_total_cash + amanda_total_cash
    adam_target = pool_total * adam_share_normal
    amanda_target = pool_total * amanda_share_normal
    transfer_from_adam_to_amanda = adam_total_cash - adam_target
    _t = abs(round(transfer_from_adam_to_amanda))
    if transfer_from_adam_to_amanda > 0:
        settlement_note = f"{name_adam} pays {name_amanda} {_t:,} SEK ({fair_split_label})."
    elif transfer_from_adam_to_amanda < 0:
        settlement_note = f"{name_amanda} pays {name_adam} {_t:,} SEK ({fair_split_label})."
    else:
        settlement_note = "No transfer needed for this split rule."

    timeline: list[dict[str, Any]] = []
    n = len(weekly_income)
    amanda_pre13_end = amanda_pre13_weeks_remaining
    amanda_end = amanda_weeks
    adam_pre_end = amanda_weeks + adam_pre13_weeks
    for i in range(n):
        week = i + 1
        parental = weekly_income[i]
        household = complete_household_income[i]
        approx_month = int((i) / WEEKS_PER_MONTH) + 1
        if amanda_pre13_weeks_remaining > 0 and week <= amanda_pre13_end:
            phase = (
                f"{name_amanda}: parental benefit before month 13 at "
                f"~{amanda_pre13_dpw:.2f} days/week ({name_adam} works full salary)"
            )
            leave_focus = (
                f"{name_amanda} on parental leave (pre–month 13; ~{amanda_pre13_dpw:.1f} d/wk)"
            )
            salary_note = f"{name_adam} salary {adam_weekly_salary:,.0f} SEK/wk"
        elif amanda_post13_weeks_remaining > 0 and week <= amanda_end:
            phase = (
                f"{name_amanda}: parental benefit from month 13 at 5 days/week "
                f"({name_adam} works full salary)"
            )
            leave_focus = (
                f"{name_amanda} on parental leave (5 d/wk from month 13 in this model)"
            )
            salary_note = f"{name_adam} salary {adam_weekly_salary:,.0f} SEK/wk"
        elif week <= adam_pre_end:
            phase = (
                f"{name_adam}: parental benefit before month 13 at "
                f"{adam_parental_days_per_week_before_month_13} day(s)/week "
                f"({name_amanda} works full salary)"
            )
            leave_focus = (
                f"{name_adam} on parental leave (pre–month 13; "
                f"{adam_parental_days_per_week_before_month_13} d/wk)"
            )
            salary_note = f"{name_amanda} salary {amanda_weekly_salary:,.0f} SEK/wk"
        else:
            phase = (
                f"{name_adam}: parental benefit from month 13 at 5 days/week "
                f"({name_amanda} works full salary)"
            )
            leave_focus = f"{name_adam} on parental leave (5 d/wk from month 13 in this model)"
            salary_note = f"{name_amanda} salary {amanda_weekly_salary:,.0f} SEK/wk"

        timeline.append(
            {
                "week": week,
                "approx_month": approx_month,
                "phase": phase,
                "leave_focus": leave_focus,
                "parental_benefit_weekly": round(parental),
                "household_total": round(household),
                "adam_cash_weekly": round(adam_cash_weekly[i]),
                "amanda_cash_weekly": round(amanda_cash_weekly[i]),
                "salary_note": salary_note,
                "phase_kind": "leave",
            }
        )

    post_leave_weeks_used = max(0, int(post_leave_weeks))
    post_leave_household_weekly = adam_weekly_salary + amanda_weekly_salary
    for j in range(post_leave_weeks_used):
        week = n + j + 1
        approx_month = int((week - 1) / WEEKS_PER_MONTH) + 1
        timeline.append(
            {
                "week": week,
                "approx_month": approx_month,
                "phase": "Back to work — both parents on full salary (no parental benefit).",
                "leave_focus": "Post-leave baseline",
                "parental_benefit_weekly": 0,
                "household_total": round(post_leave_household_weekly),
                "adam_cash_weekly": round(adam_weekly_salary),
                "amanda_cash_weekly": round(amanda_weekly_salary),
                "salary_note": (
                    f"{name_adam} {adam_weekly_salary:,.0f} + "
                    f"{name_amanda} {amanda_weekly_salary:,.0f} SEK/wk"
                ),
                "phase_kind": "post_leave",
            }
        )

    total_income_fk = round(sum(weekly_income)) + adam_daily * double_days
    total_income = sum(complete_household_income)
    avg_weekly = round(total_income_fk / len(weekly_income), 2) if weekly_income else 0
    avg_total_income = round(total_income / len(complete_household_income), 2) if complete_household_income else 0

    full_weeks_count = n - (1 if remaining_days_last_week > 0 else 0)
    if capping_weeks_effective is not None and saved_sgi_days > 0:
        weeks_of_leave_desc = (
            f"Full weeks {n} (capped; {saved_sgi_days} SGI days saved for later)"
        )
    elif remaining_days_last_week > 0:
        weeks_of_leave_desc = (
            f"Full weeks {full_weeks_count} and {round(remaining_days_last_week)} SGI days "
            f"worth in last week"
        )
    else:
        weeks_of_leave_desc = f"Full weeks {n}"

    summary = {
        "Weeks of Leave": weeks_of_leave_desc,
        "Total Household Income (parental leave)": total_income_fk,
        "Total Household Income in total": total_income,
        "Average Weekly Parental Income": avg_weekly,
        "Average Weekly total income": avg_total_income,
        "Usual weekly income": round(adam_weekly_salary + amanda_weekly_salary, 2),
        "Usual monthly income": salary_adam + salary_amanda,
        f"{name_adam} weekly salary (SEK)": round(adam_weekly_salary, 2),
        f"{name_amanda} weekly salary (SEK)": round(amanda_weekly_salary, 2),
        f"{name_amanda} avg. parental days/week": round(implied_days_per_week, 2),
        "Weeks elapsed (baby in year 1)": weeks_elapsed_first_year,
        f"{name_amanda} leave — planned weeks (total)": amanda_leave_weeks,
        f"{name_amanda} leave — weeks remaining (forward)": amanda_leave_weeks_remaining,
        f"{name_amanda} weeks at pre–month-13 rate (forward)": amanda_pre13_weeks_remaining,
        f"{name_amanda} weeks at post–month-13 rate (5 d/wk, auto)": amanda_post13_weeks_remaining,
        f"{name_adam} weeks at pre–month-13 rate (forward)": weeks_adam_parental_before_month_13,
        f"{name_adam} weeks at post–month-13 rate (5 d/wk)": adam_full_weeks,
        f"{name_amanda} SGI Days (total: pre + post–month 13)": sgi_days_amanda,
        f"{name_amanda} SGI days (before month 13)": int(round(amanda_pre13_sgi_days)),
        f"{name_amanda} SGI days (from month 13, 5 d/wk auto)": int(round(amanda_post13_sgi_days)),
        f"{name_adam} SGI days (before month 13)": round(adam_sgi_days_pre_month_13),
        f"{name_adam} SGI days available (from month 13, 5 d/wk)": round(adam_remaining_days),
        f"{name_adam} SGI days actually used (from month 13)": round(adam_remaining_days - saved_sgi_days),
        f"{name_adam} SGI days saved (for later)": int(saved_sgi_days),
        "Post-leave preview weeks (both salaries)": post_leave_weeks_used,
        "Low-Level Days Saved": low_level_days_total,
        "Double Days": double_days,
        "FK benefit fraction (of salary)": round(fk_benefit_fraction, 4),
        f"{name_adam} employer top-up fraction": round(adam_employer_topup_fraction, 4),
        f"{name_amanda} employer top-up fraction": round(amanda_employer_topup_fraction, 4),
        f"{name_adam} daily parental income (SEK)": round(adam_daily),
        f"{name_amanda} daily parental income (SEK)": round(amanda_daily),
        f"{name_amanda} parental days already used (extra)": amanda_parental_days_already_used,
        f"{name_adam} parental days already used (year-1 segment)": adam_parental_days_already_used,
        "SGI pool days already used (rest)": sgi_pool_days_already_used,
        "Fair split mode": fair_split_label,
        f"{name_adam} fair share (%)": round(100 * adam_share_normal, 2),
        f"{name_amanda} fair share (%)": round(100 * amanda_share_normal, 2),
        f"Earned income (period, SEK) — {name_adam}": round(adam_salary_period),
        f"Earned income (period, SEK) — {name_amanda}": round(amanda_salary_period),
        f"Parental benefit received (period, SEK) — {name_adam}": round(adam_parental_received_total),
        f"Parental benefit received (period, SEK) — {name_amanda}": round(amanda_parental_received_total),
        "Parental benefit (period, SEK) — household": round(total_parental_household),
        "Double-day benefit (household, SEK; excluded from fair split)": round(double_benefit_value),
        "Reference total for fair split (earned + parental excl. double days, SEK)": round(pool_total),
        f"{name_adam} total cash (model period)": round(adam_total_cash),
        f"{name_amanda} total cash (model period)": round(amanda_total_cash),
        f"Fair share for {name_adam} (SEK)": round(adam_target),
        f"Fair share for {name_amanda} (SEK)": round(amanda_target),
        f"Net transfer {name_adam} → {name_amanda} (SEK; negative = the other way)": round(
            transfer_from_adam_to_amanda
        ),
        "Settlement": settlement_note,
    }

    return {
        "weekly_income": weekly_income,
        "complete_household_income": complete_household_income,
        "adam_cash_weekly": adam_cash_weekly,
        "amanda_cash_weekly": amanda_cash_weekly,
        "timeline": timeline,
        "summary": summary,
        "names": {"adam": name_adam, "amanda": name_amanda},
        "fair_split": {
            "fair_split_mode": fair_split_mode,
            "fair_split_label": fair_split_label,
            "adam_share_normal": adam_share_normal,
            "amanda_share_normal": amanda_share_normal,
            "adam_salary_period": adam_salary_period,
            "amanda_salary_period": amanda_salary_period,
            "adam_weekly_salary": adam_weekly_salary,
            "amanda_weekly_salary": amanda_weekly_salary,
            "adam_parental_received": adam_parental_received_total,
            "amanda_parental_received": amanda_parental_received_total,
            "total_parental_household": total_parental_household,
            "double_benefit_household": double_benefit_value,
            "total_labor_period": total_labor_period,
            "reference_earned_plus_parental": pool_total,
            "adam_total_cash": adam_total_cash,
            "amanda_total_cash": amanda_total_cash,
            "pool_total": pool_total,
            "adam_target": adam_target,
            "amanda_target": amanda_target,
            "transfer_from_adam_to_amanda": transfer_from_adam_to_amanda,
            "settlement_note": settlement_note,
        },
        "internals": {
            "adam_sgi_days_pre_month_13": adam_sgi_days_pre_month_13,
            "adam_remaining_days": adam_remaining_days,
            "adam_sgi_days_saved": int(saved_sgi_days),
            "post_leave_weeks": post_leave_weeks_used,
            "remaining_days_last_week": remaining_days_last_week,
            "adam_capping_weeks_input": adam_capping_weeks,
            "adam_saved_sgi_days_input": adam_saved_sgi_days,
            "adam_capping_weeks_effective": capping_weeks_effective,
            "weeks_per_year": WEEKS_PER_YEAR,
            "weeks_per_month_approx": WEEKS_PER_MONTH,
            "amanda_leave_weeks_planned": amanda_leave_weeks,
            "weeks_elapsed_first_year": weeks_elapsed_first_year,
            "amanda_leave_weeks_remaining": amanda_leave_weeks_remaining,
            "amanda_pre13_weeks_remaining": amanda_pre13_weeks_remaining,
            "amanda_post13_weeks_remaining": amanda_post13_weeks_remaining,
            "amanda_pre13_sgi_days": int(round(amanda_pre13_sgi_days)),
            "amanda_post13_sgi_days": int(round(amanda_post13_sgi_days)),
            "amanda_pre13_days_per_week": round(amanda_pre13_dpw, 4),
            "weeks_adam_parental_before_month_13": weeks_adam_parental_before_month_13,
            "adam_weeks_post_month_13_full_rate": adam_full_weeks,
            "amanda_parental_days_per_week_input": amanda_parental_days_per_week,
            "sgi_days_amanda_source": sgi_days_source,
            "amanda_implied_days_per_week": implied_days_per_week,
            "amanda_parental_days_already_used": amanda_parental_days_already_used,
            "adam_parental_days_already_used": adam_parental_days_already_used,
            "sgi_pool_days_already_used": sgi_pool_days_already_used,
            "adam_weekly_salary": adam_weekly_salary,
            "amanda_weekly_salary": amanda_weekly_salary,
        },
    }


def parental_leave_with_plot(
    salary_adam=50000,
    salary_amanda=40000,
    sgi_days_total=390,
    low_level_days_total=90,
    adam_parental_days_per_week_before_month_13=4,
    sgi_days_amanda=SGI_DAYS_AMANDA,
    amanda_leave_weeks=AMANDA_LEAVE_WEEKS_DEFAULT,
    amanda_parental_days_per_week=None,
    double_days=DOUBLE_DAYS_TO_TAKE,
    adam_capping_weeks: int | None = None,
    adam_saved_sgi_days: int | None = None,
    post_leave_weeks: int = int(round(WEEKS_PER_MONTH)),
    weeks_elapsed_first_year: int = 0,
    amanda_parental_days_already_used: int = 0,
    adam_parental_days_already_used: int = 0,
    sgi_pool_days_already_used: int = 0,
    fair_split_mode: FairSplitMode = "earnings",
    fk_benefit_fraction: float = 0.80,
    adam_employer_topup_fraction: float = 0.10,
    amanda_employer_topup_fraction: float = 0.10,
    name_adam: str = "Adam",
    name_amanda: str = "Amanda",
    save_path="monthly_income.png",
):
    """
    Calculates and plots weekly household income during parental leave.

    Parameters:
        salary_adam (int): Adam's monthly salary (higher income).
        salary_amanda (int): Amanda's monthly salary (lower income).
        sgi_days_total (int): SGI days available (shared pool).
        low_level_days_total (int): Low-level days reserved.
        adam_parental_days_per_week_before_month_13 (int): Adam's parental-benefit days per
            week before month 13 (this model uses full 5 days/week from month 13).
        sgi_days_amanda (int): SGI days Amanda will use.
        amanda_leave_weeks (int): Weeks Amanda is on leave in the baby's first year; Adam's
            weeks at the pre–month-13 rate are ``52 − amanda_leave_weeks``.
        double_days (int): Shared leave days (counted as 2).
        adam_capping_weeks (int or None): Cap Adam's full-time leave in weeks.

    Returns:
        dict: Summary statistics, timeline, and series for charts.
    """
    data = compute_parental_leave(
        salary_adam=salary_adam,
        salary_amanda=salary_amanda,
        sgi_days_total=sgi_days_total,
        low_level_days_total=low_level_days_total,
        adam_parental_days_per_week_before_month_13=adam_parental_days_per_week_before_month_13,
        sgi_days_amanda=sgi_days_amanda,
        amanda_leave_weeks=amanda_leave_weeks,
        amanda_parental_days_per_week=amanda_parental_days_per_week,
        double_days=double_days,
        adam_capping_weeks=adam_capping_weeks,
        adam_saved_sgi_days=adam_saved_sgi_days,
        post_leave_weeks=post_leave_weeks,
        weeks_elapsed_first_year=weeks_elapsed_first_year,
        amanda_parental_days_already_used=amanda_parental_days_already_used,
        adam_parental_days_already_used=adam_parental_days_already_used,
        sgi_pool_days_already_used=sgi_pool_days_already_used,
        fair_split_mode=fair_split_mode,
        fk_benefit_fraction=fk_benefit_fraction,
        adam_employer_topup_fraction=adam_employer_topup_fraction,
        amanda_employer_topup_fraction=amanda_employer_topup_fraction,
        name_adam=name_adam,
        name_amanda=name_amanda,
    )
    weekly_income = data["weekly_income"]
    complete_household_income = data["complete_household_income"]
    months, monthly_parental, monthly_household = aggregate_timeline_monthly(data["timeline"])
    leave_end_month = leave_end_month_from_timeline(data["timeline"])

    plt.figure(figsize=(12, 6))
    plt.plot(
        months,
        monthly_parental,
        marker="o",
        linewidth=2,
        label="Parental benefit (household, monthly)",
    )
    plt.plot(
        months,
        monthly_household,
        marker="o",
        linewidth=2,
        label="Household total (monthly)",
    )
    if leave_end_month is not None and leave_end_month < (months[-1] if months else 0):
        plt.axvline(
            x=leave_end_month + 0.5,
            color="#94a3b8",
            linestyle="--",
            linewidth=1,
            label="Leave ends",
        )
    plt.title(
        f"Monthly household income during parental leave ({name_adam} & {name_amanda})",
        fontsize=14,
    )
    plt.xlabel("Month", fontsize=12)
    plt.ylabel("SEK / month", fontsize=12)
    plt.grid(True)
    plt.tight_layout()
    plt.legend()
    plt.savefig(save_path)

    out = dict(data["summary"])
    out["timeline"] = data["timeline"]
    out["weekly_income_series"] = weekly_income
    out["complete_household_income_series"] = complete_household_income
    out["monthly_parental_series"] = monthly_parental
    out["monthly_household_series"] = monthly_household
    out["month_axis"] = months
    out["fair_split"] = data["fair_split"]
    out["internals"] = data["internals"]
    out["names"] = data["names"]
    return out


if __name__ == "__main__":
    results = parental_leave_with_plot()
    names = results.get("names", {"adam": "Adam", "amanda": "Amanda"})
    print(f"\nSummary ({names['adam']} & {names['amanda']}):")
    for key, value in results.items():
        if key in (
            "timeline",
            "weekly_income_series",
            "complete_household_income_series",
            "monthly_parental_series",
            "monthly_household_series",
            "month_axis",
            "internals",
            "fair_split",
            "names",
        ):
            continue
        print(f"{key}: {value}")
    print("\n--- First weeks of timeline (who is on leave) ---")
    for row in results["timeline"][:5]:
        print(row)
    if len(results["timeline"]) > 5:
        print("...")
    print(f"\nSaved plot: monthly_income.png")
