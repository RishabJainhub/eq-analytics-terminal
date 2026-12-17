"""Small persistence layer for pilot data (forecast ledger, feedback, usage).

Two backends:

* ``LocalStore``  - files under ``data/pilot/`` (development; ephemeral on
  Streamlit Cloud).
* ``GitHubStore`` - files in a **private** GitHub repository via the REST
  contents API. Survives app restarts and gives a timestamped, tamper-evident
  history (every write is a commit). Needs a fine-grained token with
  read/write access to that one repository.

Keep pilot data out of the public application repository: forecasts and
feedback written there would be public.
"""

import base64
import json
import logging
import os
import time
from typing import Dict, List, Optional

import requests

log = logging.getLogger("nexus.store")


class StoreError(RuntimeError):
    pass


class LocalStore:
    kind = "local"

    def __init__(self, root: str):
        self.root = root

    def describe(self) -> str:
        return f"local files (…/{os.path.basename(os.path.dirname(self.root))}/{os.path.basename(self.root)})"

    def _path(self, path: str) -> str:
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def read_text(self, path: str) -> Optional[str]:
        full = os.path.join(self.root, path)
        if not os.path.exists(full):
            return None
        with open(full, encoding="utf-8") as f:
            return f.read()

    def write_text(self, path: str, text: str, message: str = "") -> None:
        with open(self._path(path), "w", encoding="utf-8") as f:
            f.write(text)

    def append_lines(self, path: str, lines: List[str], message: str = "") -> None:
        with open(self._path(path), "a", encoding="utf-8") as f:
            for line in lines:
                f.write(line.rstrip("\n") + "\n")

    def list_dir(self, path: str) -> List[str]:
        full = os.path.join(self.root, path)
        return sorted(os.listdir(full)) if os.path.isdir(full) else []


class GitHubStore:
    kind = "github"
    API = "https://api.github.com"

    def __init__(self, repo: str, token: str, branch: str = "main", timeout: float = 20.0):
        if not repo or not token:
            raise StoreError("GitHub store needs both a repository and a token")
        self.repo, self.branch, self.timeout = repo, branch, timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    def describe(self) -> str:
        return f"private GitHub repo {self.repo}@{self.branch}"

    def _url(self, path: str) -> str:
        return f"{self.API}/repos/{self.repo}/contents/{path}"

    def _get(self, path: str):
        r = self.session.get(self._url(path), params={"ref": self.branch}, timeout=self.timeout)
        if r.status_code == 404:
            return None, None
        if r.status_code >= 400:
            raise StoreError(f"GitHub read {path}: HTTP {r.status_code} {r.text[:200]}")
        meta = r.json()
        if isinstance(meta, list):
            return meta, None
        if meta.get("encoding") == "base64" and meta.get("content"):
            text = base64.b64decode(meta["content"]).decode("utf-8")
        else:  # files over 1 MB: fetch raw
            raw = self.session.get(self._url(path), params={"ref": self.branch}, timeout=self.timeout,
                                   headers={"Accept": "application/vnd.github.raw"})
            raw.raise_for_status()
            text = raw.text
        return text, meta.get("sha")

    def _put(self, path: str, text: str, sha: Optional[str], message: str) -> int:
        body = {"message": message or f"update {path}", "branch": self.branch,
                "content": base64.b64encode(text.encode("utf-8")).decode("ascii")}
        if sha:
            body["sha"] = sha
        r = self.session.put(self._url(path), json=body, timeout=self.timeout)
        return r.status_code

    def read_text(self, path: str) -> Optional[str]:
        text, _ = self._get(path)
        return text if isinstance(text, str) else None

    def write_text(self, path: str, text: str, message: str = "") -> None:
        self._update(path, lambda _old: text, message)

    def append_lines(self, path: str, lines: List[str], message: str = "") -> None:
        add = "".join(line.rstrip("\n") + "\n" for line in lines)
        self._update(path, lambda old: (old or "") + add, message)

    def _update(self, path: str, fn, message: str) -> None:
        # Optimistic concurrency: retry when another writer changed the file (409/422).
        for attempt in range(5):
            old, sha = self._get(path)
            status = self._put(path, fn(old if isinstance(old, str) else None), sha, message)
            if status in (200, 201):
                return
            if status in (409, 422):
                time.sleep(0.5 * (attempt + 1))
                continue
            raise StoreError(f"GitHub write {path}: HTTP {status}")
        raise StoreError(f"GitHub write {path}: gave up after concurrent updates")

    def list_dir(self, path: str) -> List[str]:
        items, _ = self._get(path)
        return sorted(i["name"] for i in items) if isinstance(items, list) else []


def make_store(config: Optional[Dict] = None, default_root: str = "") -> object:
    """Build a store from a config mapping or environment variables.

    Config keys (e.g. Streamlit ``[storage]`` secrets): ``repo``, ``token``,
    ``branch``. Environment fallback: ``NEXUS_DATA_REPO``, ``NEXUS_DATA_TOKEN``,
    ``NEXUS_DATA_BRANCH``. Without a repository and token, a local store is used.
    """
    cfg = dict(config or {})
    repo = cfg.get("repo") or os.environ.get("NEXUS_DATA_REPO", "")
    token = cfg.get("token") or os.environ.get("NEXUS_DATA_TOKEN", "")
    branch = cfg.get("branch") or os.environ.get("NEXUS_DATA_BRANCH", "main")
    if repo and token:
        return GitHubStore(repo, token, branch)
    root = default_root or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "pilot")
    return LocalStore(root)


def append_jsonl(store, path: str, records: List[dict], message: str = "") -> None:
    if records:
        store.append_lines(path, [json.dumps(r, default=str, sort_keys=True) for r in records], message)


def read_jsonl(store, path: str) -> List[dict]:
    text = store.read_text(path) or ""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                log.warning("skipping malformed line in %s", path)
    return out
