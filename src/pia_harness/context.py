from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from .budget import ModelTokenBudget
from .session import ConversationContext, MemoryDocument, ToolObservation


class PromptContextKind(StrEnum):
    SYSTEM = "SYSTEM"
    # A document the host keeps for the user (PIA: the portfolio operation status).
    HOST_DOCUMENT = "HOST_DOCUMENT"
    MEMORY = "MEMORY"
    SUMMARY = "SUMMARY"
    USER_TURN = "USER_TURN"
    ASSISTANT_TURN = "ASSISTANT_TURN"
    CURRENT_USER = "CURRENT_USER"
    TOOL_REQUEST = "TOOL_REQUEST"
    TOOL_RESULT = "TOOL_RESULT"
    # Harness text inside the conversation: where earlier turns end, actions
    # waiting for confirmation, or the note that research hit its limit.
    HARNESS_NOTE = "HARNESS_NOTE"


# Earlier turns replay as they happened, tool calls included; without a line
# between them, research from an earlier question can read as this one's.
EARLIER_TURNS_NOTE = "The messages above are earlier turns, each already answered."


class PromptTrust(StrEnum):
    TRUSTED_INSTRUCTION = "TRUSTED_INSTRUCTION"
    UNTRUSTED_DATA = "UNTRUSTED_DATA"


@dataclass(frozen=True, slots=True)
class PromptContextPart:
    kind: PromptContextKind
    content: str
    trust: PromptTrust
    # Tool parts only: the call they belong to. A TOOL_REQUEST's content is its
    # arguments JSON; consecutive requests came in one model response.
    call_id: str = ""
    tool_name: str = ""


@dataclass(frozen=True, slots=True)
class AssembledPromptContext:
    parts: tuple[PromptContextPart, ...]
    estimated_input_tokens: int
    input_budget: int
    user_key: str = ""
    # The tools this request shows the model. The list stays the same through
    # a conversation (a changed list loses the whole prompt cache); answer_only
    # asks for an answer without letting the model call them.
    tools: tuple[ToolSpec, ...] = ()
    answer_only: bool = False


class ToolSpec(Protocol):
    """What the model sees of a tool."""

    @property
    def name(self) -> str: ...

    @property
    def description(self) -> str: ...

    @property
    def arguments_schema(self) -> Mapping[str, Any] | None: ...


class PromptContextAssembler:
    def __init__(
        self,
        # Counts the whole request: the parts and the tools offered with them.
        count_input_tokens: Callable[
            [tuple[PromptContextPart, ...], tuple[ToolSpec, ...]], int
        ],
    ) -> None:
        self._count_input_tokens = count_input_tokens

    def assemble(
        self,
        *,
        user_key: str,
        session_id: str,
        system_prompt: str,
        memory: MemoryDocument | None,
        conversation: ConversationContext,
        current_user_message: str,
        token_budget: ModelTokenBudget,
        tool_observations: tuple[ToolObservation, ...] = (),
        tools: tuple[ToolSpec, ...] = (),
        note: str | None = None,
        closing_note: str | None = None,
        host_document: str | None = None,
        answer_only: bool = False,
    ) -> AssembledPromptContext:
        input_budget = token_budget.input_tokens
        parts = _parts(
            system_prompt=system_prompt,
            host_document=host_document,
            memory=memory,
            conversation=conversation,
            current_user_message=current_user_message,
            tool_observations=tool_observations,
            note=note,
            closing_note=closing_note,
        )
        estimated_input_tokens = self._count_input_tokens(parts, tools)
        return AssembledPromptContext(
            parts, estimated_input_tokens, input_budget, user_key, tools, answer_only
        )


def _parts(
    *,
    system_prompt: str,
    host_document: str | None,
    memory: MemoryDocument | None,
    conversation: ConversationContext,
    current_user_message: str,
    tool_observations: tuple[ToolObservation, ...],
    note: str | None,
    closing_note: str | None,
) -> tuple[PromptContextPart, ...]:
    parts = [
        PromptContextPart(
            PromptContextKind.SYSTEM,
            system_prompt,
            PromptTrust.TRUSTED_INSTRUCTION,
        )
    ]
    if conversation.summary is not None:
        parts.append(
            PromptContextPart(
                PromptContextKind.SUMMARY,
                conversation.summary.summary_text,
                PromptTrust.UNTRUSTED_DATA,
            )
        )
    for turn in conversation.turns:
        # Each earlier Turn replays as it happened: request, tool calls and
        # results, answer. Rounds restart in every Turn, so each is closed here.
        parts.append(
            PromptContextPart(
                PromptContextKind.USER_TURN,
                turn.user_message,
                PromptTrust.UNTRUSTED_DATA,
            )
        )
        parts.extend(_tool_parts(turn.tool_observations))
        parts.append(
            PromptContextPart(
                PromptContextKind.ASSISTANT_TURN,
                turn.assistant_message,
                PromptTrust.UNTRUSTED_DATA,
            )
        )
    if conversation.summary is not None or conversation.turns:
        parts.append(_note(EARLIER_TURNS_NOTE))
    # What changes between requests comes after the earlier Turns, which stay
    # the same while the conversation goes on: a changed document or Memory
    # then leaves the earlier Turns in the prompt cache.
    if host_document is not None and host_document.strip():
        parts.append(
            PromptContextPart(
                PromptContextKind.HOST_DOCUMENT,
                host_document,
                PromptTrust.UNTRUSTED_DATA,
            )
        )
    if memory is not None and memory.memory_text.strip():
        parts.append(
            PromptContextPart(
                PromptContextKind.MEMORY,
                memory.memory_text,
                PromptTrust.UNTRUSTED_DATA,
            )
        )
    parts.append(
        PromptContextPart(
            PromptContextKind.CURRENT_USER,
            current_user_message,
            PromptTrust.UNTRUSTED_DATA,
        )
    )
    if note is not None:
        parts.append(_note(note))
    parts.extend(_tool_parts(tool_observations))
    if closing_note is not None:
        parts.append(_note(closing_note))
    return tuple(parts)


def _tool_parts(
    tool_observations: tuple[ToolObservation, ...],
) -> list[PromptContextPart]:
    """One Turn's tool calls: each response's calls, then one result for each."""
    parts: list[PromptContextPart] = []
    rounds: dict[int, list[ToolObservation]] = {}
    for observation in tool_observations:
        rounds.setdefault(observation.round, []).append(observation)
    for _round, observations in sorted(rounds.items()):
        parts.extend(
            PromptContextPart(
                PromptContextKind.TOOL_REQUEST,
                observation.arguments_json,
                PromptTrust.UNTRUSTED_DATA,
                call_id=observation.call_id,
                tool_name=observation.name,
            )
            for observation in observations
        )
        parts.extend(
            PromptContextPart(
                PromptContextKind.TOOL_RESULT,
                observation.result_text,
                PromptTrust.UNTRUSTED_DATA,
                call_id=observation.call_id,
                tool_name=observation.name,
            )
            for observation in observations
        )
    return parts


def _note(text: str) -> PromptContextPart:
    return PromptContextPart(
        PromptContextKind.HARNESS_NOTE,
        text,
        PromptTrust.TRUSTED_INSTRUCTION,
    )
