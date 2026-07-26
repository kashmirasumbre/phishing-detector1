from pydantic import BaseModel, Field
from typing import Optional, List


class CheckUrlRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)


class Reason(BaseModel):
    feature: str
    contribution: float


class CheckUrlResponse(BaseModel):
    url: str
    verdict: str          # "phishing" | "legit"
    confidence: float      # 0-1, probability of phishing
    top_reasons: List[Reason]
    model_version: str


class ReportRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    reported_as: str = Field(..., pattern="^(false_positive|false_negative)$")
    comment: Optional[str] = Field(None, max_length=500)


class StatsResponse(BaseModel):
    total_checked: int
    phishing_caught: int
    legit_passed: int
    reports_received: int
    avg_confidence: float
