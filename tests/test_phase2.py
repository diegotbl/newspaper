import datetime as dt
import json
import shutil

from nuntius.context import build_context
from nuntius.edition import build, plan_item_ids
from nuntius.modules import weight

from .conftest import FIX
from .test_edition import prepare


def test_weight_trend(ctx):
    rows = [(dt.date(2026, 11, 1) + dt.timedelta(days=i), 70 + 0.05 * i) for i in range(35)]
    rows.append((dt.date(2026, 12, 5), 80.0))   # another weighing on the same day is averaged
    d = weight.analyse(rows, dt.date(2026, 12, 5), 8, {"rate_kg_per_week": 0.25, "target_kg": 73})
    assert d["count"] == 35
    assert d["points"][-1]["kg"] == round((70 + 0.05 * 34 + 80) / 2, 2)
    assert 0.3 < d["slope_kg_week"] < 0.6
    assert d["verdict"] in ("on track", "above goal")


def test_weight_needs_data(ctx, tmp_path):
    out = weight.run(ctx, {}, tmp_path / "missing.json")
    assert out.status == "error"


def test_weight_csv(ctx, tmp_path, monkeypatch):
    f = tmp_path / "w.csv"
    f.write_text("date,kg\n2026-12-01,70,2\n2026-12-02,70.4\n2026-12-03,70.5\n".replace("70,2", '"70,2"'))
    rows = weight.load_measurements(None, f)
    assert rows[0] == (dt.date(2026, 12, 1), 70.2)


def test_wednesday_edition_has_weight_and_votes(cfg, tmp_repo):
    wed = build_context(cfg, dt.date(2026, 12, 9))
    prepare(wed, cfg)
    shutil.copy(FIX / "weight_raw_sample.json", wed.inputs / "weight_raw.json")
    weight.run(wed, cfg.module("weight"), wed.inputs / "weight_raw.json").write(wed.inputs / "weight.json")
    rec = build(cfg, wed)
    ids = plan_item_ids(rec["plan"])
    assert "weight" in rec["modules"] and "votes" in ids
    codes = sorted(int(s["code"]) for s in rec["stories"])
    assert codes == list(range(1, len(codes) + 1))
    assert rec["pages"] <= 3


def test_weight_waits_for_wednesday(ctx, cfg):
    prepare(ctx, cfg)   # Sunday
    shutil.copy(FIX / "weight_raw_sample.json", ctx.inputs / "weight_raw.json")
    weight.run(ctx, cfg.module("weight"), ctx.inputs / "weight_raw.json").write(ctx.inputs / "weight.json")
    rec = build(cfg, ctx)
    assert "weight" not in rec["modules"]
