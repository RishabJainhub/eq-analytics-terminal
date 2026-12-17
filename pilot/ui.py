"""Streamlit pieces for the private pilot: sign-in, track record, feedback, status."""

import datetime as dt
import json
import logging
import time

import pandas as pd
import streamlit as st

from .auth import check_code
from .ledger import TRACK_RECORD
from .store import append_jsonl, make_store

log = logging.getLogger("nexus.pilot")

HORIZON_LABELS = {1: "1 day", 5: "1 week", 10: "2 weeks", 20: "1 month"}


def secret_section(name: str) -> dict:
    """A [section] of Streamlit secrets as a dict, or {} when not configured."""
    try:
        return dict(st.secrets[name]) if name in st.secrets else {}
    except Exception:  # no secrets file at all
        return {}


def access_users() -> dict:
    return {str(k).lower(): str(v) for k, v in secret_section("access").items()}


@st.cache_resource(show_spinner=False)
def get_store():
    return make_store(secret_section("storage"))


def pilot_mode() -> bool:
    return bool(access_users())


def is_admin(user: str) -> bool:
    """Demo mode: everyone. Pilot mode: users listed in [pilot] admins = ["name", ...]."""
    if not pilot_mode():
        return True
    admins = secret_section("pilot").get("admins", [])
    return user in {str(a).lower() for a in admins}


def _log_event(event: str, **extra) -> None:
    try:
        now = dt.datetime.now(dt.timezone.utc)
        append_jsonl(get_store(), f"usage/{now:%Y-%m}.jsonl",
                     [{"ts": now.isoformat(timespec="seconds"), "event": event, **extra}],
                     message=f"usage: {event}")
    except Exception as exc:  # usage logging must never break the app
        log.warning("usage log failed: %s", exc)


def require_access() -> str:
    """Block the page until a valid access code is entered (pilot mode only)."""
    if st.session_state.get("pilot_user"):
        return st.session_state.pilot_user
    users = access_users()
    if not users:
        st.session_state.pilot_user = "demo"
        return "demo"

    st.html('''
    <div style="max-width:560px; margin:40px auto 10px auto; text-align:center;">
        <div style="font-size:11px; color:#10b981; font-weight:700; letter-spacing:3px;">PRIVATE PILOT</div>
        <div style="font-size:26px; color:#fff; font-weight:800; margin:8px 0;">Sign in with your access code</div>
        <div style="font-size:14px; color:#a1a1aa; line-height:1.6;">This terminal is being tested by a small invited group.
        Ask Rishab for your personal code.</div>
    </div>''')
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        with st.form("pilot_login"):
            code = st.text_input("Access code", type="password", placeholder="xxxx-xxxx-xxxx")
            agree = st.checkbox(
                "I understand this is an experimental pilot for learning and discussion. It is not investment "
                "advice, forecasts can be wrong, and I will not make financial decisions based on it alone."
            )
            ok = st.form_submit_button("Enter", type="primary", width="stretch")
        if ok:
            fails = st.session_state.get("pilot_fails", 0)
            if fails >= 5:
                time.sleep(min(30, 2 ** (fails - 4)))   # slow down guessing
            user = check_code(code, users)
            if not agree:
                st.warning("Please tick the acknowledgement to continue.")
            elif user:
                st.session_state.pilot_user = user
                st.session_state.pilot_fails = 0
                _log_event("login", user=user)
                st.rerun()
            else:
                st.session_state.pilot_fails = fails + 1
                st.error("That code was not recognised.")
    st.stop()


def render_user_bar(user: str) -> None:
    if user == "demo":
        st.caption("Demo mode: statistical forecasts for learning, not investment advice.")
        return
    c1, c2 = st.columns([6, 1])
    with c1:
        st.caption(f"Signed in as **{user}** · Private pilot · Not investment advice")
    with c2:
        if st.button("Sign out", key="pilot_signout"):
            st.session_state.pop("pilot_user", None)
            st.rerun()


