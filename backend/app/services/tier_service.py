"""Employer tier ladder. The tier sets a trust prior and a badge. It never drops a seeker.

Tier 1 and Tier 2 checks are simulated shape checks. The number is not stored.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Anchor, EmployerProfile, Vouch, utcnow
from app.scoring.trust import tier_prior, trust_band, trust_score

NOTICE = "We verify trust, not tax. Data is used only for matching, never for enforcement."
SIMULATED = "Simulated"

# Posting caps for a shop. They limit the shop, not who can be matched to it.
TIER_POLICY = {
    0: {"max_open_jobs": 2, "max_openings": 3, "trial_days_min": 1},
    1: {"max_open_jobs": 8, "max_openings": 10, "trial_days_min": 0},
    2: {"max_open_jobs": 30, "max_openings": 20, "trial_days_min": 0},
}

TIER_LABEL = {
    0: "Tier 0 · Local Vouched",
    1: "Tier 1 · Udyam",
    2: "Tier 2 · GST or EPFO",
}

_GST = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")
_UDYAM = re.compile(r"^UDYAM-[A-Z]{2}-\d{2}-\d{7}$")
_EPFO = re.compile(r"^[A-Z]{2}/[A-Z]{3}/\d{5,7}$")


class TierError(ValueError):
    pass


def label_for(tier: int | None) -> str:
    if tier is None:
        return ""
    return TIER_LABEL.get(int(tier), "")


def shape_ok(kind: str, value: str) -> bool:
    """Simulated register shape. The caller must not store `value`."""
    text = (value or "").strip().upper()
    if kind == "udyam":
        return bool(_UDYAM.match(text))
    if kind == "gst":
        return bool(_GST.match(text)) and not text.endswith("ZZ")
    if kind == "epfo":
        return bool(_EPFO.match(text))
    return False


def check_posting(tier: int | None, trial_days: int, openings: int, open_jobs: int) -> None:
    """Raise TierError when a shop is past its own cap. Seekers are not mentioned."""
    if tier is None:
        raise TierError("Finish shop verification before posting")
    policy = TIER_POLICY[int(tier)]
    if int(trial_days) < policy["trial_days_min"]:
        raise TierError("Tier 0 shops include at least 1 paid trial day")
    if int(openings) > policy["max_openings"]:
        raise TierError(f"This tier can post at most {policy['max_openings']} openings on a job")
    if int(open_jobs) >= policy["max_open_jobs"]:
        raise TierError(f"This tier can have {policy['max_open_jobs']} open jobs")


def apply_tier(profile: EmployerProfile, tier: int) -> dict:
    """Set the trust prior from the tier and forget any register number."""
    alpha, beta = tier_prior(tier)
    profile.tier = int(tier)
    profile.verified = True
    profile.trust_alpha0 = alpha
    profile.trust_beta0 = beta
    profile.trust_alpha = alpha
    profile.trust_beta = beta
    profile.trust_score = trust_score(alpha, beta)
    profile.gstin = ""
    profile.udyam = ""
    profile.epfo_id = ""
    profile.aadhaar_masked = ""
    record = {
        "mode": "SIMULATED",
        "banner": SIMULATED,
        "tier": int(tier),
        "label": label_for(tier),
        "notice": NOTICE,
        "trust_prior": {"alpha": alpha, "beta": beta},
        "trust_score": profile.trust_score,
        "trust_band": trust_band(profile.trust_score),
    }
    return record


def record_vouch(db: Session, profile: EmployerProfile, anchor: Anchor, voucher_name: str, note: str) -> Vouch:
    name = voucher_name.strip()
    if len(name) < 2:
        raise TierError("Name the person who vouches for this shop")
    row = Vouch(
        anchor_id=anchor.id,
        employer_id=profile.user_id,
        voucher_name=name,
        note=note.strip(),
    )
    db.add(row)
    db.flush()
    return row


def revoke_vouch(db: Session, vouch: Vouch, reason: str) -> Vouch:
    """Mark a vouch revoked. A Tier 0 shop with no live vouch is no longer verified."""
    if vouch.revoked:
        raise TierError("That vouch is already revoked")
    vouch.revoked = True
    vouch.revoked_at = utcnow()
    vouch.revoked_reason = (reason or "").strip() or "Revoked by the district desk"
    profile = db.get(EmployerProfile, vouch.employer_id)
    if profile is not None and profile.tier == 0:
        live = db.scalars(
            select(Vouch).where(Vouch.employer_id == profile.user_id, Vouch.revoked.is_(False), Vouch.id != vouch.id)
        ).all()
        if not live:
            profile.verified = False
            profile.tier = None
    return vouch
