"""Smart Roster Management System - Streamlit front end."""

from __future__ import annotations

import calendar as _cal
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from roster import engine, store
from roster.sample_data import CALENDAR_RULES

st.set_page_config(page_title="Smart Roster", page_icon="🗓️", layout="wide")
store.init_db()

STATUS_CODE = {
    engine.STATUS_WORK: "W",
    engine.STATUS_OFF: "WO",
    engine.STATUS_HOLIDAY: "PH",
    engine.STATUS_CLOSED: "–",
}
LEAVE_CODE = {"Planned leave": "L", "Comp-off": "CO", "Unavailable": "UA"}
CODE_COLOR = {
    "W": "#d8f0dc", "W*": "#ffe2a8", "WO": "#e6e9ef", "PH": "#d9e4ff", "–": "#f4f5f7",
    "L": "#ffd3d3", "CO": "#f3d4ff", "UA": "#ffc7a8",
}
LEGEND = ("**W** working · **W\\*** working on a public holiday (earns comp-off) · **WO** weekly off · "
          "**L** planned leave · **CO** comp-off · **UA** unavailable · **PH** public holiday off · **–** brand closed")


# --------------------------------------------------------------------------- state helpers
def month_key(y, m):
    return f"{y:04d}-{m:02d}"


def get_data():
    if "data" not in st.session_state:
        st.session_state.data = store.load_all()
    return st.session_state.data


def refresh_data():
    st.session_state.data = store.load_all()


def ctx_for(y, m):
    return engine.build_context(get_data(), y, m)


def set_result(res, y, m, save=True):
    st.session_state.result = res
    st.session_state.result_month = month_key(y, m)
    if save:
        store.save_roster(month_key(y, m), res.roster[["employee", "date", "status", "duties"]])


def generate(y, m):
    ctx = ctx_for(y, m)
    saved = store.load_roster(month_key(y, m))
    current = engine.evaluate(ctx, _fix_fixed_days(ctx, saved)) if saved is not None else None
    with st.spinner("Building the roster - checking coverage, weekly offs, leaves and holidays for every person and day…"):
        res = engine.solve(ctx, time_limit=20, hint=current.roster if current is not None else None)
    if current is not None and not current.violations and \
            (current.stats["gaps"], current.stats["backup_covers"]) <= (res.stats["gaps"], res.stats["backup_covers"]):
        current.status = "Optimised"
        res = current  # the existing roster is already at least as good - keep it stable
    set_result(res, y, m)
    return res


def current_result(y, m, auto=True):
    mk = month_key(y, m)
    if st.session_state.get("result_month") == mk and "result" in st.session_state:
        return st.session_state.result
    saved = store.load_roster(mk)
    if saved is not None:
        ctx = ctx_for(y, m)
        res = engine.evaluate(ctx, _fix_fixed_days(ctx, saved))
        set_result(res, y, m, save=False)
        return res
    if auto:
        return generate(y, m)
    return None


def _fix_fixed_days(ctx, roster):
    """Leaves/holidays added after a roster was saved override the saved status."""
    r = roster.copy()
    r["date"] = r["date"].map(engine._d)
    lt = []
    for i, row in r.iterrows():
        k = (row.employee, row.date)
        if k in ctx.leaves:
            r.at[i, "status"] = engine.STATUS_LEAVE
            r.at[i, "duties"] = ""
            lt.append(ctx.leaves[k][0])
        else:
            lt.append("")
    r["leave_type"] = lt
    return r


def code_of(row, holidays):
    if row["status"] == engine.STATUS_LEAVE:
        return LEAVE_CODE.get(row.get("leave_type", ""), "L")
    if row["status"] == engine.STATUS_WORK and row["date"] in holidays:
        return "W*"
    return STATUS_CODE.get(row["status"], row["status"])


