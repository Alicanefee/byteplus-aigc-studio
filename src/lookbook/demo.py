"""A demo project with drawn figures: no real people, no real products, no API calls."""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from aigc.byteplus import ArkImage

from .project import ProjectError

PEOPLE = {"oyuncu-a": ("Oyuncu A (çizim)", "#8d5a3b", "#2b211c"), "oyuncu-b": ("Oyuncu B (çizim)", "#e0b591", "#6b4423")}
THINGS = {"ceket": ("Bordo ceket", "outerwear", "#7a1f2b"), "elbise": ("Yeşil elbise", "dress", "#1f5a43"),
          "canta": ("Hardal çanta", "bag", "#c9992b")}


def figure(skin: str, hair: str, clothes: str = "#b8b4ac") -> Image.Image:
    im = Image.new("RGB", (800, 1000), "#e9e6df")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((230, 420, 570, 1000), 80, fill=clothes)
    d.rectangle((365, 340, 435, 440), fill=skin)
    d.ellipse((290, 120, 510, 330), fill=hair)
    d.ellipse((310, 150, 490, 380), fill=skin)
    for x in (365, 425):
        d.ellipse((x, 245, x + 12, 257), fill="#222222")
    d.arc((365, 280, 435, 330), 20, 160, fill="#222222", width=4)
    return im


def create(folder: Path) -> None:
    folder = Path(folder)
    if (folder / "project.yaml").exists():
        raise ProjectError(f"{folder} already holds a project")
    for sub in ("photos", "consent"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    talents, products = [], []
    for i, (name, skin, hair) in PEOPLE.items():
        figure(skin, hair).save(folder / f"photos/{i}.png")
        (folder / f"consent/{i}.txt").write_text("Demo. A drawn figure needs no consent.\n", encoding="utf-8")
        talents.append(dict(id=i, name=name, photo=f"photos/{i}.png", face_box=[0.35, 0.10, 0.66, 0.40],
                            consent=dict(document=f"consent/{i}.txt", signed_on="2026-01-01", expires_on="2099-01-01",
                                         adult=True, scope=["ai_lookbook", "byteplus_processing"])))
    for i, (name, slot, color) in THINGS.items():
        im = Image.new("RGB", (600, 600), "white")
        ImageDraw.Draw(im).rounded_rectangle((120, 120, 480, 480), 60, fill=color)
        im.save(folder / f"photos/{i}.png")
        products.append(dict(id=i, name=name, photo=f"photos/{i}.png", slot=slot, rights="own"))
    project = dict(title="Demo çekimi", budget_usd=5.0, talents=talents, products=products, looks=[
        dict(id="sehir", name="Şehir", products=["ceket", "canta"]),
        dict(id="davet", name="Davet", products=["elbise"], scene="an elegant evening venue")])
    (folder / "project.yaml").write_text(yaml.safe_dump(project, allow_unicode=True, sort_keys=False), encoding="utf-8")


class MockClient:
    """Stands in for BytePlus: pastes the products beside the person and answers yes to every check."""
    mock = True

    def image(self, model, prompt, width, height, references=(), watermark=True) -> ArkImage:
        person, *products = references
        im = person.resize((width, height))
        for i, p in enumerate(products):
            im.paste(p.resize((width // 4, width // 4)), (10, height - (i + 1) * (width // 4 + 10)))
        ImageDraw.Draw(im).text((20, 20), "MOCK - not generated", fill="#B00020", font_size=width // 24)
        return ArkImage(im, "mock", 0.0, 0.0, {})

    def ask(self, model, question, images=()) -> str:
        return json.dumps(dict(same_person=True, products_match=True, no_deformation=True, decent=True))
