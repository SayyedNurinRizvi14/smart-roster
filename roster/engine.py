"""Roster planning engine.

The monthly roster is modelled as a constraint-optimisation problem and solved
with Google OR-Tools CP-SAT.

Decision variables
------------------
x[e, d]     1 if employee e works on day d
y[e, s, d]  1 if employee e covers service s (= brand + process) on day d
short[s, d] number of people missing for service s on day d (kept as a
            penalised variable so the solver never returns "infeasible" -
            it returns the best roster *and* tells you exactly where it falls short)

Mandatory rules (hard constraints)
----------------------------------
* nobody works on an approved leave / comp-off / unavailable day
* nobody covers a brand-process they are not trained / assigned for
* an employee covers only services that operate that day
* daily workload of an employee <= 100% (prevents overlapping responsibilities)
* every employee gets their weekly off(s) in every week
* no more than `max_consecutive` working days in a row
* manually locked cells are respected

Priorities (soft constraints, in order of weight)
--------------------------------------------------
1. client coverage (minimum staff per brand-process per operating day)
2. stability: when re-planning, change as few cells as possible
3. use the primary owner before a trained backup, and a backup before the pod lead
4. avoid unnecessary public-holiday work (each holiday worked earns a comp-off)
5. no extra unplanned days off
6. preferred weekly-off day
7. fair spread of Sunday work
"""

from __future__ import annotations

import calendar as _cal
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd
from ortools.sat.python import cp_model

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
CAPACITY = 100  # one person-day, in workload percentage points

W_SHORT = 1000
W_CHANGE = 40
W_DUTY_CHANGE = 10
W_PODLEAD = 60
W_BACKUP = 20
W_HOLIDAY = 15
W_EXTRA_OFF = 30
W_PREF = 5
W_FAIR = 3
W_PRIMARY_REWARD = 1

STATUS_WORK = "WORK"
STATUS_OFF = "OFF"  # weekly off
STATUS_LEAVE = "LEAVE"
STATUS_HOLIDAY = "HOLIDAY"
STATUS_CLOSED = "CLOSED"  # none of the employee's services operate that day


