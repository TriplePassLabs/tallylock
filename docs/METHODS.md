# How TallyLock counts a score

This page explains what `tallylock run` records and what the claim line means. It is written for readers of a result, not only for the person who produced it.

## Plans and attempts

A plan is one fixed setup. It is the git commit, the exact uncommitted changes to tracked files, the command and its arguments, the contents of any config files you declared, and the most attempts you allow (100 by default). TallyLock hashes all of these into a plan key. If any part changes, the next run starts a new plan. `tallylock run --new-record` starts one too, for the same setup. Old plans stay where they are, and every plan gets a number of its own.

An attempt is one run of that setup. Each attempt gets its own sealed receipt with the command's output, its exit code and its score, if it printed one. Attempts are numbered run-1, run-2 and so on, and every one is written to the plan's ledger in order. Each ledger line carries the digest of the line before it. Editing a line, changing the order or taking out a line in the middle breaks the chain or no longer matches a receipt, and the check says which of those happened.

The last lines are different. They can be cut off together with their runs, and neither the folder nor a receipt file shows that. A receipt file says how many runs its plan allows. So for a result that you publish, let the plan allow exactly the runs that you make, as in `tallylock run --repeat 5 --max-attempts 5 -- python eval.py`. When the file holds all of them, no run of that plan is missing.

You can also anchor the latest ledger line to public timestamp calendars. That gives outside evidence that the ledger already had that many lines at that time. Anchoring is on by default for `run`. If the calendars cannot be reached, the run still counts and the anchor is reported as pending.

## Where the score comes from

The command reports a score by printing a line like `tallylock: score=0.742` or `tallylock: score=74/100`. If it prints several, the last one counts. A decimal is recorded exactly up to 15 decimals and rounded beyond that, because Python prints 5/6 with 16. It can instead write a file with `{"numerator": 74, "denominator": 100}`. TallyLock stores the score as exact whole numbers, never as a rounded decimal. If no score is found, the attempt is recorded with no score.

## Why the mean, not the best

Running the same setup again gives a different result each time because of random seeds, sampling and timing. Each attempt is one draw from that spread. The best of many draws is biased upward: the more times you try, the higher the best gets, even when nothing improved. The mean of completed attempts does not have that bias, so it is the honest estimate of what the setup scores.

The claim line shows both. "Best" is the highest completed score. "Adjusted" is the mean of completed attempts. The range after it is a 95% interval for that mean, using the Student t distribution with the sample standard deviation. With one completed attempt there is no interval. The mean and the best are computed exactly; only the interval width is rounded, and it is rounded up.

Failed attempts, meaning a nonzero exit code, are counted and shown but are not averaged and cannot be the best. A completed attempt that printed no score is shown as unscored and is also left out of the mean.

## Reading a claim line

    0.742 best of 14 runs; adjusted 0.712 ± 0.011 (95% CI, 12 completed, 2 failed); plan 3f2a9c1d (1 of 3 in repo); ledger 9b1e04aa; tallylock check

This says 14 attempts ran under plan 3f2a9c1d. Twelve completed and two failed. The best completed score was 0.742 and the mean of the twelve was 0.712, give or take 0.011. This plan was number 1 in its folder, and the highest number that the folder had given was 3. The ledger short ID names the exact ledger line the numbers were computed from, so a claim made after run 14 still checks after more runs are added.

`tallylock check` finds the plan and ledger line, rechecks the ledger and every attempt receipt, recomputes each number and reports match, mismatch with the fields that differ, or not found. Plans made after the claim change nothing. When an older plan was deleted, the count no longer matches, and the check says so.

## When is a new result worse?

`tallylock gate` and `tallylock compare --claims` answer this for two sets of runs. An eval of a language model gives a slightly different result every time, so a lower number alone means little. In a simulation with 100 cases, half of them flaky or failing, and nothing changed, a rule that blocks on any drop blocks about half of all releases. TallyLock asks a different question: if nothing had changed, how often would chance alone give a result this bad?

**Two tests for the pass rate.** Both look at each case on its own, so a hard case is compared only with itself.

