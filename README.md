# Smart Roster Management System

A browser-based tool that helps an operations manager **plan, generate, validate and manage monthly rosters** for a customer-experience team that supports many D2C brands, processes and pods.

It solves the underlying scheduling problem - who works on which day and covers which brand-process - while respecting client coverage rules, weekly offs, leaves, comp-offs and public holidays. When something cannot be satisfied, it **explains why and suggests a fix** instead of silently producing an invalid roster.

**Live app:** https://smart-roster-nurin.streamlit.app  
**Demo video:** [docs/Smart_Roster_Demo.mp4](docs/Smart_Roster_Demo.mp4)  
**Approach note:** [docs/Smart_Roster_Approach_Note.pdf](docs/Smart_Roster_Approach_Note.pdf)  
**Author:** Sayyed Nurin Zehra Rizvi · [LinkedIn](https://www.linkedin.com/in/nurin-rizvi-sayyed-1813a242a) · sayyednurinr@gmail.com

---

## Try it in 2 minutes

1. **Dashboard** - the December 2026 roster: 99.6% of 1,673 required staffing slots covered and 0 rule violations. The few remaining gaps are intentional: the sample data contains leave clashes, so you can see how each conflict is explained with a suggested fix.
2. **Roster views → Brand → GlowLeaf Skincare** - one brand, three processes, three different operating calendars.
3. **Handle a change** - pick an employee, mark them unavailable, click **Apply change & show impact**, then **Re-plan with minimal changes** to see exactly which cells change.
4. **Edit & validate** - change any cell and validate the impact before saving.
5. **Setup data** - add or edit employees, brands, rules, assignments, leaves and holidays without touching code. **Reset everything to the sample dataset** restores the original data.

---

## Features

| Area | What it does |
|---|---|
| **Central database** | Employees, pods & pod leads, brands, processes, brand rules, assignments (primary / backup / pod lead), leaves, comp-offs and holidays - all editable from the UI (SQLite). |
| **Client-specific rules** | Each brand-process has its own operating calendar (365 days, daily with holidays off, Mon-Sat, Mon-Fri), minimum staff per day and workload. A brand's operating calendar is separate from an employee's working schedule. |
| **Monthly roster generation** | One click builds the whole month for 36 people across 25 brands using a constraint-optimisation model (Google OR-Tools CP-SAT), in about 15 seconds. |
| **Readiness check** | Before scheduling, finds structural risks: 7-day processes with a single trained person, leave clashes, people owning more than a full day of work. |
| **Conflict detection** | Every uncovered brand-process-day lists the reason (who is on leave, on weekly off, or fully loaded) and possible resolutions. |
| **Views** | Company, pod, brand, process and employee views, plus a daily coverage heat-map. |
| **Manual edits** | Edit any cell, validate the impact (coverage, weekly offs, consecutive days, leave, workload) and optionally auto-fix around your edits. |
| **Change handling** | Mark someone unavailable or change a brand's requirement → see the impact → re-plan only the affected team with the fewest changes → publish. |
| **Comp-offs** | Public-holiday working days are tracked as comp-offs earned. |
| **Export** | Download the roster as CSV. |

## Quick start

```bash
git clone https://github.com/SayyedNurinRizvi14/smart-roster.git
cd smart-roster
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. On first run it creates `data/roster.db` with the sample dataset and generates the December 2026 roster.

Run the tests:

```bash
pytest -q
```

Optional configuration (see `.env.example`): `ROSTER_DB_PATH` - where the SQLite database is stored.

### Deploy (free)
1. Push this repository to GitHub.
2. Go to share.streamlit.io → **New app** → pick the repo, branch `main`, file `app.py` → **Deploy**.

## Project structure

```
app.py                  Streamlit UI (dashboard, views, editing, change handling, setup)
roster/engine.py        Scheduling model, validation, conflict explanations, re-planning
roster/store.py         SQLite schema and persistence
roster/sample_data.py   Realistic sample dataset (36 employees, 4 pods, 25 brands, 5 processes)
docs/approach.md        Approach and assumptions (also shown in the app)
tests/test_engine.py    Automated checks of all mandatory rules
```

## Sample data

- **36 employees** in **4 pods**, each with a pod lead.
- **25 fictional brands**, **5 processes** - Customer Support (CS), Abandoned Cart Conversion (ACC), NDR Management (NDR), Retention (RET), Returns & Refunds (RR).
- **20 brands (80%)** are handled by one dedicated employee; **5 brands** have 2-3 employees - some split processes (e.g. one person on CS, another on NDR), some share a process (two people on Velvet Hue CS with a minimum of 2 per day).
- Mixed calendars: 365-day support, daily with holidays off, Mon-Sat and Mon-Fri processes.
- Planned leaves, a comp-off, an "unavailable" day and Christmas as a public holiday in December 2026.
- Trained backups inside each pod, and one relief / floater employee.

---

## Tell us how you think

**1. How did you model employees, brands, processes, pods, and their relationships?**
Pods own brands and have a pod lead. Each brand has one rule per process (brand × process = a "service"): operating calendar, minimum staff and workload as a share of one person-day. Employees are linked to services through assignments with a role - Primary, trained Backup, or Pod lead (last-resort cover). This many-to-many assignment table is what lets one person own a whole brand, split processes between people, share a process, or back up a colleague, without any special cases in code.

**2. How does your system generate a roster and determine whether it satisfies the required constraints?**
The month is an optimisation problem. For every person and day the model decides whether they work, and which services they cover. Mandatory rules are hard constraints: no work on leave, only trained people, only on operating days, workload ≤ 100% per person-day, weekly offs every week, and a maximum number of consecutive working days. Coverage is a weighted goal with an explicit "shortfall" variable, so the solver always returns the best possible roster and reports exactly where it falls short. After generation the same validator used for manual edits re-checks every rule independently.

**3. How did you handle the difference between single-resource brands and brands with multiple employees?**
Both use the same model - the difference is only in the data. For a single-resource brand, the owner covers every process; on their weekly off a trained backup from the same pod covers if they have spare workload, and the solver chooses weekly-off days that make this possible. For multi-employee brands, coverage is counted per process, so two people can split CS and NDR, or both work CS when the minimum is 2.

**4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?**
In "Handle a change" you mark them unavailable. The tool immediately shows which brand-processes become uncovered, why, and who could cover (trained backups with spare capacity first, then colleagues whose weekly off could be moved safely). "Re-plan with minimal changes" then re-optimises only that person's team, starting from the published roster and penalising every change, and lists exactly which cells changed.

**5. How does your system handle conflicting requirements or insufficient staffing?**
Client coverage outranks preferences (for example, a preferred weekly-off day), but never outranks mandatory rules (weekly off, approved leave, workload limit). If coverage still cannot be met, the gap stays visible with its reasons and suggestions, and the readiness check points at the structural cause - for example, a 7-day process with only one trained person.

**6. Which parts of the process did you automate, and which did you leave under human control?**
Automated: roster generation, rule validation, gap detection and explanation, re-planning after a change, and comp-off tracking. Human control: approving leaves, deciding who to train as a backup, accepting or editing the suggested resolution, manual overrides (locked during auto-fix), and publishing the roster. The tool recommends; the operations manager decides.

**7. If the company doubled its team and brand count, what would you change about your solution?**
The model already splits into independent teams (connected groups of people and brands - usually pods) and solves them separately, so it scales roughly linearly. Next steps: move from SQLite to PostgreSQL, run generation as a background job, add role-based access for pod leads, and carry over consecutive-day counts and comp-off balances between months.

**8. If you had one additional week to work on this, what would you improve first?**
Shift timings within a day (morning/evening shifts and overlap rules), leave requests and approvals inside the tool with automatic impact preview, carry-over of comp-off balances across months, and an export that pod leads can share directly with their team.

## Assumptions
- One shift per day; workload is a share of one person-day.
- Leaves and public holidays do not count as weekly offs; a day when an employee's brand is closed counts as their weekly off.
- Partial weeks at month edges get proportional weekly offs; consecutive-day limits are checked within the month.
- Each public holiday worked earns one comp-off.
- Pod leads supervise and are used for coverage only as a last resort.
