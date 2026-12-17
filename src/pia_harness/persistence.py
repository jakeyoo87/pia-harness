from __future__ import annotations

from datetime import datetime
from typing import Protocol

from .session import (
    ActiveSession,
    CompletedTurn,
    ConversationContext,
    MemoryDocument,
    RollingSummary,
    ToolObservation,
)


class SessionStoreError(RuntimeError):
    pass


class TurnConflictError(SessionStoreError):
    pass


class TurnTooLargeError(SessionStoreError):
    pass


class ConversationAbandoned(RuntimeError):
    """The consuming application no longer permits this conversation."""


class ConversationStore(Protocol):
    """Persistence contract required by the conversation runtime.

    Implementations own their database, physical schema, retention policy, and
    application lifecycle checks. Methods are synchronous because the runtime
    moves durable calls to worker threads.
    """

    def get_or_create_active_session(
        self, user_key: str, *, now: datetime | None = None
    ) -> ActiveSession: ...

    def append_completed_turn(
        self,
        *,
        user_key: str,
        session_id: str,
        turn_id: str,
        user_message: str,
        assistant_message: str,
        created_at: datetime,
        # The Turn's tool calls and results; part of the Turn's content.
        tool_observations: tuple[ToolObservation, ...] = (),
    ) -> CompletedTurn: ...

    def load_context(
        self,
        *,
        user_key: str,
        session_id: str,
        now: datetime | None = None,
    ) -> ConversationContext: ...

    def get_memory(self, user_key: str) -> MemoryDocument | None: ...

    def replace_memory(
        self,
        memory: MemoryDocument,
        *,
        expected_last_reviewed_turn_id: str | None,
    ) -> bool: ...

    def load_unreviewed_turns(
        self,
        *,
        user_key: str,
        session_id: str,
        after_turn_id: str | None,
        now: datetime | None = None,
    ) -> tuple[CompletedTurn, ...]: ...

    def replace_summary(
        self,
        summary: RollingSummary,
        *,
        expected_through_turn_id: str | None,
    ) -> bool: ...

    def delete_turns_through(
        self, *, user_key: str, session_id: str, through_turn_id: str
    ) -> int: ...
