import csv
from pathlib import Path
from typing import Dict, List, Optional, Set


class IdentityRecord:
    def __init__(self, user_id: str, name: str, email: str, phone: str, email_hash: str, updated_at: str):
        self.user_id = user_id
        self.name = name
        self.email = email
        self.phone = phone
        self.email_hash = email_hash
        self.updated_at = updated_at
        self.all_emails: Set[str] = {email.lower()} if email else set()
        self.all_phones: Set[str] = {phone.strip()} if phone else set()
        self.all_hashes: Set[str] = {email_hash.lower()} if email_hash else set()


class IdentityResolver:
    """Resolves emails and identifiers to stable user_ids using current snapshot and audit log."""

    def __init__(self, identities_csv: Path, audit_log_csv: Path):
        self.users_by_id: Dict[str, IdentityRecord] = {}
        self.email_to_uid: Dict[str, str] = {}
        self.phone_to_uid: Dict[str, str] = {}
        self.hash_to_uid: Dict[str, str] = {}
        self._load(identities_csv, audit_log_csv)

    def _load(self, identities_csv: Path, audit_log_csv: Path):
        if identities_csv.exists():
            with identities_csv.open("r", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    uid = row["user_id"]
                    rec = IdentityRecord(
                        user_id=uid,
                        name=row.get("name", ""),
                        email=row.get("email", ""),
                        phone=row.get("phone", ""),
                        email_hash=row.get("email_hash", ""),
                        updated_at=row.get("updated_at", "")
                    )
                    self.users_by_id[uid] = rec
                    if rec.email:
                        self.email_to_uid[rec.email.lower()] = uid
                    if rec.phone:
                        self.phone_to_uid[rec.phone.strip()] = uid
                    if rec.email_hash:
                        self.hash_to_uid[rec.email_hash.lower()] = uid

        if audit_log_csv.exists():
            with audit_log_csv.open("r", encoding="utf-8-sig") as f:
                # Sort by event_time ascending to follow chronological history
                rows = list(csv.DictReader(f))
                rows.sort(key=lambda r: r.get("event_time", ""))
                for row in rows:
                    uid = row["user_id"]
                    field = row.get("field_name", "")
                    old_v = row.get("old_value", "")
                    new_v = row.get("new_value", "")
                    rec = self.users_by_id.get(uid)
                    if not rec:
                        continue
                    if field == "email":
                        if old_v:
                            self.email_to_uid[old_v.lower()] = uid
                            rec.all_emails.add(old_v.lower())
                        if new_v:
                            self.email_to_uid[new_v.lower()] = uid
                            rec.all_emails.add(new_v.lower())
                    elif field == "phone":
                        if old_v:
                            self.phone_to_uid[old_v.strip()] = uid
                            rec.all_phones.add(old_v.strip())
                        if new_v:
                            self.phone_to_uid[new_v.strip()] = uid
                            rec.all_phones.add(new_v.strip())
                    elif field == "email_hash":
                        if old_v:
                            self.hash_to_uid[old_v.lower()] = uid
                            rec.all_hashes.add(old_v.lower())
                        if new_v:
                            self.hash_to_uid[new_v.lower()] = uid
                            rec.all_hashes.add(new_v.lower())

    def resolve_email(self, email: str) -> Optional[IdentityRecord]:
        clean = (email or "").strip().lower()
        uid = self.email_to_uid.get(clean)
        if uid:
            return self.users_by_id.get(uid)
        return None

    def resolve_identifier(self, ident: str) -> Optional[IdentityRecord]:
        clean = (ident or "").strip()
        clean_lower = clean.lower()
        if clean_lower in self.users_by_id:
            return self.users_by_id[clean_lower]
        if clean in self.users_by_id:
            return self.users_by_id[clean]
        if clean_lower in self.email_to_uid:
            return self.users_by_id[self.email_to_uid[clean_lower]]
        if clean in self.phone_to_uid:
            return self.users_by_id[self.phone_to_uid[clean]]
        if clean_lower in self.hash_to_uid:
            return self.users_by_id[self.hash_to_uid[clean_lower]]
        return None
