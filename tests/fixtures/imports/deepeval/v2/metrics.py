"""Metrics that need no model and no key."""
from deepeval.errors import MissingTestCaseParamsError
from deepeval.metrics import BaseConversationalMetric, BaseMetric


class _Metric(BaseMetric):
    label = "Metric"

    def __init__(self, threshold=1.0, flaky=False):
        self.threshold, self.flaky = threshold, flaky

    def rate(self, case):
        raise NotImplementedError

    def measure(self, test_case, *args, **kwargs):
        self.score = self.rate(test_case)
        self.reason = "a reason"
        self.success = None if self.threshold is None else self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    @property
    def __name__(self):
        return self.label


class Contains(_Metric):
    """The share of the expected words that the answer has."""
    label = "Contains"

    def rate(self, case):
        words = case.expected_output.split()
        return sum(word in case.actual_output for word in words) / len(words)


class Concise(_Metric):
    label = "Concise"

    def rate(self, case):
        return 1.0 if len(case.actual_output) <= 40 else 0.0


class Judge(_Metric):
    """A judge that does not answer when the question says so."""
    label = "Judge"

    def rate(self, case):
        if "no judge" in case.input:
            raise RuntimeError("the judge did not answer")
        return 1.0


class Grounded(_Metric):
    label = "Grounded"

    def rate(self, case):
        if case.retrieval_context is None:
            raise MissingTestCaseParamsError("'retrieval_context' cannot be None for the 'Grounded' metric")
        return 1.0


class OwnSuccess(_Metric):
    """A metric that is itself called success, and fails."""
    label = "success"

    def rate(self, case):
        return 0.0


class Resolved(BaseConversationalMetric):
    def __init__(self, threshold=1.0):
        self.threshold = threshold

    def measure(self, test_case, *args, **kwargs):
        self.score = 1.0 if test_case.turns[-1].content.endswith("done") else 0.0
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    @property
    def __name__(self):
        return "Resolved"
