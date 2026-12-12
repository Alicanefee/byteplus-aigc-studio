"""Reads and validates project.yaml. A person without valid consent stops the whole project."""
from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, model_validator

from aigc.config import load_yaml

REQUIRED_SCOPE = {"ai_lookbook", "byteplus_processing"}
MODEL = "dola-seedream-5-0-pro-260628"
# One price list for the whole repo: configs/byteplus.yaml (list prices, with the date they were read)
PRICES = load_yaml("configs/byteplus.yaml")
VISION_MODEL = "seed-2-0-pro-260328"
Id = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,40}$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Consent(Strict):
    document: str
    signed_on: date
    expires_on: date
    adult: Literal[True]
    scope: list[str]


class Talent(Strict):
    id: str = Id
    name: str
    photo: str
    # head area in the photo as shares of width and height: left, top, right, bottom
    face_box: tuple[float, float, float, float] | None = None
    consent: Consent


class Product(Strict):
    id: str = Id
    name: str
    photo: str
    slot: Literal["top", "bottom", "dress", "outerwear", "shoes", "bag", "headwear", "eyewear", "jewellery"]
    rights: Literal["own", "client", "licensed"]


class Look(Strict):
    id: str = Id
    name: str
    products: list[str] = Field(min_length=1, max_length=6)
    scene: str = ""


class Project(Strict):
    title: str
    budget_usd: float = Field(gt=0)
    # first choice; if the account cannot use it, the next model in configs/byteplus.yaml fallbacks.edit is tried
    model: Literal["dola-seedream-5-0-pro-260628", "dola-seedream-5-5-261028", "seedream-4-5-251128"] = MODEL
    options_per_look: int = Field(default=1, ge=1, le=4)
    talents: list[Talent] = Field(min_length=1)
    products: list[Product] = Field(min_length=1)
    looks: list[Look] = Field(min_length=1)

    @model_validator(mode="after")
    def references_exist(self):
        for kind in ("talents", "products", "looks"):
            ids = [x.id for x in getattr(self, kind)]
            if len(ids) != len(set(ids)):
                raise ValueError(f"two {kind} share an id")
        slots = {p.id: p.slot for p in self.products}
        for look in self.looks:
            missing = [p for p in look.products if p not in slots]
            if missing:
                raise ValueError(f"look '{look.id}' uses unknown products {missing}")
            used = [slots[p] for p in look.products]
            if len(used) != len(set(used)):
                raise ValueError(f"look '{look.id}' has two products in the same slot")
            if "dress" in used and {"top", "bottom"} & set(used):
                raise ValueError(f"look '{look.id}' mixes a dress with a top or bottom")
        return self


class ProjectError(RuntimeError):
    pass


def consent_problems(t: Talent, today: date | None = None) -> list[str]:
    c, today = t.consent, today or date.today()
    out = []
    if c.signed_on > today:
        out.append("consent is dated in the future")
    if c.expires_on < today:
        out.append(f"consent expired on {c.expires_on}")
    missing = REQUIRED_SCOPE - set(c.scope)
    if missing:
        out.append(f"consent does not cover {sorted(missing)}")
    return out


class Workspace:
    """One project folder: project.yaml plus the photos and consent documents it names."""

    def __init__(self, folder: str | Path):
        self.root = Path(folder).resolve()
        try:
            data = yaml.safe_load((self.root / "project.yaml").read_text(encoding="utf-8"))
            self.project = Project.model_validate(data)
        except FileNotFoundError:
            raise ProjectError(f"no project.yaml in {self.root}") from None
        except ValueError as exc:
            raise ProjectError(f"project.yaml: {exc}") from None

    def path(self, name: str) -> Path:
        p = (self.root / name).resolve()
        if not p.is_relative_to(self.root):
            raise ProjectError(f"'{name}' is outside the project folder")
        return p

    def validate(self, today: date | None = None, skip_talents: set[str] = frozenset()) -> None:
        problems = []
        for t in self.project.talents:
            if t.id in skip_talents:
                continue
            problems += [f"{t.id}: {p}" for p in consent_problems(t, today)]
            doc = self.path(t.consent.document)
            if not doc.is_file() or doc.stat().st_size == 0:
                problems.append(f"{t.id}: consent document '{t.consent.document}' is missing or empty")
        for x in [t for t in self.project.talents if t.id not in skip_talents] + self.project.products:
            try:
                with Image.open(self.path(x.photo)) as im:
                    im.verify()
            except (OSError, SyntaxError):
                problems.append(f"{x.id}: photo '{x.photo}' is missing or unreadable")
        if problems:
            raise ProjectError("Project is not ready:\n- " + "\n- ".join(problems))

    def load(self, name: str) -> Image.Image:
        with Image.open(self.path(name)) as im:
            return ImageOps.exif_transpose(im).convert("RGB")

    def variants(self, skip_talents: set[str] = frozenset()) -> list["Variant"]:
        products = {p.id: p for p in self.project.products}
        return [Variant(self, t, look, [products[p] for p in look.products], n)
                for t in self.project.talents if t.id not in skip_talents
                for look in self.project.looks for n in range(1, self.project.options_per_look + 1)]


class Variant:
    """One picture to make: a person, a look, and an option number."""

    def __init__(self, ws: Workspace, talent: Talent, look: Look, products: list[Product], n: int):
        self.ws, self.talent, self.look, self.products, self.n = ws, talent, look, products, n

    @property
    def prompt(self) -> str:
        items = " ".join(f"Image {i} is the {p.slot}: {p.name}." for i, p in enumerate(self.products, 2))
        background = (f"Change only the background to: {self.look.scene}." if self.look.scene
                      else "Keep the background unchanged.")
        return (f"Image 1 is the person. {items} Edit image 1 so that the person wears exactly these items, "
                "replacing only the matching clothing or accessories. Keep unchanged: the person's identity, face, "
                "facial features, expression, skin tone, hair, body shape, pose, hands and camera angle. "
                f"{background} Keep each item's colour, pattern, cut and details as in its own image. "
                "Fully clothed, photorealistic, natural fabric folds, no added text.")

    @property
    def size(self) -> tuple[int, int]:
        """The photo's own shape, at about 1.5 million pixels, so a face box stays in the same place."""
        with Image.open(self.ws.path(self.talent.photo)) as im:
            w, h = ImageOps.exif_transpose(im).size
        ratio = min(max(w / h, 0.4), 2.5)
        height = (1_500_000 / ratio) ** 0.5
        return round(height * ratio / 16) * 16, round(height / 16) * 16

    @property
    def id(self) -> str:
        """Changes when a photo, the prompt or the model changes, so old pictures are never reused by mistake."""
        h = hashlib.sha256()
        for part in [self.prompt, self.ws.project.model, str(self.n), str(self.size)]:
            h.update(part.encode() + b"\0")
        for x in [self.talent, *self.products]:
            h.update(hashlib.sha256(self.ws.path(x.photo).read_bytes()).digest())
        return h.hexdigest()[:16]
