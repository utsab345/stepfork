# External comparison protocol

## Purpose

This protocol defines conditions for fair comparisons of deterministic agent-test semantics in DeepEval, Promptfoo, Inspect AI, and related tools. A limited adapter-conformance experiment now exists at `stepfork_bench/external_baselines/`: three frameworks were run on the same three precomputed outputs for one output-only oracle. That run does not compare trajectory or mutation-testing semantics and is not a product effectiveness comparison. The 15-task runner still evaluates Stepfork's own API only.

## Equivalence gate

Do not compare detection rates until each system can consume the same fixed task inputs, tool-call/result observations, retrieval evidence, and ground-truth labels without model calls. An adapter must implement only documented public interfaces and must be checked against hand-authored conformance cases before scoring. Record adapter code, package versions, config, dependencies, and raw per-case outcomes.

The comparison unit is a task × controlled mutation × assertion strategy. The same mutation set and benign alternatives must be supplied to every system. Invalid mutations are excluded from kill/survival denominators and listed separately. Rejected benign alternatives count as false positives. Frozen replay is an environment control; it is not assigned a mutation score unless a specific assertion oracle is declared and applied equally.

## Candidate tools and feasibility

| System | Candidate semantics | Fair offline path | Gate / exclusion |
|---|---|---|---|
| DeepEval | Custom deterministic metrics over fixture observations | Executed for a two-field JSON output subset via `BaseMetric`; versions/config/results are pinned in `stepfork_bench/external_baselines/`. | Excludes LLM judge; no trajectory/tool/retrieval claims were compared. |
| Promptfoo | Assertions over deterministic provider outputs and test cases | Executed with local echo provider and custom JavaScript subset assertion; see pinned package and raw output. | Promptfoo reports expected test failure via exit 100; runner validates per-case expected decisions. This is output-only. |
| Inspect AI | Task/scorer execution over local fixture samples | Executed custom scorer directly over fixture outputs without task solver or model; see pinned package and raw output. | No trajectory/tool/retrieval claims were compared. |
| pytest | Direct deterministic assertions | Yes, as a transparent hand-written baseline | Useful only if the assertion authoring effort and oracle are matched; do not present generic pytest as a product comparator. |

The checked-in run uses DeepEval 4.3.7, Inspect AI 0.3.295, Promptfoo 0.126.0, and Python 3.12.14. Promptfoo 0.126.0 was chosen for the available Node runtime; it should not be read as the newest version. Tool capabilities change; see the experiment's pinned files and access dates in this repository. The existing experiment is one conformance point, not a complete cross-tool study.

## Protocol

1. Freeze the dataset manifest and task fixture hashes.
2. Have independent authors implement adapters from this protocol, blinded to Stepfork outcomes.
3. Run a public conformance suite containing baseline acceptance, one valid mutation per operator, and benign-alternative handling.
4. Report task-level results and adapter exclusions; do not substitute tool defaults that change the estimand.
5. Publish complete commands, lockfiles, versions, machine-readable outputs, and failures.

No superiority claim is supported by the current experiment. Framework output decisions matched on three cases; this narrow agreement does not establish general semantic equivalence. A broader comparison must still implement shared tool-call, trajectory, retrieval, mutation, and benign-variant fixtures, pass a conformance gate, and receive independent review.
