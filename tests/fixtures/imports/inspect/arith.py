"""The Inspect AI task behind this fixture: eight sums answered by Inspect's own mock model, no network, no key.

The mock model answers a fixed table. The table, the solver and the scorers are built to give one of each thing the
profile maps: C, I, P and N, a number, an object value, an unscored value (NaN), a task error, a scorer error, a
priced and an unpriced model call, an approval and a hand-off to a person.
"""
import os

from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.log import transcript
from inspect_ai.model import ModelOutput, ModelUsage, get_model
from inspect_ai.scorer import (CORRECT, INCORRECT, NOANSWER, PARTIAL, Score, accuracy, mean, scorer, stderr)
from inspect_ai.solver import generate, solver, use_tools
from inspect_ai.tool import tool

QUESTIONS = {"arith-1": ("2+2", "4"), "arith-2": ("3*3", "9"), "arith-3": ("10-7", "3"), "arith-4": ("8/2", "4"),
             "arith-5": ("5+5", "10"), "arith-6": ("9-9", "0"), "arith-7": ("6*7", "42"), "arith-8": ("1/0", "none")}
ANSWERS = {"2+2": "4", "3*3": "9", "10-7": "3", "8/2": "about 4", "5+5": "10", "9-9": "0", "6*7": "42"}


def answer(messages, tools, tool_choice, config):
    """One mock reply: a tool call for 5+5 first, then the table. Run 2 gets 3*3 wrong."""
    question = next(m.text for m in messages if m.role == "user")
    usage = ModelUsage(input_tokens=7, output_tokens=3, total_tokens=10)
    if question == "5+5" and not any(m.role == "tool" for m in messages):
        output = ModelOutput.for_tool_call("mockllm/model", "add", {"left": 5, "right": 5})
        output.usage = usage
    else:
        text = ANSWERS[question]
        if question == "3*3" and os.environ.get("ARITH_RUN") == "2":
            text = "6"
        output = ModelOutput.from_content("mockllm/model", text)
        output.usage = usage
    return output


@tool
def add():
    async def execute(left: int, right: int) -> int:
        """Add two numbers.

        Args:
            left: The first number.
            right: The second number.
        """
        return left + right
    return execute


@solver
def steps():
    async def solve(state, generate):
        if state.sample_id == "arith-8":
            raise RuntimeError("division by zero")
        if state.sample_id == "arith-7":
            transcript().info({"note": "an operator confirmed the answer"}, source="human-handoff")
        if state.sample_id == "arith-6":
            # A second model with no price: its cost is unknown.
            await get_model("mockllm/unpriced").generate("9-9")
        return state
    return solve


@scorer(metrics=[accuracy(), stderr()])
def exact():
    async def score(state, target):
        text = state.output.completion
        if state.sample_id == "arith-4":
            return Score(value=PARTIAL, answer=text, explanation="right number, extra words")
        if state.sample_id == "arith-6":
            return Score(value=NOANSWER, answer=None)
        return Score(value=CORRECT if text == target.text else INCORRECT, answer=text)
    return score


@scorer(metrics=[mean()])
def concise():
    async def score(state, target):
        if state.sample_id == "arith-3":
            return Score.unscored(reason="grader_failed", explanation="the grader gave no verdict")
        if state.sample_id == "arith-7":
            raise RuntimeError("the concise scorer broke")
        return Score(value=1 / len(state.output.completion))
    return score


@scorer(metrics={"tone": [mean()], "facts": [accuracy()]})
def rubric():
    async def score(state, target):
        return Score(value={"tone": 0.5, "facts": CORRECT})
    return score


@task
def arith():
    samples = [Sample(id=name, input=question, target=target, metadata={"handoff": "human"} if name == "arith-1" else {})
               for name, (question, target) in QUESTIONS.items()]
    return Task(dataset=MemoryDataset(samples, name="arith-regression-set"), solver=[steps(), use_tools(add()), generate()],
                scorer=[exact(), concise(), rubric()], approval="auto", tags=["nightly"])
