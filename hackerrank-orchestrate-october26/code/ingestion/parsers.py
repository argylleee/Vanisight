import base64
import csv
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, List, Optional, Set
import zlib

from code.identity.resolver import IdentityResolver
from code.ingestion import ocr


@dataclass
class Observation:
    evidence_id: str
    source_path: str
    source_type: str
    captured_at: str
    observed_at: str
    system_id: str
    resource_id: str
    data_category: str
    subject_refs: Set[str] = field(default_factory=set)
    observed_state: str = "PRESENT"
    exposed_fields: Set[str] = field(default_factory=set)
    details: Dict[str, Any] = field(default_factory=dict)
    file_captured_at: str = ""


def normalize_ref(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return s.lower() if "@" in s or s.startswith("user_") or len(s) == 64 else s


def extract_pdf_strings(file_path: Path) -> List[str]:
    """Pure stdlib PDF text extractor for ReportLab ASCII85+Flate streams."""
    try:
        data = file_path.read_bytes()
        extracted: List[str] = []
        pattern = rb"<<\s*[^>]*?/Filter\s*\[\s*/ASCII85Decode\s*/FlateDecode\s*\][^>]*?/Length\s+(\d+)\s*>>\s*stream[\r\n]+"
        for m in re.finditer(pattern, data):
            length = int(m.group(1))
            start = m.end()
            raw = data[start:start+length].rstrip(b"\r\n")
            t_idx = raw.find(b"~>")
            if t_idx != -1:
                raw = raw[:t_idx+2]
            if not raw.startswith(b"<~"):
                raw = b"<~" + raw
            try:
                decomp = base64.a85decode(raw, adobe=True)
                text = zlib.decompress(decomp).decode("latin-1", errors="ignore")
                for s in re.findall(r"\((.*?)\)\s*Tj", text):
                    extracted.append(s)
            except Exception:
                pass
        return extracted
    except Exception:
        return []


class EvidenceIngestor:
    """Parses all 94 evidence files and system activity into canonical observations."""

    def __init__(self, dataset_dir: Path, resolver: IdentityResolver):
        self.dataset_dir = dataset_dir
        self.resolver = resolver
        self.observations: List[Observation] = []
        self.diagnostics: Dict[str, Dict[str, Any]] = {}
        # Files that capture the whole customer-profile store (an empty one included): file_id -> manifest origin.
        # An account missing from such a capture is evidence that it was absent at that time.
        self.profile_snapshots: Dict[str, str] = {}
        self._origin: Dict[str, str] = {}
        self._ingest_all()

    def _add_obs(self, obs: Observation):
        if not obs.file_captured_at:
            obs.file_captured_at = obs.captured_at
        # Resolve subject refs to canonical user_id if possible
        uids = set()
        for ref in list(obs.subject_refs):
            rec = self.resolver.resolve_identifier(ref)
            if rec:
                uids.add(rec.user_id)
        obs.subject_refs.update(uids)
        self.observations.append(obs)

    def _ingest_all(self):
        manifest_path = self.dataset_dir / "evidence_files.csv"
        if not manifest_path.exists():
            return
        with manifest_path.open("r", encoding="utf-8-sig") as f:
            manifest_rows = list(csv.DictReader(f))

        # First, ingest system activity events (especially catalog links and worker events)
        self._ingest_system_activity()

        for m in manifest_rows:
            fid = m["file_id"]
            rel_path = m["file_path"]
            fpath = self.dataset_dir / rel_path
            captured_at = m.get("captured_at", "")
            self._origin[fid] = m.get("origin", "")
            ext = rel_path.rsplit(".", 1)[-1].lower()

            if not fpath.exists():
                self.diagnostics[fid] = {"status": "failed", "error": "file not found"}
                continue

            try:
                if ext == "json":
                    self._parse_json(fid, rel_path, fpath, captured_at)
                    self.diagnostics[fid] = {"status": "parsed"}
                elif ext == "sql":
                    self._parse_sql(fid, rel_path, fpath, captured_at)
                    self.diagnostics[fid] = {"status": "parsed"}
                elif ext in ("log", "txt"):
                    self._parse_log_or_txt(fid, rel_path, fpath, captured_at)
                    self.diagnostics[fid] = {"status": "parsed"}
                elif ext == "pdf":
                    self._parse_pdf(fid, rel_path, fpath, captured_at)
                    self.diagnostics[fid] = {"status": "parsed"}
                elif ext == "png":
                    if self._parse_png(fid, rel_path, fpath, captured_at):
                        self.diagnostics[fid] = {"status": "parsed"}
                    else:
                        self.diagnostics[fid] = {"status": "partially_parsed",
                                                 "note": "not OCR'd: pip install rapidocr-onnxruntime"}
                else:
                    self.diagnostics[fid] = {"status": "partially_parsed", "note": "unrecognized extension"}
            except Exception as e:
                self.diagnostics[fid] = {"status": "failed", "error": str(e)}

    def _ingest_system_activity(self):
        act_path = self.dataset_dir / "system_activity.csv"
        if not act_path.exists():
            return
        with act_path.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                aid = row["activity_id"]
                etime = row["event_time"]
                etype = row["event_type"]
                src = row["source_system"]
                tgt = row["target_system"]
                rid = row["resource_id"]
                res = row["reported_result"]
                details = row["details"]

                # Extract emails and user_ids from details
                refs = set()
                for em in re.findall(r"[\w\.-]+@[\w\.-]+\.\w+", details):
                    refs.add(em.lower())
                for uid in re.findall(r"\buser_\d+\b", details):
                    refs.add(uid)

                if etype == "LINK_RESOURCE_IDENTITY":
                    # Explicit catalog link: details contains exact email and user_id
                    obs = Observation(
                        evidence_id=aid,
                        source_path="system_activity.csv",
                        source_type="activity",
                        captured_at=etime,
                        observed_at=etime,
                        system_id=tgt,
                        resource_id=rid,
                        data_category="CATALOG_LINK",
                        subject_refs=refs,
                        observed_state="PRESENT",
                        details={"activity_id": aid, "details": details}
                    )
                    self._add_obs(obs)

    def _parse_json(self, fid: str, rel_path: str, fpath: Path, captured_at: str):
        with fpath.open("r", encoding="utf-8") as f:
            data = json.load(f)

        # 1. Snapshot bundles (e.g. customer_data_snapshot_bundle_*.json)
        for snap in data.get("snapshots", []):
            dstore = snap.get("data_store", "")
            coll = snap.get("collection", "")
            if str(coll).startswith("customer_profiles"):
                self.profile_snapshots[fid] = self._origin.get(fid, "")
            snap_time = snap.get("captured_at") or captured_at
            for rec in snap.get("records", []):
                rid = rec.get("resource_id") or rec.get("ticket_id") or rec.get("file_name")
                if not rid:
                    continue
                rec_time = rec.get("created_at") or rec.get("recorded_at") or snap_time
                refs = set()
                exposed = set()
                for k in ("customer_reference", "user_id", "owner_email", "email", "subject_reference",
                          "subject_selector", "uploaded_by", "requester_email"):
                    v = rec.get(k)
                    if v:
                        refs.add(normalize_ref(v))
                        if "@" in str(v):
                            exposed.add("email")
                if rec.get("phone"):
                    refs.add(str(rec["phone"]).strip())
                    exposed.add("phone")
                if rec.get("full_name") or rec.get("requester_name"):
                    exposed.add("full_name")
                if rec.get("email_hash"):
                    refs.add(str(rec["email_hash"]).lower())
                    exposed.add("email_hash")

                if isinstance(rec.get("document"), dict):
                    doc = rec["document"]
                    for k in ("customer_reference", "email", "user_id"):
                        v = doc.get(k)
                        if v:
                            refs.add(normalize_ref(v))
                            if "@" in str(v):
                                exposed.add("email")

                state = "PRESENT"
                if dstore == "integration_service" or "connector" in coll:
                    state = "ACTIVE" if rec.get("enabled") is True else "DISABLED"
                elif dstore == "backup_service" or "backup" in coll:
                    state = "ACTIVE" if rec.get("restore_allowed") is True else "BLOCKED"
                elif dstore == "analytics_platform" or "analytics" in coll:
                    state = "ANONYMIZED" if not exposed else "PRESENT"
                elif dstore == "support_platform" or "support" in coll:
                    state = "REDACTED" if not exposed else "PRESENT"
                elif dstore == "identity_service" or "tombstone" in rid:
                    state = "REDACTED" if not exposed else "PRESENT"

                obs = Observation(
                    evidence_id=fid,
                    source_path=rel_path,
                    source_type="json",
                    captured_at=snap_time,
                    observed_at=rec_time,
                    system_id=dstore,
                    resource_id=rid,
                    data_category=coll,
                    subject_refs=refs,
                    observed_state=state,
                    exposed_fields=exposed,
                    details=rec,
                    file_captured_at=captured_at
                )
                self._add_obs(obs)

        # 2. Service resource exports (e.g. service_resource_export_*.json)
        sexp = data.get("service_exports", {})
        for svc_name, svc_data in sexp.items():
            if not isinstance(svc_data, dict):
                continue
            for list_name, items in svc_data.items():
                if not isinstance(items, list):
                    continue
                for it in items:
                    rid = it.get("resource_id")
                    if not rid:
                        continue
                    obs_at = it.get("observed_at", captured_at)
                    refs = set()
                    exposed = set()
                    status_code = it.get("status_code")

                    # Handle nested profile or document
                    prof = it.get("profile")
                    if isinstance(prof, dict):
                        for k, v in prof.items():
                            if v:
                                refs.add(normalize_ref(v))
                                if k in ("email", "phone", "full_name", "email_hash"):
                                    exposed.add(k)

                    hits = it.get("hits", {})
                    if isinstance(hits, dict):
                        for doc in hits.get("documents", []):
                            for k, v in doc.items():
                                if v:
                                    refs.add(normalize_ref(v))
                                    if k in ("email", "phone", "display_name", "email_hash"):
                                        exposed.add(k)

                    for k in ("customer_reference", "email", "customer_email", "owner_email",
                              "requester_email", "subject_reference", "query"):
                        v = it.get(k)
                        if v:
                            refs.add(normalize_ref(v))
                            if "@" in str(v):
                                exposed.add("email")
                    if it.get("phone"):
                        refs.add(str(it["phone"]).strip())
                        exposed.add("phone")
                    if it.get("email_hash"):
                        refs.add(str(it["email_hash"]).lower())
                        exposed.add("email_hash")

                    state = "PRESENT"
                    if status_code == 404 or it.get("profile") is None and status_code is not None:
                        state = "ABSENT"
                    elif svc_name == "integration_service":
                        state = "ACTIVE" if it.get("enabled") is True else "DISABLED"
                    elif svc_name == "backup_service":
                        state = "ACTIVE" if it.get("restore_allowed") is True else "BLOCKED"
                    elif svc_name == "analytics_platform":
                        state = "ANONYMIZED" if not exposed else "PRESENT"
                    elif svc_name == "support_platform":
                        state = "REDACTED" if not exposed else "PRESENT"
                    elif svc_name == "identity_service" or "tombstone" in rid:
                        state = "REDACTED" if not exposed else "PRESENT"

                    obs = Observation(
                        evidence_id=fid,
                        source_path=rel_path,
                        source_type="json",
                        captured_at=obs_at,
                        observed_at=obs_at,
                        system_id=svc_name,
                        resource_id=rid,
                        data_category=list_name,
                        subject_refs=refs,
                        observed_state=state,
                        exposed_fields=exposed,
                        details=it
                    )
                    self._add_obs(obs)

        # 3. Simple list-based JSONs (customer_export_jobs, customer_analytics_report, etc.)
        for rec in data.get("records", []):
            rid = rec.get("resource_id") or rec.get("file_name")
            if not rid:
                continue
            rec_time = rec.get("created_at") or rec.get("recorded_at") or captured_at
            refs = set()
            exposed = set()
            for k in ("owner_email", "email", "customer_reference", "user_id", "subject_reference"):
                v = rec.get(k)
                if v:
                    refs.add(normalize_ref(v))
                    if "@" in str(v):
                        exposed.add("email")
            if rec.get("phone"):
                refs.add(str(rec["phone"]).strip())
                exposed.add("phone")
            if rec.get("email_hash"):
                refs.add(str(rec["email_hash"]).lower())
                exposed.add("email_hash")

            sys_id = rec.get("system") or data.get("collection") or "export_service"
            obs = Observation(
                evidence_id=fid,
                source_path=rel_path,
                source_type="json",
                captured_at=captured_at,
                observed_at=rec_time,
                system_id=sys_id,
                resource_id=rid,
                data_category=data.get("collection", "RECORDS"),
                subject_refs=refs,
                observed_state="PRESENT",
                exposed_fields=exposed,
                details=rec
            )
            self._add_obs(obs)

    def _parse_sql(self, fid: str, rel_path: str, fpath: Path, captured_at: str):
        con = sqlite3.connect(":memory:")
        try:
            sql_content = fpath.read_text(encoding="utf-8")
            con.executescript(sql_content)

            scope_times: Dict[str, str] = {}
            try:
                for row in con.execute("SELECT origin_system, captured_at FROM snapshot_scope"):
                    scope_times[row[0]] = row[1]
            except Exception:
                pass

            # Check tables
            for (tbl,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                if tbl.startswith("customer_profiles"):
                    self.profile_snapshots[fid] = self._origin.get(fid, "")
                if tbl == "snapshot_scope":
                    continue
                cols = [r[1] for r in con.execute(f'PRAGMA table_info("{tbl}")')]
                for row in con.execute(f'SELECT * FROM "{tbl}"'):
                    rdict = dict(zip(cols, row))
                    rid = rdict.get("resource_id")
                    updated_at = rdict.get("updated_at") or rdict.get("indexed_at") or captured_at
                    refs = set()
                    exposed = set()

                    if "record_json" in rdict:
                        # Replica record_json table
                        try:
                            rj = json.loads(rdict["record_json"])
                            # Identifiers can sit one level down, e.g. a search entry's "document".
                            for part in [rj] + [v for v in rj.values() if isinstance(v, dict)]:
                                for k in ("customer_reference", "user_id", "email", "owner_email", "customer_email",
                                          "requester_email", "subject_reference"):
                                    v = part.get(k)
                                    if v:
                                        refs.add(normalize_ref(v))
                                        if "@" in str(v):
                                            exposed.add("email")
                                if part.get("phone") or part.get("owner_phone") or part.get("requester_phone"):
                                    exposed.add("phone")
                        except Exception:
                            pass
                    else:
                        for k in ("customer_reference", "user_id", "email", "owner_email", "customer_email",
                                  "requester_email", "subject_reference"):
                            v = rdict.get(k)
                            if v:
                                refs.add(normalize_ref(v))
                                if "@" in str(v):
                                    exposed.add("email")
                        if rdict.get("phone") or rdict.get("owner_phone") or rdict.get("requester_phone"):
                            exposed.add("phone")
                        if rdict.get("full_name") or rdict.get("requester_name") or rdict.get("display_name"):
                            exposed.add("full_name")
                        if rdict.get("email_hash"):
                            exposed.add("email_hash")

                    # Determine system_id
                    sys_id = "account_service"
                    if "search" in tbl:
                        sys_id = "search_service"
                    elif "analytics" in tbl:
                        sys_id = "analytics_platform"
                    elif "support" in tbl:
                        sys_id = "support_platform"
                    elif "connector" in tbl:
                        sys_id = "integration_service"
                    elif "backup" in tbl:
                        sys_id = "backup_service"
                    elif "export" in tbl:
                        sys_id = "export_service"
                    elif "security" in tbl:
                        sys_id = "security_service"

                    snap_time = scope_times.get(sys_id) or updated_at or captured_at

                    state = "PRESENT"
                    if "connector" in tbl:
                        state = "ACTIVE" if rdict.get("enabled") in (1, "true", "TRUE", True) else "DISABLED"
                    elif "backup" in tbl:
                        state = "ACTIVE" if rdict.get("restore_allowed") in (1, "true", "TRUE", True) else "BLOCKED"
                    elif "analytics" in tbl:
                        state = "ANONYMIZED" if not exposed else "PRESENT"
                    elif "support" in tbl:
                        state = "REDACTED" if not exposed else "PRESENT"
                    elif "tombstone" in rid:
                        state = "REDACTED" if not exposed else "PRESENT"

                    obs = Observation(
                        evidence_id=fid,
                        source_path=rel_path,
                        source_type="sql",
                        captured_at=snap_time,
                        observed_at=updated_at,
                        system_id=sys_id,
                        resource_id=rid,
                        data_category=tbl,
                        subject_refs=refs,
                        observed_state=state,
                        exposed_fields=exposed,
                        details=rdict
                    )
                    self._add_obs(obs)
        finally:
            con.close()

    KV_REF_KEYS = ("lookup_key", "subject_key", "subject_ref", "matched_value", "customer_email", "email",
                   "correlation_key", "subject_reference")

    @classmethod
    def _kv_refs(cls, line: str) -> Set[str]:
        refs = set()
        for key in cls.KV_REF_KEYS:
            m_val = re.search(rf'\b{key}=["\']?([^"\'\s]+)["\']?', line)
            if m_val:
                v = m_val.group(1).strip()
                if v and v != "null":
                    refs.add(normalize_ref(v))
        return refs

    def _parse_log_or_txt(self, fid: str, rel_path: str, fpath: Path, captured_at: str):
        lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()

        # A lookup is logged as a "*_started" line naming the person and a result line naming the resource,
        # joined by trace_id; collect each trace's identifiers so the result line can carry them.
        trace_refs: Dict[str, Set[str]] = {}
        for line in lines:
            line_clean = line.strip().replace('\\"', '"')
            m_tr = re.search(r'trace_id=["\']?([A-Za-z0-9_\-]+)', line_clean)
            if m_tr:
                trace_refs.setdefault(m_tr.group(1), set()).update(self._kv_refs(line_clean))

        for line in lines:
            line_str = line.strip()
            if not line_str or line_str.startswith("#"):
                continue

            # Pipe format (evidence_03 handover)
            if ("|" in line_str and line_str.startswith("- ")) or ("|" in line_str and " - " in line_str):
                parts = [p.strip() for p in line_str.lstrip("- ").split("|")]
                if len(parts) >= 6:
                    ts, sys_id, rid, cat, res_state, subj = parts[:6]
                    state = "ABSENT" if res_state in ("NOT_FOUND", "DELETED") else ("ACTIVE" if res_state == "ACTIVE" else "PRESENT")
                    if res_state == "ANONYMIZED":
                        state = "ANONYMIZED"
                    elif res_state in ("BLOCKED", "DISABLED"):
                        state = "BLOCKED" if sys_id == "backup_service" else "DISABLED"
                    elif res_state == "REDACTED":
                        state = "REDACTED"

                    obs = Observation(
                        evidence_id=fid,
                        source_path=rel_path,
                        source_type="txt",
                        captured_at=captured_at,
                        observed_at=ts,
                        system_id=sys_id,
                        resource_id=rid,
                        data_category=cat,
                        subject_refs={normalize_ref(subj)},
                        observed_state=state,
                        details={"line": line_str},
                        file_captured_at=captured_at
                    )
                    self._add_obs(obs)
                continue

            # JSON lines format (evidence_06, evidence_34, etc.)
            if "{" in line_str and "}" in line_str:
                j_idx = line_str.find("{")
                try:
                    jd = json.loads(line_str[j_idx:])
                    rid = jd.get("resource_id")
                    if rid:
                        sys_id = jd.get("service") or jd.get("logger") or "account_service"
                        m_ts = re.search(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", line_str)
                        log_time = m_ts.group(0) if m_ts else (jd.get("event_time") or captured_at)
                        refs = set()
                        for k in ("lookup_key", "subject_ref", "subject_key", "matched_value", "correlation_key", "email", "customer_email"):
                            v = jd.get(k)
                            if v and v != "null":
                                refs.add(normalize_ref(v))
                        state = "PRESENT"
                        http_st = jd.get("http_status")
                        if http_st in ("404", 404) or jd.get("rows") in ("0", 0):
                            state = "ABSENT"
                        elif jd.get("enabled") in ("false", False):
                            state = "DISABLED"
                        elif jd.get("enabled") in ("true", True):
                            state = "ACTIVE"
                        elif jd.get("restore_allowed") in ("false", False):
                            state = "BLOCKED"
                        elif jd.get("restore_allowed") in ("true", True):
                            state = "ACTIVE"
                        elif jd.get("result") == "anonymized":
                            state = "ANONYMIZED"
                        elif jd.get("integrity_check") == "passed":
                            state = "PRESENT"
                        obs = Observation(
                            evidence_id=fid,
                            source_path=rel_path,
                            source_type="log",
                            captured_at=captured_at,
                            observed_at=log_time,
                            system_id=sys_id,
                            resource_id=rid,
                            data_category="LOG_TRACE",
                            subject_refs=refs,
                            observed_state=state,
                            details=jd,
                            file_captured_at=captured_at
                        )
                        self._add_obs(obs)
                        continue
                except Exception:
                    pass

            # Key-value / log format (with unescaped quotes)
            line_clean = line_str.replace('\\"', '"')
            m_rid = re.search(r'resource_id=["\']?([A-Za-z0-9_]+)["\']?', line_clean)
            if not m_rid:
                continue
            rid = m_rid.group(1)
            # A request line says nothing about the record's state; its result line does.
            if re.search(r'event=["\']?[A-Za-z0-9_]+_started\b', line_clean):
                continue

            m_ts = re.search(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", line_clean)
            log_time = m_ts.group(0) if m_ts else captured_at

            m_svc = re.search(r'service=["\']?([A-Za-z0-9_]+)["\']?', line_clean) or re.search(r'function=["\']?([A-Za-z0-9_]+)["\']?', line_clean) or re.search(r'\[([a-z_]+)\]', line_clean)
            sys_id = m_svc.group(1) if m_svc else "account_service"

            refs = self._kv_refs(line_clean)
            m_tr = re.search(r'trace_id=["\']?([A-Za-z0-9_\-]+)', line_clean)
            if m_tr:
                refs |= trace_refs.get(m_tr.group(1), set())

            state = "PRESENT"
            if "http_status=404" in line_clean or 'http_status="404"' in line_clean or 'rows="0"' in line_clean or 'rows=0' in line_clean or 'result="not_found"' in line_clean:
                state = "ABSENT"
            elif 'enabled="true"' in line_clean or 'enabled=true' in line_clean:
                state = "ACTIVE"
            elif 'enabled="false"' in line_clean or 'enabled=false' in line_clean:
                state = "DISABLED"
            elif 'restore_allowed=false' in line_clean or 'decision="deny"' in line_clean:
                state = "BLOCKED"
            elif 'restore_allowed=true' in line_clean or 'eligible="true"' in line_clean:
                state = "ACTIVE"
            elif 'direct_identifiers="0"' in line_clean or 'direct_identifiers=0' in line_clean:
                state = "ANONYMIZED"
            elif 'message_read' in line_clean and '[REDACTED]' in line_clean:
                state = "REDACTED"
            elif 'marker_found=false' in line_clean:
                state = "PRESENT"

            obs = Observation(
                evidence_id=fid,
                source_path=rel_path,
                source_type="log",
                captured_at=captured_at,
                observed_at=log_time,
                system_id=sys_id,
                resource_id=rid,
                data_category="LOG_TRACE",
                subject_refs=refs,
                observed_state=state,
                details={"line": line_clean},
                file_captured_at=captured_at
            )
            self._add_obs(obs)

    def _parse_pdf(self, fid: str, rel_path: str, fpath: Path, captured_at: str):
        strings = extract_pdf_strings(fpath)
        full_text = " ".join(strings)
        refs = set()
        for em in re.findall(r"[\w\.-]+@[\w\.-]+\.\w+", full_text):
            refs.add(em.lower())
        for uid in re.findall(r"\buser_\d+\b", full_text):
            refs.add(uid)

        # Look for resource IDs in strings
        for rid in re.findall(r"\b(?:account|analytics|audit_record|backup|data_flow|export|legal_hold|object|search|support|tombstone)_[A-Za-z0-9_]+\b", full_text):
            sys_id = "support_platform" if "support" in rid else ("export_service" if "export" in rid else ("security_service" if "audit_record" in rid else "legal_service"))
            obs = Observation(
                evidence_id=fid,
                source_path=rel_path,
                source_type="pdf",
                captured_at=captured_at,
                observed_at=captured_at,
                system_id=sys_id,
                resource_id=rid,
                data_category="DOCUMENT",
                subject_refs=refs,
                observed_state="PRESENT",
                details={"pdf_text": full_text[:200]},
                file_captured_at=captured_at
            )
            self._add_obs(obs)

    SCREEN_RESOURCE_RE = re.compile(
        r"\b(?:account|analytics|support|search|export|tombstone|audit_record|legal_hold|object|marketing)_\d+\b")
    SCREEN_PERSON_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|\buser_\d+\b")

    def _parse_png(self, fid: str, rel_path: str, fpath: Path, captured_at: str) -> bool:
        """Records shown on an app screenshot, linked to the person shown with them. False when OCR is unavailable.

        A screen about one person links every record on it to that person; a list of several people links a record
        only to the identifiers on its own row. Flows and backups are skipped: the screens do not state reliably
        whether they are enabled or blocked, and a shown record is all a screenshot proves.
        """
        rows = ocr.read_rows(fpath)
        if rows is None:
            return False
        people_on_screen = {p for row in rows for p in self.SCREEN_PERSON_RE.findall(row)}
        persons = {(self.resolver.resolve_identifier(p).user_id if self.resolver.resolve_identifier(p) else p)
                   for p in people_on_screen}
        single_subject = len(persons) == 1
        for row in rows:
            row_people = set(self.SCREEN_PERSON_RE.findall(row))
            refs = people_on_screen if single_subject else row_people
            if not refs:
                continue
            for rid in sorted(set(self.SCREEN_RESOURCE_RE.findall(row))):
                self._add_obs(Observation(
                    evidence_id=fid,
                    source_path=rel_path,
                    source_type="png",
                    captured_at=captured_at,
                    observed_at=captured_at,
                    system_id="",
                    resource_id=rid,
                    data_category="SCREENSHOT",
                    subject_refs={normalize_ref(r) for r in refs},
                    observed_state="PRESENT",
                    details={"ocr_row": row},
                    file_captured_at=captured_at
                ))
        return True