def grid(roster, holidays, employees=None):
    r = roster.copy()
    if employees is not None:
        r = r[r.employee.isin(employees)]
    r["code"] = r.apply(lambda row: code_of(row, holidays), axis=1)
    g = r.pivot(index="employee", columns="date", values="code")
    order = [e for e in (employees if employees is not None else r.employee.unique()) if e in g.index]
    g = g.loc[order]
    g.columns = [f"{d:%d}\n{d:%a}"[:6] for d in g.columns]
    return g


def style_grid(g):
    return g.style.map(lambda v: f"background-color:{CODE_COLOR.get(v, 'white')};text-align:center")


def sev_badge(sev):
    return {"Critical": "🔴", "Warning": "🟠", "Rule": "🟣", "Preference": "🔵"}.get(sev, "⚪")


# --------------------------------------------------------------------------- sidebar
st.sidebar.title("🗓️ Smart Roster")
st.sidebar.caption("Monthly roster planning for multi-brand support & operations teams")
months = [(2026, 12), (2027, 1), (2027, 2), (2027, 3)]
y, m = st.sidebar.selectbox("Roster month", months, format_func=lambda t: f"{_cal.month_name[t[1]]} {t[0]}")
page = st.sidebar.radio(
    "Go to",
    ["📊 Dashboard", "👀 Roster views", "✏️ Edit & validate", "🔄 Handle a change", "🗂️ Setup data", "📘 How it works"],
)
st.sidebar.divider()
if st.sidebar.button("⚙️ Generate fresh roster", width="stretch"):
    generate(y, m)
    st.sidebar.success("Roster generated")
st.sidebar.caption("Generating builds the best roster for the month from the current rules, people, leaves and holidays.")

data = get_data()
ctx = ctx_for(y, m)
res = current_result(y, m)
H = ctx.holidays

# --------------------------------------------------------------------------- dashboard
if page == "📊 Dashboard":
    st.title(f"Roster dashboard - {_cal.month_name[m]} {y}")
    s = res.stats
    c = st.columns(6)
    c[0].metric("Coverage", f"{s['coverage_pct']}%", help="Share of required brand-process-day staffing slots that are filled")
    c[1].metric("Coverage gaps", s["gaps"])
    c[2].metric("Rule violations", len(res.violations))
    c[3].metric("Backup covers", s["backup_covers"], help="Person-days where a trained backup or pod lead covers")
    c[4].metric("Comp-offs earned", s["comp_offs"], help="Public-holiday working days - each earns a comp-off")
    c[5].metric("People · Brands", f"{s['employees']} · {s['brands']}")
    st.caption(f"Roster status: **{res.status}** · {s['required_slots']} staffing slots this month")

    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("⚠️ Needs attention before publishing")
        if not res.gaps and not res.violations:
            st.success("No coverage gaps and no rule violations - this roster is ready to publish.")
        for v in res.violations:
            st.error(f"{sev_badge(v['severity'])} **{v['area']}** - {v['issue']}  \n➜ {v['action']}")
        for g in sorted(res.gaps, key=lambda g: g["date"]):
            with st.expander(f"🔴 {g['date']:%a %d %b} · {g['brand']} · {g['process']} - "
                             f"{g['assigned']}/{g['required']} staffed"):
                st.markdown("**Why it is uncovered**")
                for r_ in g["reasons"]:
                    st.markdown(f"- {r_}")
                if g["suggestions"]:
                    st.markdown("**Possible resolution**")
                    for s_ in g["suggestions"]:
                        st.markdown(f"- ✅ {s_}")
                else:
                    st.markdown("**Possible resolution**  \n- Train another person from the pod on this process, or agree reduced coverage with the client for this day.")
    with right:
        st.subheader("🔍 Readiness check (structural risks)")
        st.caption("Risks in the setup itself, found before scheduling - fixing these prevents recurring gaps.")
        issues = engine.readiness_check(ctx)
        if issues:
            with st.container(height=430):
                for i in issues:
                    st.markdown(f"{sev_badge(i['severity'])} **{i['area']}** - {i['issue']}  \n"
                                f"<span style='color:#6b7280'>➜ {i['action']}</span>", unsafe_allow_html=True)
        else:
            st.success("No structural risks found.")
        if len(res.comp_offs):
            st.subheader("🎟️ Comp-offs earned (holiday work)")
            st.dataframe(res.comp_offs, hide_index=True, width="stretch")

    st.subheader("Daily coverage heat-map")
    cov = res.coverage.copy()
    cov["svc"] = cov.brand + " · " + cov.process
    cov["ratio"] = cov.apply(lambda r: None if not r.operates else min(r.assigned / r.required, 1.0) if r.required else 1.0, axis=1)
    piv = cov.pivot(index="svc", columns="date", values="ratio")
    txt = cov.pivot(index="svc", columns="date", values="assigned").astype(str) + "/" + \
        cov.pivot(index="svc", columns="date", values="required").astype(str)
    fig = go.Figure(go.Heatmap(
        z=piv.values, x=[f"{d:%d %a}" for d in piv.columns], y=piv.index, text=txt.values,
        hovertemplate="%{y}<br>%{x}: %{text} staffed<extra></extra>",
        colorscale=[[0, "#e5484d"], [0.5, "#f5a524"], [1, "#30a46c"]], zmin=0, zmax=1, showscale=False, xgap=1, ygap=1))
    fig.update_layout(height=max(400, 16 * len(piv)), margin=dict(l=10, r=10, t=10, b=10), yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, width="stretch")
    st.caption("Green = fully staffed · Red = short · Blank = brand-process not operating that day")

    st.download_button("⬇️ Download roster (CSV)", res.roster.to_csv(index=False).encode(),
                       file_name=f"roster_{month_key(y, m)}.csv", mime="text/csv")

