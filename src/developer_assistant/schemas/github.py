
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RepositoryInput(BaseModel):
    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)

    @field_validator("owner", "repo")
    @classmethod
    def validate_names(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
            raise ValueError("Invalid GitHub owner or repository name.")

        if value in {".", ".."}:
            raise ValueError("Invalid GitHub owner or repository name.")

        return value


class ListIssuesInput(RepositoryInput):
    state: Literal["open", "closed", "all"] = "open"


class IssueNumberInput(RepositoryInput):
    issue_number: int = Field(gt=0)


class ListPullRequestsInput(RepositoryInput):
    state: Literal["open", "closed", "all"] = "open"


class PullRequestInput(RepositoryInput):
    pull_number: int = Field(gt=0)


class RepositoryContentsInput(RepositoryInput):
    path: str = Field(default="", max_length=500)
    ref: str | None = Field(default=None, max_length=255)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        if not value:
            return value

        if (
            value.startswith("/")
            or "\\" in value
            or "\x00" in value
        ):
            raise ValueError("Invalid repository file path.")

        segments = value.split("/")

        if any(segment in {"", ".", ".."} for segment in segments):
            raise ValueError("Invalid repository file path.")

        return value
