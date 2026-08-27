from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ContextEnum(str, Enum):
    chat = "chat"
    course_review = "course_review"
    comment = "comment"


class CategoryEnum(str, Enum):
    clean = "clean"
    profanity = "profanity"
    spam = "spam"
    harassment = "harassment"
    other = "other"


class SourceEnum(str, Enum):
    cache = "cache"
    rule_based = "rule_based"
    gemini_llm = "gemini_llm"


class ConfidenceEnum(str, Enum):
    high = "high"
    low = "low"


class ModerationRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000, description="Message text to moderate")
    user_id: str = Field(..., min_length=1, description="Caller identifier, used for rate limiting")
    context: Optional[ContextEnum] = Field(
        default=None, description="Optional context: chat | course_review | comment"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "text": "yaar ye class bakwas thi",
                "user_id": "user_10432",
                "context": "course_review",
            }
        }


class ModerationResponse(BaseModel):
    is_flagged: bool
    category: CategoryEnum
    cleaned_text: str
    explanation: str
    source: SourceEnum
    confidence: ConfidenceEnum

    class Config:
        json_schema_extra = {
            "example": {
                "is_flagged": True,
                "category": "profanity",
                "cleaned_text": "yaar ye class ****** thi",
                "explanation": "Contains a Hinglish profanity term",
                "source": "rule_based",
                "confidence": "high",
            }
        }
