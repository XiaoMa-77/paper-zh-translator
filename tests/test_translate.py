"""Translation responses from OpenAI-compatible reasoning models."""

import json

import pytest

from papertrans.translate import OpenAIProvider


@pytest.mark.parametrize(
    "prefix,suffix",
    [
        ("", ""),
        ("```json\n", "\n```"),
        ("<think>Preserve {M0, . . . , Mj} in the translation.</think>\n", ""),
    ],
)
def test_translate_reads_final_json_after_reasoning(monkeypatch, prefix, suffix):
    expected = {"b1": "记忆 token {M0, . . . , Mj} <think>原文标签</think>"}
    answer = json.dumps(
        {"translations": [{"id": "b1", "zh": expected["b1"]}]}, ensure_ascii=False
    )
    provider = OpenAIProvider(api_key="test-key")
    monkeypatch.setattr(
        provider, "_post",
        lambda payload: {"choices": [{"message": {"content": prefix + answer + suffix}}]},
    )

    assert provider.translate([("b1", "Memory tokens")], {}) == expected


def test_translate_rejects_unfinished_reasoning(monkeypatch):
    provider = OpenAIProvider(api_key="test-key")
    content = '<think>Draft: {"translations":[{"id":"b1","zh":"未确认草稿"}]}'
    monkeypatch.setattr(
        provider, "_post",
        lambda payload: {"choices": [{"message": {"content": content}}]},
    )

    with pytest.raises(RuntimeError, match="思考"):
        provider.translate([("b1", "Memory tokens")], {})


def test_retry_only_unusable_translations(monkeypatch):
    from papertrans.model import Block, Doc
    from papertrans.translate import translate_doc

    provider = OpenAIProvider(api_key="test")
    doc = Doc("sample", blocks=[Block(k, 1, "body", k, 0, 0, 10, 10) for k in "abcd"])
    answers = iter([
        [{"id": "a", "zh": "甲"}, {"id": "b", "zh": None},
         {"id": "c", "zh": "  "}, {}, None, {"id": "d", "zh": ["wrong"]}],
        [{"id": "a", "zh": "错误"}, {"id": "b", "zh": "乙"},
         {"id": "c", "zh": "丙"}, {"id": "d", "zh": "丁"}],
    ])
    calls = []

    def post(payload):
        calls.append(payload["messages"][-1]["content"])
        content = json.dumps({"translations": next(answers)})
        return {"choices": [{"message": {"content": content}}]}

    monkeypatch.setattr(provider, "_post", post)
    assert translate_doc(doc, provider)["translated"] == 4
    assert [block.zh for block in doc.blocks] == ["甲", "乙", "丙", "丁"]
    assert len(calls) == 2
    assert '"id": "a"' not in calls[1]


def test_invalid_translations_container_is_retried(monkeypatch):
    provider = OpenAIProvider(api_key="test")
    monkeypatch.setattr(provider, "_post", lambda payload: {
        "choices": [{"message": {"content": '{"translations":null}'}}]
    })
    assert provider.translate([("a", "Example")], {}) == {}
