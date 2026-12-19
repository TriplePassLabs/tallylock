"""Record a small deterministic DeepEval 4.3.7 test run with code metrics only (no LLM, no API key)."""
import sys
from pathlib import Path

from deepeval import evaluate
from deepeval.evaluate.configs import AsyncConfig, DisplayConfig, ErrorConfig
from deepeval.metrics import BaseConversationalMetric, BaseMetric
from deepeval.test_case import ConversationalTestCase, LLMTestCase, Turn

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


class ExactMatch(BaseMetric):
    """Score 1 when the answer equals the expected answer; a pretend judge cost of 0.0004 per case."""

    def __init__(self, threshold=1.0):
        self.threshold = threshold

    def measure(self, test_case, *args, **kwargs):
        self.evaluation_cost = 0.0004
        self.score = 1.0 if test_case.actual_output == test_case.expected_output else 0.0
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return bool(self.success)

    @property
    def __name__(self):
        return "Exact Match"


class Concise(BaseMetric):
    """Score 1 when the answer is short; fails on purpose for one case, as a broken scorer would."""

    def __init__(self, threshold=0.5):
        self.threshold = threshold

    def measure(self, test_case, *args, **kwargs):
        if test_case.input == "10-7":
            raise RuntimeError("deliberate scorer failure")
        self.score = 1.0 if len(test_case.actual_output) <= 3 else 0.0
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return bool(self.success) and self.error is None

    @property
    def __name__(self):
        return "Concise"


class Resolved(BaseConversationalMetric):
    """Score 1 when the last assistant turn says 'done'."""

    def __init__(self, threshold=1.0):
        self.threshold = threshold

    def measure(self, test_case, *args, **kwargs):
        self.score = 1.0 if test_case.turns[-1].content == "done" else 0.0
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return bool(self.success)

    @property
    def __name__(self):
        return "Resolved"


def agent(question):
    return "7" if question == "3*3" else str(int(eval(question)))  # noqa: S307 - fixed local questions


QUESTIONS = [("2+2", "4"), ("3*3", "9"), ("10-7", "3"), ("5+5", "10"), ("7*6", "42"), ("9-9", "0")]
cases = []
for index, (question, expected) in enumerate(QUESTIONS, 1):
    extra = {}
    if question == "5+5":
        extra = {"tags": ["needs-approval", "human-approved"], "metadata": {"handoff": "human"}}
    if question == "7*6":
        extra = {"metadata": {"handoff": "none"}}
    cost = None if question == "9-9" else round(0.001 * index, 6)
    cases.append(LLMTestCase(input=question, actual_output=agent(question), expected_output=expected,
                             name=f"arith-{index}", token_cost=cost, **extra))
# One unnamed case: DeepEval names it test_case_<order>, which a lock should not use.
cases.append(LLMTestCase(input="1+1", actual_output=agent("1+1"), expected_output="2", token_cost=0.0))
evaluate(test_cases=cases, metrics=[ExactMatch(), Concise()],
         async_config=AsyncConfig(run_async=False), error_config=ErrorConfig(ignore_errors=True),
         display_config=DisplayConfig(results_folder=str(OUT/"run-llm"), print_results=False, show_indicator=False),
         identifier="tl-step2-llm")

conversations = [ConversationalTestCase(name="chat-1", turns=[Turn(role="user", content="refund"),
                                                               Turn(role="assistant", content="done")],
                                        tags=["escalated"]),
                 ConversationalTestCase(name="chat-2", turns=[Turn(role="user", content="refund"),
                                                               Turn(role="assistant", content="pending")])]
evaluate(test_cases=conversations, metrics=[Resolved()],
         async_config=AsyncConfig(run_async=False), error_config=ErrorConfig(ignore_errors=True),
         display_config=DisplayConfig(results_folder=str(OUT/"run-chat"), print_results=False, show_indicator=False),
         identifier="tl-step2-chat")
print("recorded")
