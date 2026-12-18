"""LLM access for the AI analyst brief.

Providers are tried in order, and each provider's models in order:

1. Groq (``GROQ_API_KEY``): OpenAI-compatible API with a free tier.
   Models from ``NEXUS_GROQ_MODELS`` or ``DEFAULT_GROQ_MODELS``.
2. Hugging Face Inference Providers (``HF_TOKEN``), with automatic provider routing.
   Models from ``NEXUS_LLM_MODELS`` or ``DEFAULT_HF_MODELS``.

A provider is used only when its key is set. A rejected key, exhausted credits or a
rate limit moves on to the next provider; an unavailable model moves on to the next model.
"""

import logging
import os
import re
import time

import requests

log = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Groq's Llama 3.x models are enterprise-only since Aug 2026; gpt-oss is on the free/developer plans.
DEFAULT_GROQ_MODELS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
)

DEFAULT_HF_MODELS = (
    "meta-llama/Llama-3.1-8B-Instruct",
    "meta-llama/Llama-3.3-70B-Instruct",
    "Qwen/Qwen2.5-72B-Instruct",
    "openai/gpt-oss-120b",
)

SYSTEM_PROMPT = (
    "You are an equity research analyst. Always reply with the single JSON object the user asks for, "
    "with every field filled in. If the data provided is sparse, complete the analysis from your own "
    "knowledge of the company and use reasonable estimates. Never reply with an error or a refusal object."
)

PROVIDER_NAMES = {"groq": "Groq", "hf": "Hugging Face"}

# Problems with the account rather than the model: skip the rest of this provider's models.
ACCOUNT_ERRORS = ("auth", "credits", "rate_limited")


class LLMUnavailable(Exception):
    """Every configured provider and model failed. ``str()`` is a user-facing message."""


def _env_list(env, name, default):
    raw = env.get(name, "")
    items = tuple(m.strip() for m in raw.split(",") if m.strip())
    return items or default


def configured_providers(env=None):
    """[(provider_id, api_key, models)] for every provider whose key is set, in priority order."""
    env = os.environ if env is None else env
    out = []
    if env.get("GROQ_API_KEY", "").strip():
        out.append(("groq", env["GROQ_API_KEY"].strip(), _env_list(env, "NEXUS_GROQ_MODELS", DEFAULT_GROQ_MODELS)))
    if env.get("HF_TOKEN", "").strip():
        out.append(("hf", env["HF_TOKEN"].strip(), _env_list(env, "NEXUS_LLM_MODELS", DEFAULT_HF_MODELS)))
    return out


class ProviderHTTPError(Exception):
    def __init__(self, status_code, body):
        super().__init__(f"HTTP {status_code}: {body}")
        self.response = type("Resp", (), {"status_code": status_code})()


def groq_chat(api_key, model, prompt, max_tokens=2500, timeout=90):
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_completion_tokens": max_tokens,
        # JSON mode: the reply is guaranteed to be a single JSON object.
        "response_format": {"type": "json_object"},
    }
    if model.startswith("openai/gpt-oss"):
        # Reasoning tokens count against max_completion_tokens: keep them short and leave room for the JSON.
        payload["reasoning_effort"] = "low"
        payload["max_completion_tokens"] = max_tokens + 4000
    r = requests.post(GROQ_URL, json=payload, timeout=timeout,
                      headers={"Authorization": f"Bearer {api_key}"})
    if r.status_code != 200:
        raise ProviderHTTPError(r.status_code, r.text[:500])
    return r.json()["choices"][0]["message"].get("content") or ""


def hf_chat(api_key, model, prompt, max_tokens=2500):
    from huggingface_hub import InferenceClient
    # provider="auto" routes to whichever provider currently serves the model.
    cl = InferenceClient(provider="auto", api_key=api_key)
    r = cl.chat.completions.create(model=model, messages=[{"role": "system", "content": SYSTEM_PROMPT},
                                                          {"role": "user", "content": prompt}],
                                   max_tokens=max_tokens, temperature=0.1)
    return r.choices[0].message.content or ""


CHAT_FUNCS = {"groq": groq_chat, "hf": hf_chat}


