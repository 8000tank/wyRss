"""Unit tests for the OpenAI-compatible LLM client."""
from __future__ import annotations

import json

import responses

from src.clients.llm_client import LLMClient


@responses.activate
def test_chat_uses_configured_max_tokens() -> None:
    responses.post(
        "https://api.example.com/v1/chat/completions",
        json={
            "choices": [
                {
                    "message": {
                        "content": "ok",
                    },
                },
            ],
        },
        status=200,
    )
    client = LLMClient(
        api_key="test-key",
        base_url="https://api.example.com/v1",
        model="test-model",
        max_tokens=8192,
    )

    result = client.chat(system_prompt="system", user_prompt="user")

    assert result == "ok"
    body = json.loads(responses.calls[0].request.body)
    assert body["max_tokens"] == 8192


@responses.activate
def test_chat_merges_provider_extra_body() -> None:
    responses.post(
        "https://api.example.com/v1/chat/completions",
        json={
            "choices": [
                {
                    "message": {
                        "content": "{}",
                    },
                },
            ],
        },
        status=200,
    )
    client = LLMClient(
        api_key="test-key",
        base_url="https://api.example.com/v1",
        model="test-model",
        extra_body={"reasoning_split": True},
    )

    client.chat(system_prompt="system", user_prompt="user")

    body = json.loads(responses.calls[0].request.body)
    assert body["reasoning_split"] is True


@responses.activate
def test_retry_transient_error_once(monkeypatch) -> None:
    import requests

    waits = []
    monkeypatch.setattr("src.clients.llm_client.time.sleep", waits.append)
    url = "https://api.example.com/v1/chat/completions"
    client = LLMClient(api_key="test-key", base_url="https://api.example.com/v1", model="MiniMax-M4")
    for failure in ({"body": requests.ReadTimeout()}, {"status": 503}):
        responses.post(url, **failure)
        responses.post(url, json={"choices": [{"message": {"content": "成功"}}]})
        assert client.chat(system_prompt="编辑", user_prompt="评分") == "成功"
        assert responses.calls[-1].request.body == responses.calls[-2].request.body
    assert waits == [2, 2]


@responses.activate
def test_stop_on_repeated_timeout_or_auth_error(monkeypatch) -> None:
    import pytest
    import requests

    waits = []
    monkeypatch.setattr("src.clients.llm_client.time.sleep", waits.append)
    url = "https://api.example.com/v1/chat/completions"
    client = LLMClient(api_key="test-key", base_url="https://api.example.com/v1", model="MiniMax-M4")
    responses.post(url, body=requests.ReadTimeout())
    responses.post(url, body=requests.ReadTimeout())
    responses.post(url, status=401)
    with pytest.raises(requests.ReadTimeout):
        client.chat(system_prompt="编辑", user_prompt="评分")
    with pytest.raises(requests.HTTPError):
        client.chat(system_prompt="编辑", user_prompt="评分")
    assert len(responses.calls) == 3
    assert waits == [2]
