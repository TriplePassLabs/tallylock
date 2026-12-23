"""One test file with every kind of case that the import has to know."""
from pathlib import Path

import pytest
from deepeval import assert_test
from deepeval.test_case import ConversationalTestCase, LLMTestCase, MLLMImage, Turn

from metrics import Concise, Contains, Grounded, Judge, OwnSuccess, Resolved

REFUND = [("refund-1", "Can I get a refund?", "Yes, within 30 days.", "30 days"),
          ("refund-2", "And after 40 days?", "Sorry, only a voucher.", "voucher 30 days"),
          ("refund-3", "How do I pay?", "By card.", "invoice")]


@pytest.mark.parametrize("name,question,answer,wanted", REFUND, ids=[row[0] for row in REFUND])
def test_refund(name, question, answer, wanted):
    assert_test(LLMTestCase(name=name, input=question, actual_output=answer, expected_output=wanted), [Contains(0.3)])


TONE = [("tone-1", "Hello", "Hello! How can I help?"), ("tone-2", "Bye", "Bye, and thank you for the long and friendly talk today.")]


@pytest.mark.parametrize("name,question,answer", TONE, ids=[row[0] for row in TONE])
def test_tone(name, question, answer):
    assert_test(LLMTestCase(name=name, input=question, actual_output=answer, expected_output="Hello"), [Concise(0.5), Contains(0.0)])


def test_judge_silent():
    assert_test(LLMTestCase(name="judge-silent", input="no judge", actual_output="a", expected_output="a"), [Contains(1.0), Judge(1.0)])


def test_judge_silent_flaky():
    assert_test(LLMTestCase(name="judge-silent-flaky", input="no judge", actual_output="a", expected_output="a"),
                [Contains(1.0), Judge(1.0, flaky=True)])


def test_flaky_fails():
    assert_test(LLMTestCase(name="flaky-fails", input="q", actual_output="a", expected_output="b"), [Contains(1.0, flaky=True), Concise(1.0)])


def test_only_flaky():
    assert_test(LLMTestCase(name="only-flaky", input="q", actual_output="a", expected_output="b"), [Contains(1.0, flaky=True)])


def test_no_threshold():
    assert_test(LLMTestCase(name="no-threshold", input="q", actual_output="a", expected_output="b"), [Contains(None)])


def test_no_threshold_beside():
    assert_test(LLMTestCase(name="no-threshold-beside", input="q", actual_output="a", expected_output="b"), [Contains(None), Concise(1.0)])


def test_flaky_case():
    assert_test(LLMTestCase(name="flaky-case", input="q", actual_output="a", expected_output="b", flaky=True), [Contains(1.0)])


def test_named_success():
    assert_test(LLMTestCase(name="named-success", input="q", actual_output="a", expected_output="a"), [Contains(1.0), OwnSuccess(0.5, flaky=True)])


def test_named_success_decides():
    assert_test(LLMTestCase(name="named-success-decides", input="q", actual_output="a", expected_output="a"), [Contains(1.0), OwnSuccess(0.5)])


def test_missing_context():
    assert_test(LLMTestCase(name="missing-context", input="q", actual_output="a", expected_output="a"), [Contains(1.0), Grounded(0.5)])


def test_only_missing_context():
    assert_test(LLMTestCase(name="only-missing-context", input="q", actual_output="a", expected_output="a"), [Grounded(0.5)])


def test_raises_first():
    raise RuntimeError("the app did not answer")


def test_chat():
    assert_test(ConversationalTestCase(name="chat-1", turns=[Turn(role="user", content="refund"), Turn(role="assistant", content="all done")]),
                [Resolved()])


def test_chat_fails():
    assert_test(ConversationalTestCase(name="chat-2", turns=[Turn(role="user", content="refund"), Turn(role="assistant", content="wait")]),
                [Resolved()])


def test_image():
    picture = MLLMImage(url=str(Path(__file__).with_name("dot.png")), local=True)
    assert_test(LLMTestCase(name="image-1", input=f"What is in {picture}?", actual_output="A dot.", expected_output="dot"), [Contains(1.0)])
