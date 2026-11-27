import logging
from developer_assistant.config import Settings
from developer_assistant.core.logging_config import setup_logging

def main() -> None:
    setup_logging()
    logger = logging.getLogger(__name__)
    settings = Settings()

    logger.info("Developer Assistant starting...")
    logger.info("Model: %s", settings.ollama_model)
    logger.info("Ollama URL: %s", settings.ollama_base_url)


if __name__ == "__main__":
    main()