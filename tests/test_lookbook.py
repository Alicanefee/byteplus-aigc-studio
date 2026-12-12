import csv
import json
from datetime import date

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient
from PIL import Image

from aigc.byteplus import ArkError
from lookbook import demo
from lookbook.cli import main
from lookbook.engine import Engine, face_match
from lookbook.project import ProjectError, Workspace
from lookbook.server import Users, create_app
from lookbook.store import StoreError


@pytest.fixture
def folder(tmp_path):
    demo.create(tmp_path / "p")
    return tmp_path / "p"


def edit(folder, change):
    f = folder / "project.yaml"
    data = yaml.safe_load(f.read_text(encoding="utf-8"))
    change(data)
    f.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def engine(folder, client=None):
    return Engine(Workspace(folder), client or demo.MockClient())


def made(folder, **kw):
    e = engine(folder, **kw)
    e.run(say=lambda *_: None)
    return e


# --- consent -----------------------------------------------------------------
@pytest.mark.parametrize("change", [
    {"expires_on": "2020-01-01"}, {"signed_on": "2099-01-01"}, {"scope": ["ai_lookbook"]}, {"adult": False},
    {"document": "consent/none.pdf"}, {"document": "../../secret.txt"}])
def test_no_valid_consent_means_nothing_is_made(folder, change):
    edit(folder, lambda d: d["talents"][0]["consent"].update(change))

    class Never:
        def image(self, *a, **k):
            raise AssertionError("a photo was sent without consent")
    with pytest.raises(ProjectError):
        engine(folder, Never()).run()


def test_empty_consent_document(folder):
    (folder / "consent/oyuncu-a.txt").write_text("")
    with pytest.raises(ProjectError, match="missing or empty"):
        engine(folder).plan()


def test_consent_that_runs_out_later_hides_and_blocks_export(folder):
    e = made(folder)
    first = next(p["id"] for p in e.store.state()["pictures"].values() if p["talent"] == "oyuncu-a")
    e.store.shortlist("d", first, True)
    e.store.sign("d")
    edit(folder, lambda d: d["talents"][0]["consent"].update(expires_on="2020-01-01"))
    with pytest.raises(ProjectError, match="no longer valid"):
        engine(folder).export("d")
    token = Users(folder).add("d", "director")
    c = TestClient(create_app(engine(folder)))
    assert c.get(f"/images/{first}", auth=("d", token)).status_code == 404
    assert c.get("/originals/oyuncu-a", auth=("d", token)).status_code == 404


def test_withdrawal_deletes_everything_and_keeps_the_others(folder):
    e = made(folder)
    for i in list(e.store.state()["pictures"]):
        e.store.shortlist("d", i, True)
    e.store.sign("d")
    out = e.export("d")
    e.revoke("d", "oyuncu-a")
    s = e.store.state()
    assert {p["talent"] for p in s["pictures"].values()} == {"oyuncu-b"}
    assert len(list(e.store.images.glob("*.png"))) == 2 and not out.exists()
    assert s["signed"] is None and len(s["shortlist"]) == 2
    assert not (folder / "photos/oyuncu-a.png").exists()
    e.run(say=lambda *_: None)  # still works for the other person, and never remakes the first
    assert {p["talent"] for p in e.store.state()["pictures"].values()} == {"oyuncu-b"}


# --- project file -------------------------------------------------------------
@pytest.mark.parametrize("change", [
    lambda d: d["looks"][0].update(products=["nope"]),
    lambda d: d["looks"][0].update(products=["ceket", "ceket"]),
    lambda d: d["products"][0].update(rights="found online"),
    lambda d: d["talents"][1].update(id="oyuncu-a"),
    lambda d: d["talents"][0].update(id="../x"),
    lambda d: d.update(budget_usd=0), lambda d: d.update(typo=1)])
def test_bad_project_files(folder, change):
    edit(folder, change)
    with pytest.raises(ProjectError):
        engine(folder).plan()


def test_prompt_names_the_images_in_the_order_sent(folder):
    v = Workspace(folder).variants()[0]
    assert "Image 1 is the person" in v.prompt and "Image 2 is the outerwear: Bordo ceket" in v.prompt
    assert "Image 3 is the bag" in v.prompt and "identity" in v.prompt


def test_size_keeps_the_photo_shape(folder):
    w, h = Workspace(folder).variants()[0].size
    assert abs(w / h - 0.8) < 0.02 and 921_600 <= w * h <= 2_610_000


# --- money --------------------------------------------------------------------
class Paid(demo.MockClient):
    """Behaves like the real service: its pictures cost money and count as done."""
    mock = False

    def image(self, model, *a, **k):
        r = super().image(model, *a, **k)
        r.model, r.cost_usd = model, 0.05
        return r


