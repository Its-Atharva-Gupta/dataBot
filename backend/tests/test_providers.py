"""The DeepSeek client sends the thinking setting the right way, and never retries on its own."""

from types import SimpleNamespace

import pytest

from app.ai.providers import AIError, OpenAICompatible, planner_model, summary_model
from app.config import Settings


def client_with(thinking, reply='{"ok": true}', finish="stop"):
    m = OpenAICompatible("key", "https://example.invalid", "deepseek-flash", "DeepSeek Flash", thinking=thinking)
    sent = {}

    def create(**kw):
        sent.update(kw)
        msg = SimpleNamespace(content=reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason=finish)])

    m._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return m, sent


@pytest.mark.parametrize("thinking, expected", [
    ("off", {"extra_body": {"thinking": {"type": "disabled"}}}),
    ("low", {"reasoning_effort": "low"}),
    (None, {}),
])
def test_thinking_setting_is_sent(thinking, expected):
    m, sent = client_with(thinking)
    assert m.complete_json("s", "u", timeout=3) == {"ok": True}
    for key in ("extra_body", "reasoning_effort"):
        assert sent.get(key) == expected.get(key)


def test_cut_off_reply_is_an_error():
    m, _ = client_with("low", reply='{"ok": tr', finish="length")
    with pytest.raises(AIError, match="cut off"):
        m.complete_json("s", "u", timeout=3)


def test_settings_choose_thinking_per_job_and_no_sdk_retries():
    s = Settings(_env_file=None, deepseek_api_key="k")
    planner, summary = planner_model(s), summary_model(s)
    assert planner._thinking == {"reasoning_effort": "low"}
    assert summary._thinking == {"extra_body": {"thinking": {"type": "disabled"}}}
    assert planner._client.max_retries == 0
    other = planner_model(Settings(_env_file=None, planner_provider="openai_compatible",
                                   openai_compatible_api_key="k", openai_compatible_base_url="https://example.invalid"))
    assert other._thinking == {}  # other APIs may reject DeepSeek's parameters
