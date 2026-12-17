"""Offline tests for pilot infrastructure (auth, stores, ledger)."""

import base64
import os
import sys
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pilot.auth import check_code, hash_code, new_code  # noqa: E402
from pilot.ledger import load_ledger, record_forecasts, score, summarize  # noqa: E402
from pilot.store import GitHubStore, LocalStore, append_jsonl, make_store, read_jsonl  # noqa: E402


def test_access_codes():
    code = new_code()
    assert len(code) == 14 and code.count("-") == 2
    users = {"mom": hash_code(code), "dad": hash_code(new_code())}
    assert check_code(code, users) == "mom"
    assert check_code("  " + code.upper() + " ", users) == "mom"   # forgiving about case/space
    assert check_code("wrong-code-1234", users) is None
    assert check_code("", users) is None


def test_local_store_roundtrip(tmp_path):
    st = LocalStore(str(tmp_path))
    append_jsonl(st, "a/b.jsonl", [{"x": 1}, {"x": 2}])
    append_jsonl(st, "a/b.jsonl", [{"x": 3}])
    assert [r["x"] for r in read_jsonl(st, "a/b.jsonl")] == [1, 2, 3]
    assert st.list_dir("a") == ["b.jsonl"]
    assert st.read_text("missing.txt") is None


def test_make_store_defaults_to_local(monkeypatch, tmp_path):
    monkeypatch.delenv("NEXUS_DATA_REPO", raising=False)
    monkeypatch.delenv("NEXUS_DATA_TOKEN", raising=False)
    assert make_store(default_root=str(tmp_path)).kind == "local"
    assert make_store({"repo": "o/r", "token": "t"}).kind == "github"


def _rec(asset, h, as_of, last, q10, q90, p_up=0.6):
    return {"id": f"{asset}|{h}|{as_of}", "asset": asset, "name": asset.title(), "horizon": h, "as_of": as_of,
            "created_at": f"{as_of}T22:30:00+00:00", "last_price": last, "p_up": p_up,
            "q05": q10 - 1, "q10": q10, "q25": last - 1, "q50": last, "q75": last + 1, "q90": q90, "q95": q90 + 1}


def test_ledger_dedupe_and_scoring(tmp_path):
    st = LocalStore(str(tmp_path))
    recs = [_rec("gold", 1, "2026-01-05", 100, 95, 105), _rec("gold", 1, "2026-01-06", 102, 97, 107)]
    assert record_forecasts(st, recs) == 2
    assert record_forecasts(st, recs) == 0                  # re-running the job adds nothing
    later = dict(recs[0], created_at="2026-01-09T00:00:00+00:00", q50=999)
    record_forecasts(st, [later], existing=[])              # force a duplicate line on disk
    ledger = load_ledger(st)
    assert len(ledger) == 2 and ledger[0]["q50"] == 100     # the earlier (pre-outcome) record wins

    hist = pd.Series([100.0, 102.0, 110.0], index=pd.to_datetime(["2026-01-05", "2026-01-06", "2026-01-07"]))
    scored = score(ledger, {"gold": hist})
    assert list(scored["realised"]) == [102.0, 110.0]
    s = summarize(scored)[0]
    assert s["n"] == 2
    assert s["cov80"] == 0.5          # 102 inside [95,105]; 110 outside [97,107]
    assert s["hit"] == 1.0            # p_up 0.6 and both went up


def test_unmatured_forecasts_are_pending():
    hist = pd.Series([100.0], index=pd.to_datetime(["2026-01-05"]))
    scored = score([_rec("gold", 5, "2026-01-05", 100, 95, 105)], {"gold": hist})
    assert scored["realised"].isna().all()
    assert summarize(scored) == []


class _FakeGitHub:
    """Minimal in-memory GitHub contents API with sha-based concurrency."""

    def __init__(self):
        self.files, self.n, self.conflict_once = {}, 0, False

    def get(self, url, params=None, timeout=None, headers=None):
        path = url.split("/contents/", 1)[1]
        if path in self.files:
            text, sha = self.files[path]
            return SimpleNamespace(status_code=200, json=lambda: {
                "encoding": "base64", "content": base64.b64encode(text.encode()).decode(), "sha": sha}, text=text)
        listing = [{"name": p.split("/")[-1]} for p in self.files if p.startswith(path + "/")]
        if listing:
            return SimpleNamespace(status_code=200, json=lambda: listing, text="")
        return SimpleNamespace(status_code=404, json=lambda: {}, text="")

    def put(self, url, json=None, timeout=None):
        path = url.split("/contents/", 1)[1]
        if self.conflict_once:
            self.conflict_once = False
            self.files[path] = (self.files.get(path, ("", None))[0] + '{"other": 1}\n', f"sha{self.n}")
            self.n += 1
            return SimpleNamespace(status_code=409)
        current = self.files.get(path, (None, None))[1]
        if json.get("sha") != current:
            return SimpleNamespace(status_code=409)
        self.n += 1
        self.files[path] = (base64.b64decode(json["content"]).decode(), f"sha{self.n}")
        return SimpleNamespace(status_code=201)


def test_github_store_append_with_conflict_retry():
    store = GitHubStore("owner/private", "token")
    fake = _FakeGitHub()
    store.session = fake
    append_jsonl(store, "feedback/2026-01.jsonl", [{"a": 1}])
    fake.conflict_once = True                               # someone else writes concurrently
    append_jsonl(store, "feedback/2026-01.jsonl", [{"a": 2}])
    rows = read_jsonl(store, "feedback/2026-01.jsonl")
    assert rows == [{"a": 1}, {"other": 1}, {"a": 2}]       # nothing lost
    assert store.list_dir("feedback") == ["2026-01.jsonl"]


def test_github_store_requires_credentials():
    with pytest.raises(Exception):
        GitHubStore("", "")
