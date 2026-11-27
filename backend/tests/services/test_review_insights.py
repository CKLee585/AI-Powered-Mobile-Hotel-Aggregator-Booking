from types import SimpleNamespace

from app.services import review_insights as service


def test_mixed_review_preserves_source_and_excludes_neutral(monkeypatch):
    def predict(texts, **kwargs):
        assert texts == ["Spotless", "noisy.", "Reception opens at seven."]
        return [{"label": label} for label in ("cleanliness/positive", "noise/negative", "service/neutral")]
    monkeypatch.setattr(service, "classifier", lambda _: predict)
    row = SimpleNamespace(original_language_code="en", original_text="Spotless but noisy. Reception opens at seven.",
                          id="review-1", author=SimpleNamespace(display_name="Lee"))
    groups = service.analyse([row], None)["groups"]
    assert [(g["aspect"], g["polarity"], g["evidence"][0]["quote"]) for g in groups] == [
        ("cleanliness", "positive", "Spotless"), ("noise", "negative", "noisy.")]
    assert all(g["evidence"][0]["review_id"] == row.id for g in groups)


def test_no_reviews():
    assert service.analyse([], None) == {"status": "empty", "groups": []}
