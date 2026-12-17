### The problem in one line
Every month, decide **who works on which day and covers which brand-process**, so that every client's coverage rule is met while every employee still gets their weekly offs, approved leaves and public holidays.

### How the data is modelled
| Entity | What it holds |
|---|---|
| **Employee** | pod, number of weekly offs, preferred off day, max consecutive working days |
| **Pod** | group of employees under a pod lead |
| **Brand** | belongs to a pod |
| **Brand rule** (brand × process) | operating calendar, minimum staff per day, workload (share of one person-day) |
| **Assignment** (employee × brand × process) | role: *Primary*, trained *Backup*, or *Pod lead* (last-resort cover) |
| **Leave** | planned leave, approved comp-off, or unavailable - per employee per day |
| **Holiday** | public holidays (brands decide whether they operate on them) |

A **brand's operating calendar** (when the client needs cover) is kept separate from an **employee's working schedule** (when that person works). The roster is the bridge between the two.

### How a roster is generated
The month is modelled as an optimisation problem and solved with **Google OR-Tools CP-SAT**:

- `x[employee, day]` - does this person work today?
- `y[employee, brand-process, day]` - are they covering this brand-process today?
- `short[brand-process, day]` - how many people are missing (kept explicit so the tool always returns a roster **and** pinpoints exactly where it falls short instead of failing silently).

**Mandatory rules (never broken):** no work on leave days · only trained people cover a brand-process · a process is only covered on days it operates · daily workload ≤ 100% (no overlapping responsibilities) · weekly offs in every week · max consecutive working days · manual locks.

**Priorities (weighted, highest first):** client coverage → stability when re-planning → primary owner before backup before pod lead → avoid unnecessary holiday work (each holiday worked earns a comp-off) → no extra unplanned offs → preferred weekly-off day → fair Sunday spread.

So a client's required coverage day always wins over someone's *preferred* weekly-off day, but never over their *mandatory* weekly off or an approved leave.

### Single-resource vs multi-employee brands
- **Single-resource brand:** one dedicated owner covers all processes. On their weekly off, a trained backup from the same pod covers - if that backup has spare workload capacity. If nobody can, the gap is flagged with the reason.
- **Multi-employee brand:** people can own different processes or share one (e.g. two people on Customer Support with min staff 2). Coverage is counted per process.

### Conflicts and how they are explained
Each uncovered brand-process-day lists **why** (who is on leave, on weekly off, or already at full workload) and **what would fix it** - assign a trained colleague with spare capacity, move someone's weekly off to a safe day in the same week, or cross-train a pod colleague. A separate **readiness check** finds structural risks before scheduling (e.g. a 7-day process with only one trained person, leave clashes, or one person owning more than a full day of work).

### Handling changes
When someone becomes unavailable or a brand changes its requirement, the tool:
1. shows the immediate impact on the published roster,
2. re-plans **only the affected team**, starting from the published roster and penalising every change,
3. shows exactly which cells changed, and flags anything that still needs a manager decision.

Independent teams (usually pods) are solved separately, which keeps generation fast and makes re-planning local.

### Assumptions
- One shift per day; workload is expressed as a share of one person-day (e.g. 0.5 = half a day).
- Leaves and public holidays do not count as weekly offs. If a brand is closed on a day for an employee, that day counts as their weekly off.
- Partial weeks at the start/end of the month get proportional weekly offs; consecutive-day limits are checked within the month.
- A public holiday worked earns one comp-off (listed on the dashboard).
- Pod leads supervise their pod and are used for coverage only as a last resort.
