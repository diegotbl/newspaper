"""The Study Desk: Tuesdays commodities, Thursdays data, at most half a page."""

import datetime as dt
import json
import shutil

import pytest

from .conftest import FIX
from nuntius import state
from nuntius.context import build_context
from nuntius.edition import build, plan_item_ids
from nuntius.editor import module_due
from nuntius.modules import study

TUE, THU = dt.date(2026, 12, 8), dt.date(2026, 12, 10)


def raw():
    return json.loads((FIX / "study_raw_sample.json").read_text())


def test_prints_on_tuesdays_and_thursdays(cfg, tmp_repo):
    days = [dt.date(2026, 12, 7) + dt.timedelta(days=i) for i in range(7)]
    assert [d.strftime("%a") for d in days if module_due(cfg, "study", d, history=[])] == ["Tue", "Thu"]


def test_syllabus_ids_are_unique_and_well_formed():
    syl = study.load_syllabus()
    assert set(syl) == {"commodities", "data"}
    for track in syl.values():
        ids = [x["id"] for x in track["lessons"]]
        assert len(ids) == len(set(ids)) >= 20
        assert all(study._FOCUS_LINES[1].match(f"data: [{i}]") for i in ids)
        assert all(x["title"] and x["angle"] for x in track["lessons"])


def test_plan_follows_the_syllabus_by_track(cfg, tmp_repo):
    syl = study.load_syllabus()
    p = study.plan(TUE, cfg.module("study"))
    assert p["track"] == "commodities" and p["topic"] == syl["commodities"]["lessons"][0]["id"]
    assert p["previous"] is None and p["lesson_no"] == 1
    assert study.plan(THU, cfg.module("study"))["topic"] == syl["data"]["lessons"][0]["id"]
    with pytest.raises(ValueError):
        study.plan(dt.date(2026, 12, 9), cfg.module("study"))


def test_taught_lessons_are_not_repeated_and_the_answer_comes_next(cfg, tmp_repo):
    first = study.plan(TUE, cfg.module("study"))
    state.record_study(TUE, {"track": "commodities", "topic": first["topic"], "title": first["title"],
                             "question": "Q?", "answer": "A."})
    nxt = study.plan(TUE + dt.timedelta(days=7), cfg.module("study"))
    assert nxt["topic"] != first["topic"] and nxt["lesson_no"] == 2
    thu = study.plan(THU, cfg.module("study"))
    assert thu["previous"] == {"question": "Q?", "answer": "A.", "title": first["title"]}


def test_weekly_focus_picks_the_topic(cfg, tmp_repo):
    (tmp_repo / "state").mkdir()
    (tmp_repo / "state" / "study_focus.yaml").write_text(
        "week_of: 2026-12-07\ncommodities: [the-fixture, laycan-and-demurrage]\ndata: [extraction-evaluation]\n")
    assert study.plan(TUE, cfg.module("study"))["topic"] == "the-fixture"
    assert study.plan(THU, cfg.module("study"))["topic"] == "extraction-evaluation"
    # a focus from another week is ignored
    later = study.plan(TUE + dt.timedelta(days=7), cfg.module("study"))
    assert later["topic"] == study.load_syllabus()["commodities"]["lessons"][0]["id"]


@pytest.mark.parametrize("text", [
    "week_of: 2026-12-07\ncommodities: [the-fixture]\n# met with the trading desk\n",
    "week_of: 2026-12-07\ncommodities: [the-fixture]\nnote: something private\n",
    "week_of: 2026-12-07\ncommodities: [some-client-system]\n",
    "week_of: 2026-12-07\ncommodities: [the-fixture]  # why\n",
    "week_of: 2026-12-07\ndata: [grain, scd-type-2, delta-merge, data-lineage]\n",
    "commodities: [the-fixture]\n",
    "week_of: 2026-12-07\ndata: [the-fixture]\n",
])
def test_focus_file_accepts_nothing_but_syllabus_ids(text):
    with pytest.raises(ValueError):
        study.check_focus(text, study.load_syllabus())


def test_invalid_focus_is_ignored(cfg, tmp_repo):
    (tmp_repo / "state").mkdir()
    (tmp_repo / "state" / "study_focus.yaml").write_text("week_of: 2026-12-07\ncommodities: [the-fixture]\nwhy: x\n")
    p = study.plan(TUE, cfg.module("study"))
    assert p["why"] == "syllabus order" and "ignored" in p["focus_note"]


def test_lesson_checks():
    p = {"topic": "units-and-conversions"}
    assert study.check_lesson(raw(), p) == []
    bad = {**raw(), "concept": "word " * 200, "sources": [{"name": "memory"}], "topic": "grain"}
    problems = " ".join(study.check_lesson(bad, p))
    assert "concept" in problems and "sources" in problems and "topic" in problems


def test_tuesday_edition_has_the_lesson_within_half_a_page(cfg, tmp_repo):
    from .test_edition import prepare
    ctx = build_context(cfg, TUE)
    prepare(ctx, cfg)
    shutil.copy(FIX / "study_raw_sample.json", ctx.inputs / "study_raw.json")
    out = study.run(ctx, cfg.module("study"))
    assert out.status == "ok", out.error
    assert out.candidates[0].data["height_mm"] <= study.max_height(cfg.module("study"))
    out.write(ctx.inputs / "study.json")
    rec = build(cfg, ctx)
    assert "study" in rec["modules"] and "study-units-and-conversions" in plan_item_ids(rec["plan"])
    assert rec["study"]["topic"] == "units-and-conversions" and rec["pages"] <= 3
    # not on Wednesday
    wed = build_context(cfg, TUE + dt.timedelta(days=1))
    prepare(wed, cfg)
    shutil.copy(ctx.inputs / "study.json", wed.inputs / "study.json")
    assert "study" not in build(cfg, wed)["modules"]


def test_too_tall_lesson_is_refused(cfg, tmp_repo):
    ctx = build_context(cfg, TUE)
    ctx.inputs.mkdir(parents=True)
    (ctx.inputs / "study_raw.json").write_text(json.dumps(raw()))
    out = study.run(ctx, {**cfg.module("study"), "max_height_fraction": 0.1})
    assert out.status == "error" and "shorten" in out.error


def test_missing_lesson_is_noted_on_tuesday(cfg, tmp_repo):
    from .test_edition import prepare
    ctx = build_context(cfg, TUE)
    prepare(ctx, cfg)
    rec = build(cfg, ctx)
    assert any(e.startswith("Study Desk") for e in rec["errors"])


def test_repo_focus_file_if_present_is_valid():
    path = study.ROOT / "state" / "study_focus.yaml"
    if path.exists():
        study.check_focus(path.read_text(encoding="utf-8"), study.load_syllabus())