# --------------------------------------------------------------------------- views
elif page == "👀 Roster views":
    st.title(f"Roster views - {_cal.month_name[m]} {y}")
    st.caption(LEGEND)
    t1, t2, t3, t4, t5 = st.tabs(["🏢 Company", "👥 Pod", "🏷️ Brand", "⚙️ Process", "🙋 Employee"])
    emps = data["employees"]
    with t1:
        order = emps.sort_values(["pod", "employee"]).employee.tolist()
        st.dataframe(style_grid(grid(res.roster, H, order)), width="stretch", height=900)
    with t2:
        pod = st.selectbox("Pod", data["pods"].pod.tolist())
        lead = data["pods"].set_index("pod").loc[pod, "pod_lead"]
        st.markdown(f"**Pod lead:** {lead}")
        members = [lead] + emps[(emps.pod == pod) & (emps.employee != lead)].employee.tolist()
        st.dataframe(style_grid(grid(res.roster, H, members)), width="stretch")
        pc = res.coverage[(res.coverage.pod == pod) & res.coverage.operates]
        short = pc[pc.assigned < pc.required]
        c1, c2 = st.columns(2)
        c1.metric("Pod coverage", f"{100 * pc[['required', 'assigned']].min(axis=1).sum() / max(pc.required.sum(), 1):.1f}%")
        c2.metric("Pod gaps", len(short))
        if len(short):
            st.dataframe(short[["date", "brand", "process", "required", "assigned"]], hide_index=True, width="stretch")
    with t3:
        brand = st.selectbox("Brand", sorted(data["brands"].brand))
        reqs = data["requirements"][data["requirements"].brand == brand]
        asg = data["assignments"][data["assignments"].brand == brand]
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Operating rules**")
            st.dataframe(reqs.assign(calendar=reqs.calendar.map(lambda c: CALENDAR_RULES.get(c, c)))[
                ["process", "calendar", "min_staff", "workload"]], hide_index=True, width="stretch")
        with c2:
            st.markdown("**Assigned employees**")
            st.dataframe(asg[["employee", "process", "role"]].sort_values(["role", "process"]), hide_index=True,
                         width="stretch")
        bc = res.coverage[res.coverage.brand == brand].copy()
        bc["cell"] = bc.apply(lambda r: "closed" if not r.operates else
                              (("✅ " if r.assigned >= r.required else "❌ ") + (r.staff or "nobody")), axis=1)
        t = bc.pivot(index="date", columns="process", values="cell")
        t.index = [f"{d:%a %d %b}" for d in t.index]
        st.markdown("**Daily coverage**")
        st.dataframe(t, width="stretch", height=600)
    with t4:
        proc = st.selectbox("Process", data["processes"].process.tolist(),
                            format_func=lambda p: f"{p} - {data['processes'].set_index('process').loc[p, 'name']}")
        pcv = res.coverage[(res.coverage.process == proc)].copy()
        pcv["cell"] = pcv.apply(lambda r: "" if not r.operates else f"{r.assigned}/{r.required}", axis=1)
        t = pcv.pivot(index="brand", columns="date", values="cell")
        t.columns = [f"{d:%d}" for d in t.columns]
        st.dataframe(t.style.map(lambda v: "" if not v else
                                 ("background-color:#d8f0dc" if int(v.split('/')[0]) >= int(v.split('/')[1])
                                  else "background-color:#ffd3d3")), width="stretch")
        st.caption("staffed / required per brand per day")
    with t5:
        e = st.selectbox("Employee", sorted(emps.employee))
        er = res.roster[res.roster.employee == e].copy()
        info = emps.set_index("employee").loc[e]
        c = st.columns(5)
        c[0].metric("Working days", int((er.status == engine.STATUS_WORK).sum()))
        c[1].metric("Weekly offs", int(er.status.isin([engine.STATUS_OFF, engine.STATUS_CLOSED]).sum()))
        c[2].metric("Leave / comp-off", int((er.status == engine.STATUS_LEAVE).sum()))
        c[3].metric("Holiday work", int(((er.status == engine.STATUS_WORK) & er.date.isin(H.keys())).sum()))
        c[4].metric("Preferred off", info.preferred_off or "-")
        st.markdown(f"**Pod:** {info.pod} · **Weekly offs:** {info.weekly_offs}/week · **Max consecutive days:** {info.max_consecutive}")
        er["day"] = er.date.map(lambda d: f"{d:%a %d %b}" + (f"  🎉 {H[d]}" if d in H else ""))
        er["status"] = er.apply(lambda r: code_of(r, H), axis=1)
        st.dataframe(er[["day", "status", "duties", "leave_type"]], hide_index=True, width="stretch", height=600)

