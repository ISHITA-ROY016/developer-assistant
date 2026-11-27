from developer_assistant.llm.client import OllamaClient
from developer_assistant.schemas.issue import IssueAnalysis
from developer_assistant.services.response_validator import validate_issue_analysis
from developer_assistant.core.exceptions import InvalidLLMResponseError


class IssueService:
    def __init__(self, ollama_client: OllamaClient) -> None:
        self.ollama_client = ollama_client

    def analyze_issue(self, issue_description: str) -> IssueAnalysis:
        schema = IssueAnalysis.model_json_schema()

        messages = [
            {
                "role": "system",
                "content": (
                    "Analyze the given software issue. "
                    "Return its priority, category, and summary."
                )
            },
            {
                "role": "user",
                "content": issue_description
            }
        ]

        response_chunks = []

        for chunk in self.ollama_client.chat(
            messages=messages,
            format=schema
        ):
            content = chunk.message.content or ""

            if content:
                response_chunks.append(content)

        raw_response = "".join(response_chunks)

        if not raw_response.strip():
            raise InvalidLLMResponseError(
                "LLM returned an empty response."
            )

        return validate_issue_analysis(raw_response)