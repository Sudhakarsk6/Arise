import json, os, time
from datetime import date, timedelta
import pytest
from arise import notifs, tracking as t
from arise.adapters import RecorderAdapter
from arise.db import DB
from arise.scripts import Scripts, TEMPLATE

T = date(2026, 11, 19)


@pytest.fixture()
def db():
    return DB(":memory:")


def test_tasks_progress_and_overdue(db):
    a = t.add_task(db, "Pay bill", "2026-11-19"); b = t.add_task(db, "Old task", "2026-11-10"); t.add_task(db, "Tomorrow", "2026-11-20")
    assert [r["title"] for r in t.pending_tasks(db, T)] == ["Old task", "Pay bill"]          # overdue stays, future hidden
    h = t.add_habit(db, "Read")
    p = t.daily_progress(db, T)
    assert (p["done"], p["total"], p["pct"]) == (0, 3, 0)
    t.set_task(db, a, True, T); t.set_done(db, h, "2026-11-19")
    p = t.daily_progress(db, T)
    assert (p["done"], p["total"], p["remaining"], p["pct"]) == (2, 3, 1, 67)
    assert [r["title"] for r in t.todo_list(db, T)] == ["Old task", "Pay bill"]
    t.set_task(db, a, False); assert t.daily_progress(db, T)["done"] == 1
    t.delete_task(db, b); assert len(t.pending_tasks(db, T)) == 1
    with pytest.raises(ValueError):
        t.add_task(db, " ")
    with pytest.raises(ValueError):
        t.add_task(db, "x", "tomorrow")


def test_no_items_means_zero_progress(db):
    assert t.daily_progress(db, T)["pct"] == 0 and t.overall_streak(db, T) == (0, 0)


def test_overall_streak_and_history(db):
    h1, h2 = t.add_habit(db, "A"), t.add_habit(db, "B")
    for d in ("2026-11-15", "2026-11-16", "2026-11-17", "2026-11-18"): t.set_done(db, h1, d)
    t.set_done(db, h2, "2026-11-18"); t.set_done(db, h1, "2026-11-10")
    assert t.overall_streak(db, T) == (4, 4)                       # today empty, yesterday counts
    assert t.overall_streak(db, date(2026, 11, 25)) == (0, 4)
    assert t.habit_history(db, 5, T) == [0.5, 0.5, 0.5, 1.0, 0.0]


def test_habit_series_shapes(db):
    h = t.add_habit(db, "A"); t.set_done(db, h, "2026-11-18"); t.set_done(db, h, "2026-11-19")
    day = t.habit_series(db, "Day", T)
    assert len(day) == 14 and day[-1] == ("19 Nov", 100.0) and day[0][1] == 0.0
    mon = t.habit_series(db, "Month", T)
    assert len(mon) == 12 and mon[-1][0] == "Nov" and round(mon[-1][1], 1) == round(100 * 2 / 19, 1)
    yr = t.habit_series(db, "Year", T)
    assert len(yr) == 5 and yr[-1][0] == "2026" and yr[-1][1] > 0 and yr[0][1] == 0


def test_finance_dashboard_helpers(db):
    t.add_txn(db, "income", 5000000, "Salary", ts="2026-11-01 10:00:00"); t.add_txn(db, "income", 100000, "Gift", ts="2026-10-01 10:00:00")
    for cat, amt in (("food", 1000), ("Clothes", 500), ("Rent", 4000), ("Transport", 250), ("Shopping", 700)):
        t.add_txn(db, "expense", amt, cat, ts="2026-11-05 10:00:00")
    t.add_txn(db, "saving", 99999, "x", ts="2026-11-06 10:00:00")
    br = dict(t.category_breakdown(db, 2026, 11))
    assert br == {"Food": 1000, "Clothes": 500, "Shopping": 700, "Transport": 250, "Other": 4000}
    assert t.total_balance(db) == 5100000 - 6450
    assert [r["category"] for r in t.recent_txns(db, 2)] == ["x", "Shopping"]


def test_notification_counts(tmp_path):
    p = tmp_path / "n.jsonl"; now = time.mktime((2026, 11, 19, 12, 0, 0, 0, 0, -1))
    ms = lambda h: int(time.mktime((2026, 11, 19, h, 0, 0, 0, 0, -1)) * 1000)
    lines = [{"t": ms(9), "p": "com.whatsapp"}] * 5 + [{"t": ms(10), "p": "com.google.android.gm"}] * 2 + \
            [{"t": ms(11), "p": "com.some.newapp"}] + [{"t": ms(1) - 86400000, "p": "com.whatsapp"}]
    p.write_text("\n".join(json.dumps(x) for x in lines) + "\nnot json\n")
    total, top = notifs.counts_today(str(p), now)
    assert total == 8 and top == [("WhatsApp", 5), ("Gmail", 2), ("Newapp", 1)]
    assert notifs.counts_today(str(tmp_path / "missing"), now) == (0, [])


def test_script_stats_and_on_home():
    sc = Scripts(DB(":memory:"), RecorderAdapter())
    ok = sc.import_source("a.py", TEMPLATE, on_home=0); sc.approve(ok["id"], ok["version_id"]); sc.run(ok["id"])
    bad = sc.import_source("b.py", "import os\ndef main():\n    pass")
    pend = sc.import_source("c.py", TEMPLATE.replace("Hello Arise", "Other"))
    assert sc.stats() == {"created": 3, "working": 1, "failed": 1, "on_home": 2}
    sc.set_on_home(ok["id"], True, title="My icon", icon="star")
    assert sc.get(ok["id"])["title"] == "My icon" and sc.get(ok["id"])["icon"] == "star" and sc.stats()["on_home"] == 3
    assert sc.script_state(sc.get(bad["id"]))[0] == "FAILED" and sc.script_state(sc.get(pend["id"]))[0] == "PENDING"
    runs = sc.recent_runs(5)
    assert len(runs) == 1 and runs[0]["title"] == "My icon" and runs[0]["status"] == "success"
