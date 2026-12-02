"""Mock DigiLocker e-KYC with the shape of a masked Aadhaar response.

The provider function builds a sample envelope that includes a full number the
way a real payload would. The parser drops that number, the photo, and the
address before anything is stored. The database has no column for a full Aadhaar.
"""

from __future__ import annotations

import json
import re

from sqlalchemy.orm import Session

from app.integrity.police import clear_approved
from app.models import AuditLog, KycConsent, SeekerProfile, User

LABEL = "Simulated DigiLocker"
PURPOSE = "digilocker_ekyc"
VERSION = "kyc-v1"
MASK_RE = re.compile(r"^XXXX-XXXX-\d{4}$")
FULL_RE = re.compile(r"\d{12}")


class KycError(ValueError):
    pass


def mock_envelope(name: str, year: int, user_id: int) -> dict:
    """Sample DigiLocker-shaped document. The uid exists only in this dict."""
    last4 = f"{(user_id * 17 + 4096) % 10000:04d}"
    full = f"{(200000000000 + user_id * 97) % 1000000000000:012d}"
    if full[0] in "09":
        full = "2" + full[1:]
    return {
        "provider": "digilocker",
        "mode": "SIMULATED",
        "label": LABEL,
        "txn": f"DL-SIM-{user_id:06d}",
        "consent": True,
        "uid": full,
        "maskedAadhaar": f"XXXX-XXXX-{last4}",
        "poi": {"name": (name or "SEEKER").upper(), "dob": f"{int(year):04d}-01-01", "gender": "F"},
        "poa": {"dist": "Thanjavur", "state": "Tamil Nadu", "pc": "613001"},
        "Pht": "NOT-STORED",
    }


def parse_ekyc(raw: dict) -> dict:
    """Keep masked number, name, and year of birth. Drop everything else."""
    masked = str(raw.get("maskedAadhaar") or "")
    if not MASK_RE.match(masked):
        raise KycError("The simulated response did not include a masked Aadhaar")
    dob = str((raw.get("poi") or {}).get("dob") or "")
    year_text = dob[:4]
    if not year_text.isdigit():
        raise KycError("The simulated response did not include a year of birth")
    name = str((raw.get("poi") or {}).get("name") or "").strip()
    if not name:
        raise KycError("The simulated response did not include a name")
    parsed = {
        "provider": "simulated-digilocker",
        "label": LABEL,
        "masked_aadhaar": masked,
        "name": name,
        "year_of_birth": int(year_text),
        "txn": str(raw.get("txn") or ""),
    }
    if FULL_RE.search(json.dumps(parsed)):
        raise KycError("Refusing to keep a 12-digit number")
    return parsed


def start_kyc(db: Session, user: User, profile: SeekerProfile, consent: bool, year: int) -> dict:
    if not consent:
        raise KycError("Consent is required before the simulated DigiLocker check")
    if year < 1940 or year > 2015:
        raise KycError("Year of birth is out of range")
    db.add(KycConsent(user_id=user.id, action="grant", purpose=PURPOSE, version=VERSION))
    raw = mock_envelope(user.name, year, user.id)
    parsed = parse_ekyc(raw)
    profile.kyc_status = "verified"
    profile.kyc_masked = parsed["masked_aadhaar"]
    profile.kyc_name = parsed["name"]
    profile.kyc_year = parsed["year_of_birth"]
    profile.kyc_txn = parsed["txn"]
    profile.kyc_provider = parsed["provider"]
    _award_verified(profile)
    db.add(
        AuditLog(
            actor_id=user.id,
            action="kyc_grant",
            entity="seeker",
            entity_id=user.id,
            detail=f"{LABEL} {parsed['masked_aadhaar']} txn {parsed['txn']}",
        )
    )
    db.flush()
    stored = public_kyc(profile)
    blob = json.dumps(stored)
    if raw["uid"] in blob or FULL_RE.search(profile.kyc_masked or ""):
        raise KycError("Full Aadhaar was about to be stored")
    return stored


def withdraw_kyc(db: Session, user: User, profile: SeekerProfile) -> dict:
    profile.kyc_status = "withdrawn"
    profile.kyc_masked = ""
    profile.kyc_name = ""
    profile.kyc_year = 0
    profile.kyc_txn = ""
    profile.kyc_provider = ""
    _drop_badge(profile, "id_verified")
    clear_approved(db, user.id)
    db.add(KycConsent(user_id=user.id, action="withdraw", purpose=PURPOSE, version=VERSION))
    db.add(AuditLog(actor_id=user.id, action="kyc_withdraw", entity="seeker", entity_id=user.id, detail=LABEL))
    db.flush()
    return public_kyc(profile)


def public_kyc(profile: SeekerProfile) -> dict:
    verified = profile.kyc_status == "verified"
    return {
        "status": profile.kyc_status or "none",
        "verified": verified,
        "masked_aadhaar": profile.kyc_masked if verified else "",
        "name": profile.kyc_name if verified else "",
        "year_of_birth": profile.kyc_year if verified else 0,
        "txn": profile.kyc_txn if verified else "",
        "provider": profile.kyc_provider if verified else "",
        "label": LABEL,
        "label_ta": "உருவக டிஜிலாக்கர்",
        "disclaimer_en": "Simulated DigiLocker. No government system was contacted. The full Aadhaar number is not stored.",
        "disclaimer_ta": "உருவக டிஜிலாக்கர். எந்த அரசு அமைப்பையும் தொடர்பு கொள்ளவில்லை. முழு ஆதார் எண் சேமிக்கப்படவில்லை.",
    }


def _award_verified(profile: SeekerProfile) -> None:
    current = json.loads(profile.badges_json or "[]")
    if any(item.get("code") == "id_verified" for item in current):
        return
    current.append(
        {
            "code": "id_verified",
            "en": "ID verified (Simulated DigiLocker)",
            "ta": "அடையாளம் சரிபார்க்கப்பட்டது (உருவக டிஜிலாக்கர்)",
        }
    )
    profile.badges_json = json.dumps(current)


def _drop_badge(profile: SeekerProfile, code: str) -> None:
    current = json.loads(profile.badges_json or "[]")
    profile.badges_json = json.dumps([item for item in current if item.get("code") != code])
