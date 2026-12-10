import datetime as dt
import json
import shutil

from nuntius.context import build_context
from nuntius.edition import build, plan_item_ids
from nuntius.modules import weight

from .conftest import FIX
from .test_edition import prepare


def test_weight_needs_data(ctx, tmp_path):
    out = weight.run(ctx, {}, tmp_path / "missing.json")
    assert out.status == "error"


def test_weight_csv(ctx, tmp_path, monkeypatch):
    f = tmp_path / "w.csv"
    f.write_text("date,kg\n2026-12-01,\"70,2\"\n2026-12-02,70.4\n")
    rows = weight.load_measurements(None, f)
    assert rows[0] == (dt.date(2026, 12, 1), 70.2)


def test_wednesday_edition_has_weight_and_votes(cfg, tmp_repo):
    cfg.printing.enabled = True   # the vote sheet only exists in the printed paper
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


def test_no_vote_sheet_when_printing_is_off(cfg, tmp_repo):
    cfg.printing.enabled = False
    assert cfg.module("votes").get("enabled") and not cfg.votes_enabled()
    wed = build_context(cfg, dt.date(2026, 12, 9))
    prepare(wed, cfg)
    rec = build(cfg, wed)
    assert rec["stories"] and "votes" not in plan_item_ids(rec["plan"]) and rec["pages"] <= 3
    import pypdfium2 as pdfium
    text = "".join(pg.get_textpage().get_text_range() for pg in pdfium.PdfDocument(rec["pdf"]))
    assert "Your votes" not in text and "No. 1 " not in text   # story numbers exist only for the vote sheet


def test_weight_prints_on_wednesdays_and_sundays_only(cfg, tmp_repo):
    from nuntius.editor import module_due
    days = {dt.date(2026, 12, 6) + dt.timedelta(days=i): None for i in range(7)}   # Sun 6 .. Sat 12
    due = [d.strftime("%a") for d in days if module_due(cfg, "weight", d, history=[])]
    assert due == ["Sun", "Wed"]
    mon = build_context(cfg, dt.date(2026, 12, 7))
    prepare(mon, cfg)
    shutil.copy(FIX / "weight_raw_sample.json", mon.inputs / "weight_raw.json")
    weight.run(mon, cfg.module("weight"), mon.inputs / "weight_raw.json").write(mon.inputs / "weight.json")
    rec = build(cfg, mon)
    assert "weight" not in rec["modules"]


def test_votes_update_profile_and_ranking(cfg, ctx):
    from nuntius import feedback
    from nuntius.context import EDITIONS_DIR  # noqa: F401
    from nuntius import context as cm
    prepare(ctx, cfg)
    rec = build(cfg, ctx)
    by_code = {s["code"]: s for s in rec["stories"]}
    church = next(s for s in rec["stories"] if s["topic"] == "church")
    world = next(s for s in rec["stories"] if s["topic"] != "church")
    raw = {"edition": rec["number"], "votes": [
        {"code": church["code"], "vote": "less"}, {"code": world["code"], "vote": "more"},
        {"code": "99", "vote": "more"}, {"code": "1", "vote": "weak"}],
        "more_about": ["lithium prices"]}
    nxt = ctx.date + dt.timedelta(days=1)
    r = feedback.apply(raw, cm.EDITIONS_DIR, nxt)
    assert r["status"] == "applied" and r["unknown_codes"] == ["99"]
    assert feedback.apply(raw, cm.EDITIONS_DIR, nxt)["status"] == "already applied"
    p = feedback.load_profile()
    assert p["topics"]["church"] < 1.0 and p["topics"][world["topic"]] > 1.0
    assert all(p["tags"][t] < 0 for t in church["tags"])
    assert feedback.profile_summary(p, nxt)["more_about"] == ["lithium prices"]
    assert "1 weak" in feedback.receipt_line(r)
    assert feedback.adjusted_relevance(0.8, "church", church["tags"], p) < 0.8
    assert by_code  # codes exist


def test_email_rules(ctx, cfg):
    from nuntius.modules import inbox
    raw = {"checked": 20, "items": [
        {"from": "Newsletter", "subject": "Weekly digest", "action": "Nothing"},
        {"from": "Ana", "subject": "Contrato 📄", "action": "Review and reply", "received": "2026-12-05T18:20:00-03:00"},
        {"from": "Banco", "subject": "Fatura vence amanhã", "action": "Pay the bill", "priority": "high",
         "received": "2026-12-05T08:00:00-03:00", "due": "Mon 7"},
        {"from": "Diego", "subject": "Nuntius votes", "action": "Read votes"},
    ]}
    d = inbox.build(raw, ctx, {"ignore_senders": ["^newsletter$"], "ignore_subjects": ["^nuntius votes"]})
    assert [i["from"] for i in d["items"]] == ["Banco", "Ana"]
    assert d["items"][1]["subject"] == "Contrato 📄" and d["items"][1]["received"] == "Sat 18:20"
    assert d["others"] == 18


