"""Offline tests for LLM provider selection, fallback and error handling."""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import llm  # noqa: E402

GOOD = json.dumps({"ok": True})


def validate(raw):
    return json.loads(llm.strip_reply(raw))


def http_error(code, body):
    return llm.ProviderHTTPError(code, body)


def run(env, groq=None, hf=None, **kw):
    calls = []

    def make(pid, behaviour):
        def f(key, model, prompt):
            calls.append((pid, model))
            out = behaviour(model) if callable(behaviour) else behaviour
            if isinstance(out, Exception):
                raise out
            return out
        return f

    funcs = {"groq": make("groq", groq), "hf": make("hf", hf)}
    return llm.generate("p", validate, env=env, chat_funcs=funcs, sleep=lambda s: None, **kw), calls


def test_no_keys_explains_what_to_add():
    with pytest.raises(llm.LLMUnavailable, match="GROQ_API_KEY"):
        llm.generate("p", validate, env={})


def test_groq_is_tried_first():
    (out, pid, model), calls = run({"GROQ_API_KEY": "g", "HF_TOKEN": "h"}, groq=GOOD, hf=GOOD)
    assert out == {"ok": True} and pid == "groq" and model == "openai/gpt-oss-120b"
    assert calls == [("groq", "openai/gpt-oss-120b")]


def test_falls_back_to_hf_when_groq_rate_limited():
    (_, pid, model), calls = run({"GROQ_API_KEY": "g", "HF_TOKEN": "h"},
                                 groq=http_error(429, "rate_limit_exceeded"), hf=GOOD)
    assert pid == "hf" and model == "meta-llama/Llama-3.1-8B-Instruct"
    assert calls[0] == ("groq", "openai/gpt-oss-120b") and len(calls) == 2


def test_decommissioned_model_moves_to_next_model():
    def groq(model):
        if model == "openai/gpt-oss-120b":
            return http_error(400, '{"error":{"code":"model_decommissioned"}}')
        return "```json\n" + GOOD + "\n```"
    (_, pid, model), calls = run({"GROQ_API_KEY": "g"}, groq=groq)
    assert (pid, model) == ("groq", "openai/gpt-oss-20b")
    assert len(calls) == 2  # no retry of the decommissioned model


def test_hf_novita_error_moves_to_next_model():
    def hf(model):
        if model == "meta-llama/Llama-3.1-8B-Instruct":
            return Exception("Bad request: The requested model is not supported by provider 'novita'.")
        return GOOD
    (_, pid, model), _ = run({"HF_TOKEN": "h"}, hf=hf)
    assert model == "meta-llama/Llama-3.3-70B-Instruct"


def test_bad_json_is_retried_then_next_model():
    replies = iter(["not json", "still not json", GOOD])
    (_, _, model), calls = run({"GROQ_API_KEY": "g"}, groq=lambda m: next(replies))
    assert model == "openai/gpt-oss-20b" and len(calls) == 3


def test_all_fail_reports_each_provider():
    with pytest.raises(llm.LLMUnavailable) as e:
        run({"GROQ_API_KEY": "g", "HF_TOKEN": "h"},
            groq=http_error(401, "invalid_api_key"),
            hf=Exception("402 Payment Required: You have exceeded your monthly included credits"))
    msg = str(e.value)
    assert "Groq API key was rejected" in msg and "monthly Inference Providers credits" in msg


def test_model_overrides():
    env = {"GROQ_API_KEY": "g", "NEXUS_GROQ_MODELS": "a/b, c/d", "HF_TOKEN": "h", "NEXUS_LLM_MODELS": "x/y"}
    assert llm.configured_providers(env) == [("groq", "g", ("a/b", "c/d")), ("hf", "h", ("x/y",))]


def test_strip_reply_handles_think_blocks():
    assert json.loads(llm.strip_reply("<think>{no}</think>\n" + GOOD)) == {"ok": True}