class Paused(Paid):
    """An account where the 5.x models are paused (as in the free mode) and only Seedream 4.5 answers."""

    def __init__(self):
        self.sizes = []

    def image(self, model, prompt, width, height, *a, **k):
        if model != "seedream-4-5-251128":
            raise ArkError("SetLimitExceeded", "paused", 429)
        self.sizes.append((width, height))
        return super().image(model, prompt, width, height, *a, **k)


def test_paused_models_fall_back_and_keep_the_asked_size(folder):
    client = Paused()
    e = made(folder, client=client)
    pictures = e.store.state()["pictures"]
    assert len(pictures) == 4 and {p["model"] for p in pictures.values()} == {"seedream-4-5-251128"}
    assert all(w * h >= 3_686_400 for w, h in client.sizes)  # 4.5's minimum
    v = e.ws.variants()[0]
    assert Image.open(e.store.image_path(v.id)).size == tuple(v.size)
    assert set(e.skipped) == {"dola-seedream-5-0-pro-260628", "dola-seedream-5-5-261028"}


def test_other_errors_do_not_move_to_the_next_model(folder):
    class Refused(Paid):
        def image(self, model, *a, **k):
            raise ArkError("InputImageSensitiveContentDetected", "refused", 400)
    e = made(folder, client=Refused())
    assert e.skipped == {} and e.store.state()["pictures"] == {} or all(
        not e.store.image_path(i).exists() for i in e.store.state()["pictures"])


def test_placeholders_are_free_and_do_not_block_the_real_run(folder):
    e = made(folder)
    assert e.store.state()["spent_usd"] == 0 and e.plan()["todo"] == []
    assert len(engine(folder, Paid()).plan()["todo"]) == 4
    e = made(folder, client=Paid())
    assert {p["model"] for p in e.store.state()["pictures"].values()} == {"dola-seedream-5-0-pro-260628"}


def test_budget_stops_the_run(folder):
    edit(folder, lambda d: d.update(budget_usd=0.11))
    e = made(folder, client=Paid())
    s = e.store.state()
    assert len(s["pictures"]) == 2 and s["spent_usd"] <= 0.11


def test_a_second_run_makes_nothing_new(folder):
    e = made(folder, client=Paid())
    spent = e.store.state()["spent_usd"]
    e.run(say=lambda *_: None)
    assert spent > 0 and e.store.state()["spent_usd"] == spent and e.plan()["todo"] == []


def test_a_new_product_photo_means_a_new_picture(folder):
    made(folder, client=Paid())
    Image.new("RGB", (50, 50), "blue").save(folder / "photos/elbise.png")
    assert {v.look.id for v in engine(folder).plan()["todo"]} == {"davet"}


class Broken(demo.MockClient):
    def __init__(self, exc):
        self.exc = exc

    def image(self, *a, **k):
        raise self.exc


def test_refusals_are_free_but_silence_counts_as_spent(folder):
    assert made(folder, client=Broken(ArkError("Sensitive", "no", 400))).store.state()["spent_usd"] == 0
    assert made(folder, client=Broken(httpx.ReadTimeout("slow"))).store.state()["spent_usd"] > 0


def test_wrong_key_stops_at_once(folder):
    with pytest.raises(ArkError):
        made(folder, client=Broken(ArkError("Auth", "no", 401)))


# --- checks -------------------------------------------------------------------
class Says(demo.MockClient):
    def __init__(self, **answers):
        self.answers = answers

    def ask(self, *a, **k):
        good = dict(same_person=True, products_match=True, no_deformation=True, decent=True)
        return json.dumps(good | self.answers)


def test_indecent_is_hidden_but_other_flags_are_advice(folder):
    e = made(folder, client=Says(decent=False))
    first = next(iter(e.store.state()["pictures"]))
    with pytest.raises(StoreError):
        e.store.shortlist("d", first, True)


def test_flags_do_not_hide(folder):
    e = made(folder, client=Says(same_person=False))
    p = next(iter(e.store.state()["pictures"].values()))
    assert p["check"]["flags"] == ["same_person"] and not p["check"]["hidden"]


def test_unclear_answer_hides_until_checked_again(folder):
    e = made(folder, client=Says(decent="probably"))
    assert all(p["check"]["hidden"] for p in e.store.state()["pictures"].values())
    e.client = demo.MockClient()
    e.run(say=lambda *_: None)
    assert not any(p["check"]["hidden"] for p in e.store.state()["pictures"].values())


