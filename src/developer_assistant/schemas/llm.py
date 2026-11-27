from pydantic import BaseModel


class LLMMetadata(BaseModel):
    total_duration: int
    load_duration: int
    prompt_eval_count: int
    prompt_eval_duration: int
    eval_count: int
    eval_duration: int

    @property
    def generation_tokens_per_second(self) -> float:
        if self.eval_duration == 0:
            return 0.0

        return self.eval_count / (self.eval_duration / 1_000_000_000)

    @property
    def total_duration_seconds(self) -> float:
        return self.total_duration / 1_000_000_000