# --------------------------------------------------------------------------- edit
elif page == "✏️ Edit & validate":
    st.title("Edit the roster and validate the impact")
    st.caption("Change any day to WORK / OFF / LEAVE. Validation re-checks coverage, weekly offs, consecutive days, "
               "leaves and workload before you save.")
    pod = st.selectbox("Pod to edit", data["pods"].pod.tolist())
    lead = data["pods"].set_index("pod").loc[pod, "pod_lead"]
    emps = data["employees"]
    members = [lead] + emps[(emps.pod == pod) & (emps.employee != lead)].employee.tolist()
    base = res.roster.copy()
    sub = base[base.employee.isin(members)]
    g = sub.pivot(index="employee", columns="date", values="status").loc[members]
    g.columns = [d.isoformat() for d in g.columns]
    opts = [engine.STATUS_WORK, engine.STATUS_OFF, engine.STATUS_LEAVE, engine.STATUS_HOLIDAY, engine.STATUS_CLOSED]
    cfg = {c: st.column_config.SelectboxColumn(date.fromisoformat(c).strftime("%d %a"), options=opts, width="small")
           for c in g.columns}
    edited = st.data_editor(g, column_config=cfg, width="stretch", key=f"edit_{pod}_{month_key(y, m)}")
    changed = [(e, d) for e in edited.index for d in edited.columns if edited.at[e, d] != g.at[e, d]]
    st.write(f"**{len(changed)} cell(s) changed**")

    def edited_roster():
        r = base.copy()
        idx = {(row.employee, row.date.isoformat()): i for i, row in r.iterrows()}
        for e, d in changed:
            i = idx[(e, d)]
            r.at[i, "status"] = edited.at[e, d]
            if edited.at[e, d] != engine.STATUS_WORK:
                r.at[i, "duties"] = ""
            if edited.at[e, d] == engine.STATUS_LEAVE and not r.at[i, "leave_type"]:
                r.at[i, "leave_type"] = "Planned leave"
        return engine.allocate_duties(ctx, r)

    c1, c2, c3 = st.columns(3)
    if c1.button("✅ Validate changes", type="primary", disabled=not changed):
        new = edited_roster()
        ev = engine.evaluate(ctx, new)
        st.session_state.edit_eval = (ev, changed)
    if c2.button("🛠️ Auto-fix around my changes", disabled=not changed,
                 help="Keeps your edits locked and re-plans the rest of the affected group with as few changes as possible"):
        new = edited_roster()
        lock = new[[(r.employee, r.date.isoformat()) in set(changed) for r in new.itertuples()]]
        with st.spinner("Re-planning with minimal changes…"):
            fixed = engine.solve(ctx, previous=new, locked=lock, scope={e for e, _ in changed}, time_limit=10)
        st.session_state.edit_eval = (fixed, changed)
    if c3.button("💾 Save as current roster", disabled="edit_eval" not in st.session_state):
        ev, _ = st.session_state.edit_eval
        set_result(ev, y, m)
        st.session_state.pop("edit_eval")
        st.success("Saved.")
        st.rerun()
    if "edit_eval" in st.session_state:
        ev, ch = st.session_state.edit_eval
        b, a = res.stats, ev.stats
        k = st.columns(4)
        k[0].metric("Coverage", f"{a['coverage_pct']}%", f"{a['coverage_pct'] - b['coverage_pct']:+.2f} pts")
        k[1].metric("Coverage gaps", a["gaps"], a["gaps"] - b["gaps"], delta_color="inverse")
        k[2].metric("Rule violations", len(ev.violations), len(ev.violations) - len(res.violations), delta_color="inverse")
        k[3].metric("Backup covers", a["backup_covers"], a["backup_covers"] - b["backup_covers"], delta_color="inverse")
        for v in ev.violations:
            st.error(f"{sev_badge(v['severity'])} **{v['area']}** - {v['issue']}  \n➜ {v['action']}")
        old_gaps = {(g_["brand"], g_["process"], g_["date"]) for g_ in res.gaps}
        new_gaps = [g_ for g_ in ev.gaps if (g_["brand"], g_["process"], g_["date"]) not in old_gaps]
        if new_gaps:
            st.warning(f"{len(new_gaps)} new coverage gap(s) caused by these changes:")
            for g_ in new_gaps:
                st.markdown(f"- **{g_['date']:%a %d %b} · {g_['brand']} · {g_['process']}** - " + "; ".join(g_["reasons"]))
                for s_ in g_["suggestions"][:2]:
                    st.markdown(f"  - ✅ {s_}")
        elif not ev.violations:
            st.success("These changes keep every client covered and respect all rules.")
        if len(ev.changes):
            with st.expander(f"{len(ev.changes)} cell(s) adjusted by auto-fix"):
                st.dataframe(ev.changes, hide_index=True, width="stretch")

