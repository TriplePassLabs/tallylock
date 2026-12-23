### TallyLock (release): not compared, check blocked

- Blocked: The lock changed since the baseline \(1 case is gone\), so nothing was compared. To compare, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing \(the old prompt, model or code\), and run it. To let the change pass without a comparison, use --on-lock-change accept \(in the action, on-lock-change: accept\).

Case that is gone since the baseline (1):

- `case-001`

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 5f0e1bc4 at commit c0c0c0c0
