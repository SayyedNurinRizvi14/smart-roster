"""Checks that every generated roster respects the mandatory rules."""

import os
import sys
import tempfile
from datetime import date

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from roster import engine, store  # noqa: E402


@pytest.fixture(scope="module")
def setup():
    path = os.path.join(tempfile.mkdtemp(), "test.db")
    store.init_db(path, force=True)
    data = store.load_all(path)
    ctx = engine.build_context(data, 2026, 12)
    res = engine.solve(ctx, time_limit=15)
    return data, ctx, res


def test_sample_data_shape(setup):
    data, ctx, _ = setup
    assert len(ctx.employees) >= 30
    brands = data["brands"].brand
    primaries = data["assignments"][data["assignments"].role == "Primary"]
    owners = primaries.groupby("brand").employee.nunique()
    single = (owners == 1).sum()
    assert single / len(brands) >= 0.75  # most brands are single-resource
    assert (owners >= 2).any()  # and some have several employees


def test_no_work_on_leave(setup):
    _, ctx, res = setup
    for (e, d) in ctx.leaves:
        row = res.roster[(res.roster.employee == e) & (res.roster.date == d)].iloc[0]
        assert row.status == engine.STATUS_LEAVE


def test_weekly_offs_and_consecutive_days(setup):
    _, _, res = setup
    assert res.violations == []


def test_only_trained_people_and_operating_days(setup):
    _, ctx, res = setup
    for r in res.roster[res.roster.status == engine.STATUS_WORK].itertuples():
        for s in engine.parse_duties(r.duties):
            assert r.employee in dict(ctx.eligible[s])
            assert ctx.operates[(s, r.date)]


def test_workload_capacity(setup):
    _, ctx, res = setup
    for r in res.roster[res.roster.status == engine.STATUS_WORK].itertuples():
        load = sum(ctx.svc_info[s]["load"] for s in engine.parse_duties(r.duties))
        assert load <= engine.CAPACITY


def test_high_coverage_and_explained_gaps(setup):
    _, _, res = setup
    assert res.stats["coverage_pct"] >= 98
    for g in res.gaps:
        assert g["reasons"], "every gap must explain why"


def test_closed_on_holiday_respected(setup):
    _, ctx, res = setup
    xmas = date(2026, 12, 25)
    for s in ctx.services:
        if ctx.svc_info[s]["calendar"] != "ALL_DAYS":
            assert not ctx.operates[(s, xmas)]


def test_replan_is_local_and_minimal(setup):
    data, ctx, res = setup
    worker = res.roster[(res.roster.employee == "Yash Thakur") & (res.roster.status == engine.STATUS_WORK)].iloc[2]
    data2 = {k: v.copy() for k, v in data.items()}
    data2["leaves"] = pd.concat([data2["leaves"], pd.DataFrame([dict(
        employee="Yash Thakur", date=worker.date.isoformat(), type="Unavailable", note="test")])])
    ctx2 = engine.build_context(data2, 2026, 12)
    new = engine.solve(ctx2, previous=res.roster, scope={"Yash Thakur"}, time_limit=10)
    changed_pods = {ctx2.emp_pod[e] for e in new.changes.employee}
    assert changed_pods <= {"Pod C - Food & Wellness"}  # other pods untouched
    assert len(new.changes) <= 10
    assert new.roster[(new.roster.employee == "Yash Thakur") & (new.roster.date == worker.date)].iloc[0].status == engine.STATUS_LEAVE


def test_manual_edit_validation_flags_problems(setup):
    _, ctx, res = setup
    r = res.roster.copy()
    e = "Karan Malhotra"
    # make him work every day of the month -> consecutive-day and weekly-off rules must fire
    mask = (r.employee == e) & (r.status == engine.STATUS_OFF)
    r.loc[mask, "status"] = engine.STATUS_WORK
    ev = engine.evaluate(ctx, engine.allocate_duties(ctx, r))
    assert any(v["area"] == e for v in ev.violations)


def test_readiness_finds_single_points_of_failure(setup):
    _, ctx, _ = setup
    issues = engine.readiness_check(ctx)
    assert any("only" in i["issue"] for i in issues)