# --------------------------------------------------------------------------- change handling
elif page == "🔄 Handle a change":
    st.title("Handle a change after the roster is published")
    st.caption("Apply a real-world change, see exactly what breaks, then re-plan with the fewest possible changes.")
    kind = st.radio("What changed?", ["An employee becomes unavailable / takes leave", "A brand changes its operating requirement"],
                    horizontal=True)
    if kind.startswith("An employee"):
        c1, c2, c3 = st.columns(3)
        e = c1.selectbox("Employee", sorted(data["employees"].employee))
        days = c2.date_input("Date(s)", value=(ctx.days[9], ctx.days[9]), min_value=ctx.days[0], max_value=ctx.days[-1])
        lt = c3.selectbox("Type", ["Unavailable", "Planned leave", "Comp-off"])
        d0, d1 = (days if isinstance(days, tuple) and len(days) == 2 else (days[0], days[0]) if isinstance(days, tuple) else (days, days))
        if st.button("1️⃣ Apply change & show impact", type="primary"):
            lv = data["leaves"].copy()
            new_rows = [dict(employee=e, date=d.isoformat(), type=lt, note="Added via change handling")
                        for d in pd.date_range(d0, d1).date]
            lv = pd.concat([lv[~((lv.employee == e) & lv.date.isin([r["date"] for r in new_rows]))], pd.DataFrame(new_rows)])
            store.save_table("leaves", lv)
            refresh_data()
            st.session_state.change = dict(scope={e}, label=f"{e} - {lt.lower()} {d0:%d %b}" + (f" to {d1:%d %b}" if d1 != d0 else ""))
            st.rerun()
    else:
        req = data["requirements"]
        c1, c2 = st.columns(2)
        brand = c1.selectbox("Brand", sorted(req.brand.unique()))
        proc = c2.selectbox("Process", req[req.brand == brand].process.tolist())
        cur = req[(req.brand == brand) & (req.process == proc)].iloc[0]
        c3, c4 = st.columns(2)
        cal = c3.selectbox("New operating calendar", list(CALENDAR_RULES), index=list(CALENDAR_RULES).index(cur.calendar)
                           if cur.calendar in CALENDAR_RULES else 0, format_func=lambda k: CALENDAR_RULES[k])
        mn = c4.number_input("Minimum staff per day", 1, 5, int(cur.min_staff))
        if st.button("1️⃣ Apply change & show impact", type="primary"):
            req = req.copy()
            sel = (req.brand == brand) & (req.process == proc)
            req.loc[sel, "calendar"] = cal
            req.loc[sel, "min_staff"] = mn
            store.save_table("requirements", req)
            refresh_data()
            st.session_state.change = dict(scope={(brand, proc)},
                                           label=f"{brand} · {proc} now runs '{CALENDAR_RULES[cal]}' with {mn} staff/day")
            st.rerun()

    if "change" in st.session_state:
        ch = st.session_state.change
        st.divider()
        st.subheader(f"Impact of: {ch['label']}")
        impacted = engine.evaluate(ctx, _fix_fixed_days(ctx, res.roster))
        old = {(g_["brand"], g_["process"], g_["date"]) for g_ in res.gaps}
        new_g = [g_ for g_ in impacted.gaps if (g_["brand"], g_["process"], g_["date"]) not in old]
        c = st.columns(3)
        c[0].metric("Coverage now", f"{impacted.stats['coverage_pct']}%", f"{impacted.stats['coverage_pct'] - res.stats['coverage_pct']:+.2f} pts")
        c[1].metric("New gaps", len(new_g))
        c[2].metric("Rule violations", len(impacted.violations))
        if new_g:
            for g_ in new_g:
                with st.expander(f"🔴 {g_['date']:%a %d %b} · {g_['brand']} · {g_['process']} - {g_['assigned']}/{g_['required']}", expanded=len(new_g) <= 3):
                    for r_ in g_["reasons"]:
                        st.markdown(f"- {r_}")
                    for s_ in g_["suggestions"]:
                        st.markdown(f"- ✅ {s_}")
        else:
            st.success("No new gaps - the rest of the team already covers this change.")
        if st.button("2️⃣ Re-plan with minimal changes", type="primary"):
            with st.spinner("Re-planning only the affected team…"):
                new = engine.solve(ctx, previous=impacted.roster, scope=ch["scope"], time_limit=12)
            new.changes = engine.diff_rosters(res.roster, new.roster)
            st.session_state.replan = new
        if "replan" in st.session_state:
            new = st.session_state.replan
            c = st.columns(3)
            c[0].metric("Coverage after re-plan", f"{new.stats['coverage_pct']}%", f"{new.stats['coverage_pct'] - impacted.stats['coverage_pct']:+.2f} pts")
            c[1].metric("Gaps after re-plan", new.stats["gaps"], new.stats["gaps"] - impacted.stats["gaps"], delta_color="inverse")
            c[2].metric("Roster cells changed", len(new.changes))
            st.markdown("**Exactly what changed** (everything else stays as published):")
            st.dataframe(new.changes, hide_index=True, width="stretch")
            remaining = [g_ for g_ in new.gaps if (g_["brand"], g_["process"], g_["date"]) in {(x["brand"], x["process"], x["date"]) for x in new_g}]
            if remaining:
                st.warning(f"{len(remaining)} gap(s) cannot be solved with the current team and need a manager decision:")
                for g_ in remaining:
                    st.markdown(f"- **{g_['date']:%a %d %b} · {g_['brand']} · {g_['process']}** - " + (g_["suggestions"][0] if g_["suggestions"] else "train a backup or agree reduced coverage"))
            if st.button("💾 Publish re-planned roster"):
                set_result(new, y, m)
                st.session_state.pop("replan")
                st.session_state.pop("change")
                st.success("Published.")
                st.rerun()

