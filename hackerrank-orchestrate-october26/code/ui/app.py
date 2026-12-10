"""Vanisight - read-only investigation UI over the deletion-audit engine.

Run from the repository root (so .streamlit/config.toml applies):
    streamlit run code/ui/app.py

The UI reads output.csv and the participant dataset. It never makes its own deletion
decision: verdicts and steps come from output.csv, explanations from the engine trace.
"""
from __future__ import annotations

import csv
import html
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

# Ensure repo root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.modules.pop("code", None)

try:
    import streamlit as st
except ImportError:
    print("Streamlit is not installed. To run the UI, execute: pip install streamlit")
    print("Then run: streamlit run code/ui/app.py")
    sys.exit(0)

from code.agent.audit_agent import DeletionAuditAgent

DATASET_DIR = REPO_ROOT / "dataset"
OUTPUT_PATH = REPO_ROOT / "output.csv"
LOGO_PATH = Path(__file__).resolve().parent / "logo.svg"

VIEWS = ["Overview", "Investigation", "Evidence & remediation"]

VERDICT_LABEL = {"COMPLETE": "Complete", "INCOMPLETE": "Incomplete", "NOT_APPLICABLE": "Not applicable"}
CLAIM_LABEL = {"COMPLETE": "Complete", "PARTIALLY_COMPLETE": "Partially complete", "NOT_STARTED": "Not started"}
VERDICT_PILL = {"COMPLETE": "cob", "INCOMPLETE": "emb", "NOT_APPLICABLE": "neu"}

OPERATION_LABEL = {
    "REPORT_REMAINING_RECORD": "Record still present",
    "REPORT_EXPOSED_PII": "Identifiers still exposed",
    "REPORT_ACTIVE_DATA_FLOW": "Active flow can copy the data",
    "REPORT_RESTORE_RISK": "Backup can restore the data",
    "DISABLE_DATA_FLOW": "Disable the data flow",
    "BLOCK_RESTORE": "Block the restore",
    "DELETE_RECORD": "Delete the record",
    "REDACT_RECORD": "Redact identifiers",
    "ANONYMIZE_RECORD": "Anonymize the record",
    "VERIFY_RECORD_ABSENT": "Check the record is gone",
    "VERIFY_RECORD_PRESENT": "Check the retained record remains",
    "VERIFY_RECORD_REDACTED": "Check identifiers are redacted",
    "VERIFY_RECORD_ANONYMIZED": "Check the record is anonymized",
    "VERIFY_DATA_FLOW_DISABLED": "Check the flow is disabled",
    "VERIFY_RESTORE_BLOCKED": "Check the restore is blocked",
}
RISK_FINDINGS = ("REPORT_ACTIVE_DATA_FLOW", "REPORT_RESTORE_RISK")
FLOW_EVENTS = {
    "SYNC_RECORD", "CHECK_DATA_FLOW", "DISABLE_DATA_FLOW", "BLOCK_RESTORE",
    "CHECK_RESTORE_ACCESS", "RESTORE_BACKUP", "CREATE_EXPORT",
}

# Three palettes, each in a light and a dark form: ink (neutrals and chrome), cobalt (the brand, the data,
# the cutoff, a verified result) and ember (what deletion left behind: residue, risk, proposed work).
THEMES = {
    "light": {
        "ground": "#f3f4f6", "surface": "#ffffff", "tone": "#f7f8fa", "active": "#e6e9ee",
        "border": "#e4e6ea", "rule": "#eef0f3", "control": "#cfd4db", "field": "#ffffff",
        "text": "#0d1117", "muted": "#5c6470",
        "hue": "#1f56d1", "hue-tint": "#ebf1fd", "hue-ink": "#173f9c",
        "ember": "#c2410c", "ember-tint": "#fdefe7", "ember-ink": "#8a2c07",
        "neu-bg": "#eef0f3", "neu-ink": "#3c434d",
        "primary": "#0d1117", "primary-ink": "#ffffff", "track": "#9aa1ab",
        "grid-filter": "none",
    },
    "dark": {
        "ground": "#0c0c0d", "surface": "#131315", "tone": "#18181b", "active": "#25252a",
        "border": "#26262b", "rule": "#1d1d21", "control": "#3a3a41", "field": "#18181b",
        "text": "#ececef", "muted": "#a1a1aa",
        "hue": "#7aa2ff", "hue-tint": "#18223a", "hue-ink": "#b3c9ff",
        "ember": "#ff8f5a", "ember-tint": "#2e1c12", "ember-ink": "#ffb48c",
        "neu-bg": "#232327", "neu-ink": "#c9c9d0",
        "primary": "#ececef", "primary-ink": "#0c0c0d", "track": "#6b6b74",
        # shortcut: the data grid paints on a canvas from Streamlit's light theme, so dark mode inverts it;
        # replace with a native dark theme if Streamlit exposes one to apps.
        "grid-filter": "invert(0.92) hue-rotate(180deg)",
    },
}


def _icon(path: str) -> str:
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' "
           f"stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'>{path}</svg>")
    return "url(\"data:image/svg+xml," + svg.replace("<", "%3C").replace(">", "%3E").replace("#", "%23") + "\")"


NAV_ICONS = [
    _icon("<rect x='3.5' y='3.5' width='7' height='7' rx='1.5'/><rect x='13.5' y='3.5' width='7' height='7' rx='1.5'/>"
          "<rect x='3.5' y='13.5' width='7' height='7' rx='1.5'/><rect x='13.5' y='13.5' width='7' height='7' rx='1.5'/>"),
    _icon("<circle cx='10.5' cy='10.5' r='6'/><path d='M15 15l5 5'/>"),
    _icon("<path d='M14 3.5H7a1.5 1.5 0 0 0-1.5 1.5v14A1.5 1.5 0 0 0 7 20.5h10a1.5 1.5 0 0 0 1.5-1.5V8z'/>"
          "<path d='M14 3.5V8h4.5'/><path d='M9 14l2 2 4-4'/>"),
]


def theme_css(mode: str) -> str:
    tokens = "".join(f"--{k}: {v};" for k, v in THEMES[mode].items())
    icons = "".join(
        f'[data-testid="stSidebar"] [role="radiogroup"] > :nth-child({i + 1}) [data-testid="stRadioOption"] p::before {{ '
        f'-webkit-mask-image: {u}; mask-image: {u}; }}'
        for i, u in enumerate(NAV_ICONS)
    )
    # One <style> element: st.html keeps only the first.
    return f"<style>:root {{ {tokens} }} {icons} {CSS}</style>"


