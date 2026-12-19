"""Record a small deterministic OTLP trace + log fixture through the OpenTelemetry Collector file exporter."""
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.logs import set_logger_provider
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import SimpleLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import Status, StatusCode

ENDPOINT = "http://127.0.0.1:4328"
resource = Resource.create({"service.name": "tl-step2-agent"})
tracer_provider = TracerProvider(resource=resource)
tracer_provider.add_span_processor(SimpleSpanProcessor(OTLPSpanExporter(endpoint=f"{ENDPOINT}/v1/traces")))
trace.set_tracer_provider(tracer_provider)
logger_provider = LoggerProvider(resource=resource)
logger_provider.add_log_record_processor(SimpleLogRecordProcessor(OTLPLogExporter(endpoint=f"{ENDPOINT}/v1/logs")))
set_logger_provider(logger_provider)
tracer = trace.get_tracer("tl-step2-agent")
logger = logger_provider.get_logger("tl-step2-eval")

CASES = [("case-01", "2+2", "4"), ("case-02", "3*3", "9"), ("case-03", "10-7", "3"), ("case-04", "6/2", "3"),
         ("case-05", "5+5", "10"), ("case-06", "7*6", "42"), ("case-07", "9-9", "0")]
COSTS = {"case-01": 0.0012, "case-02": 0.0015, "case-03": 0.001, "case-05": 0.002, "case-06": 0.0031}


def evaluate(name, score=None, label=None, error=None):
    attributes = {"gen_ai.evaluation.name": name}
    if score is not None:
        attributes["gen_ai.evaluation.score.value"] = score
    if label is not None:
        attributes["gen_ai.evaluation.score.label"] = label
    if error is not None:
        attributes["error.type"] = error
    # Emitted inside the root span, so the record carries its trace and span IDs.
    logger.emit(event_name="gen_ai.evaluation.result", attributes=attributes, body=None)


for case_id, question, expected in CASES:
    with tracer.start_as_current_span("agent.run") as root:
        root.set_attribute("tl.case_id", case_id)
        root.set_attribute("tl.attempt", 1)
        answer = None
        try:
            with tracer.start_as_current_span("plan") as span:
                if case_id == "case-05":
                    span.add_event("human.approval", {"approver": "reviewer-1"})
                if case_id == "case-06":
                    span.set_attribute("agent.handoff", "human")
                    span.add_event("human.approval", {"approver": "reviewer-2"})
            if question == "6/2":
                raise ValueError("deliberate task failure")
            if case_id != "case-07":
                with tracer.start_as_current_span("llm call") as span:
                    span.set_attribute("gen_ai.operation.name", "chat")
                    span.set_attribute("gen_ai.usage.input_tokens", 12)
                    span.set_attribute("tl.cost_usd", COSTS[case_id])
            answer = "7" if question == "3*3" else str(int(eval(question)))  # noqa: S307 - fixed local questions
        except ValueError as error:
            root.record_exception(error)
            root.set_status(Status(StatusCode.ERROR, "deliberate task failure"))
        if answer is not None:
            correct = answer == expected
            evaluate("exact", score=1.0 if correct else 0.0, label="correct" if correct else "wrong")
            if case_id == "case-03":
                evaluate("concise", error="RuntimeError")
            else:
                evaluate("concise", score=1, label="short")
        if case_id == "case-02":
            # Some tracers also write the result as a span event; with a logs file it is never read.
            root.add_event("gen_ai.evaluation.result", {"gen_ai.evaluation.name": "exact",
                                                        "gen_ai.evaluation.score.value": 0.0})
# A root span that is not a case (a warm-up call), so it counts as an extra row.
with tracer.start_as_current_span("warmup") as span:
    span.set_attribute("tl.note", "not a case")
tracer_provider.force_flush()
logger_provider.force_flush()
tracer_provider.shutdown()
logger_provider.shutdown()
print("recorded")
