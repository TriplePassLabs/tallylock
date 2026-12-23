"""python run_eval.py batch|classes|expects|trace [metric] : DeepEval without pytest, for the forms that a test file cannot give.
With metric, a metric for the whole case comes on top."""
import json
import shutil
import sys

from deepeval import evaluate
from deepeval.classifiers import BaseClassifier, Label
from deepeval.dataset import EvaluationDataset, Golden
from deepeval.dataset.expectations import Expectations
from deepeval.evaluate.configs import AsyncConfig, DisplayConfig, ErrorConfig
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase
from deepeval.tracing import observe, update_current_span, update_current_trace

from metrics import Concise, Contains, Grounded

QUIET = dict(async_config=AsyncConfig(run_async=False), display_config=DisplayConfig(print_results=False, show_indicator=False))


def case(name, question, answer, wanted, **more):
    return LLMTestCase(name=name, input=question, actual_output=answer, expected_output=wanted, **more)


def batch():
    """One list of metrics for all cases. Without a context, Grounded is skipped and only the flaky metric is left."""
    evaluate([case("only-flaky-left", "q", "a", "b"), case("both", "q", "a", "a", retrieval_context=["a"]),
              case("only-scored", "no judge", "a", "b")],
             metrics=[Grounded(0.5), Contains(1.0, flaky=True), Concise(None)],
             error_config=ErrorConfig(ignore_errors=True, skip_on_missing_params=True), **QUIET)


class Topic(BaseClassifier):
    def __init__(self, name="Topic"):
        self.name, self.labels = name, [Label(name="refund"), Label(name="other")]

    def classify(self, test_case, *args, **kwargs):
        if "no judge" in test_case.input:
            raise RuntimeError("the judge did not answer")
        self.label = "refund" if "refund" in test_case.input else "other"
        return self.label

    async def a_classify(self, test_case, *args, **kwargs):
        return self.classify(test_case)


def classes():
    """Classifiers, alone and beside a metric."""
    evaluate([case("class-right", "a refund", "a", "a", expected_labels={"Topic": "refund"}),
              case("class-wrong", "a pizza", "a", "a", expected_labels={"Topic": "refund"}),
              case("class-no-label", "a pizza", "a", "a"),
              case("class-error", "no judge", "a", "a", expected_labels={"Topic": "refund"})],
             metrics=[Concise(1.0)] if "metric" in sys.argv else None, classifiers=[Topic()],
             error_config=ErrorConfig(ignore_errors=True), **QUIET)


class Stub(DeepEvalBaseLLM):
    """Says for every condition what the condition itself says."""

    def __init__(self):
        super().__init__("stub")

    def load_model(self, *args, **kwargs):
        return self

    def get_model_name(self, *args, **kwargs):
        return "stub"

    def generate(self, prompt, *args, **kwargs):
        if "verdicts array" not in prompt:
            return json.dumps({"reason": "a reason"})
        wanted = json.loads(prompt.split("Requirements: ")[1].split("\nObserved case:")[0])
        return json.dumps({"verdicts": [{"id": item["id"], "status": item["condition"], "reason": "r", "evidence": ""} for item in wanted]})

    async def a_generate(self, prompt, *args, **kwargs):
        return self.generate(prompt)


def expects():
    stub = Stub()
    evaluate([case(f"expects-{word}", "q", "a", "a", expectations=Expectations(model=stub, must=["pass", word])) for word in
              ("pass", "fail", "unable_to_evaluate")], metrics=[Concise(1.0)] if "metric" in sys.argv else None,
             error_config=ErrorConfig(ignore_errors=True), **QUIET)


@observe(metrics=[Contains(1.0)])
def search(question):
    if "crash" in question:
        raise RuntimeError("the search is down")
    update_current_span(test_case=LLMTestCase(input=question, actual_output="found a", expected_output="b" if "bad" in question else "a"))
    return "found a"


@observe(type="agent", metrics=[Concise(1.0, flaky=True)])
def agent(question):
    found = search(question)
    update_current_trace(name=question, tags=["x"], output=found)
    return found


def trace():
    """Metrics on the parts of an agent. The second case fails in one part, the third raises in it."""
    data = EvaluationDataset(goldens=[Golden(name="part-good", input="good"), Golden(name="part-bad", input="bad"),
                                      Golden(name="part-crash", input="crash")])
    for golden in data.evals_iterator(metrics=[Concise(1.0)] if "metric" in sys.argv else None,
                                      error_config=ErrorConfig(ignore_errors=True), **QUIET):
        try:
            agent(golden.input)
        except RuntimeError as error:
            print("raised", error)


globals()[sys.argv[1]]()
shutil.copy(".deepeval/.latest_run_full.json", f"out/{'-'.join(sys.argv[1:])}.json")
