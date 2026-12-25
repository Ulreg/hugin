import pytest

from hugin.reviews import SkillReviewStore


def test_review_store_defaults_to_review(tmp_path):
    store = SkillReviewStore(tmp_path / "review.json")
    assert store.status("example") == "review"
    assert not store.is_approved("example")


def test_review_store_approves_and_persists(tmp_path):
    path = tmp_path / "review.json"
    store = SkillReviewStore(path)
    store.set_status("example", "approved", approved_by="operator", reason="tested")
    assert store.is_approved("example")
    assert SkillReviewStore(path).status("example") == "approved"


def test_review_store_rejects_invalid_status(tmp_path):
    store = SkillReviewStore(tmp_path / "review.json")
    with pytest.raises(ValueError, match="invalid review status"):
        store.set_status("example", "unknown")