def classify_llm_error(exc):
    msg = str(exc).lower()
    code = getattr(getattr(exc, "response", None), "status_code", None)
    if code in (401, 403) or "invalid credentials" in msg or "invalid username or password" in msg \
            or "unauthorized" in msg or "invalid api key" in msg or "invalid_api_key" in msg:
        return "auth"
    if code == 402 or "exceeded your monthly included credits" in msg or "payment required" in msg \
            or "insufficient credits" in msg:
        return "credits"
    if code == 429 or "rate limit" in msg or "rate_limit" in msg:
        return "rate_limited"
    if code in (400, 404, 422) and ("not supported" in msg or "not found" in msg or "does not exist" in msg
                                    or "decommissioned" in msg) \
            or any(t in msg for t in ("not supported by provider", "is not supported", "no inference provider",
                                      "model not found", "model_not_found", "does not exist", "not available",
                                      "model_decommissioned", "has been decommissioned")):
        return "unavailable"
    return "transient"


_ACCOUNT_HELP = {
    ("groq", "auth"): "the Groq API key was rejected (check GROQ_API_KEY)",
    ("groq", "credits"): "the Groq account is out of credits",
    ("groq", "rate_limited"): "Groq's rate limit was hit (try again in a minute)",
    ("hf", "auth"): "the Hugging Face token was rejected (check HF_TOKEN; it needs the "
                    "'Make calls to Inference Providers' permission)",
    ("hf", "credits"): "the Hugging Face account has used up its monthly Inference Providers credits",
    ("hf", "rate_limited"): "Hugging Face's rate limit was hit (try again in a minute)",
}


def generate(prompt, validate, progress=None, env=None, chat_funcs=None, sleep=time.sleep, tries=2):
    """Return ``(validate(reply), provider_id, model)`` from the first provider and model that works.

    ``validate`` parses the raw reply and raises on a bad one (which counts as a failed attempt).
    ``progress(text)`` is called before each attempt. Raises ``LLMUnavailable`` when all fail.
    """
    providers = configured_providers(env)
    if not providers:
        raise LLMUnavailable("AI analysis needs an LLM key: add GROQ_API_KEY (free at console.groq.com/keys) "
                             "or HF_TOKEN to the app's secrets.")
    chat_funcs = chat_funcs or CHAT_FUNCS
    problems = []
    for pid, key, models in providers:
        pname = PROVIDER_NAMES[pid]
        model_errors = []
        account_problem = None
        for model in models:
            short = model.split("/")[-1]
            for attempt in range(tries):
                if progress:
                    progress(f"Synthesizing with {short} via {pname}" + (" (retry)" if attempt else "") + "...")
                try:
                    raw = chat_funcs[pid](key, model, prompt)
                    try:
                        return validate(raw), pid, model
                    except Exception as e:  # noqa: BLE001
                        log.warning("LLM %s/%s reply failed validation: %r", pid, model, raw[:500])
                        snippet = " ".join(raw.split())[:80] or "(empty reply)"
                        raise ValueError(f"{str(e)[:80]} [reply: {snippet}]") from e
                except Exception as e:  # noqa: BLE001 - every failure is classified and reported
                    kind = classify_llm_error(e)
                    log.warning("LLM %s/%s attempt %d failed (%s): %s", pid, model, attempt + 1, kind, str(e)[:300])
                    if kind in ACCOUNT_ERRORS:
                        account_problem = kind
                        break
                    model_errors.append(f"{short}: {str(e)[:120]}")
                    if kind == "unavailable":
                        break
                    if attempt + 1 < tries:
                        sleep(2)
            if account_problem:
                break
        if account_problem:
            problems.append(_ACCOUNT_HELP[(pid, account_problem)])
        else:
            problems.append(f"{pname} failed with every model ({' | '.join(model_errors[-3:])})")
    raise LLMUnavailable("AI analysis failed: " + "; ".join(problems) + ".")


def strip_reply(raw):
    """Remove reasoning blocks and code fences, and return the JSON object text in an LLM reply."""
    raw = re.sub(r"<think>.*?</think>", "", raw.strip(), flags=re.DOTALL)
    raw = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    raw = re.sub(r"\s*```$", "", raw)
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        raise ValueError("No valid JSON block detected from LLM.")
    return m.group()
