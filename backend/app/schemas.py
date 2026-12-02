"""Request bodies. Responses are plain dicts built next to the route that owns them."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class OtpRequest(BaseModel):
    phone: str
    role: str


class OtpVerify(BaseModel):
    phone: str
    otp: str
    role: str
    name: str = ""
    company_name: str = ""
    district_id: str = "thanjavur"
    device_id: str = ""


class SkillIn(BaseModel):
    code: str
    level: int = Field(ge=1, le=5)


class AnswerIn(BaseModel):
    question_id: str
    answer: str


AGE_TOO_YOUNG = "You must be 18 or older to sign up. பதிவு செய்ய 18 வயது நிரம்பியிருக்க வேண்டும்."


class OnboardingIn(BaseModel):
    name: str
    district_id: str
    education: str
    gender: str
    age: int = Field(le=60)

    @field_validator("age")
    @classmethod
    def at_least_18(cls, value: int) -> int:
        if value < 18:
            raise ValueError(AGE_TOO_YOUNG)
        return value
    years_experience: int = Field(ge=0, le=40)
    expected_wage: int = Field(ge=0, le=200000)
    shift: str
    night_ok: bool
    physical: int = Field(ge=1, le=5)
    setting: str
    lodging_needed: bool
    max_commute_km: int = Field(ge=0, le=200)
    supervision: str
    team_size: str
    consent: bool
    skills: list[SkillIn]
    free_text_skill: str = ""
    answers: list[AnswerIn]


class ConsentIn(BaseModel):
    consent: bool


class CheckinIn(BaseModel):
    mood: str
    note: str = ""


class FeedbackIn(BaseModel):
    hire_id: int
    week: int
    rating: int = Field(ge=1, le=5)
    comment: str = ""


class VerifyIn(BaseModel):
    aadhaar: str = ""
    gstin: str = ""
    udyam: str = ""
    epfo_id: str = ""


class TierIn(BaseModel):
    tier: int = Field(ge=0, le=2)
    anchor_id: int | None = None
    voucher_name: str = ""
    note: str = ""
    place_id: str = ""
    udyam: str = ""
    gstin: str = ""
    epfo_id: str = ""


class ChatIn(BaseModel):
    message: str
    lang: str = "en"


class MapIn(BaseModel):
    text: str
    level: int = 2


class RadiusIn(BaseModel):
    priority_radius_km: int = Field(ge=5, le=20)
    outside_zone_ok: bool = False
    place_id: str = ""
    lat: float | None = None
    lng: float | None = None


class TrialFundIn(BaseModel):
    upi_ref: str = Field(min_length=4, max_length=80)


class TrialRateIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = ""


class TrialCancelIn(BaseModel):
    reason: str = ""


class TrialNoShowIn(BaseModel):
    by: str