CSS = """
:root {
  --serif: "Newsreader", Georgia, "Times New Roman", serif;
  --ease: cubic-bezier(.2, .7, .2, 1);
}
.stApp, [data-testid="stMain"] { background: var(--surface); color: var(--text); }
.stApp p, .stApp li, .stApp label, .stApp span { color: inherit; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { padding: 36px 40px 64px; max-width: 1360px; }
[data-testid="stSidebar"], [data-testid="stSidebarContent"] { background: var(--ground); }
[data-testid="stSidebar"] { border-right: 1px solid var(--border); color: var(--text); }
[data-testid="stSidebarUserContent"] { padding-top: 0; }
[data-testid="stSidebarHeader"] { height: 44px; padding-top: 12px; }
[data-testid="stSidebarCollapseButton"] svg, [data-testid="stExpandSidebarButton"] svg { color: var(--muted); }
.stApp, .v-card, .v-strip, .pill, table.v-t td {
  transition: background-color .3s ease, border-color .3s ease, color .3s ease;
}
/* The sidebar keeps Streamlit's slide (transform and width) and adds the theme fade; its content fades with it. */
[data-testid="stSidebar"] {
  transition: transform .4s var(--ease), width .4s var(--ease), min-width .4s var(--ease), max-width .4s var(--ease),
              background-color .3s ease, border-color .3s ease !important;
}
[data-testid="stSidebarContent"] { transition: opacity .3s ease, background-color .3s ease; }
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarContent"] { opacity: 0; }
[data-testid="stSidebarCollapseButton"] button, [data-testid="stExpandSidebarButton"] {
  border-radius: 8px; transition: background-color .2s ease, transform .2s var(--ease);
}
[data-testid="stSidebarCollapseButton"] button:hover, [data-testid="stExpandSidebarButton"]:hover { background: var(--active); transform: scale(1.06); }
h1, h2, h3 { letter-spacing: 0 !important; }

/* Brand */
.v-brand { display: flex; align-items: center; gap: 10px; margin: 0; color: var(--text); }
.v-brand svg { width: 30px; height: 30px; flex: none; }
.v-brand b { font-family: var(--serif); font-size: 25px; font-weight: 600; letter-spacing: -0.01em; line-height: 1; }
.v-mark .ink { stroke: currentColor; }
.v-mark .dots { stroke: currentColor; animation: v-dots 1.4s var(--ease) .2s both; }
.v-mark .point { fill: var(--hue); transform-box: fill-box; transform-origin: center; animation: v-pop .5s var(--ease) 1s both; }
.v-brand:hover .v-mark .dots { animation: v-dots 1.2s var(--ease) both; }
.v-tagline { font-family: var(--serif); font-style: italic; font-size: 15px; color: var(--muted); margin: 8px 0 2px 40px; line-height: 1.35; }
.v-author { font-size: 12px; color: var(--muted); margin: 0 0 22px 40px; }
.v-author b { color: var(--text); font-weight: 500; }
.v-side-label { font-size: 12px; color: var(--muted); margin: 22px 0 6px 2px; }
.v-case { margin-top: 8px; font-size: 12px; color: var(--muted); display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.v-fresh { font-size: 12px; color: var(--muted); line-height: 1.6; margin: 26px 0 8px; padding-top: 16px; border-top: 1px solid var(--border); }

/* Sidebar nav: the radio becomes a list of icon rows; the active row is a pill with a cobalt icon. */
[data-testid="stSidebar"] [data-testid="stRadio"], [data-testid="stSidebar"] [data-testid="stRadio"] > div { width: 100%; }
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] { gap: 2px; width: 100%; }
[data-testid="stSidebar"] [role="radiogroup"] > div { width: 100%; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] {
  width: 100%; min-height: 36px; padding: 7px 10px; margin: 0; border-radius: 8px; cursor: pointer;
  transition: background-color .2s ease, transform .2s var(--ease);
}
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div { width: 100%; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) { display: none; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] { width: 100%; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] p { font-size: 14px; white-space: nowrap; display: flex; align-items: center; gap: 10px; width: 100%; color: var(--muted); transition: color .2s ease; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] p::before {
  content: ""; width: 17px; height: 17px; flex: none; background: currentColor;
  -webkit-mask-size: contain; mask-size: contain; -webkit-mask-repeat: no-repeat; mask-repeat: no-repeat;
  transition: transform .25s var(--ease), background-color .2s ease;
}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover { background: var(--active); }
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover p { color: var(--text); }
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover p::before { transform: translateX(2px); }
[data-testid="stSidebar"] [data-testid="stRadioOption"]:active { transform: scale(.98); }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] { background: var(--surface); box-shadow: inset 0 0 0 1px var(--border); }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p { color: var(--text); font-weight: 500; }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p::before { background: var(--hue); }
[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(input:focus-visible) { outline: 2px solid var(--hue); outline-offset: 1px; }

/* Native controls take the tokens, so both themes reach every widget. */
[data-testid="stSelectbox"] [role="group"], [data-testid="stTextInputRootElement"] {
  background: var(--field) !important; border-color: var(--control) !important; border-radius: 8px !important;
  transition: border-color .2s ease, box-shadow .2s ease;
}
[data-testid="stSelectbox"] [role="group"]:hover, [data-testid="stTextInputRootElement"]:hover { border-color: var(--muted) !important; }
[data-testid="stSelectbox"] [role="group"]:focus-within, [data-testid="stTextInputRootElement"]:focus-within {
  border-color: var(--hue) !important; box-shadow: 0 0 0 3px var(--hue-tint);
}
[data-testid="stSelectbox"] input, [data-testid="stTextInput"] input { color: var(--text) !important; background: transparent !important; }
[data-testid="stTextInput"] input::placeholder { color: var(--muted) !important; opacity: 1; }
[data-testid="stSelectbox"] button svg { color: var(--muted); }
[role="listbox"] { background: var(--surface) !important; border: 1px solid var(--border); }
[role="listbox"] [role="option"] { color: var(--text) !important; transition: background-color .15s ease; }
[role="listbox"] [role="option"]:hover, [role="listbox"] [role="option"][data-focused="true"] { background: var(--active) !important; }

[data-testid^="stBaseButton-"] {
  border-radius: 8px; transition: transform .18s var(--ease), background-color .2s ease, border-color .2s ease, color .2s ease, box-shadow .2s ease;
}
[data-testid="stBaseButton-primary"] { background: var(--primary) !important; border-color: var(--primary) !important; color: var(--primary-ink) !important; min-height: 40px; }
[data-testid="stBaseButton-primary"] p { color: var(--primary-ink) !important; font-weight: 500; display: inline-flex; align-items: center; }
[data-testid="stBaseButton-primary"] p::after { content: "→"; margin-left: 8px; transition: transform .25s var(--ease); }
[data-testid="stBaseButton-primary"]:hover { background: var(--hue) !important; border-color: var(--hue) !important; transform: translateY(-1px); box-shadow: 0 6px 16px -8px var(--hue); }
[data-testid="stBaseButton-primary"]:hover p { color: var(--primary-ink) !important; }
[data-testid="stBaseButton-primary"]:hover p::after { transform: translateX(4px); }
[data-testid="stBaseButton-secondary"] { background: var(--surface) !important; border-color: var(--control) !important; color: var(--text) !important; min-height: 40px; }
[data-testid="stBaseButton-secondary"] p { color: var(--text) !important; }
[data-testid="stBaseButton-secondary"]:hover { border-color: var(--text) !important; background: var(--tone) !important; transform: translateY(-1px); }
[data-testid^="stBaseButton-"]:active { transform: translateY(0) scale(.98); }
[data-testid^="stBaseButton-"]:focus-visible { outline: 2px solid var(--hue) !important; outline-offset: 2px; box-shadow: none; }

[data-testid="stButtonGroup"] button { background: var(--surface) !important; border-color: var(--control) !important; color: var(--muted) !important; transition: background-color .2s ease, color .2s ease; }
[data-testid="stButtonGroup"] button p { color: inherit !important; }
[data-testid="stButtonGroup"] button:hover { background: var(--tone) !important; color: var(--text) !important; }
[data-testid="stButtonGroup"] button[data-selected="true"] { background: var(--primary) !important; border-color: var(--primary) !important; color: var(--primary-ink) !important; }
[data-testid="stButtonGroup"] button:focus-visible { outline: 2px solid var(--hue); outline-offset: 2px; }

[data-testid="stTabs"] [role="tab"] { color: var(--muted); transition: color .2s ease; }
[data-testid="stTabs"] [role="tab"]:hover, [data-testid="stTabs"] [role="tab"][aria-selected="true"] { color: var(--text); }
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background: var(--hue); height: 2px; }
[data-testid="stTabs"] [data-baseweb="tab-border"] { background: var(--border); }
[data-testid="stCode"] pre { background: var(--tone) !important; border: 1px solid var(--border); }
[data-testid="stCode"] code { font-size: 13px !important; color: var(--text) !important; }
[data-testid="stDataFrame"] { filter: var(--grid-filter); border-radius: 8px; overflow: hidden; }
[data-testid="stSpinner"] { color: var(--muted); }

/* Type */
.v-crumb { font-size: 13px; color: var(--muted); margin-bottom: 4px; }
.v-h1 { font-family: var(--serif); font-size: 32px; font-weight: 600; letter-spacing: -0.015em; line-height: 1.15; margin: 0; color: var(--text); display: flex; align-items: center; gap: 12px; }
.v-sub { font-size: 15px; color: var(--muted); margin: 8px 0 0; max-width: 820px; line-height: 1.5; }
.v-sub b { color: var(--text); font-weight: 500; }
h2.v-h2 { font-family: var(--serif) !important; font-size: 20px !important; font-weight: 600 !important; line-height: 1.3 !important; margin: 0 !important; padding: 0 !important; color: var(--text) !important; }
p.v-h2-note { font-size: 13px !important; color: var(--muted) !important; margin: 2px 0 12px !important; }

/* Blocks */
.v-card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 20px; }
.v-card + .v-card { margin-top: 12px; }
.v-pair { display: grid; gap: 16px; align-items: stretch; }
.v-pair > * { min-width: 0; margin: 0 !important; }
.v-split { display: grid; grid-template-columns: 1fr 1fr; }
.v-split > div { min-width: 0; padding: 0 0 0 24px; }
.v-split > div:first-child { padding: 0 24px 0 0; border-right: 1px solid var(--border); }
@media (max-width: 900px) {
  .v-pair, .v-split { grid-template-columns: 1fr !important; }
  .v-split > div, .v-split > div:first-child { padding: 0; border-right: 0; }
  .v-split > div + div { border-top: 1px solid var(--border); margin-top: 20px; padding-top: 20px; }
}

.v-strip { display: grid; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); overflow: hidden; }
.v-strip > div { padding: 16px 20px; border-left: 1px solid var(--border); min-width: 0; animation: v-rise .6s var(--ease) both; }
.v-strip > div:nth-child(2) { animation-delay: 60ms; } .v-strip > div:nth-child(3) { animation-delay: 120ms; }
.v-strip > div:nth-child(4) { animation-delay: 180ms; } .v-strip > div:nth-child(5) { animation-delay: 240ms; }
.v-strip > div:first-child { border-left: 0; }
.v-label { font-size: 13px; color: var(--muted); }
.v-value { font-family: var(--serif); font-size: 30px; font-weight: 500; line-height: 1.2; margin-top: 4px; color: var(--text); white-space: nowrap; font-variant-numeric: lining-nums tabular-nums; }
.v-meta { font-size: 13px; color: var(--muted); margin-top: 2px; }
.num { font-variant-numeric: tabular-nums; }

.v-lead { font-family: var(--serif); font-size: 44px; font-weight: 500; color: var(--hue); line-height: 1.1; font-variant-numeric: lining-nums tabular-nums; }
.v-lead-note { font-size: 14px; color: var(--muted); margin: 4px 0 16px; }

table.v-t { width: 100%; border-collapse: collapse; font-size: 14px; }
table.v-t th { font-size: 12px; font-weight: 400; color: var(--muted); text-align: left; padding: 0 10px 8px; border-bottom: 1px solid var(--border); }
table.v-t td { padding: 11px 10px; border-bottom: 1px solid var(--rule); vertical-align: top; color: var(--text); }
table.v-t tr:last-child td { border-bottom: 0; }
table.v-t th:first-child, table.v-t td:first-child { padding-left: 0; }
table.v-t th:last-child, table.v-t td:last-child { padding-right: 0; }
table.v-t tr:not(.v-phase):not(.v-head):hover td { background: var(--tone); }
table.v-t .r { text-align: right; font-variant-numeric: tabular-nums; }
table.v-t .g { color: var(--muted); }
table.v-t tr.v-phase td { padding-top: 22px; font-family: var(--serif); font-weight: 600; font-size: 17px; border-bottom: 1px solid var(--border); }
table.v-t tr.v-phase td span { font-family: Geist, sans-serif; font-weight: 400; font-size: 13px; color: var(--muted); margin-left: 8px; }
table.v-t tr.v-after td { color: var(--muted); }
table.v-t tbody tr { animation: v-fade .5s var(--ease) both; animation-delay: calc(var(--i, 0) * 35ms); }
.v-matrix td.r { font-family: var(--serif); font-size: 22px; font-variant-numeric: lining-nums tabular-nums; }
.v-matrix td.hot { color: var(--hue); font-weight: 600; background: var(--hue-tint); animation: v-mark-cell 1s var(--ease) .6s both; }
.v-matrix th.r, .v-matrix td.r { width: 22%; }

.mono { font-variant-numeric: tabular-nums; letter-spacing: .01em; color: var(--text); }
.v-op { display: block; font-size: 12px; color: var(--muted); margin-top: 2px; letter-spacing: .02em; }

.pill { display: inline-flex; align-items: center; gap: 6px; flex: none; white-space: nowrap; height: 22px; padding: 0 9px; border-radius: 999px; font-size: 12px; font-weight: 500; }
.pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; opacity: .85; }
.pill.cob { background: var(--hue-tint); color: var(--hue-ink); }
.pill.emb { background: var(--ember-tint); color: var(--ember-ink); }
.pill.neu { background: var(--neu-bg); color: var(--neu-ink); }
.pill.dash { background: transparent; color: var(--ember-ink); box-shadow: inset 0 0 0 1px var(--ember); }
.pill.dash::before { background: transparent; box-shadow: inset 0 0 0 1.5px currentColor; }
.v-titleline { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.v-titleline .pill { height: 26px; font-size: 13px; }

.v-bars { list-style: none; margin: 0 !important; padding: 0 !important; }
.v-bars li { padding: 7px 0; margin: 0 !important; }
.v-bars .row { display: flex; justify-content: space-between; gap: 12px; font-size: 14px; }
.v-bars .row span:first-child { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.v-bars .track { height: 4px; background: var(--rule); margin-top: 7px; border-radius: 4px; overflow: hidden; }
.v-bars .fill { height: 4px; background: var(--track); border-radius: 4px; transform-origin: left; animation: v-grow .9s var(--ease) both; animation-delay: calc(200ms + var(--i, 0) * 80ms); }
.v-bars li:first-child .fill { background: var(--ember); }

.v-kv { display: grid; grid-template-columns: 132px 1fr; gap: 8px 16px; font-size: 14px; margin: 0; }
.v-kv dt { color: var(--muted); }
.v-kv dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.v-quote { font-family: var(--serif); font-size: 18px; line-height: 1.5; margin: 0 0 16px; color: var(--text); }
.v-note { font-size: 14px; line-height: 1.6; color: var(--text); margin: 0; }
.v-notice { background: var(--ember-tint); border: 1px solid var(--ember); color: var(--ember-ink); border-radius: 8px; padding: 10px 14px; font-size: 13px; margin-top: 12px; }
.v-empty { border: 1px dashed var(--control); border-radius: 8px; padding: 12px 14px; font-size: 14px; color: var(--muted); }

.v-timeline svg { width: 100%; height: auto; display: block; }
.tl-axis { stroke: var(--control); }
.tl-after { fill: var(--tone); }
.tl-ink { fill: var(--text); } .tl-muted { fill: var(--muted); }
.tl-tick { stroke: var(--text); }
.tl-cut { stroke: var(--hue); stroke-dasharray: 100; animation: v-draw .9s var(--ease) .25s both; }
.tl-cut-label { fill: var(--hue); }
.tl-dot { fill: var(--text); transform-box: fill-box; transform-origin: center; animation: v-pop .45s var(--ease) both; animation-delay: calc(400ms + var(--i, 0) * 60ms); transition: transform .2s var(--ease); }
.tl-dot.late { fill: var(--surface); stroke: var(--muted); stroke-width: 1.5; }
.tl-dot:hover { transform: scale(1.6); }
.v-legend { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 12px; color: var(--muted); margin-top: 8px; }
.v-legend i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; vertical-align: 0; }

/* Motion: blocks rise in once, figures count up, bars grow, the cutoff draws. */
.v-anim { animation: v-rise .6s var(--ease) both; animation-delay: calc(var(--i, 0) * 70ms); }
@property --n { syntax: "\\3c integer\\3e"; inherits: false; initial-value: 0; }
.v-count { --n: var(--to); counter-reset: n var(--n); animation: v-count 1.1s var(--ease) .15s both; }
.v-count::after { content: counter(n); }
@keyframes v-count { from { --n: 0; } }
@keyframes v-rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
@keyframes v-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes v-grow { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@keyframes v-pop { from { opacity: 0; transform: scale(0); } to { opacity: 1; transform: scale(1); } }
@keyframes v-draw { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }
@keyframes v-dots { from { stroke-dashoffset: 12; opacity: 0; } to { stroke-dashoffset: 0; opacity: 1; } }
@keyframes v-mark-cell { from { background: transparent; color: var(--text); } }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}

.v-gap { height: 28px; }
.v-gap-s { height: 12px; }
.v-scroll { overflow-x: auto; }
@media (max-width: 1100px) {
  .v-strip { grid-template-columns: 1fr 1fr !important; }
  .v-strip > div { border-left: 0; border-top: 1px solid var(--border); }
  .v-strip > div:nth-child(-n+2) { border-top: 0; }
  .v-strip > div:nth-child(even) { border-left: 1px solid var(--border); }
  .v-strip > div:last-child:nth-child(odd) { grid-column: 1 / -1; }
}
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 56px 16px 48px; }
  .v-h1 { font-size: 26px; }
  .v-kv { grid-template-columns: 1fr; gap: 2px; }
  .v-kv dd { margin-bottom: 8px; }
  .v-scroll table.v-t { min-width: 560px; }
  .v-timeline .v-scroll svg { min-width: 760px; }
}
"""


