"""A fake LLM: returns canned JSON and records what it was asked. No network involved."""

from app.llm import LLMError


class FakeLLM:
    def __init__(self, *answers):
        self.answers = list(answers)  # dicts to return, or exceptions to raise, in order
        self.prompts: list[tuple[str, str]] = []

    def complete_json(self, system, user, max_tokens=1024):
        self.prompts.append((system, user))
        if not self.answers:
            raise LLMError("FakeLLM has no more answers")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
