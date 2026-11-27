import httpx
from collections.abc import Iterator

from ollama import Client, ChatResponse, ResponseError

from developer_assistant.config import Settings
from developer_assistant.core.exceptions import (
    LLMUnavailableError,
    LLMTimeoutError,
    LLMRequestError,
)


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self.client = Client(host=settings.ollama_base_url)
        self.model = settings.ollama_model


    def chat(self, messages: list[dict], format: str | dict | None = None) -> Iterator[ChatResponse]:
        try:
            response = self.client.chat(
                model=self.model,
                messages=messages,
                keep_alive="10m",
                stream=True,
                format=format
            )

            yield from self._handle_stream(response)

        except httpx.ConnectError as exc:
            raise LLMUnavailableError("Cannot connect to Ollama.") from exc

        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama request timed out.") from exc

        except ResponseError as exc:
            raise LLMRequestError("Ollama could not process the request.") from exc

    def _handle_stream(self, response: Iterator[ChatResponse]) -> Iterator[ChatResponse]:
        yield from response
