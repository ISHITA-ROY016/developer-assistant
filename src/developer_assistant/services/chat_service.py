from developer_assistant.llm.client import OllamaClient
from developer_assistant.conversation.manager import ConversationManager
from collections.abc import Iterator
from developer_assistant.schemas.llm import LLMMetadata

class ChatService:
    def __init__(self, ollama_client: OllamaClient, conversation_manager: ConversationManager) -> None:
        self.ollama_client = ollama_client
        self.conversation_manager = conversation_manager
        self.last_metadata : LLMMetadata | None = None

    def start_conversation(self) -> str:
        return self.conversation_manager.create_conversation()
    
    def send_message(self, conversation_id: str, content: str) -> Iterator[str]:
        # conversation_history = self.conversation_manager.get_messages(conversation_id)
        self.conversation_manager.add_message(conversation_id=conversation_id, role="user", content=content)
        conversation_history_updated = self.conversation_manager.get_messages(conversation_id)
        response = self.ollama_client.chat(messages=conversation_history_updated)
        response_list = []
        final_chunk = None
        self.last_metadata = None
        for chunk in response:
            final_chunk = chunk
            response_content = chunk.message.content or ""
            if response_content:
                response_list.append(response_content)
                yield response_content

        complete_response = "".join(response_list)

        if not complete_response.strip():
            raise ValueError("LLM returned an empty response.")

        if final_chunk is None or not final_chunk.done:
            raise RuntimeError("LLM stream did not complete successfully.")
        
        self.conversation_manager.add_message(conversation_id=conversation_id, role="assistant", content=complete_response)

        self.last_metadata = LLMMetadata(
            total_duration=final_chunk.total_duration,
            load_duration=final_chunk.load_duration,
            prompt_eval_count=final_chunk.prompt_eval_count,
            prompt_eval_duration=final_chunk.prompt_eval_duration,
            eval_count=final_chunk.eval_count,
            eval_duration=final_chunk.eval_duration
        )