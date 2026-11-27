from pydantic import ValidationError
from developer_assistant.schemas.issue import IssueAnalysis
from developer_assistant.core.exceptions import InvalidLLMResponseError


def validate_issue_analysis(raw_response: str) -> IssueAnalysis:
    try:
        return IssueAnalysis.model_validate_json(raw_response)

    except ValidationError as exc:
        raise InvalidLLMResponseError(
            "LLM returned an invalid IssueAnalysis response."
        ) from exc