# --------------------------------------------------------------------------- setup
elif page == "🗂️ Setup data":
    st.title("Setup data")
    st.caption("Everything is configurable here - add brands, processes, employees, rules, leaves and holidays "
               "without touching code. Click Save on a tab, then generate a fresh roster.")
    tabs = st.tabs(["Employees", "Pods", "Brands", "Processes", "Brand rules", "Assignments", "Leaves", "Holidays"])
    names = ["employees", "pods", "brands", "processes", "requirements", "assignments", "leaves", "holidays"]
    cfgs = {
        "requirements": {"calendar": st.column_config.SelectboxColumn("calendar", options=list(CALENDAR_RULES),
                                                                       help="; ".join(f"{k} = {v}" for k, v in CALENDAR_RULES.items())),
                         "workload": st.column_config.NumberColumn("workload (share of a person-day)", min_value=0.05, max_value=1.0, step=0.05)},
        "assignments": {"role": st.column_config.SelectboxColumn("role", options=["Primary", "Backup", "Pod lead"])},
        "leaves": {"type": st.column_config.SelectboxColumn("type", options=["Planned leave", "Comp-off", "Unavailable"])},
        "employees": {"preferred_off": st.column_config.SelectboxColumn("preferred_off", options=[""] + engine.DAY_NAMES)},
    }
    for tab, name in zip(tabs, names):
        with tab:
            df = data[name]
            ed = st.data_editor(df, num_rows="dynamic", width="stretch", column_config=cfgs.get(name, {}),
                                key=f"setup_{name}", height=480)
            if st.button(f"💾 Save {name}", key=f"save_{name}"):
                store.save_table(name, ed)
                refresh_data()
                st.success("Saved. Generate a fresh roster to apply it.")
    st.divider()
    if st.button("♻️ Reset everything to the sample dataset"):
        store.init_db(force=True)
        refresh_data()
        for k in ("result", "result_month", "change", "replan", "edit_eval"):
            st.session_state.pop(k, None)
        st.success("Sample data restored.")
        st.rerun()

# --------------------------------------------------------------------------- docs
else:
    st.title("How the scheduling works")
    st.markdown(open("docs/approach.md", encoding="utf-8").read())
