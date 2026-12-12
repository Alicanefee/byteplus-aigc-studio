"""The all-BytePlus checker, against a fake client: what it asks, and that bad answers fail closed."""
import json

import pytest
from PIL import Image

from aigc import vlm_qa
from aigc.ark_inspector import ArkInspector
from aigc.config import brand_rules

GOOD = dict(product_visible=True, logo_area_clear=True, no_unwanted_text=True, no_deformation=True,
            style_match=True, caption_tr="fincan", caption_en="cup", tags=["cup", "coffee", "table"])


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def ask(self, model, question, images=(), thinking=None):
        self.calls.append((question, len(images), thinking))
        answer = self.answers.pop(0)
        return answer if isinstance(answer, str) else json.dumps(answer)


def inspector(*answers, **kw):
    return ArkInspector(client=FakeClient(*answers), model="seed-test", fallbacks=kw.pop("fallbacks", []), **kw)


def picture(colour="#6B3E26"):
    return Image.new("RGB", (64, 64), colour)


def test_prompt_match_and_safety_take_one_call():
    i = inspector({"prompt_match": 0.85, "unsafe": False})
    im = picture()
    assert i.clip_score(im, "cup on a table") == 0.85
    assert i.nsfw_score(im) == 0.0
    assert len(i.client.calls) == 1 and "cup on a table" in i.client.calls[0][0]


def test_safety_is_asked_when_there_was_no_match_call():
    i = inspector({"unsafe": True})
    assert i.nsfw_score(picture()) == 1.0
    assert len(i.client.calls) == 1


@pytest.mark.parametrize("answer", [{"prompt_match": 1.4, "unsafe": False}, {"prompt_match": "high", "unsafe": False},
                                    {"prompt_match": True, "unsafe": False}, {"prompt_match": 0.9}, "no json"])
def test_odd_answers_raise(answer):
    with pytest.raises(ValueError):
        inspector(answer).clip_score(picture(), "cup")


def test_judge_needs_all_three_the_same():
    same = {"same_shape": True, "same_colour": True, "same_handle": True, "score": 5}
    assert inspector(same).judge(picture(), picture())["same_product"] is True
    assert inspector({**same, "same_handle": "yes"}).judge(picture(), picture())["same_product"] is False


def test_reference_similarity_takes_the_worst_photo(tmp_path):
    refs = []
    for n in range(4):
        refs.append(tmp_path / f"ref{n}.png")
        picture().save(refs[-1])
    same = {"same_shape": True, "same_colour": True, "same_handle": True, "score": 5}
    i = inspector(same, {**same, "score": 4}, same)
    assert i.reference_similarity(picture(), refs) == 0.8
    assert len(i.client.calls) == 3 and i.client.calls[0][1] == 2  # at most 3 photos, two images per call
    # a high score with a different handle still cannot pass the 0.8 threshold
    assert inspector({**same, "same_handle": False}).reference_similarity(picture(), refs[:1]) == 0.6


def test_thinking_switch_reaches_the_client():
    i = inspector({"prompt_match": 0.7, "unsafe": False}, thinking=False)
    i.clip_score(picture(), "cup")
    assert i.client.calls[0][2] is False


def test_gate_end_to_end_with_seed_answers(tmp_path):
    rules = brand_rules()
    path = tmp_path / "a.png"
    picture().save(path)
    ok = vlm_qa.evaluate(path, "cup", rules, inspector(GOOD, {"prompt_match": 0.9, "unsafe": False}))
    assert ok.decision == "accept" and ok.clip_score == 0.9 and ok.nsfw_score == 0.0
    unsafe = vlm_qa.evaluate(path, "cup", rules, inspector(GOOD, {"prompt_match": 0.9, "unsafe": True}))
    assert unsafe.decision == "reject" and "nsfw" in unsafe.reasons
    weak = vlm_qa.evaluate(path, "cup", rules, inspector(GOOD, {"prompt_match": 0.3, "unsafe": False}))
    assert "clip_score" in weak.reasons
    broken = vlm_qa.evaluate(path, "cup", rules, inspector(GOOD, "the picture looks fine"))
    assert broken.decision == "reject" and broken.reasons[0].startswith("check_error")


def test_a_paused_checker_moves_to_the_next_model():
    from aigc.byteplus import ArkError

    class Paused(FakeClient):
        def ask(self, model, question, images=(), thinking=None):
            if model == "seed-test":
                raise ArkError("SetLimitExceeded", "paused", 429)
            self.calls.append(model)
            return json.dumps({"prompt_match": 0.8, "unsafe": False})

    i = ArkInspector(client=Paused(), model="seed-test", fallbacks=["seed-other"])
    assert i.clip_score(picture(), "cup") == 0.8 and i.name == "byteplus:seed-other"
    assert i.skipped == {"seed-test": "SetLimitExceeded"}
    i.clip_score(picture(), "cup")
    assert i.client.calls == ["seed-other", "seed-other"]  # the paused one is not asked again


def test_when_every_checker_is_paused_the_gate_fails_closed(tmp_path):
    from aigc.byteplus import ArkError

    class AllPaused(FakeClient):
        def ask(self, *a, **k):
            raise ArkError("SetLimitExceeded", "paused", 429)

    path = tmp_path / "a.png"
    picture().save(path)
    report = vlm_qa.evaluate(path, "cup", brand_rules(), ArkInspector(client=AllPaused(), model="x", fallbacks=["y"]))
    assert report.decision == "reject" and "SetLimitExceeded" in report.reasons[0]
