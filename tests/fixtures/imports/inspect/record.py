"""Record the Inspect AI logs of this fixture. Run by run_inspect.sh from an empty working folder."""
import os
from pathlib import Path
import sys

from inspect_ai import eval as inspect_eval
from inspect_ai.log import (ProvenanceData, edit_score, invalidate_samples, read_eval_log, write_eval_log)
from inspect_ai.model import ModelCost, ModelInfo, get_model, set_model_info
from inspect_ai.scorer import ScoreEdit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arith import answer, arith  # noqa: E402


OUT = Path(sys.argv[1])
set_model_info("mockllm/model", ModelInfo(cost=ModelCost(input=0.15, output=0.6, input_cache_write=0, input_cache_read=0)))


def record(name, run="1", log_format="json", **options):
    os.environ["ARITH_RUN"] = run
    log = inspect_eval(arith(), model=get_model("mockllm/model", custom_outputs=answer), log_dir="logs",
                       log_format=log_format, fail_on_error=False, display="none", **options)[0]
    path = Path(log.location.removeprefix("file://"))
    path.rename(OUT/name)
    print(name, log.status, (OUT/name).stat().st_size)


record("run-1.json")
record("run-2.json", run="2")
record("first-two.json", sample_id=["arith-1", "arith-2"])
record("two-epochs.json", epochs=2, sample_id=["arith-1"])
record("no-samples.json", log_samples=False)
record("run-1.eval", log_format="eval")

# What a person can change afterwards: a score edited from I to C, and a sample marked as not valid.
who = ProvenanceData(author="reviewer", reason="the answer was right")
log = read_eval_log(str(OUT/"run-2.json"))
edit_score(log, "arith-2", "exact", ScoreEdit(value="C", provenance=who))
log = invalidate_samples(log, [sample.uuid for sample in log.samples if sample.id == "arith-1"], who)
write_eval_log(log, str(OUT/"edited.json"))