# --------------------------------------------------------------------------- context
@dataclass
class Context:
    year: int
    month: int
    days: list[date]
    employees: pd.DataFrame
    services: list[tuple[str, str]]  # (brand, process)
    svc_info: dict  # (brand, process) -> dict(calendar, min_staff, load, pod)
    operates: dict  # (svc, day) -> bool
    eligible: dict  # svc -> list[(employee, role)]
    emp_services: dict  # employee -> list[(svc, role)]
    leaves: dict  # (employee, day) -> (type, note)
    holidays: dict  # day -> name
    emp_pod: dict
    pod_leads: dict  # pod -> lead
    brand_pod: dict

    @property
    def month_key(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"

    def weeks(self) -> list[list[date]]:
        """Calendar weeks (Mon-Sun) clipped to the month."""
        out, cur = [], []
        for d in self.days:
            if d.weekday() == 0 and cur:
                out.append(cur)
                cur = []
            cur.append(d)
        if cur:
            out.append(cur)
        return out


def calendar_operates(rule: str, d: date, is_holiday: bool) -> bool:
    wd = d.weekday()
    if rule == "ALL_DAYS":
        return True
    if is_holiday:
        return False
    if rule == "DAILY_NO_HOLIDAY":
        return True
    if rule == "MON_SAT_NO_HOLIDAY":
        return wd <= 5
    if rule == "MON_FRI_NO_HOLIDAY":
        return wd <= 4
    # custom rule: comma separated day names, optional "+HOL" to also run on holidays
    parts = {p.strip().upper() for p in rule.split(",")}
    if is_holiday and "+HOL" not in parts:
        return False
    return DAY_NAMES[wd].upper() in parts


def build_context(data: dict[str, pd.DataFrame], year: int, month: int) -> Context:
    n = _cal.monthrange(year, month)[1]
    days = [date(year, month, i) for i in range(1, n + 1)]
    emps = data["employees"].copy()
    emps = emps[emps["active"].fillna(1).astype(int) == 1].reset_index(drop=True)
    emp_set = set(emps["employee"])
    holidays = {date.fromisoformat(str(r.date)[:10]): r.name for r in data["holidays"].itertuples()}
    brand_pod = dict(zip(data["brands"]["brand"], data["brands"]["pod"]))

    services, svc_info = [], {}
    for r in data["requirements"].itertuples():
        if r.brand not in brand_pod:
            continue
        s = (r.brand, r.process)
        services.append(s)
        svc_info[s] = dict(
            calendar=r.calendar,
            min_staff=int(r.min_staff),
            load=int(round(float(r.workload) * CAPACITY)),
            pod=brand_pod[r.brand],
        )
    operates = {(s, d): calendar_operates(svc_info[s]["calendar"], d, d in holidays) for s in services for d in days}

    rank = {"Primary": 0, "Backup": 1, "Pod lead": 2}
    eligible: dict = defaultdict(list)
    emp_services: dict = defaultdict(list)
    for r in data["assignments"].itertuples():
        s = (r.brand, r.process)
        if s not in svc_info or r.employee not in emp_set:
            continue
        eligible[s].append((r.employee, r.role))
    for s in eligible:
        best: dict = {}
        for e, role in eligible[s]:
            if e not in best or rank.get(role, 9) < rank.get(best[e], 9):
                best[e] = role
        eligible[s] = sorted(best.items(), key=lambda t: rank.get(t[1], 9))
        for e, role in eligible[s]:
            emp_services[e].append((s, role))

    leaves = {}
    for r in data["leaves"].itertuples():
        d = date.fromisoformat(str(r.date)[:10])
        if d.year == year and d.month == month and r.employee in emp_set:
            leaves[(r.employee, d)] = (r.type, r.note if isinstance(r.note, str) else "")

    return Context(
        year=year,
        month=month,
        days=days,
        employees=emps,
        services=services,
        svc_info=svc_info,
        operates=operates,
        eligible=dict(eligible),
        emp_services=dict(emp_services),
        leaves=leaves,
        holidays=holidays,
        emp_pod=dict(zip(emps["employee"], emps["pod"])),
        pod_leads=dict(zip(data["pods"]["pod"], data["pods"]["pod_lead"])),
        brand_pod=brand_pod,
    )


def svc_label(s) -> str:
    return f"{s[0]} · {s[1]}"


def _day_kind(ctx: Context, e: str, d: date) -> str:
    """LEAVE / HOLIDAY / CLOSED / WORKABLE for an employee on a day."""
    if (e, d) in ctx.leaves:
        return STATUS_LEAVE
    if any(ctx.operates[(s, d)] for s, _ in ctx.emp_services.get(e, [])):
        return "WORKABLE"
    return STATUS_HOLIDAY if d in ctx.holidays else STATUS_CLOSED


def _primary_operates(ctx: Context, e: str, d: date) -> bool:
    return any(ctx.operates[(s, d)] for s, role in ctx.emp_services.get(e, []) if role == "Primary")


def _offs_needed(weekly_offs: int, week_len: int) -> int:
    if week_len >= 7:
        return weekly_offs
    return int(weekly_offs * week_len // 7)


# --------------------------------------------------------------------------- readiness
def readiness_check(ctx: Context) -> list[dict]:
    """Structural risks that can be seen before generating a roster."""
    issues = []
    for s in ctx.services:
        info = ctx.svc_info[s]
        elig = ctx.eligible.get(s, [])
        non_lead = [e for e, r in elig if r != "Pod lead"]
        primaries = [e for e, r in elig if r == "Primary"]
        op_days = sum(ctx.operates[(s, d)] for d in ctx.days)
        if not elig:
            issues.append(dict(severity="Critical", area=svc_label(s),
                               issue="No employee is assigned to this brand-process.",
                               action="Assign a primary owner in Setup → Assignments."))
            continue
        if len(non_lead) < info["min_staff"]:
            issues.append(dict(severity="Critical", area=svc_label(s),
                               issue=f"Needs {info['min_staff']} people per day but only {len(non_lead)} trained (excl. pod lead).",
                               action="Train / assign more people or reduce minimum staffing."))
        if not primaries:
            issues.append(dict(severity="Warning", area=svc_label(s),
                               issue="No primary owner - only backups are assigned.",
                               action="Assign a primary owner."))
        # weekly coverage need vs people
        weekly_days = sum(1 for d in ctx.days[:7] if ctx.operates[(s, d)])
        if len(non_lead) == 1 and weekly_days >= 7:
            issues.append(dict(severity="Warning", area=svc_label(s),
                               issue=f"Runs 7 days a week but only {non_lead[0]} is trained - their weekly off will leave it uncovered "
                                     f"(pod lead becomes the only fallback).",
                               action="Add a trained backup from the same pod."))
        elif len(non_lead) >= 1 and info["min_staff"] == len(non_lead) and weekly_days >= 7 and info["min_staff"] > 1:
            issues.append(dict(severity="Warning", area=svc_label(s),
                               issue=f"Needs {info['min_staff']} people on all 7 days with exactly {len(non_lead)} trained - weekly offs cannot be covered.",
                               action="Add a backup or allow lower staffing on low-volume days."))
        # leave clashes
        for d in ctx.days:
            if not ctx.operates[(s, d)]:
                continue
            avail = [e for e in non_lead if (e, d) not in ctx.leaves]
            if len(avail) < info["min_staff"] and op_days:
                on_leave = [e for e in non_lead if (e, d) in ctx.leaves]
                if on_leave:
                    issues.append(dict(severity="Critical", area=svc_label(s),
                                       issue=f"{d:%a %d %b}: {', '.join(on_leave)} on leave - not enough trained people available.",
                                       action="Arrange cover from the pod or reschedule the leave."))
    # overlapping responsibilities: an employee's primary workload above 100% on a day
    for e, svcs in ctx.emp_services.items():
        worst, worst_day = 0, None
        for d in ctx.days:
            load = sum(ctx.svc_info[s]["load"] for s, r in svcs
                       if r == "Primary" and ctx.operates[(s, d)]
                       and sum(1 for _, rr in ctx.eligible[s] if rr == "Primary") == 1)
            if load > worst:
                worst, worst_day = load, d
        if worst > CAPACITY:
            issues.append(dict(severity="Warning", area=e,
                               issue=f"Owns {worst}% of a person-day alone on busy days (e.g. {worst_day:%a %d %b}) - overlapping responsibilities.",
                               action="Move a process to a colleague or add a co-owner."))
    order = {"Critical": 0, "Warning": 1}
    return sorted(issues, key=lambda i: order.get(i["severity"], 2))


# --------------------------------------------------------------------------- solver
@dataclass
class Result:
    roster: pd.DataFrame  # employee, date, status, duties, leave_type
    coverage: pd.DataFrame  # brand, process, pod, date, operates, required, assigned, staff
    gaps: list[dict]
    stats: dict
    comp_offs: pd.DataFrame
    status: str
    changes: pd.DataFrame = field(default_factory=pd.DataFrame)
    violations: list = field(default_factory=list)


def _components(ctx: Context) -> list[tuple[list[str], list]]:
    """Split the problem into independent groups (usually one per pod).
    Employees are linked when they share a brand-process; each group is solved
    separately, which keeps the model small and the result close to optimal."""
    parent = {e: e for e in ctx.employees["employee"]}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for s in ctx.services:
        el = [e for e, _ in ctx.eligible.get(s, []) if e in parent]
        for e in el[1:]:
            parent[find(e)] = find(el[0])
    groups: dict = defaultdict(lambda: ([], []))
    for e in parent:
        groups[find(e)][0].append(e)
    for s in ctx.services:
        el = [e for e, _ in ctx.eligible.get(s, []) if e in parent]
        if el:
            groups[find(el[0])][1].append(s)
    return [g for g in groups.values() if g[1]]


def solve(ctx: Context, previous: pd.DataFrame | None = None, locked: pd.DataFrame | None = None,
          time_limit: float = 20.0, scope: set | None = None, hint: pd.DataFrame | None = None) -> Result:
    """Generate (or re-plan) the roster.

    previous + scope: incremental re-planning. Only the independent group(s)
    touched by the change (employees or (brand, process) services in `scope`)
    are re-optimised, starting from the previous roster and penalising every
    change; all other groups keep their existing roster untouched.
    """
    emps = list(ctx.employees["employee"])
    kind = {(e, d): _day_kind(ctx, e, d) for e in emps for d in ctx.days}
    groups = _components(ctx)
    if previous is not None and scope:
        groups_to_solve = [g for g in groups if scope & (set(g[0]) | set(g[1]))]
    else:
        groups_to_solve = groups
    size = sum(len(g[0]) * len(g[1]) for g in groups_to_solve) or 1
    xval, yval, codes = {}, {}, []
    if previous is not None:
        for r in previous.itertuples():
            d = _d(r.date)
            if r.status == STATUS_WORK and kind.get((r.employee, d)) == "WORKABLE":
                xval[(r.employee, d)] = 1
                for s in parse_duties(r.duties):
                    yval[(r.employee, s, d)] = 1
    for g_emps, g_svcs in groups_to_solve:
        for e in g_emps:  # drop previous values of re-solved employees
            for d in ctx.days:
                xval.pop((e, d), None)
                for s, _ in ctx.emp_services.get(e, []):
                    yval.pop((e, s, d), None)
        t = max(3.0, time_limit * len(g_emps) * len(g_svcs) / size)
        code, xv, yv = _solve_group(ctx, g_emps, g_svcs, kind, previous, locked, t, hint)
        codes.append(code)
        xval.update(xv)
        yval.update(yv)

    rows = []
    for e in emps:
        for d in ctx.days:
            k = kind[(e, d)]
            duties, leave_type = "", ""
            if k == STATUS_LEAVE:
                status = STATUS_LEAVE
                leave_type = ctx.leaves[(e, d)][0]
            elif k in (STATUS_HOLIDAY, STATUS_CLOSED):
                status = k
            elif xval.get((e, d)):
                status = STATUS_WORK
                cov = [s for s, _ in ctx.emp_services[e] if yval.get((e, s, d))]
                duties = _duty_text(ctx, e, cov)
            else:
                status = STATUS_HOLIDAY if d in ctx.holidays else STATUS_OFF
            rows.append(dict(employee=e, date=d, status=status, duties=duties, leave_type=leave_type))
    roster = pd.DataFrame(rows)
    res = evaluate(ctx, roster)
    res.status = "Proven optimal" if all(c == cp_model.OPTIMAL for c in codes) else "Optimised"
    if previous is not None and len(previous):
        res.changes = diff_rosters(previous, roster)
    return res


def _solve_group(ctx, emps, services, kind, previous, locked, time_limit, hint=None):
    m = cp_model.CpModel()
    erow = ctx.employees.set_index("employee")
    x, y, short = {}, {}, {}

    for e in emps:
        for d in ctx.days:
            if kind[(e, d)] == "WORKABLE":
                x[(e, d)] = m.NewBoolVar(f"x_{e}_{d}")
    for s in services:
        for d in ctx.days:
            if not ctx.operates[(s, d)]:
                continue
            for e, role in ctx.eligible.get(s, []):
                if (e, d) in x:
                    y[(e, s, d)] = m.NewBoolVar(f"y_{e}_{s}_{d}")
                    m.AddImplication(y[(e, s, d)], x[(e, d)])
            mn = ctx.svc_info[s]["min_staff"]
            short[(s, d)] = m.NewIntVar(0, mn, f"short_{s}_{d}")
            m.Add(sum(y[(e, s, d)] for e, _ in ctx.eligible.get(s, []) if (e, s, d) in y) + short[(s, d)] >= mn)

    # daily workload capacity (no overlapping responsibilities)
    by_ed = defaultdict(list)
    for (e, s, d), v in y.items():
        by_ed[(e, d)].append((ctx.svc_info[s]["load"], v))
    for k, lst in by_ed.items():
        m.Add(sum(l * v for l, v in lst) <= CAPACITY)

    obj = []
    # weekly offs + no extra offs
    for e in emps:
        wo = int(erow.loc[e, "weekly_offs"])
        has_primary = any(r == "Primary" for _, r in ctx.emp_services.get(e, []))
        for week in ctx.weeks():
            need = _offs_needed(wo, len(week))
            base = [d for d in week if kind[(e, d)] in ("WORKABLE", STATUS_CLOSED) and d not in ctx.holidays]
            off_terms = [(1 - x[(e, d)]) if (e, d) in x else 1 for d in base]
            if not base:
                continue
            total_off = sum(off_terms)
            m.Add(total_off >= min(need, len(base)))
            natural = sum(1 for d in base if has_primary and not _primary_operates(ctx, e, d))
            allowed = max(min(need, len(base)), natural)
            extra = m.NewIntVar(0, len(base), f"extra_{e}_{week[0]}")
            m.Add(total_off - allowed <= extra)
            obj.append(W_EXTRA_OFF * extra)
        # max consecutive working days
        mc = int(erow.loc[e, "max_consecutive"])
        for i in range(len(ctx.days) - mc):
            window = [x[(e, d)] for d in ctx.days[i:i + mc + 1] if (e, d) in x]
            if len(window) > mc:
                m.Add(sum(window) <= mc)
        # preferred off day
        pref = str(erow.loc[e, "preferred_off"] or "").strip()[:3].title()
        for d in ctx.days:
            if (e, d) in x and pref and DAY_NAMES[d.weekday()] == pref:
                obj.append(W_PREF * x[(e, d)])
            if (e, d) in x and d in ctx.holidays:
                obj.append(W_HOLIDAY * x[(e, d)])

    # role preferences
    for (e, s, d), v in y.items():
        role = dict(ctx.eligible[s])[e]
        if role == "Backup":
            obj.append(W_BACKUP * v)
        elif role == "Pod lead":
            obj.append(W_PODLEAD * v)
        else:
            obj.append(-W_PRIMARY_REWARD * v)
    obj += [W_SHORT * v for v in short.values()]

    # fair Sunday spread among non-lead staff
    leads = set(ctx.pod_leads.values())
    sundays = [d for d in ctx.days if d.weekday() == 6]
    if sundays:
        max_sun = m.NewIntVar(0, len(sundays), "max_sun")
        for e in emps:
            if e in leads:
                continue
            terms = [x[(e, d)] for d in sundays if (e, d) in x]
            if terms:
                m.Add(sum(terms) <= max_sun)
        obj.append(W_FAIR * max_sun)

    # stability against a previous roster (+ warm start from it)
    if previous is not None and len(previous):
        prev = {(r.employee, _d(r.date)): r.status for r in previous.itertuples()}
        prev_y = {(r.employee, s_, _d(r.date)) for r in previous.itertuples()
                  if r.status == STATUS_WORK for s_ in parse_duties(r.duties)}
        for (e, d), v in x.items():
            p = prev.get((e, d))
            if p is None:
                continue
            obj.append(W_CHANGE * (1 - v) if p == STATUS_WORK else W_CHANGE * v)
            m.AddHint(v, 1 if p == STATUS_WORK else 0)
        for k, v in y.items():
            was = k in prev_y
            obj.append(W_DUTY_CHANGE * (1 - v) if was else W_DUTY_CHANGE * v)
            m.AddHint(v, 1 if was else 0)
    # manual locks
    if locked is not None and len(locked):
        for r in locked.itertuples():
            k = (r.employee, _d(r.date))
            if k in x:
                m.Add(x[k] == (1 if r.status == STATUS_WORK else 0))

    if hint is not None and len(hint) and (previous is None or not len(previous)):
        hw = {(r.employee, _d(r.date)) for r in hint.itertuples() if r.status == STATUS_WORK}
        hy = {(r.employee, s_, _d(r.date)) for r in hint.itertuples()
              if r.status == STATUS_WORK for s_ in parse_duties(r.duties)}
        for k, v in x.items():
            m.AddHint(v, 1 if k in hw else 0)
        for k, v in y.items():
            m.AddHint(v, 1 if k in hy else 0)
    m.Minimize(sum(obj))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = 8
    solver.parameters.relative_gap_limit = 0.0
    solver.parameters.random_seed = 7
    st = solver.Solve(m)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError("The rules are contradictory (for example, a locked working day breaks the consecutive-day limit). "
                           "Remove manual locks and try again.")
    xv = {k: solver.Value(v) for k, v in x.items()}
    yv = {k: solver.Value(v) for k, v in y.items()}
    return st, xv, yv


def _d(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def _duty_text(ctx: Context, e: str, svcs: list) -> str:
    if not svcs:
        if e in ctx.pod_leads.values():
            return "Pod supervision"
        return "Standby / floating support"
    roles = dict(ctx.emp_services[e])
    parts = []
    for s in svcs:
        tag = "" if roles[s] == "Primary" else f" ({roles[s].lower()} cover)"
        parts.append(f"{s[0]} · {s[1]}{tag}")
    return "; ".join(parts)


def parse_duties(text: str) -> list[tuple[str, str]]:
    out = []
    for part in str(text or "").split(";"):
        part = part.strip()
        if " · " not in part:
            continue
        b, p = part.split(" · ", 1)
        p = p.split(" (")[0].strip()
        out.append((b.strip(), p))
    return out


# --------------------------------------------------------------------------- evaluation
def allocate_duties(ctx: Context, roster: pd.DataFrame) -> pd.DataFrame:
    """Rebuild duties after manual edits: keep existing valid duties, then let
    newly working people take their primary services, then fill remaining gaps
    with trained backups that still have spare capacity."""
    r = roster.copy()
    r["date"] = r["date"].map(_d)
    work = {(row.employee, row.date): i for i, row in r.iterrows() if row.status == STATUS_WORK}
    load = defaultdict(int)
    cover = defaultdict(list)  # (e,d) -> svcs
    count = defaultdict(int)
    for (e, d), i in work.items():
        for s in parse_duties(r.at[i, "duties"]):
            if s in ctx.svc_info and ctx.operates[(s, d)] and e in dict(ctx.eligible.get(s, [])):
                if load[(e, d)] + ctx.svc_info[s]["load"] <= CAPACITY:
                    cover[(e, d)].append(s)
                    load[(e, d)] += ctx.svc_info[s]["load"]
                    count[(s, d)] += 1
    for (e, d) in work:
        if cover[(e, d)]:
            continue
        for s, role in ctx.emp_services.get(e, []):
            if role == "Primary" and ctx.operates[(s, d)] and load[(e, d)] + ctx.svc_info[s]["load"] <= CAPACITY:
                cover[(e, d)].append(s)
                load[(e, d)] += ctx.svc_info[s]["load"]
                count[(s, d)] += 1
    for s in ctx.services:
        for d in ctx.days:
            if not ctx.operates[(s, d)]:
                continue
            for e, role in ctx.eligible.get(s, []):
                if count[(s, d)] >= ctx.svc_info[s]["min_staff"]:
                    break
                if (e, d) in work and s not in cover[(e, d)] and load[(e, d)] + ctx.svc_info[s]["load"] <= CAPACITY:
                    cover[(e, d)].append(s)
                    load[(e, d)] += ctx.svc_info[s]["load"]
                    count[(s, d)] += 1
    for (e, d), i in work.items():
        r.at[i, "duties"] = _duty_text(ctx, e, cover[(e, d)])
    return r


def evaluate(ctx: Context, roster: pd.DataFrame) -> Result:
    """Coverage table, gap explanations, rule checks and stats for any roster."""
    r = roster.copy()
    r["date"] = r["date"].map(_d)
    st = {(row.employee, row.date): row.status for row in r.itertuples()}
    duties = {(row.employee, row.date): parse_duties(row.duties) for row in r.itertuples() if row.status == STATUS_WORK}
    erow = ctx.employees.set_index("employee")

    cov_rows, gaps = [], []
    staff_on = defaultdict(list)
    load_on = defaultdict(int)
    for (e, d), svcs in duties.items():
        for s in svcs:
            if s in ctx.svc_info:
                staff_on[(s, d)].append(e)
                load_on[(e, d)] += ctx.svc_info[s]["load"]
    for s in ctx.services:
        info = ctx.svc_info[s]
        for d in ctx.days:
            op = ctx.operates[(s, d)]
            staff = staff_on.get((s, d), [])
            req = info["min_staff"] if op else 0
            cov_rows.append(dict(brand=s[0], process=s[1], pod=info["pod"], date=d, operates=op,
                                 required=req, assigned=len(staff), staff=", ".join(staff)))
            if op and len(staff) < req:
                gaps.append(_explain_gap(ctx, s, d, st, duties, load_on, len(staff)))
    coverage = pd.DataFrame(cov_rows)

    # rule checks
    violations = []
    for e in ctx.employees["employee"]:
        mc = int(erow.loc[e, "max_consecutive"])
        run, start = 0, None
        for d in ctx.days:
            if st.get((e, d)) == STATUS_WORK:
                run += 1
                start = start or d
                if run == mc + 1:
                    violations.append(dict(severity="Rule", area=e,
                                           issue=f"Works more than {mc} days in a row (from {start:%d %b} to {d:%d %b}).",
                                           action="Give a day off inside this stretch."))
            else:
                run, start = 0, None
        wo = int(erow.loc[e, "weekly_offs"])
        for week in ctx.weeks():
            need = _offs_needed(wo, len(week))
            base = [d for d in week if st.get((e, d)) not in (STATUS_LEAVE, STATUS_HOLIDAY)]
            offs = sum(1 for d in base if st.get((e, d)) in (STATUS_OFF, STATUS_CLOSED))
            if offs < min(need, len(base)):
                violations.append(dict(severity="Rule", area=e,
                                       issue=f"Week of {week[0]:%d %b}: {offs} weekly off(s), needs {need}.",
                                       action="Mark one working day in this week as OFF."))
        for d in ctx.days:
            if (e, d) in ctx.leaves and st.get((e, d)) == STATUS_WORK:
                violations.append(dict(severity="Critical", area=e,
                                       issue=f"Scheduled to work on {d:%d %b} but has approved {ctx.leaves[(e, d)][0].lower()}.",
                                       action="Set the day to LEAVE and arrange cover."))
            if st.get((e, d)) == STATUS_WORK:
                for s in duties.get((e, d), []):
                    if s in ctx.svc_info and e not in dict(ctx.eligible.get(s, [])):
                        violations.append(dict(severity="Rule", area=e,
                                               issue=f"{d:%d %b}: assigned to {svc_label(s)} without being trained/assigned.",
                                               action="Add the assignment or remove the duty."))
                if load_on[(e, d)] > CAPACITY:
                    violations.append(dict(severity="Rule", area=e,
                                           issue=f"{d:%d %b}: workload {load_on[(e, d)]}% - overlapping responsibilities.",
                                           action="Move one duty to a colleague."))

    # comp-offs earned for public-holiday work
    comp = []
    for (e, d), s_ in st.items():
        if s_ == STATUS_WORK and d in ctx.holidays:
            comp.append(dict(employee=e, holiday=d, name=ctx.holidays[d]))
    comp_offs = pd.DataFrame(comp, columns=["employee", "holiday", "name"])

    # preference report
    pref_miss = 0
    for e in ctx.employees["employee"]:
        pref = str(erow.loc[e, "preferred_off"] or "")[:3].title()
        for d in ctx.days:
            if pref and DAY_NAMES[d.weekday()] == pref and st.get((e, d)) == STATUS_WORK:
                pref_miss += 1

    op = coverage[coverage.operates]
    need = int(op.required.sum())
    met = int(op[["required", "assigned"]].min(axis=1).sum())
    backup_days = sum(1 for (e, d), svcs in duties.items() for s in svcs
                      if s in ctx.svc_info and dict(ctx.eligible.get(s, [])).get(e) in ("Backup", "Pod lead"))
    stats = dict(
        coverage_pct=round(100 * met / need, 2) if need else 100.0,
        required_slots=need,
        gaps=len(gaps),
        rule_violations=len(violations),
        backup_covers=backup_days,
        comp_offs=len(comp),
        preferred_off_missed=pref_miss,
        employees=len(ctx.employees),
        brands=len({s[0] for s in ctx.services}),
    )
    return Result(roster=r, coverage=coverage, gaps=gaps, stats=stats, comp_offs=comp_offs,
                  status="Evaluated", violations=violations)


def _explain_gap(ctx, s, d, st, duties, load_on, have) -> dict:
    info = ctx.svc_info[s]
    reasons, suggestions, direct = [], [], []
    for e, role in ctx.eligible.get(s, []):
        status = st.get((e, d))
        who = f"{e} ({role.lower()})"
        if status == STATUS_LEAVE:
            lt = ctx.leaves.get((e, d), ("Planned leave",))[0]
            reasons.append(f"{who} is marked unavailable" if lt == "Unavailable"
                           else f"{who} has an approved {lt.lower()}")
        elif status == STATUS_OFF:
            reasons.append(f"{who} has a weekly off")
            alt = _alternative_off_day(ctx, e, d, st, duties)
            if alt:
                suggestions.append(f"Move {e}'s weekly off from {d:%a %d} to {alt:%a %d %b} - nothing they own goes uncovered that day.")
            else:
                suggestions.append(f"Ask {e} to swap their weekly off to another day this week.")
        elif status == STATUS_WORK:
            busy = ", ".join(svc_label(x) for x in duties.get((e, d), [])) or "standby"
            used = load_on.get((e, d), 0)
            if used + info["load"] <= CAPACITY:
                reasons.append(f"{who} is working with {CAPACITY - used}% spare capacity but is not assigned to it")
                direct.append(f"Assign {e} to cover {svc_label(s)} - already trained ({role.lower()}) and has {CAPACITY - used}% free.")
            else:
                reasons.append(f"{who} is working at {used}% on {busy} - not enough spare capacity "
                               f"({CAPACITY - used}% free, this needs {info['load']}%)")
        elif status:
            reasons.append(f"{who} is {status.lower()}")
    # colleagues in the same pod with spare capacity who are not trained yet
    trained = {e for e, _ in ctx.eligible.get(s, [])}
    for e in ctx.employees["employee"]:
        if e in trained or ctx.emp_pod.get(e) != info["pod"]:
            continue
        if st.get((e, d)) == STATUS_WORK and load_on.get((e, d), 0) + info["load"] <= CAPACITY:
            suggestions.append(f"{e} is working with spare capacity ({CAPACITY - load_on.get((e, d), 0)}% free) - "
                               f"add them as a backup for {svc_label(s)}.")
    if not reasons:
        reasons.append("Nobody is assigned to this brand-process.")
    return dict(brand=s[0], process=s[1], pod=info["pod"], date=d, required=info["min_staff"], assigned=have,
                reasons=reasons, suggestions=(direct + suggestions)[:4])


def _alternative_off_day(ctx, e, d, st, duties):
    week = next(w for w in ctx.weeks() if d in w)
    for alt in week:
        if alt == d or st.get((e, alt)) != STATUS_WORK:
            continue
        ok = True
        for s in duties.get((e, alt), []):
            if s not in ctx.svc_info:
                continue
            others = [x for x, _ in ctx.eligible.get(s, [])
                      if x != e and st.get((x, alt)) == STATUS_WORK and s in duties.get((x, alt), [])]
            if len(others) < ctx.svc_info[s]["min_staff"]:
                ok = False
                break
        if ok:
            return alt
    return None


def diff_rosters(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    o = {(r.employee, _d(r.date)): (r.status, r.duties) for r in old.itertuples()}
    rows = []
    for r in new.itertuples():
        k = (r.employee, _d(r.date))
        if k in o and (o[k][0] != r.status or (r.status == STATUS_WORK and o[k][1] != r.duties)):
            rows.append(dict(employee=r.employee, date=k[1], before=o[k][0], after=r.status,
                             before_duties=o[k][1], after_duties=r.duties))
    return pd.DataFrame(rows, columns=["employee", "date", "before", "after", "before_duties", "after_duties"])
