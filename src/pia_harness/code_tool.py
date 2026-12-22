"""The coding tool: Python over this Turn's tool data, run by a runner the host gives.

The model writes only the code. The Harness passes the data the read tools of this
Turn returned (`ReadToolResult.data`) to the host's runner, which runs the code
where it can reach nothing (no network, keys or tools) and returns what it printed.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

RUN_PYTHON = "run_python"
# What the code printed, as far as the model needs it; a result longer than this is
# a dump of the data, not an answer.
MAX_CODE_OUTPUT = 4000

RUN_PYTHON_DESCRIPTION = (
    "Run Python 3 over the data this Turn's earlier tool results carry and get back what "
    "it prints. Use it for any calculation over many rows or several steps: returns, "
    "averages, moving averages, volatility, correlation, sums over periods, filtering and "
    "sorting rows. Do not work those out yourself; numbers from this tool are exact. "
    "Fetch the data first with the other tools; this tool sees only results that came "
    "back before this call (not calls made in the same response), and fetches nothing. "
    "The data is in the variable `results`: a list in call order of "
    '{"tool": name, "arguments": {...}, "data": ...}; each tool\'s description says '
    "what its data holds. Exact decimals come as strings: convert them with float() or "
    "decimal.Decimal(). The standard library, numpy and pandas are there; there is no "
    "network. The run stops at about 30 seconds. Print the final numbers with their "
    "labels; the output is cut at 4,000 characters."
)

RUN_PYTHON_ARGUMENTS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "code": {
            "type": "string",
            "description": "Python code that reads `results` and prints the answer.",
        },
    },
    "required": ["code"],
    "additionalProperties": False,
}


class CodeRunner(Protocol):
    """Runs the code where it reaches nothing outside, with `results` set to the data.

    Returns what the code printed, its error output included when it failed. A
    failure of the runner itself (it could not run the code) is an exception.
    """

    async def run(self, code: str, data: Sequence[dict[str, Any]]) -> str: ...


def code_result(output: str) -> str:
    """The tool result for what the code printed."""
    if len(output) > MAX_CODE_OUTPUT:
        output = (
            output[:MAX_CODE_OUTPUT]
            + f"\n[Cut at {MAX_CODE_OUTPUT} characters: print only what the answer needs.]"
        )
    return f"run_python output:\n{output}" if output.strip() else "run_python printed nothing."
