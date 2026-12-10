import requests

import summarizer


class FakeResponse:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


def fake_post(body, status=200):
    def _post(*args, **kwargs):
        return FakeResponse(body, status)
    return _post


EMPTY = {"key_points": [], "decisions": [], "action_items": [], "questions": []}


def test_extract_json_plain_fenced_and_embedded():
    assert summarizer._extract_json('{"a": 1}') == {"a": 1}
    assert summarizer._extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert summarizer._extract_json('Sure! Here you go: {"a": 1} hope that helps') == {"a": 1}
    assert summarizer._extract_json("no json here") == {}


def test_summarize_normalizes_model_output(monkeypatch):
    content = (
        '{"key_points": ["  Ship by Friday ", "", "line one\\nline two"],'
        ' "decisions": "not a list",'
        ' "action_items": [{"task": "Write report", "owner": null, "deadline": "Mon"},'
        '                  "Book room", {"task": "  "}, 42],'
        ' "questions": ["Who presents?"]}'
    )
    monkeypatch.setattr(summarizer.requests, "post", fake_post({"message": {"content": content}}))
    out = summarizer.summarize("text", EMPTY)
    assert out["key_points"] == ["Ship by Friday", "line one line two"]
    assert out["decisions"] == []
    assert out["action_items"] == [
        {"task": "Write report", "owner": "", "deadline": "Mon"},
        {"task": "Book room", "owner": "", "deadline": ""},
    ]
    assert out["questions"] == ["Who presents?"]


def test_summarize_returns_empty_on_http_error(monkeypatch):
    monkeypatch.setattr(summarizer.requests, "post", fake_post({}, status=500))
    assert summarizer.summarize("text", EMPTY) == EMPTY


def test_summarize_survives_unexpected_response_shapes(monkeypatch):
    for body in ({"message": None}, {"error": "model not found"}, [], {"message": {"content": None}}):
        monkeypatch.setattr(summarizer.requests, "post", fake_post(body))
        assert summarizer.summarize("text", EMPTY) == EMPTY


def test_summarize_survives_non_json_body(monkeypatch):
    err = requests.exceptions.JSONDecodeError("bad", "doc", 0)
    monkeypatch.setattr(summarizer.requests, "post", fake_post(err))
    assert summarizer.summarize("text", EMPTY) == EMPTY


def test_prompt_includes_already_captured_items(monkeypatch):
    seen = {}

    def _post(url, json, timeout):
        seen["user"] = json["messages"][1]["content"]
        return FakeResponse({"message": {"content": "{}"}})

    monkeypatch.setattr(summarizer.requests, "post", _post)
    existing = dict(EMPTY, key_points=["Budget approved"],
                    action_items=[{"task": "Email Raj", "owner": "", "deadline": ""}])
    summarizer.summarize("new words", existing)
    assert "- Budget approved" in seen["user"]
    assert "Email Raj (owner: ?, deadline: ?)" in seen["user"]
    assert "new words" in seen["user"]
