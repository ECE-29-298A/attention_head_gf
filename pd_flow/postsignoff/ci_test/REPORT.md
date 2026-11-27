# CI `test` workflow failure at the divider step (phase 1, agent F)

Written by the orchestrator from the agent's hand-back (the harness blocked the agent from writing this
file). Items marked "checked" were re-verified by the orchestrator on 2026-11-27.

## Root cause
At end of file, `$fscanf` returns 0 in Verilator 5.020 (ubuntu-24.04 apt, what CI installs) and -1 in
Verilator 5.046 (this machine). `test/divider/tb_divider.sv:86` asserted `status == -1`.

- Instrumented original testbench (`logs/instr_*.log`, checked):
  - 5.020: `status=0 checked=1099545 feof=1`, then the fatal at `[276725350000]`, the same timestamp as CI.
  - 5.046: `status=-1 checked=1099545 feof=1`, PASS.
- So every vector passed in CI; only the end-of-file check failed. The divider RTL is not involved.
- The old check was also weak under 5.046: a truncated file, a short last line, a dropped line, a dropped
  line plus a duplicate, and an extra vector all passed (`logs/negctl_old_tb_host_verilator5046.log`, checked).

## Fix: `ci_test.patch` (test/divider/run.py, test/divider/tb_divider.sv)
- `run.py` passes `+COUNT` (the number of vectors it generated) and `+DIGEST` (a 32-bit hash of every field).
  The vector file is byte-for-byte what it was.
- The testbench recomputes the hash and asserts `$feof(fd) && checked == count && digest == expected_digest`.
  It still requires `count > 100000`.
- The check is stricter than before: the file must hold exactly the generated vectors, in order.

## Verification
- CI-like container (`Dockerfile`, `ci_steps.sh`): `ubuntu:24.04` arm64, iverilog 12.0, Verilator 5.020,
  Python 3.11.18, cocotb 2.1.0. All seven steps of `test.yaml` against HEAD's source:

  | Step | Before | After |
  |---|---|---|
  | 3 `test/` make | pass (3 pass, 1 skipped) | pass |
  | 4 block tests | pass, 3 of 3 | pass, 3 of 3 |
  | 5 controller | pass | pass |
  | 6 divider | FAIL, same error as CI | pass, 1,099,545 vectors |
  | 7 spi_byte test and lint | pass | pass |

  Step 7 had never run in GitHub CI on this branch. The skipped test in step 3 is `real_smollm_head`, which
  skips when its data file is absent; CI skips it too.
- Negative controls with the new testbench, under both Verilator versions (`logs/negctl_new_tb_*.log`,
  checked for 5.020): truncated by 1000 lines, last line cut short, corrupt token, dropped line, dropped line
  plus duplicate, extra vector, trailing junk, wrong expected value. All eight fail.
- Orchestrator's own run: patch applied to a clean `git archive HEAD` copy, `python3 test/divider/run.py`
  under Verilator 5.046: PASS, 1,099,545 vectors. `git apply --check` passes on the repo.

## Not verified
- x86-64: the container is arm64. Tool versions match CI and the failure reproduced at CI's timestamp, but
  only a real CI run after a push confirms it.

## Leftovers
- Docker image `cidiv-ci:2404` and scratch copies under `~/ttharden/cidiv_*`.