def test_edition_with_email(ctx, cfg):
    from nuntius.modules import inbox
    prepare(ctx, cfg)
    (ctx.inputs / "email_raw.json").write_text(json.dumps({"checked": 5, "items": [
        {"from": f"Sender {k}", "subject": f"Subject {k}", "action": "Reply"} for k in range(4)]}))
    inbox.run(ctx, cfg.module("email"), ctx.inputs / "email_raw.json").write(ctx.inputs / "email.json")
    rec = build(cfg, ctx)
    assert "email" in rec["modules"] and rec["pages"] <= 3


def test_email_with_nothing_to_do_is_omitted(ctx, cfg):
    from nuntius.modules import inbox
    prepare(ctx, cfg)
    (ctx.inputs / "email_raw.json").write_text(json.dumps({"checked": 12, "items": []}))
    out = inbox.run(ctx, cfg.module("email"), ctx.inputs / "email_raw.json")
    assert out.candidates[0].empty
    out.write(ctx.inputs / "email.json")
    rec = build(cfg, ctx)
    assert "email" not in rec["modules"] and "email" not in plan_item_ids(rec["plan"])
    assert not any("E-mail" in e for e in rec["errors"])          # no "missing today" notice either
    assert any("omit_when_empty" in line for line in rec["log"])
    # without the option the empty block still prints
    cfg.modules["email"]["omit_when_empty"] = False
    assert "email" in build(cfg, ctx)["modules"]


def test_google_health_parsing(cfg):
    from nuntius.sources import google_health as gh
    pts = [{"weight": {"weightGrams": "71234"}, "sampleTime": {"physicalTime": "2026-12-05T09:10:00Z",
                                                               "utcOffset": "-10800s"}},
           {"weight": {"weightGrams": 70900}, "sampleTime": {"civilTime": {"date": "2026-12-04"}}},
           {"nothing": 1}]
    rows = gh.parse_points(pts, cfg.schedule.tz)
    assert rows == [{"date": "2026-12-04", "kg": 70.9}, {"date": "2026-12-05", "kg": 71.23}]   # time order


def test_weight_without_google_health_is_skipped(cfg, ctx, monkeypatch, capsys):
    from nuntius import cli
    for k in ("GOOGLE_HEALTH_CLIENT_ID", "GOOGLE_HEALTH_CLIENT_SECRET", "GOOGLE_HEALTH_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    cli.main(["weight", "--date", "2026-12-09"])
    assert "skipped" in capsys.readouterr().out


def test_fund_consultation_emails_are_ignored(ctx, cfg):
    from nuntius.modules import inbox
    raw = {"checked": 3, "items": [
        {"from": "BTG Pactual", "subject": "A Consulta Formal do BTLG11 está aberta", "action": "Cast your vote"},
        {"from": "Ana", "subject": "Contrato", "action": "Review the contract"}]}
    d = inbox.build(raw, ctx, cfg.module("email"))
    assert [i["from"] for i in d["items"]] == ["Ana"]


def test_condominium_bills_are_ignored(ctx, cfg):
    """The broker pays the condominium, so its bills are not the reader's to act on."""
    from nuntius.modules import inbox
    raw = {"checked": 4, "items": [
        {"from": "Sabino Condomínios", "subject": "CONDOMINIO EDILICIO VIVENDAS APOLLO vencerá daqui a 2 dias.",
         "action": "Pay the condominium bill (R$ 948.36)"},
        {"from": "Administradora", "subject": "Boleto da taxa condominial de dezembro", "action": "Pay"},
        {"from": "Síndico", "subject": "Assembleia do condomínio: confirme presença", "action": "Confirm"},
        {"from": "Ana", "subject": "Contrato", "action": "Review the contract"}]}
    d = inbox.build(raw, ctx, cfg.module("email"))
    assert [i["from"] for i in d["items"]] == ["Síndico", "Ana"]


def test_emoji_render_with_the_repository_fonts(tmp_path):
    """Emoji (e.g. a calendar event titled ☀️) fall back to Noto Color Emoji, drawn as a picture,
    instead of a missing-glyph box."""
    import typst
    from nuntius.layout import FONTS

    def pdf(text):
        src = tmp_path / "t.typ"
        src.write_text('#set page(width: 6cm, height: 2cm)\n#text(font: "Libre Caslon Text")[' + text + "]")
        return typst.compile(str(src), font_paths=[str(FONTS)], ignore_system_fonts=True)

    assert b"/Subtype/Image" not in pdf("Coffee")
    assert b"/Subtype/Image" in pdf("Coffee ☀️ ☕")
