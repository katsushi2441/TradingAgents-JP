import pytest

from tradingagents_jp.llm import LLMError, extract_json_object


def test_extract_json_after_reasoning() -> None:
    assert extract_json_object('<reasoning>確認</reasoning>{"score": 0.4}') == {
        "score": 0.4
    }


def test_extract_json_rejects_plain_text() -> None:
    with pytest.raises(LLMError, match="JSON"):
        extract_json_object("判断できません")

