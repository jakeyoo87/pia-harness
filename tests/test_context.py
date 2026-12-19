from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta

from pia_harness import (
    AssembledPromptContext,
    CompletedTurn,
    ConversationContext,
    MemoryDocument,
    PromptContextAssembler,
    PromptContextKind,
    PromptTrust,
    RollingSummary,
    ToolObservation,
    new_turn_id,
)
from pia_harness.context import EARLIER_TURNS_NOTE


class PromptContextAssemblerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 9, 9, 12, 0, tzinfo=UTC)
        self.user_key = "member-a"
        self.session_id = "session-a"
        self.first = self.turn(1, "첫 질문", "첫 답변")
        self.second = self.turn(2, "둘째 질문", "둘째 답변")
        self.summary = RollingSummary(
            user_key=self.user_key,
            session_id=self.session_id,
            summary_text="이전 대화 요약",
            through_turn_id=new_turn_id(self.now),
            summary_tokens=5,
            model_id="test-model",
            updated_at=self.now,
        )
        self.memory = MemoryDocument(
            user_key=self.user_key,
            memory_text="장기투자를 선호함",
            last_reviewed_turn_id=self.first.turn_id,
            updated_at=self.now,
        )

    def turn(
        self, seconds: int, user_message: str, assistant_message: str
    ) -> CompletedTurn:
        created_at = self.now + timedelta(seconds=seconds)
        return CompletedTurn(
            user_key=self.user_key,
            session_id=self.session_id,
            turn_id=new_turn_id(created_at),
            user_message=user_message,
            assistant_message=assistant_message,
            created_at=created_at,
            expires_at=int((created_at + timedelta(days=30)).timestamp()),
        )

    def assemble(self, **overrides) -> AssembledPromptContext:
        values = {
            "user_key": self.user_key,
            "system_prompt": "PIA system policy",
            "memory": self.memory,
            "conversation": ConversationContext(
                summary=self.summary,
                turns=(self.first, self.second),
            ),
            "current_user_message": "현재 질문",
        }
        values.update(overrides)
        return PromptContextAssembler().assemble(**values)

    def test_tool_calls_follow_user_input_grouped_by_response(self) -> None:
        tools = ("tool-spec",)

        result = PromptContextAssembler().assemble(
            user_key=self.user_key,
            system_prompt="PIA system policy",
            memory=None,
            conversation=ConversationContext(summary=None, turns=()),
            current_user_message="현재 질문",
            tool_observations=(
                ToolObservation("search", '{"query":"a"}', "result a", "c1", 0),
                ToolObservation("search", '{"query":"b"}', "result b", "c2", 0),
                ToolObservation("web_extract", '{"urls":[]}', "result c", "c3", 1),
            ),
            tools=tools,
            note="waiting actions",
            closing_note="answer now",
        )
        self.assertEqual(tools, result.tools)
        self.assertEqual(
            [
                ("CURRENT_USER", "", "현재 질문"),
                ("HARNESS_NOTE", "", "waiting actions"),
                ("TOOL_REQUEST", "c1", '{"query":"a"}'),
                ("TOOL_REQUEST", "c2", '{"query":"b"}'),
                ("TOOL_RESULT", "c1", "result a"),
                ("TOOL_RESULT", "c2", "result b"),
                ("TOOL_REQUEST", "c3", '{"urls":[]}'),
                ("TOOL_RESULT", "c3", "result c"),
                ("HARNESS_NOTE", "", "answer now"),
            ],
            [
                (part.kind.value, part.call_id, part.content)
                for part in result.parts[1:]
            ],
        )
        notes = [part for part in result.parts if part.kind.value == "HARNESS_NOTE"]
        self.assertTrue(
            all(part.trust is PromptTrust.TRUSTED_INSTRUCTION for part in notes)
        )
        self.assertEqual(self.user_key, result.user_key)

    def test_full_context_has_exact_order_content_and_trust(self) -> None:
        result = self.assemble()
        self.assertEqual(
            (
                PromptContextKind.SYSTEM,
                PromptContextKind.SUMMARY,
                PromptContextKind.USER_TURN,
                PromptContextKind.ASSISTANT_TURN,
                PromptContextKind.USER_TURN,
                PromptContextKind.ASSISTANT_TURN,
                PromptContextKind.HARNESS_NOTE,
                # What changes between requests comes after the earlier Turns.
                PromptContextKind.MEMORY,
                PromptContextKind.CURRENT_USER,
            ),
            tuple(part.kind for part in result.parts),
        )
        self.assertEqual(
            (
                "PIA system policy",
                "이전 대화 요약",
                "첫 질문",
                "첫 답변",
                "둘째 질문",
                "둘째 답변",
                EARLIER_TURNS_NOTE,
                "장기투자를 선호함",
                "현재 질문",
            ),
            tuple(part.content for part in result.parts),
        )
        self.assertEqual(PromptTrust.TRUSTED_INSTRUCTION, result.parts[0].trust)
        self.assertEqual(PromptTrust.TRUSTED_INSTRUCTION, result.parts[-3].trust)
        self.assertTrue(
            all(
                part.trust is PromptTrust.UNTRUSTED_DATA
                for part in (*result.parts[1:-3], *result.parts[-2:])
            )
        )

    def test_the_host_document_and_memory_follow_the_earlier_turns(self) -> None:
        # They change between requests; the earlier Turns before them stay the
        # same, so the prompt cache keeps them.
        result = self.assemble(host_document="투자 운영 현황")
        kinds = [part.kind for part in result.parts]
        self.assertEqual(
            [
                PromptContextKind.HARNESS_NOTE,
                PromptContextKind.HOST_DOCUMENT,
                PromptContextKind.MEMORY,
                PromptContextKind.CURRENT_USER,
            ],
            kinds[-4:],
        )
        self.assertLess(
            max(
                i
                for i, kind in enumerate(kinds)
                if kind is PromptContextKind.ASSISTANT_TURN
            ),
            kinds.index(PromptContextKind.HOST_DOCUMENT),
        )

    def test_a_summary_alone_still_closes_earlier_turns(self) -> None:
        # Turns past their retention are gone while the Summary stays.
        result = self.assemble(
            conversation=ConversationContext(summary=self.summary, turns=()),
        )
        self.assertEqual(
            (
                PromptContextKind.SYSTEM,
                PromptContextKind.SUMMARY,
                PromptContextKind.HARNESS_NOTE,
                PromptContextKind.MEMORY,
                PromptContextKind.CURRENT_USER,
            ),
            tuple(part.kind for part in result.parts),
        )
        self.assertEqual(EARLIER_TURNS_NOTE, result.parts[2].content)

    def test_optional_empty_context_is_omitted(self) -> None:
        empty_memory = MemoryDocument(
            self.user_key,
            "",
            self.first.turn_id,
            self.now,
        )
        result = self.assemble(
            memory=empty_memory,
            conversation=ConversationContext(summary=None, turns=()),
        )
        self.assertEqual(
            (PromptContextKind.SYSTEM, PromptContextKind.CURRENT_USER),
            tuple(part.kind for part in result.parts),
        )


if __name__ == "__main__":
    unittest.main()
