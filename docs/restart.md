# Empeiria replay

A saved command or Git commit alone cannot recreate a run. `python3 empeiria.py replay FAULT_ID` inspects the evidence without running a container. Missing inputs produce a list of gaps. An imported trace never supplies a command for Empeiria to execute.

## Try the two supported paths

- Run `python3 empeiria.py prepare-lab` to recreate the ten registered practice faults. It needs Docker with a local `python:3.12-slim` image. Each case gets three fresh containers per phase. The controller scores actual outputs and keeps the expected values on the host. Repeating the command skips supported cases.
- Run `python3 -m tests.smoke_restart` to test the separate checkpoint interface. It creates a disposable image from the cached base and runs a deterministic, stateful example worker nine times. It verifies that an unapproved digest is rejected and removes its own test image. The fixture is a protocol test, not a model evaluation.

After preparing the lab, `python3 -B -m tests.smoke_practice` checks all 90 replay trials, runs all 30 registered probes in offline containers, and advances a simulated clock through the ten follow-ups. It uses temporary answers and skips your learner records. This checks the software without enrolling any learners.

Neither path pulls an image. A missing dependency or interrupted restart cannot establish a cause.

## Integrate a worker

Package your worker and its entire runtime, dependencies, checkpoints and any local model weights into an image you trust. Include GNU `/usr/bin/timeout` and an executable `/opt/empeiria/restart`. The program must read one JSON object with `input` and `state` from standard input and write one JSON value to standard output. Write diagnostics to standard error. No tools from a trace will run on the host.

Keep a private JSON manifest outside the repository with mode `0600`. Start with the shape below, substituting an actual local Docker image ID and versioned worker details. Never include credentials. A state can refer to a checkpoint **inside the pinned image**, or contain all serialized state needed for that step. Do not use host paths.

```json
{
  "format": "empeiria-restart/1",
  "image": "sha256:REPLACE_WITH_LOCAL_IMAGE_ID",
  "worker": "example worker 1.0",
  "model": "deterministic",
  "interpreter": "Python 3.12.13",
  "input": {"operation": "sum", "items": [5, 7]},
  "states": {
    "before": {"offset": 0},
    "after": {"offset": 3},
    "fixed": {"offset": 0}
  },
  "expected": {"sum": 12},
  "repeats": 3
}
```

1. Run `python3 empeiria.py pin /private/restart.json`. This reads and hashes the manifest without starting Docker. Save the returned object as `data.checkpoint` on a neutral event at or before the first symptom. Record that event through `python3 faultrec.py event`. The pin records hashes and versions but omits the input, serialized states and expected answer.
2. Inspect the trace and label the fault. Promote the label to the ledger. Preserve the checkpoint event ID and the fault ID. Check the manifest and image independently before approving the SHA-256. Do not copy a hash from an untrusted trace as authority to run an image.
3. With that approval, run the following command in the same ledger.

```sh
python3 empeiria.py replay FAULT_ID --at CHECKPOINT_EVENT_ID \
  --manifest /private/restart.json --sha256 APPROVED_DIGEST
```

The manifest must match both the approval and the recorded event. The worker runs as a non-root user, with no network, no host mounts, a read-only root, a writable temporary directory, no Linux capabilities, a time limit and bounded output. The host independently requires process exit zero **and** exact JSON equality. Every restart records the verifier status, process exit, output digest and source event. The original trace is unchanged.

The report gives counts, proportions and 95% Wilson intervals for each phase. Empeiria records the transition as reproduced only when every before and fixed check passes and every after check fails. That result concerns the supplied checkpoints and test input. It cannot isolate a particular line if the checkpoints differ in several ways. Only registered, nonprivate examples with verified fixes are eligible for practice.

The design follows the separation between worker and verifier described in the [Harbor verifier guide](https://docs.harborframework.com/tasks/separate-verifier). This implementation uses a direct Docker driver with a small restart contract. It does not assume that an [ATIF trajectory](https://docs.harborframework.com/jobs/loading-trajectories) includes restorable process state.
