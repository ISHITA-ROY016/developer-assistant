import uuid

class ConversationManager:
    def __init__(self) -> None:
        self.conversations = {}

    def create_conversation(self) -> str:
        conversation_id = str(uuid.uuid4())
        self.conversations[conversation_id]=[]
        return conversation_id


    def add_message(self, conversation_id: str, role: str, content: str) -> dict[str, str]:
        if conversation_id not in self.conversations:
            raise ValueError("Conversation not found.")

        message = {
            "role": role,
            "content": content
        }

        self.conversations[conversation_id].append(message)

        return message



    def get_messages(self, conversation_id: str) -> list[dict[str, str]]:
        if conversation_id not in self.conversations:
            raise ValueError("Conversation not found.")
        
        return self.conversations[conversation_id].copy()

manager = ConversationManager()

conversation_1 = manager.create_conversation()
conversation_2 = manager.create_conversation()

print(conversation_1)
print(conversation_2)
print(manager.conversations)

print(manager.add_message(conversation_1, "user", "hello"))

print(manager.get_messages(conversation_1))