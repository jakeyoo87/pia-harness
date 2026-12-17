from __future__ import annotations

from dataclasses import dataclass

DEFAULT_MAX_RESPONSE_TOKENS = 4_096


@dataclass(frozen=True, slots=True)
class ModelTokenBudget:
    context_limit: int
    response_tokens: int = DEFAULT_MAX_RESPONSE_TOKENS

    @property
    def input_tokens(self) -> int:
        return self.context_limit - self.response_tokens