- The whole set. Take a case that passed 7 of its 10 runs, 5 on each side. If the change did nothing, those 7 passes were dealt to the two sides at random. TallyLock counts every way to deal every case's passes and asks how many of them leave the candidate with as few passes as it has. This is the exact Cochran-Mantel-Haenszel test. It must be under 2.5%. The run totals must agree in a second, plain t test, so that one bad run (an outage, a slow server) cannot look like a real drop. That test may leave out up to half of the candidate's runs, the worst ones first, so that a few bad runs cannot hide a real drop either.
- Broken cases. A case that passed every baseline run and no candidate run is rare by chance. With 5 runs of each version, a case that passed 5 of its 10 runs looks like this by luck 1 time in 252. TallyLock counts them and asks whether there are more than luck explains, at 1%. This test finds a few cases that broke outright in a large set, where the average hardly moves.

The human intervention rate uses both tests at 0.5% each. Cost per finished task and plain scores use Welch's t test on one number per run, at 0.5% and 5%.

**Five answers.** `worse`: a test says so and the drop is larger than your tolerance. `unclear`: it looks worse, but chance does that too often to say, or only some of the runs show it, or a very bad baseline run hides that it would be worse. `not worse`: no drop beyond the tolerance. `better`: the same tests, the other way round. `not enough runs`: the check could not have seen a real problem, so it refuses to call the result safe.

**The numbers in the answer.** Rates stand in percent, and what a rate lost stands in points: from 96.7% to 85.0% is a drop of 11.7 points. How often chance alone would do that stands as a count, "at most 2 times in 10,000", so that nobody takes it for a pass rate. It is always rounded up. 100.0% and 0.0% mean all and none, so 1,999 of 2,000 is 99.95%. Costs are in US dollars, and a plain score keeps the scale of your eval.

