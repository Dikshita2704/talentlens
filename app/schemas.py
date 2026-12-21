from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from . import config


class AnalyzeRequest(BaseModel):
    title: str = Field("", max_length=120)
    description: str

    @field_validator("description")
    @classmethod
    def check_length(cls, v: str) -> str:
        v = v.strip()
        if len(v) < config.MIN_JD_CHARS:
            raise ValueError(f"Job description is too short. Paste at least {config.MIN_JD_CHARS} characters.")
        if len(v) > config.MAX_JD_CHARS:
            raise ValueError(f"Job description is too long. Keep it under {config.MAX_JD_CHARS:,} characters.")
        return v


class AnalyzeResponse(BaseModel):
    required_skills: list[str]
    nice_skills: list[str]
    min_years: Optional[float]
    warnings: list[str]


class StatusUpdate(BaseModel):
    status: Literal["pending", "shortlisted", "rejected"]
