"""Seeker sign-up accepts ages 18 to 60."""

import pytest
from pydantic import ValidationError

from app.schemas import AGE_TOO_YOUNG, OnboardingIn


def _body(age: int) -> dict:
    return {
        "name": "New seeker",
        "district_id": "thanjavur",
        "education": "ITI",
        "gender": "woman",
        "age": age,
        "years_experience": 0,
        "expected_wage": 12000,
        "shift": "day",
        "night_ok": False,
        "physical": 2,
        "setting": "indoor",
        "lodging_needed": False,
        "max_commute_km": 10,
        "supervision": "either",
        "team_size": "small",
        "consent": True,
        "skills": [{"code": "8152.02", "level": 2}],
        "answers": [],
    }


def test_seeker_signup_rejects_under_18_and_keeps_the_upper_bound():
    with pytest.raises(ValidationError) as young:
        OnboardingIn(**_body(17))
    text = str(young.value)
    assert "18 or older" in text
    assert "18 வயது" in text
    assert AGE_TOO_YOUNG in text

    assert OnboardingIn(**_body(18)).age == 18
    assert OnboardingIn(**_body(60)).age == 60

    with pytest.raises(ValidationError) as old:
        OnboardingIn(**_body(61))
    assert "18 or older" not in str(old.value)