**Too few runs is not a pass.** Fewer than 3 runs of a version is always "not enough runs". Above that, TallyLock works out how many always passing cases would have to break before it usually noticed. If that is more than 10% of the set, rounded up to whole cases, the answer is again "not enough runs". `--min-detectable` sets this share: the share of the cases that may break outright without this check usually noticing. When it says that it would usually notice 3 broken cases, it does notice them 72 to 88 times in 100 in simulation, with 20 to 400 cases and 3 or 5 runs of each version. All of this is about cases that break outright. A small drop spread over many cases [takes more runs](#how-many-runs-do-i-need).

**No results are not a pass either.** When no run of a side gave results, or when more than half of all its results are errors or missing, TallyLock compares nothing, and `gate` blocks whatever any option says. Below that, an error counts as failed, and so does a missing result.

Use at least 5 runs of each version. With steady cases the check then accepts a set of any size; 3 runs need at least 11 cases. A set of up to 10 cases with flaky ones can need 7 runs of each version, and with the default settings 7 are always accepted. In such a small set the check must notice a single broken case, and a flaky case can look broken by chance. In a simulation where every case passed half of the time, 5 runs of each version were too few to judge the pass rate 35 times in 100 with 5 cases and 74 times in 100 with 10. The message says how many runs it takes to notice that one case.

Costs need the runs more than anything else. In a simulation where half of the cases are flaky and nothing changed, 3 runs of each version were too few to judge the cost 7 to 9 times in 10, and 5 runs of each version at most 1 time in 10.

**How often it is wrong.** When nothing changed and the runs are independent, the tests of the pass rate and of the interventions, which are exact, say `worse` at most 4.5% of the time together. The cost adds about 0.5% when both sides have equally many runs. So one comparison of all three stays under 5%, and it was 1.3 to 2.1% in simulation. With 100 cases, half of them flaky or failing, and one in ten broken, it finds 93% at 3 runs of each version. With one in twenty broken it finds 76% at 5 runs of each version. `tests/test_noise.py` checks these numbers with a margin.

Welch's test, for costs and plain scores, is an approximation. With 3 runs on one side and 10 or 30 on the other, the cost alone was called worse in up to 1.5% of unchanged pairs. For a plain score the limit is about 5%. In simulation with equally many runs on both sides, 3 to 20 of them, it called an unchanged version worse 3 to 5% of the time. With 3 to 5 runs in the baseline and 10 to 30 in the candidate it was up to 7%. So record as many runs of one version as of the other.

`tallylock compare` looks both ways, for better and for worse, with a 95% range. Two equal versions looked different 4 to 6% of the time with 5 or more runs of each version, but 6 to 8% with 3 runs against 10 or 30, and 9 to 13% with 2 runs against 10 or 30. It warns when a side has fewer than 5. `tallylock gate` asks only whether the new version is worse, and that takes less evidence. So it can say `worse` where `compare` says tied, and `compare` tells you when that is so.

**On real models.** The numbers above come from simulations. [The noise study](https://github.com/TriplePassLabs/tallylock-noise-study) tried the pass-rate rule on real answers: five small open models, GSM8K and 1,000 questions of MMLU-Pro, 20 runs each, and nothing changed between the runs. For each model and test, 1,000 random draws took two groups from these runs. The answers, in percent, as a mean over models and tests:

| Runs of each version | 3 | 5 | 10 |
| --- | ---: | ---: | ---: |
| Nothing changed: `worse` | 1.8 | 2.0 | 2.0 |
| Nothing changed: `unclear` | 46.5 | 47.7 | 47.0 |
| Nothing changed: `not worse` | 51.7 | 50.3 | 51.0 |
| Next weaker model: `worse` | 100 | 100 | 100 |
| Next weaker model: `unclear` | 0 | 0 | 0 |
| Next weaker model: `not worse` | 0 | 0 | 0 |

For the pass rate alone the limit is 3.5%. Taken one by one, 1 of the 30 results behind them is above that limit, the highest with 3.7% (OLMo 2 1B on GSM8K, 3 runs of each version). The 8 swaps to the next weaker model cost 3.5 to 31.1 points, which is a large loss. All draws of a model come from the same 20 runs, so these shares describe those runs. They are not a new proof of the limits above.

**Runs that go bad together.** The tests treat the runs of one side as independent. If whole runs swing together, because of a shared seed, a cache or a service that has good and bad hours, the first test is guarded and the second is not. With 400 cases, 3 runs of each version and a swing of 20 points shared by every flaky case, the rule says `worse` 7% of the time with nothing changed. With 5 runs of each version it is 3%. Spread the runs out, and use 5.

**A very bad run in the baseline.** It pulls the baseline's average down, so a real drop can look like no drop at all. TallyLock looks at the lowest baseline runs, at most half of them. When one is far below the runs above it, both case by case at 0.5% and against their spread, and the candidate would be `worse` without it, the answer is `unclear`. The text names the run, so you can check it or record the baseline again. This is a warning and blocks nothing by default. In simulation, 30 of 100 steady cases fell to 70% and the baseline had bad runs: 1 of 3, 1 of 5 or 2 of 10. The warning came in 96 to 100% of the trials. In a mixed set of 100 cases with 1 bad run of 5 it came in 80%. When half of the cases are flaky, it came in 39% at 3 runs of each version and in 84% at 5. When most of the baseline's runs are bad, none of them stands apart and there is no warning. When nothing changed and the runs were independent, it came in at most 0.3%. When whole runs swing together, 2 to 8% of unchanged versions with 100 cases get it at 3 or 4 runs of each version, 15% with 400 cases, 3 runs and a swing of 20 points, and at most 3% from 5 runs on. When a tenth of all runs are real outages, up to 12% get it at 20 runs of each version, and there the warning is right.

Costs and plain scores have no such look. One baseline run that is far off mostly makes them `not enough runs`. One that is less far off can hide a small change without a word. In simulation with 10 runs of each version and little noise, a baseline run at 1.5 times the cost hid a rise of 3% every time and one of 5% half of the time. A baseline score of 0.5 next to scores of 0.9 hid a drop of 0.02 every time and one of 0.04 half of the time. Without a tolerance, rises of the cost by 10% stayed hidden in at most 1% of the trials, and drops of the score by 0.08 never did.

**Two comparisons are two chances.** The comparison with an older release is a second one with its own 5%. So is every re-run of a check: running it again until it passes is the best-of-N problem in another place. The pull request comment keeps the earlier verdicts for that reason. When the base branch itself is worse than that release by the same tests, the second comparison only warns, because the pull request did not cause it ([more](RELEASE_CHECK.md#where-the-baseline-comes-from)).

The worst run is still shown for every claim. It no longer decides: the worst of five runs gets worse by adding runs.

## How many runs do I need?

That depends on the change you do not want to miss. The numbers here come from a simulation in which one case in five is flaky and passes 50 to 90% of the time. With more flaky cases it takes more runs.

5 runs of each version are made for cases that break outright. They found 1 broken case of 14 in 95% of the trials, 2 of 40 in 99% and 2 of 100 in 94%, but 1 of 40 in 69%. 10 runs of each version found each of these in 96% or more.

A small drop that is spread over many cases takes more runs or more cases. This is how often the answer is `worse` when the pass rate really dropped, with the drop spread over a third of the cases:

| Cases | Real drop | 5 runs of each version | 10 runs | 20 runs | 50 runs |
|---|---|---|---|---|---|
| 14 | 2 points | 3% | 6% | 14% | 38% |
| 14 | 5 points | 11% | 30% | 63% | 96% |
| 14 | 10 points | 44% | 85% | 99% | 100% |
| 40 | 2 points | 8% | 18% | 39% | 81% |
| 40 | 5 points | 41% | 79% | 99% | 100% |
| 40 | 10 points | 91% | 100% | 100% | 100% |
| 100 | 2 points | 20% | 45% | 81% | 99% |
| 100 | 5 points | 81% | 99% | 100% | 100% |
| 400 | 2 points | 70% | 97% | 100% | 100% |

Cases count as much as runs: 100 cases find a drop of 5 points with 5 runs of each version more often than 14 cases do with 20.

The check itself says what holds for your set, such as "A drop of the pass rate under 11.4 points can look like noise when it is spread over many cases". Read that number as the middle, not as a wall. In 48 kinds of sets, with 14 to 400 cases, 3 to 20 runs of each version and no, a fifth or half of the cases flaky, a drop spread evenly over all cases was called `worse` this often:

| The real drop | Called `worse` |
|---|---|
| half of that number | in 5 to 20% of the trials |
| that number | in 33 to 56% |
| one and a half times that number | in 64 to 89% |

The number is worked out with a formula, and where the test itself counts, the real limit can be a little lower. Four times as many runs bring it down to between a quarter and a half of that, and the check says to how much. The human intervention rate has a stricter test, so its number is larger.

`python tools/how_many_runs.py` prints the whole tables, with the rule itself, fixed seeds and 1,000 trials for each number. `tests/test_noise.py` checks a part of them with a margin.

## Two models on the Receipts Board

The board ranks plans with a lock by the average of their runs. For each two of them it says whether the averages are clearly apart. It asks only the t test on the run totals that guards the first test above, with the higher average first: one-sided, at 2.5%, and it may leave out up to half of the lower plan's runs, the worst ones first. Fewer than 3 runs on a side are not enough.

The two tests on single cases are not used here. They ask whether any case got worse. That is the right question for two versions of one system. Two different models almost never pass exactly the same cases, so one of them is almost always worse somewhere. In a simulation of two models with the same true pass rate, 100 to 1,000 cases, 3 in 10 of them flaky, and 5 to 20 runs of each version, all tests together called the two models apart in 95 to 99% of the trials, and the t test alone in 4 to 6%. When the two models were alike on nine of ten cases, all tests together still did so in 27 to 53% with 100 cases and in 91 to 99% with 400 or 1,000. The t test stayed at 4 to 6%. So compare two models by the line on the board, and not with the gate. The gate is for two versions of one system.

What it can miss: with 400 cases and 5 runs of each version, it called a true gap of 1 point clearly apart in 24% of the trials and a gap of 2 points in 70%. With 20 runs of each version it was 77% and 100%. With 1,000 cases and 20 runs of each version it saw a gap of 1 point in 99%.

Every pair is a comparison of its own. Among many equally good models, some pair will look clearly apart by chance.

"Not clearly apart" is about the averages only. The two models can still pass different cases, and the board does not show which. `tests/test_board_lock.py` repeats a small part of the simulation: two equally good models and 400 cases.

## What it cannot tell you

- It cannot show that the command did what its name says, or that the score is computed correctly. TallyLock records what the command printed.
- A lock holds the names of the cases and TallyLock's own rule for a pass. It does not hold the checks inside your eval tool, such as the `assert` lines of promptfoo. Give the file that holds them to every run with `--dataset FILE`. Then `gate` and `compare --claims` say when it differs.
- It cannot see attempts run outside TallyLock, in another clone, or before the plan existed. The plan count covers this repository only.
- It cannot see runs that were cut off at the end of a plan, unless the plan allows no more runs than are there.
- It cannot stop someone from deleting a whole plan or the whole `.tallylock` folder. An anchored ledger line shows a ledger existed; it does not show what was never anchored.
- Timing is reported by the local clock and is not evidence of when anything ran.
- The interval assumes attempts are independent draws from the same setup. Shared caches, warm starts or a changing outside service can break that.
- The interval says how well the mean is pinned down for this setup. It says nothing about how the setup would do on different data.