@st.cache_data(ttl=600, show_spinner=False)
def load_track_record():
    try:
        text = get_store().read_text(TRACK_RECORD)
        return json.loads(text) if text else None
    except Exception as exc:
        log.warning("track record unavailable: %s", exc)
        return None


def track_record_caption(asset_key: str, horizon: int) -> str:
    tr = load_track_record()
    if not tr:
        return ""
    for row in tr.get("summary", []):
        if row["asset"] == asset_key and row["horizon"] == horizon:
            return (f"Live pilot track record ({row['n']} matured forecasts since {row['first']}): "
                    f"{row['cov80']:.0%} landed inside the 80% range, {row['cov50']:.0%} inside the 50% range.")
    return "Live pilot track record: no matured forecasts for this asset and horizon yet."


def render_track_record(asset_keys) -> None:
    tr = load_track_record()
    with st.expander("📒 Live track record (forecasts recorded in advance, scored after)"):
        if not tr:
            st.info("No live track record yet. The daily job records forecasts after each US close and scores "
                    "them once their horizon has passed (see docs/PILOT.md).")
            return
        rows = [r for r in tr.get("summary", []) if r["asset"] in asset_keys]
        st.caption(f"Updated {tr.get('updated_at', '?')} · {tr.get('ledger_size', 0)} forecasts recorded · "
                   f"{tr.get('pending', 0)} still waiting for their outcome.")
        if not rows:
            st.info("Forecasts are being recorded; the first 1-day results appear after the next trading day.")
            return
        df = pd.DataFrame([{
            "Asset": r["name"], "Horizon": HORIZON_LABELS.get(r["horizon"], f"{r['horizon']}d"),
            "Matured": r["n"], "In 50% range": f"{r['cov50']:.0%}", "In 80% range": f"{r['cov80']:.0%}",
            "In 90% range": f"{r['cov90']:.0%}",
            "Direction hit": "—" if r.get("hit") is None else f"{r['hit']:.0%}",
            "Median error": f"{r['mape_median']:.2%}",
        } for r in sorted(rows, key=lambda r: (r["name"], r["horizon"]))])
        st.dataframe(df, hide_index=True, width="stretch")
        st.caption("Well-calibrated ranges contain the outcome about 50% / 80% / 90% of the time. With few matured "
                   "forecasts these numbers are noisy; judge them after a few months.")


def render_feedback(user: str) -> None:
    with st.expander("💬 Send feedback"):
        with st.form("pilot_feedback", clear_on_submit=True):
            mood = st.radio("How useful was it today?", ["👍 Useful", "😐 Not sure", "👎 Not useful", "🐞 Something broke"],
                            horizontal=True)
            area = st.selectbox("About", ["Gold & Silver", "India Markets", "Stock analysis", "Valuation", "Other"])
            text = st.text_area("What should change? What confused you?", max_chars=2000)
            sent = st.form_submit_button("Send")
        if sent:
            now = dt.datetime.now(dt.timezone.utc)
            try:
                append_jsonl(get_store(), f"feedback/{now:%Y-%m}.jsonl", [{
                    "ts": now.isoformat(timespec="seconds"), "user": user, "mood": mood, "area": area, "text": text,
                }], message=f"feedback from {user}")
                st.success("Thanks, your feedback was saved.")
            except Exception as exc:
                log.error("feedback save failed: %s", exc)
                st.error("Sorry, feedback could not be saved right now.")


def render_status() -> None:
    with st.expander("⚙️ System status"):
        store = get_store()
        tr = load_track_record()
        st.markdown(
            f"- **Access control:** {'on (' + str(len(access_users())) + ' users)' if pilot_mode() else 'off (demo mode)'}\n"
            f"- **Pilot data store:** {store.describe()}"
            f"{' (ephemeral on Streamlit Cloud: configure [storage] secrets)' if store.kind == 'local' else ''}\n"
            f"- **Daily forecast job:** {('last run ' + tr['updated_at']) if tr else 'no runs recorded yet'}\n"
            f"- **Errors in last daily run:** {len(tr.get('errors', [])) if tr else 'n/a'}\n"
            f"- **Market data:** Yahoo Finance (cached for 1 hour)"
        )
