"""Fairness dashboard v2. Every number is counted from rows. Nothing is typed in."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Base, EmployerProfile, Hire, IntegrityReport, Match, RelationshipConflict, SeekerProfile, Trial
from app.scoring.metrics import gini

TIER_COLUMNS = ("verification_tier", "employer_tier", "tier")
REACH_TABLES = ("reach_calls", "reach_outs", "reachout_calls", "voice_calls", "calls")


def fairness_v2(db: Session) -> dict:
    seekers = list(db.scalars(select(SeekerProfile)).all())
    matches = list(db.scalars(select(Match)).all())
    hires = list(db.scalars(select(Hire)).all())
    n_seekers = len(seekers) or 1
    exposures = [float(item.exposure) for item in seekers]
    ring_counts = {1: 0, 2: 0, 3: 0}
    ring_people: dict[int, set[int]] = {1: set(), 2: set(), 3: set()}
    fresher_matches = 0
    for match in matches:
        if match.ring in ring_counts:
            ring_counts[match.ring] += 1
            ring_people[match.ring].add(match.seeker_id)
        if match.first_time:
            fresher_matches += 1
    match_by_id = {match.id: match for match in matches}
    fresher_hires = sum(1 for hire in hires if match_by_id.get(hire.match_id) and match_by_id[hire.match_id].first_time)
    trial_rows = list(db.execute(select(Trial.state, func.count()).group_by(Trial.state)).all())
    trials = {state: count for state, count in trial_rows}
    reports = list(db.scalars(select(IntegrityReport)).all())
    return {
        "label": "SIMULATED",
        "population": "synthetic Thanjavur",
        "rings": {
            "matches": ring_counts,
            "seekers_covered": {str(ring): len(people) for ring, people in ring_people.items()},
            "coverage_share": {str(ring): round(len(people) / n_seekers, 4) for ring, people in ring_people.items()},
        },
        "fresher_share": {
            "matches": round(fresher_matches / len(matches), 4) if matches else 0.0,
            "match_count": fresher_matches,
            "hires": round(fresher_hires / len(hires), 4) if hires else 0.0,
            "hire_count": fresher_hires,
        },
        "exposure_gini": round(gini(exposures), 4) if seekers else 0.0,
        "tiers": tier_distribution(db),
        "reach_out": reach_out_block(db),
        "trials": {
            "by_state": trials,
            "total": sum(trials.values()),
        },
        "integrity": {
            "reports_open": sum(1 for row in reports if row.status == "open"),
            "reports_reviewed": sum(1 for row in reports if row.status == "reviewed"),
            "reports_actioned": sum(1 for row in reports if row.status == "actioned"),
            "conflicts": db.scalar(select(func.count()).select_from(RelationshipConflict)) or 0,
        },
    }


def tier_distribution(db: Session) -> dict:
    column = _tier_column()
    if column is None:
        return {
            "present": False,
            "rows": [],
            "note_en": "Employer tiers are not in this database.",
            "note_ta": "இந்த தரவுத்தளத்தில் முதலாளி அடுக்குகள் இல்லை.",
        }
    values = []
    for row in db.scalars(select(EmployerProfile)).all():
        raw = getattr(row, column)
        values.append("unset" if raw is None else str(raw))
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    total = len(values) or 1
    return {
        "present": True,
        "column": column,
        "rows": [
            {"tier": name, "count": count, "share": round(count / total, 4)}
            for name, count in sorted(counts.items())
        ],
        "note_en": "Counted from employer rows. SIMULATED population.",
        "note_ta": "முதலாளி வரிசைகளிலிருந்து எண்ணப்பட்டது. உருவக மக்கள் தொகை.",
    }


def reach_out_block(db: Session) -> dict:
    table = _reach_table()
    if table is None:
        return _empty_reach()
    columns = {col.name for col in table.columns}
    consent_col = next((name for name in ("consented", "consent", "pressed_1", "outcome", "status") if name in columns), None)
    rows = db.execute(select(table)).all()
    calls = len(rows)
    if consent_col is None or calls == 0:
        return {
            "present": True,
            "calls": calls,
            "consented": 0,
            "rate": None if calls == 0 else None,
            "note_en": "Reach-out rows are stored. A consent column was not found, so no rate is shown."
            if consent_col is None
            else "No Reach-out calls are stored.",
            "note_ta": "ரிச்-அவுட் வரிசைகள் உள்ளன. ஒப்புதல் நெடுவரிசை இல்லை, அதனால் விகிதம் காட்டப்படவில்லை."
            if consent_col is None
            else "ரிச்-அவுட் அழைப்புகள் இல்லை.",
        }
    consented = 0
    for row in rows:
        value = row._mapping.get(consent_col)
        if value in (True, 1, "1", "yes", "consented", "applied"):
            consented += 1
    return {
        "present": True,
        "calls": calls,
        "consented": consented,
        "rate": round(consented / calls, 4),
        "note_en": "Counted from stored Reach-out rows.",
        "note_ta": "சேமித்த ரிச்-அவுட் வரிசைகளிலிருந்து எண்ணப்பட்டது.",
    }


def _empty_reach() -> dict:
    return {
        "present": False,
        "calls": 0,
        "consented": 0,
        "rate": None,
        "note_en": "No Reach-out calls are stored.",
        "note_ta": "ரிச்-அவுட் அழைப்புகள் இந்த தரவுத்தளத்தில் இல்லை.",
    }


def _tier_column() -> str | None:
    columns = EmployerProfile.__table__.columns
    for name in TIER_COLUMNS:
        if name in columns:
            return name
    return None


def _reach_table():
    for name in REACH_TABLES:
        table = Base.metadata.tables.get(name)
        if table is not None:
            return table
    return None
