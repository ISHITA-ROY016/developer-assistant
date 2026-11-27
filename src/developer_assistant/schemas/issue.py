from typing import Literal
from pydantic import BaseModel, field_validator



class IssueAnalysis(BaseModel):
    priority: Literal["LOW", "MEDIUM", "HIGH"]
    category: str
    summary: str

    @field_validator("priority", mode="before")
    @classmethod
    def normalize_priority(cls, value):
        if isinstance(value, str):
            return value.strip().upper()
        return value


    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value