# =====================================================================
# Data helpers
# =====================================================================
e = html.escape
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"\+\d[\d ]{7,}\d")


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return email or "—"
    u, d = email.split("@", 1)
    if len(u) <= 2:
        return f"{u[0]}*@{d}"
    return f"{u[0]}***{u[-1]}@{d}"


def mask_phone(phone: str) -> str:
    clean = (phone or "").strip()
    if len(clean) <= 4:
        return clean or "—"
    return clean[:3] + " ••• " + clean[-4:]


def parse_ts(value: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def fmt_ts(value: str) -> str:
    dt = parse_ts(value)
    return dt.strftime("%Y-%m-%d %H:%M") if dt else "—"


def fmt_day(value: str) -> str:
    dt = parse_ts(value)
    return f"{dt.day} {dt.strftime('%b %Y')}" if dt else "—"


def pill(text: str, tone: str) -> str:
    return f'<span class="pill {tone}">{e(text)}</span>'


def verdict_pill(status: str) -> str:
    return pill(VERDICT_LABEL.get(status, status), VERDICT_PILL.get(status, "neu"))


def count(n: int) -> str:
    """A figure that counts up from zero on arrival; large figures keep their separators and stay still."""
    if n >= 1000:
        return f"{n:,}"
    return f'<span class="v-count" style="--to:{n}" role="img" aria-label="{n}"></span>'


def plural(n: int, word: str, many: Optional[str] = None) -> str:
    return f"{n:,} {word if n == 1 else (many or word + 's')}"


def _rise(markup: str, i: Optional[int]) -> str:
    return markup if i is None else f'<div class="v-anim" style="--i:{i}">{markup}</div>'


def show(markup: str, i: Optional[int] = None) -> None:
    """Render trusted markup; with i, the block rises in as the i-th item of the screen."""
    st.html(_rise(markup, i))


def show_svg(markup: str, i: Optional[int] = None) -> None:
    # st.html sanitizes inline SVG away; markdown keeps it. Callers pass escaped, single-line-safe markup only.
    st.markdown(_rise(markup, i), unsafe_allow_html=True)


# The mark drawn inline so it takes the theme: ink strokes in the text colour, the remaining point in cobalt.
MARK_SVG = (
    '<svg class="v-mark" viewBox="0 0 32 32" fill="none" aria-hidden="true">'
    '<path class="ink" d="M6 7 L16 25" stroke-width="3.2" stroke-linecap="round"/>'
    '<path class="dots" d="M16 25 L23.2 12" stroke-width="3.2" stroke-linecap="round" stroke-dasharray="0.01 5.2"/>'
    '<circle class="point" cx="26" cy="7" r="2.9"/></svg>'
)


@st.cache_resource(show_spinner="Indexing evidence and identities…")
def get_initialized_agent(dataset_dir_str: str) -> DeletionAuditAgent:
    agent = DeletionAuditAgent(Path(dataset_dir_str))
    agent.perceive(verbose=False)
    return agent


def _read_csv(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@st.cache_data(show_spinner=False)
def load_output_and_metadata(dataset_dir_str: str, output_path_str: str, output_mtime: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Read output.csv and the participant files the UI displays. output_mtime busts the cache on a new run."""
    dataset_dir = Path(dataset_dir_str)
    meta: Dict[str, Any] = {
        "requests": {r["case_id"]: r for r in _read_csv(dataset_dir / "deletion_requests.csv")},
        "evidence_files": _read_csv(dataset_dir / "evidence_files.csv"),
        "identities": {r["user_id"]: r for r in _read_csv(dataset_dir / "user_identities.csv")},
        "audit_logs": _read_csv(dataset_dir / "user_audit_log.csv"),
        "system_activity": _read_csv(dataset_dir / "system_activity.csv"),
    }
    # One time per participant-visible ID, so any cited evidence can be placed on the timeline.
    times: Dict[str, str] = {}
    for f in meta["evidence_files"]:
        times[f["file_id"]] = f.get("captured_at", "")
    for a in meta["system_activity"]:
        times[a["activity_id"]] = a.get("event_time", "")
    for a in meta["audit_logs"]:
        times[a["audit_id"]] = a.get("event_time", "")
    meta["times"] = times
    activity_by_res: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for a in meta["system_activity"]:
        activity_by_res[a.get("resource_id", "")].append(a)
    meta["activity_by_res"] = dict(activity_by_res)

    rows = []
    for r in _read_csv(Path(output_path_str)):
        steps = json.loads(r["steps_json"]) if r.get("steps_json") else []
        req = meta["requests"].get(r["case_id"], {})
        rows.append({
            "case_id": r["case_id"],
            "status": r["deletion_status"],
            "steps": steps,
            "claim": req.get("reported_status", ""),
            "audit_at": req.get("audit_at", ""),
            "findings": sum(1 for s in steps if s.get("phase") == "FINDING"),
            "remediation": sum(1 for s in steps if s.get("phase") == "REMEDIATION"),
            "checks": sum(1 for s in steps if s.get("phase") == "VERIFICATION"),
            "risks": sum(1 for s in steps if s.get("operation") in RISK_FINDINGS),
        })
    return rows, meta


def case_context(agent: DeletionAuditAgent, req: Dict[str, str]) -> Dict[str, Any]:
    """Engine explanation, resolved identity and reconstructed resource states for one case."""
    trace = agent.explain_case(req.get("case_id", ""))
    if not trace:
        _, _, trace = agent.audit_case(req)
    user = agent.resolver.resolve_email(req.get("email", ""))
    states = []
    if user:
        states = agent.temporal.analyze_case(
            user=user, audit_at=req.get("audit_at", ""),
            reported_at=req.get("reported_at", ""), requested_at=req.get("requested_at", ""),
            assigned_account=agent.assigned_accounts.get(req.get("case_id", "")),
        )
    return {"trace": trace, "user": user, "states": states}


def related_activities(meta: Dict[str, Any], resource_ids: set) -> List[Dict[str, str]]:
    acts = [a for rid in resource_ids for a in meta["activity_by_res"].get(rid, [])]
    return sorted(acts, key=lambda a: a.get("event_time", ""))


# =====================================================================
# Navigation callbacks
# =====================================================================
def go(view: str, case_id: Optional[str] = None) -> None:
    st.session_state.view = view
    if case_id:
        st.session_state.case = case_id


def open_selected_case() -> None:
    sel = st.session_state.case_table.selection.rows
    if sel:
        go("Investigation", st.session_state.table_ids[sel[0]])


# =====================================================================
# Shell
# =====================================================================
def render_sidebar(rows: List[Dict[str, Any]], output_mtime: float) -> None:
    with st.sidebar:
        show_svg(f'<div class="v-brand">{MARK_SVG}<b>Vanisight</b></div>'
                 '<p class="v-tagline">See what deletion leaves behind.</p>'
                 '<p class="v-author">by <b>Aldrei Santua</b></p>')
        st.radio("Views", VIEWS, key="view", label_visibility="collapsed")
        show('<div class="v-side-label">Case under review</div>')
        st.selectbox("Case", [r["case_id"] for r in rows], key="case", label_visibility="collapsed",
                     format_func=lambda c: f"{c} · {VERDICT_LABEL.get(STATUS_BY_CASE.get(c, ''), '')}")
        row = next(r for r in rows if r["case_id"] == st.session_state.case)
        show(f'<div class="v-case">{verdict_pill(row["status"])}<span>claimed {e(CLAIM_LABEL.get(row["claim"], "—").lower())}'
             f' · {plural(row["findings"], "finding")}</span></div>')
        written = datetime.fromtimestamp(output_mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        show(f'<div class="v-fresh">Read-only view of output.csv<br>Written {e(written)}<br>'
             f'{len(rows):,} requests · deterministic engine, 0 model calls</div>')
        st.download_button("Download output.csv", OUTPUT_PATH.read_bytes(), file_name="output.csv",
                           mime="text/csv", width="stretch")
        st.toggle(":material/dark_mode: Dark mode", key="dark")


STATUS_BY_CASE: Dict[str, str] = {}


def title_row(crumb: str, title: str, sub_html: str, badge: str = "") -> Any:
    """Title on the left (the badge sits beside the h1, not in it); returns the right-hand column for the screen's one action."""
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    with left:
        show(f'<div class="v-crumb">{e(crumb)}</div><div class="v-titleline"><h1 class="v-h1">{e(title)}</h1>{badge}</div>'
             f'<p class="v-sub">{sub_html}</p>', 0)
    return right


def strip(cells: List[Tuple[str, str, str]]) -> str:
    """One container split into equal cells: (label, value html, meta html)."""
    inner = "".join(
        f'<div><div class="v-label">{e(label)}</div><div class="v-value num">{value}</div>'
        f'{f"<div class=v-meta>{note}</div>" if note else ""}</div>'
        for label, value, note in cells
    )
    return f'<div class="v-strip" style="grid-template-columns:repeat({len(cells)},1fr)">{inner}</div>'


def queue_key(r: Dict[str, Any]) -> Tuple[bool, bool, int, str]:
    """False completions first, then by how much is left behind."""
    return (not (r["claim"] == "COMPLETE" and r["status"] == "INCOMPLETE"),
            r["status"] != "INCOMPLETE", -r["findings"], r["case_id"])


def pair(left: str, right: str, cols: str = "1fr 1fr") -> str:
    """Two blocks in one grid row that end on the same bottom edge."""
    return f'<div class="v-pair" style="grid-template-columns:{cols}">{left}{right}</div>'


def section(title: str, note: str = "", i: Optional[int] = None) -> None:
    show(f'<h2 class="v-h2">{e(title)}</h2>' + (f'<p class="v-h2-note">{note}</p>' if note else '<div class="v-gap-s"></div>'), i)


# =====================================================================
# View 1: Overview
# =====================================================================
def render_overview(rows: List[Dict[str, Any]]) -> None:
    total = len(rows)
    by_status = Counter(r["status"] for r in rows)
    cross = Counter((r["claim"], r["status"]) for r in rows)
    claimed_complete = sum(1 for r in rows if r["claim"] == "COMPLETE")
    false_done = cross[("COMPLETE", "INCOMPLETE")]
    at_risk = sum(1 for r in rows if r["risks"])

    queue = sorted(rows, key=queue_key)
    # The button walks the review queue: the next case not yet opened in this session.
    reviewed = st.session_state.get("reviewed", set())
    first = next((r["case_id"] for r in queue if r["case_id"] not in reviewed), None)
    done = sum(1 for r in queue if r["case_id"] in reviewed and r["claim"] == "COMPLETE" and r["status"] == "INCOMPLETE")
    progress = f" You have opened <b>{done:,}</b> of them this session." if done else ""

    action = title_row(
        "Ghost Data audit",
        "Overview",
        f"<b>{false_done:,} of {claimed_complete:,}</b> requests the workflow reported as complete still held "
        f"personal data at their audit cutoff.{progress}",
    )
    with action:
        if first:
            st.button(f"Review next · {first}", type="primary", width="stretch", help="Opens the next unopened case in the queue",
                      on_click=go, args=("Investigation", first))

    show('<div class="v-gap"></div>' + strip([
        ("Requests audited", count(total), "one verdict per request"),
        ("Complete", count(by_status['COMPLETE']), f"{by_status['COMPLETE'] / total * 100:.1f}% of requests" if total else "—"),
        ("Incomplete", count(by_status['INCOMPLETE']), f"{by_status['INCOMPLETE'] / total * 100:.1f}% of requests" if total else "—"),
        ("Not applicable", count(by_status['NOT_APPLICABLE']), "no deletion authorised"),
        ("Recreation paths open", count(at_risk), "cases with a live copy path"),
    ]) + '<div class="v-gap"></div>')

    claims = ["COMPLETE", "PARTIALLY_COMPLETE", "NOT_STARTED"]
    verdicts = ["COMPLETE", "INCOMPLETE", "NOT_APPLICABLE"]
    head = "".join(f'<th class="r">{e(VERDICT_LABEL[v])}</th>' for v in verdicts)
    body = ""
    for c in claims:
        cells = ""
        for v in verdicts:
            n = cross[(c, v)]
            hot = " hot" if (c, v) == ("COMPLETE", "INCOMPLETE") else ""
            cells += f'<td class="r{hot}">{n:,}</td>' if n else '<td class="r g">0</td>'
        body += f'<tr><td>{e(CLAIM_LABEL[c])}</td>{cells}</tr>'
    lead = (f'<div class="v-lead">{count(false_done)}</div><div class="v-lead-note">reported complete, found incomplete · '
            f'{false_done / claimed_complete * 100:.1f}% of complete claims</div>') if claimed_complete else ""
    matrix = ('<div class="v-card"><h2 class="v-h2">Claimed against found</h2>'
              '<p class="v-h2-note">Rows are the workflow\'s reported status; columns are the verdict at each audit cutoff.</p>'
              f'{lead}<div class="v-scroll"><table class="v-t v-matrix"><tr><th>Workflow claimed</th>{head}</tr>{body}</table></div></div>')

    per_system = Counter(s.get("system_id", "") for r in rows for s in r["steps"] if s.get("phase") == "FINDING")
    top = per_system.most_common(6)
    peak = top[0][1] if top else 1
    items = "".join(
        f'<li><div class="row"><span class="mono">{e(sid)}</span><span class="num">{n:,}</span></div>'
        f'<div class="track"><div class="fill" style="width:{n / peak * 100:.1f}%;--i:{i}"></div></div></li>'
        for i, (sid, n) in enumerate(top)
    )
    rest = len(per_system) - len(top)
    more = f'<div class="v-meta">{plural(sum(per_system.values()), "finding")} in {plural(len(per_system), "system")}' \
           f'{f"; {rest} smaller not shown" if rest > 0 else ""}</div>'
    bars = (f'<ul class="v-bars">{items}</ul>{more}' if items else '<div class="v-empty">No findings in this run.</div>')
    systems = ('<div class="v-card"><h2 class="v-h2">Where data was left behind</h2>'
               f'<p class="v-h2-note">Findings by system, across all {total:,} requests</p>{bars}</div>')
    show(pair(matrix, systems, "2fr 1fr"), 2)

    show('<div class="v-gap"></div>')
    section("Cases", "Reported-complete cases that failed come first. Select a row to open its investigation.", 3)
    f1, f2 = st.columns([3, 1], vertical_alignment="bottom")
    with f1:
        options = ["All", "INCOMPLETE", "COMPLETE", "NOT_APPLICABLE"]
        counts = {"All": total, **{k: by_status[k] for k in options[1:]}}
        verdict = st.segmented_control(
            "Verdict", options, default="All", key="verdict_filter", label_visibility="collapsed",
            format_func=lambda o: f"{'All' if o == 'All' else VERDICT_LABEL[o]} {counts[o]:,}",
        ) or "All"
    with f2:
        query = st.text_input("Find a case", placeholder="Find a case, e.g. case_42",
                              label_visibility="collapsed").strip().lower()

    shown = [r for r in queue if (verdict == "All" or r["status"] == verdict) and (not query or query in r["case_id"].lower())]
    st.session_state.table_ids = [r["case_id"] for r in shown]
    if not shown:
        show('<div class="v-empty">No case matches this filter.</div>')
        return
    st.dataframe(
        [{
            "Case": r["case_id"],
            "Workflow claimed": CLAIM_LABEL.get(r["claim"], r["claim"] or "—"),
            "Verdict": VERDICT_LABEL.get(r["status"], r["status"]),
            "Findings": r["findings"],
            "Proposed actions": r["remediation"],
            "Recreation paths": r["risks"],
            "Audit cutoff": fmt_ts(r["audit_at"]),
        } for r in shown],
        key="case_table", on_select=open_selected_case, selection_mode="single-row",
        hide_index=True, width="stretch", height=min(36 + 35 * len(shown), 456),
    )
    show(f'<div class="v-meta">{len(shown):,} of {total:,} cases</div>')


# =====================================================================
# View 2: Investigation
# =====================================================================
def timeline_svg(req: Dict[str, str], marks: List[Tuple[str, str, str]]) -> str:
    """Requested, claimed and cutoff on one time axis, with every dated observation.

    marks: (time, id, description). Marks after audit_at are drawn hollow and grey: they did not inform the verdict.
    """
    cutoff = parse_ts(req.get("audit_at", ""))
    fixed = [(req.get("requested_at", ""), "Requested"), (req.get("reported_at", ""), "Workflow claimed")]
    points = [parse_ts(t) for t, _ in fixed] + [cutoff] + [parse_ts(t) for t, _, _ in marks]
    points = [p for p in points if p]
    if not cutoff or not points:
        return '<div class="v-empty">This case has no dated events to place on a timeline.</div>'
    lo, hi = min(points + [cutoff]), max(points + [cutoff])
    left_x, width = 24.0, 952.0
    # Two scales: up to the cutoff fills 80% of the width; anything later is squeezed into the shaded rest,
    # so one late observation cannot flatten everything that informed the verdict.
    cx = left_x + width * (0.8 if hi > cutoff else 0.94)
    before = max((cutoff - lo).total_seconds(), 3600.0)
    after_span = max((hi - cutoff).total_seconds(), 3600.0)

    def x(dt: datetime) -> float:
        if dt <= cutoff:
            return left_x + (dt - lo).total_seconds() / before * (cx - left_x)
        return cx + 14 + (dt - cutoff).total_seconds() / after_span * (left_x + width - cx - 14)

    parts = [f'<rect x="{cx:.1f}" y="18" width="{left_x + width - cx + 24:.1f}" height="92" class="tl-after"/>',
             f'<line x1="{left_x}" y1="64" x2="{left_x + width}" y2="64" class="tl-axis" stroke-width="1"/>']
    for i, (t, ident, desc) in enumerate(sorted(marks)):
        dt = parse_ts(t)
        if not dt:
            continue
        after = dt > cutoff
        parts.append(f'<circle cx="{x(dt):.1f}" cy="64" r="4.5" class="tl-dot{" late" if after else ""}" style="--i:{min(i, 20)}"><title>{e(ident)} · {e(fmt_ts(t))} · {e(desc)}'
                     f'{" · after cutoff, not used" if after else ""}</title></circle>')
    # The claim sits below the axis. The request sits above it, unless that would run into the cutoff label,
    # in which case it goes below and to the left of its tick.
    for i, (t, label) in enumerate(fixed):
        dt = parse_ts(t)
        if not dt:
            continue
        px = x(dt)
        if i == 0 and cx - px > 170:
            ty, anchor, tx = 32, "start", max(px, left_x)
        elif i == 0:
            ty, anchor, tx = 90, "end", max(px - 6, left_x + 110)
        else:
            ty, anchor, tx = 90, "start", min(px + 6, left_x + width - 110)
        parts.append(f'<line x1="{px:.1f}" y1="56" x2="{px:.1f}" y2="72" class="tl-tick" stroke-width="2"/>'
                     f'<text x="{tx:.1f}" y="{ty}" text-anchor="{anchor}" font-size="13" class="tl-ink">{e(label)}</text>'
                     f'<text x="{tx:.1f}" y="{ty + 15}" text-anchor="{anchor}" font-size="12" class="tl-muted">{e(fmt_ts(t))}</text>')
    lx, la = (cx - 6, "end") if cx > 860 else (cx + 6, "start")
    parts.append(f'<line x1="{cx:.1f}" y1="18" x2="{cx:.1f}" y2="110" pathLength="100" class="tl-cut" stroke-width="2"/>'
                 f'<text x="{lx:.1f}" y="32" text-anchor="{la}" font-size="13" class="tl-cut-label" font-weight="600">Audit cutoff</text>'
                 f'<text x="{lx:.1f}" y="47" text-anchor="{la}" font-size="12" class="tl-muted">{e(fmt_ts(req.get("audit_at", "")))}</text>')
    return (f'<svg viewBox="0 0 1000 116" role="img" aria-label="Timeline of the request, the workflow claim, '
            f'the audit cutoff and {len(marks)} dated observations" font-family="Geist, system-ui, sans-serif">'
            + "".join(parts) + "</svg>")


def render_investigation(case_id: str, row: Dict[str, Any], meta: Dict[str, Any], agent: DeletionAuditAgent) -> None:
    req = meta["requests"].get(case_id, {})
    ctx = case_context(agent, req)
    trace, user, states = ctx["trace"], ctx["user"], ctx["states"]
    status, steps = row["status"], row["steps"]
    claim = CLAIM_LABEL.get(req.get("reported_status", ""), req.get("reported_status", "—"))
    findings = [s for s in steps if s.get("phase") == "FINDING"]
    checks = [s for s in steps if s.get("phase") == "VERIFICATION"]
    risks = sum(1 for s in steps if s.get("operation") in RISK_FINDINGS)

    if status == "INCOMPLETE":
        sub = (f"The workflow claimed <b>{e(claim.lower())}</b> on {e(fmt_day(req.get('reported_at', '')))}. "
               f"At the cutoff, <b>{plural(len(findings) - risks, 'record')}</b> still held this person's data"
               + (f" and <b>{plural(risks, 'path')}</b> could recreate it." if risks else "."))
    elif status == "COMPLETE":
        sub = (f"Every relevant copy had its required treatment at the cutoff. "
               f"<b>{plural(len(checks), 'check')}</b> {'is' if len(checks) == 1 else 'are'} backed by evidence.")
    else:
        sub = "The request does not authorise deletion, so no deletion workflow applies and the plan is empty."

    action = title_row("Investigation", case_id, sub, verdict_pill(status))
    with action:
        st.button("Open remediation plan" if status == "INCOMPLETE" else "Open evidence", type="primary",
                  width="stretch", on_click=go, args=("Evidence & remediation",))

    def day_and_time(value: str) -> Tuple[str, str]:
        stamp = fmt_ts(value)
        return (stamp[:10], stamp[11:] + " UTC") if stamp != "—" else ("—", "")

    req_day, req_time = day_and_time(req.get("requested_at", ""))
    cut_day, cut_time = day_and_time(req.get("audit_at", ""))
    show('<div class="v-gap"></div>' + strip([
        ("Requested", e(req_day), e(req_time)),
        ("Workflow claimed", e(claim), e(fmt_ts(req.get("reported_at", "")))),
        ("Audit cutoff", e(cut_day), f"{e(cut_time)} · later evidence excluded"),
        ("Verdict", verdict_pill(status), plural(len(steps), "step")),
    ]))
    if trace and trace.status != status:
        show(f'<div class="v-notice">output.csv says {e(VERDICT_LABEL.get(status, status))}, but a fresh engine run '
             f'says {e(VERDICT_LABEL.get(trace.status, trace.status))}. Re-run <span class="mono">python code/main.py</span> '
             f'before relying on this case.</div>')

    # Every dated item the case touches: cited evidence, reconstructed observations, activity on its resources.
    resource_ids = {s.get("resource_id", "") for s in steps} | {rs.resource_id for rs in states}
    marks: Dict[str, Tuple[str, str, str]] = {}
    for s in steps:
        ev = s.get("evidence_id")
        if ev and meta["times"].get(ev):
            marks[ev] = (meta["times"][ev], ev, f"{s.get('system_id')} / {s.get('resource_id')}")
    for rs in states:
        if rs.evidence_id and rs.evidence_id not in marks and meta["times"].get(rs.evidence_id):
            marks[rs.evidence_id] = (meta["times"][rs.evidence_id], rs.evidence_id, f"{rs.system_id} / {rs.resource_id}")
    for a in related_activities(meta, resource_ids):
        marks.setdefault(a["activity_id"], (a.get("event_time", ""), a["activity_id"],
                                            f"{a.get('event_type')} on {a.get('resource_id')}"))
    cutoff = req.get("audit_at", "")
    after = sum(1 for t, _, _ in marks.values() if t > cutoff)
    show('<div class="v-gap"></div>')
    show_svg(i=2, markup='<div class="v-card v-timeline"><h2 class="v-h2">What was known at the cutoff</h2>'
         f'<p class="v-h2-note">{plural(len(marks) - after, "dated observation")} before the cutoff informed the verdict; '
         f'{plural(after, "later one")} {"is" if after == 1 else "are"} shown but excluded.</p>'
         f'<div class="v-scroll">{timeline_svg(req, list(marks.values()))}</div>'
         '<div class="v-legend"><span><i style="background:var(--text)"></i>Evidence or activity before the cutoff</span>'
         '<span><i style="background:var(--surface);border:1.5px solid var(--muted);box-sizing:border-box"></i>After the cutoff, not used</span></div>'
         '</div>')
    show('<div class="v-gap"></div>')

    intent = (trace.intent_classification if trace else "—").replace("_", " ").capitalize()
    request_html = (
        '<div><h2 class="v-h2">The request</h2><div class="v-gap-s"></div>'
        f'<p class="v-quote">“{e(req.get("request_text", "—"))}”</p>'
        f'<dl class="v-kv"><dt>Read as</dt><dd>{e(intent)}</dd>'
        f'<dt>Submitted by</dt><dd class="mono">{e(mask_email(req.get("email", "")))}</dd></dl>'
        '<div class="v-gap-s"></div><h2 class="v-h2">Engine reasoning</h2><div class="v-gap-s"></div>'
        f'<p class="v-note">{e(trace.decision_rationale if trace else "No engine trace for this case.")}</p></div>')
    if user:
        ident = meta["identities"].get(user.user_id, {})
        changes = [a for a in meta["audit_logs"] if a.get("user_id") == user.user_id]
        rows_html = ""
        for a in sorted(changes, key=lambda a: a.get("event_time", "")):
            field = a.get("field_name", "")
            mask = mask_email if field == "email" else mask_phone if field == "phone" else (lambda v: "hash " + v[:8] + "…" if len(v) > 12 else v)
            rows_html += (f'<tr{" class=v-after" if a.get("event_time", "") > cutoff else ""}><td class="num">{e(fmt_ts(a.get("event_time", "")))}</td>'
                          f'<td>{e(field)}</td><td class="mono">{e(mask(a.get("old_value", "")))}</td>'
                          f'<td class="mono g">{e(a.get("audit_id", ""))}</td></tr>')
        history = (f'<div class="v-scroll"><table class="v-t"><tr><th>Changed</th><th>Field</th><th>Earlier value</th><th>Source</th></tr>{rows_html}</table></div>'
                   if rows_html else '<div class="v-empty">No identity changes recorded for this person.</div>')
        identity_html = (
            '<div><h2 class="v-h2">Identity chain</h2>'
            '<p class="v-h2-note">Earlier identifiers are searched too: old systems may still hold them.</p>'
            f'<dl class="v-kv"><dt>Stable reference</dt><dd class="mono">{e(user.user_id)}</dd>'
            f'<dt>Current email</dt><dd class="mono">{e(mask_email(ident.get("email", "")))}</dd>'
            f'<dt>Current phone</dt><dd class="mono">{e(mask_phone(ident.get("phone", "")))}</dd>'
            f'<dt>Known identifiers</dt><dd>{plural(len(user.all_emails), "email")}, {plural(len(user.all_phones), "phone")}, '
            f'{plural(len(user.all_hashes), "hash", "hashes")}</dd></dl><div class="v-gap-s"></div>{history}</div>')
    else:
        identity_html = ('<div><h2 class="v-h2">Identity chain</h2><div class="v-gap-s"></div>'
                         '<div class="v-empty">The request email matched no current or historical identity in the searched records.</div></div>')
    show(f'<div class="v-card v-split">{request_html}{identity_html}</div>', 3)

    show('<div class="v-gap"></div>')
    section("Records at the cutoff", f"{plural(len(states), 'resource')} reconstructed for this person from evidence dated on or before the cutoff.", 4)
    if not states:
        show('<div class="v-empty">No records linked to this person were found in the searched evidence. That is not proof that none exist.</div>')
        return
    body = ""
    for i, rs in enumerate(sorted(states, key=lambda r: (not r.is_violation, r.system_id, r.resource_id))):
        seen = rs.observation.captured_at if rs.observation else meta["times"].get(rs.evidence_id, "")
        body += (f'<tr style="--i:{min(i, 15)}"><td class="mono">{e(rs.system_id)}</td><td class="mono">{e(rs.resource_id)}</td>'
                 f'<td>{e(rs.category.replace("_", " ").capitalize())}</td><td>{e(rs.state.capitalize())}</td>'
                 f'<td>{pill("Needs action", "emb") if rs.is_violation else pill("As required", "neu")}</td>'
                 f'<td class="mono">{e(rs.evidence_id or "—")}</td><td class="r g">{e(fmt_ts(seen))}</td></tr>')
    show('<div class="v-card v-scroll"><table class="v-t"><tr><th>System</th><th>Resource</th><th>Category</th>'
         f'<th>State</th><th>Policy</th><th>Evidence</th><th class="r">Observed</th></tr>{body}</table></div>', 5)


# =====================================================================
# View 3: Evidence & remediation
# =====================================================================
def render_evidence(case_id: str, row: Dict[str, Any], meta: Dict[str, Any], agent: DeletionAuditAgent) -> None:
    req = meta["requests"].get(case_id, {})
    status, steps = row["status"], row["steps"]
    cutoff = req.get("audit_at", "")
    by_phase = {p: [s for s in steps if s.get("phase") == p] for p in ("FINDING", "REMEDIATION", "VERIFICATION")}

    if status == "INCOMPLETE":
        sub = (f"<b>{plural(len(by_phase['FINDING']), 'finding')}</b> with evidence, "
               f"<b>{plural(len(by_phase['REMEDIATION']), 'action')}</b> proposed (none executed), "
               f"<b>{plural(len(by_phase['VERIFICATION']), 'check')}</b> to run afterwards.")
    elif status == "COMPLETE":
        sub = f"No remediation needed. <b>{plural(len(by_phase['VERIFICATION']), 'check')}</b> backed by evidence at the cutoff."
    else:
        sub = "No deletion workflow is authorised, so the plan is empty by contract."

    trace = case_context(agent, req)["trace"]
    record = {
        "case_id": case_id, "email_masked": mask_email(req.get("email", "")),
        "requested_at": req.get("requested_at"), "reported_status": req.get("reported_status"),
        "reported_at": req.get("reported_at"), "audit_at": cutoff, "deletion_status": status,
        "engine_rationale": trace.decision_rationale if trace else "", "steps": steps,
    }
    action = title_row("Evidence & remediation", case_id, sub, verdict_pill(status))
    with action:
        st.download_button("Download case record", json.dumps(record, indent=2, ensure_ascii=False),
                           file_name=f"{case_id}_audit_record.json", mime="application/json", width="stretch")

    show('<div class="v-gap"></div>')
    section("Ordered plan", "The exact steps written to output.csv, in contract order.", 1)
    if not steps:
        show('<div class="v-empty">No steps. A request that does not authorise deletion gets an empty plan.</div>')
    else:
        heads = {
            "FINDING": ("Findings", "observed at the cutoff"),
            "REMEDIATION": ("Remediation", "proposed, not executed"),
            "VERIFICATION": ("Verification", "evidence at the cutoff" if status == "COMPLETE" else "to run after remediation"),
        }
        body = ""
        for phase, items in by_phase.items():
            if not items:
                continue
            title, note = heads[phase]
            body += f'<tr class="v-phase"><td colspan="5">{title}<span>{len(items)} · {note}</span></td></tr>'
            for s in items:
                op = s.get("operation", "")
                ev = s.get("evidence_id")
                body += (f'<tr style="--i:{min(int(s.get("step_no", 0)), 20)}"><td class="r g" style="width:36px">{int(s.get("step_no", 0))}</td>'
                         f'<td>{e(OPERATION_LABEL.get(op, op))}<span class="v-op">{e(op)}</span></td>'
                         f'<td class="mono">{e(s.get("system_id", ""))}<br><span class="g">{e(s.get("resource_id", ""))}</span></td>'
                         f'<td>{e(s.get("state", "").capitalize())}</td>'
                         f'<td>{f"<span class=mono>{e(ev)}</span>" if ev else pill("Proposed", "dash")}</td></tr>')
        show('<div class="v-card v-scroll"><table class="v-t"><tr><th class="r">Step</th><th>Action</th>'
             f'<th>System and resource</th><th>State</th><th>Evidence</th></tr>{body}</table></div>', 2)

    show('<div class="v-gap"></div>')
    states = case_context(agent, req)["states"]
    resource_ids = {s.get("resource_id", "") for s in steps} | {rs.resource_id for rs in states}
    flows = [a for a in related_activities(meta, resource_ids) if a.get("event_type") in FLOW_EVENTS]
    section("Copy and restore paths", "Sync, export, backup and restore activity on this case's resources. "
            "Reported results are the system's claim, not proof.", 3)
    if not flows:
        show('<div class="v-empty">No sync, export or restore activity touches this case\'s resources in the activity stream.</div>')
    else:
        body = ""
        for a in flows:
            late = a.get("event_time", "") > cutoff
            source = pill("After cutoff", "neu") if late else f'<span class="mono">{e(a.get("activity_id", ""))}</span>'
            body += (f'<tr{" class=v-after" if late else ""}><td class="num">{e(fmt_ts(a.get("event_time", "")))}</td>'
                     f'<td>{e(a.get("event_type", "").replace("_", " ").capitalize())}</td>'
                     f'<td class="mono">{e(a.get("source_system", ""))} → {e(a.get("target_system", ""))}</td>'
                     f'<td class="mono">{e(a.get("resource_id", ""))}</td><td>{e(a.get("reported_result", "").capitalize())}</td>'
                     f'<td>{source}</td></tr>')
        show('<div class="v-card v-scroll"><table class="v-t"><tr><th>When</th><th>Event</th><th>From → to</th>'
             f'<th>Resource</th><th>Claimed result</th><th>Source</th></tr>{body}</table></div>', 4)

    show('<div class="v-gap"></div>')
    section("Evidence", i=5)
    diagnostics = agent.ingestor.diagnostics if agent.ingestor else {}
    obs_count = Counter(o.evidence_id for o in agent.ingestor.observations) if agent.ingestor else Counter()
    files = {f["file_id"]: f for f in meta["evidence_files"]}
    cited = sorted({s.get("evidence_id") for s in steps if s.get("evidence_id") in files}
                   | {rs.evidence_id for rs in states if rs.evidence_id in files})
    tab_case, tab_all = st.tabs([f"Cited in this case · {len(cited)}", f"All evidence files · {len(files)}"])
    with tab_case:
        if not cited:
            show('<div class="v-empty">This case cites no evidence files. Activity and audit-log citations appear in the plan above.</div>')
        else:
            pick = st.selectbox("Evidence file", cited, key=f"ev_{case_id}",
                                format_func=lambda f: f"{f} · {files[f].get('file_path', '').split('/')[-1]}")
            render_evidence_file(files[pick], diagnostics.get(pick, {}), obs_count[pick], cutoff)
    with tab_all:
        st.dataframe([{
            "File": f["file_id"],
            "Format": f.get("file_path", "").rsplit(".", 1)[-1].upper(),
            "Path": f.get("file_path", ""),
            "Origin": f.get("origin", ""),
            "Captured": fmt_ts(f.get("captured_at", "")),
            "Extraction": diagnostics.get(f["file_id"], {}).get("status", "not attempted").replace("_", " ").capitalize(),
            "Records extracted": obs_count[f["file_id"]],
        } for f in meta["evidence_files"]], hide_index=True, width="stretch", height=420)


def render_evidence_file(f: Dict[str, str], diag: Dict[str, Any], n_obs: int, cutoff: str) -> None:
    path = DATASET_DIR / f.get("file_path", "")
    status = diag.get("status", "not attempted")
    tone = {"parsed": "cob", "failed": "emb"}.get(status, "dash")
    after = f.get("captured_at", "") > cutoff
    show('<div class="v-card"><dl class="v-kv">'
         f'<dt>File</dt><dd class="mono">{e(f["file_id"])} · {e(f.get("file_path", ""))}</dd>'
         f'<dt>Origin</dt><dd>{e(f.get("origin", ""))}</dd>'
         f'<dt>Captured</dt><dd class="num">{e(fmt_ts(f.get("captured_at", "")))}{" · after this cutoff, not used" if after else ""}</dd>'
         f'<dt>Extraction</dt><dd>{pill(status.replace("_", " ").capitalize(), tone)} '
         f'<span class="g">{plural(n_obs, "record")} extracted{(" · " + e(diag["error"])) if diag.get("error") else ""}</span></dd>'
         '</dl></div>')
    if not path.exists():
        show('<div class="v-empty">The file is listed in the manifest but missing on disk.</div>')
    elif path.suffix in (".txt", ".log", ".json", ".sql"):
        with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
            excerpt = "".join(fh.readline() for _ in range(30))
        excerpt = EMAIL_RE.sub(lambda m: mask_email(m.group(0)), excerpt)
        st.code(PHONE_RE.sub(lambda m: mask_phone(m.group(0)), excerpt), language=None)
    elif path.suffix == ".png":
        st.image(str(path), width="stretch")
    else:
        show(f'<div class="v-empty">{e(path.suffix.upper().lstrip("."))} file, {path.stat().st_size:,} bytes. '
             'Its text is extracted by the engine; no preview here.</div>')


# =====================================================================
# Main
# =====================================================================
def main() -> None:
    st.set_page_config(page_title="Vanisight · See what deletion leaves behind", page_icon=str(LOGO_PATH),
                       layout="wide", initial_sidebar_state="auto")
    if "dark" not in st.session_state:
        st.session_state.dark = st.query_params.get("mode") == "dark"
    mode = "dark" if st.session_state.dark else "light"

    if not OUTPUT_PATH.exists():
        show(theme_css(mode))
        st.error("No audit output yet. Run `python code/main.py` from the repository root to write output.csv.")
        return
    output_mtime = OUTPUT_PATH.stat().st_mtime
    rows, meta = load_output_and_metadata(str(DATASET_DIR), str(OUTPUT_PATH), output_mtime)
    if not rows:
        show(theme_css(mode))
        st.error("output.csv has no rows. Run `python code/main.py` to regenerate it.")
        return
    agent = get_initialized_agent(str(DATASET_DIR))

    STATUS_BY_CASE.update({r["case_id"]: r["status"] for r in rows})
    by_id = {r["case_id"]: r for r in rows}
    slugs = dict(zip(["overview", "investigation", "evidence"], VIEWS))
    if "view" not in st.session_state:
        # First run of a session: honour a shared link such as ?view=investigation&case=case_131.
        st.session_state.view = slugs.get(st.query_params.get("view", ""), VIEWS[0])
        if st.query_params.get("case") in by_id:
            st.session_state.case = st.query_params["case"]
    if st.session_state.get("case") not in by_id:
        st.session_state.case = min(rows, key=queue_key)["case_id"]

    view, case_id = st.session_state.view, st.session_state.case
    if view != "Overview":
        st.session_state.setdefault("reviewed", set()).add(case_id)
    show(theme_css(mode))
    render_sidebar(rows, output_mtime)
    st.query_params.update(view={v: k for k, v in slugs.items()}[view], case=case_id)
    if mode == "dark":
        st.query_params["mode"] = "dark"
    else:
        st.query_params.pop("mode", None)
    if view == "Overview":
        render_overview(rows)
    elif view == "Investigation":
        render_investigation(case_id, by_id[case_id], meta, agent)
    else:
        render_evidence(case_id, by_id[case_id], meta, agent)


if __name__ == "__main__":
    main()