def test_face_match():
    a = demo.figure("#8d5a3b", "#2b211c")
    box = (0.35, 0.10, 0.66, 0.40)
    assert face_match(a, a, box) == 1.0
    assert face_match(a, demo.figure("#8d5a3b", "#2b211c", clothes="red"), box) == 1.0  # only clothes changed
    assert face_match(a, demo.figure("#e0b591", "#f0e0a0"), box) < 0.95


# --- review page ----------------------------------------------------------------
@pytest.fixture
def web(folder):
    e = made(folder)
    users = Users(folder)
    auth = {"d": ("d", users.add("d", "director")), "v": ("v", users.add("v", "viewer"))}
    return TestClient(create_app(e)), auth, e


H = {"X-Lookbook": "1"}


def test_every_route_needs_a_login(web):
    c, auth, e = web
    for route in c.app.routes:
        for method in route.methods - {"HEAD"}:
            url = route.path.replace("{variant_id}", "x").replace("{talent_id}", "oyuncu-a")
            assert c.request(method, url, headers=H).status_code == 401, url
    assert c.get("/api/project", auth=("d", "wrong")).status_code == 401
    assert c.get("/api/project", auth=("nobody", "x")).status_code == 401


def test_review_journey(web):
    c, auth, e = web
    pid = c.get("/api/project", auth=auth["v"]).json()["pictures"][0]["id"]
    assert c.get(f"/images/{pid}", auth=auth["v"]).headers["cache-control"] == "no-store"
    vote = {"id": pid, "vote": "yes", "note": "=HYPERLINK(1)"}
    assert c.post("/api/vote", json=vote, auth=auth["v"]).status_code == 403  # header missing
    assert c.post("/api/vote", json=vote, auth=auth["v"], headers=H).status_code == 200
    pick = {"id": pid, "on": True}
    assert c.post("/api/shortlist", json=pick, auth=auth["v"], headers=H).status_code == 403  # viewer
    assert c.post("/api/shortlist", json=pick, auth=auth["d"], headers=H).status_code == 200
    assert c.post("/api/export", auth=auth["d"], headers=H).status_code == 409  # not signed
    assert c.post("/api/sign", auth=auth["d"], headers=H).status_code == 200
    r = c.post("/api/export", auth=auth["d"], headers=H)
    assert r.status_code == 200
    from pathlib import Path
    out = Path(r.json()["folder"])
    assert (out / "shortlist.pdf").stat().st_size > 1000 and not (out / "tmp.png").exists()
    row = next(csv.DictReader((out / "shortlist.csv").open(encoding="utf-8-sig")))
    assert row["votes"].startswith("v: yes")
    from aigc.governance import read_c2pa
    assert read_c2pa(out / row["file"])["state"] == "Valid"
    assert [x["actor"] for x in e.store.log.verify() if x["event"] == "signed"] == ["d"]


def test_changing_the_list_cancels_the_signature(web):
    c, auth, e = web
    a, b = list(e.store.state()["pictures"])[:2]
    e.store.shortlist("d", a, True)
    e.store.sign("d")
    e.store.shortlist("d", b, True)
    with pytest.raises(ProjectError, match="not signed"):
        e.export("d")


def test_unknown_pictures(web):
    c, auth, _ = web
    assert c.post("/api/vote", json={"id": "x", "vote": "yes"}, auth=auth["d"], headers=H).status_code == 404
    assert c.get("/images/..%2f..%2fproject.yaml", auth=auth["d"]).status_code == 404


def test_tokens_are_not_stored(folder):
    token = Users(folder).add("d", "director")
    assert token not in (folder / "work/users.json").read_text()


def test_tampered_log_stops_the_page(web):
    c, auth, e = web
    text = e.store.log.path.read_text(encoding="utf-8")
    e.store.log.path.write_text(text.replace('"system"', '"someone"', 1), encoding="utf-8")
    assert c.get("/api/project", auth=auth["d"]).status_code == 500


# --- command line -----------------------------------------------------------------
def test_cli(tmp_path, capsys):
    p = str(tmp_path / "x")
    assert main(["demo", p]) == 0 and main(["demo", p]) == 1
    assert main(["plan", p]) == 0 and "4 pictures" in capsys.readouterr().out
    assert main(["run", p, "--mock"]) == 0
    assert main(["export", p, "--by", "d"]) == 1


def test_consent_dates_are_inclusive(folder):
    from lookbook.project import consent_problems
    t = Workspace(folder).project.talents[0]
    t.consent.expires_on = date(2026, 5, 1)
    assert not consent_problems(t, date(2026, 5, 1)) and consent_problems(t, date(2026, 5, 2))
