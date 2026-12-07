# Does Your Agent Regression Test Test the Specification or the Accident? Measuring Behavioral Test Effectiveness in AI Agents

**Full exploratory paper draft — not peer reviewed; no independent dataset review**
**Artifact:** Stepfork-Bench executable dataset v1, 15 maintainer-authored tasks.

## Abstract

Agent regression tests can preserve an observed execution, even when that execution contains details absent from the task specification. We present an offline, deterministic benchmark artifact for inspecting how output-only, trajectory, run-pinned, and claim-pinned assertions respond to controlled trace mutations and a benign output variation. The executable suite contains 15 synthetic tasks across tool use, retrieval-augmented generation, customer support, multi-step workflows, and MCP, with three predeclared mutations and one benign alternative per task. Across 45 valid trace mutations, output-only assertions detected 0, trajectory assertions detected 15, run-pinned assertions detected 45, and claim-pinned assertions detected 45. Each strategy was evaluated on 15 telemetry-addition alternatives: run-pinned checks rejected all 15, while the other three accepted all 15. Frozen replay was exercised as a control and is not assigned mutation-detection rates. These results are descriptive outcomes of a maintainer-authored convenience dataset. The task claims, fixture values, mutants, and evaluation mappings share an author; the claim evaluator partially restates fixture values; mutations alter recorded traces rather than independently implemented agents. We also ran a narrow external-scorer conformance experiment, not a broad baseline comparison. The results do not establish comparative effectiveness, independent ground truth, or generalization. We publish the fixtures, runner, raw per-case JSON, methodology, and an external-comparison protocol to enable inspection and independent review.

## 1. Introduction

Agent executions combine model decisions, tool calls, retrieval, application state, and orchestration. Tests at different boundaries answer different questions. Frozen replay can make dependency responses reproducible. Output checks can constrain a final response. Trajectory assertions can constrain selected calls. Run-pinned assertions can preserve a captured execution. Claim-pinned checks can encode task-level requirements. A test may be reproducible yet still encode accidental details; a correct final answer can also conceal a harmful tool interaction.

This work asks: **Does an agent regression test validate the intended specification or merely reproduce an accidental execution?** We provide an executable artifact that compares deterministic assertion styles on synthetic traces, controlled trace transformations, and benign output variation. The artifact is designed to expose method and dataset behavior rather than to claim broad efficacy.

The current dataset has 15 executable tasks, three per category. Every task is authored by the project maintainer, and all independent-review fields are pending. Task contracts, fixture values, mutation rationales, and labels have not been independently adjudicated. The benchmark is therefore not yet a validated scientific dataset. We make no novelty or superiority claim.

## 2. Related work

Agent capability benchmarks study task success in interactive environments. AgentBench evaluates language models across environments ([Liu et al., 2023; ICLR 2024](https://arxiv.org/abs/2308.03688)); τ-bench studies tool-agent-user interaction under domain rules ([Yao et al., 2024](https://arxiv.org/abs/2406.12045)); BrowserGym provides web-agent tasks and infrastructure ([Le Sellier De Chezelles et al., 2024](https://arxiv.org/abs/2412.05467)). They are relevant sources of task-design considerations, but their main estimands differ from regression-test oracle adequacy.

Chronicle studies record/replay and regression testing of LLM agents ([Chawla and Koul, 2026](https://arxiv.org/abs/2609.20625)). AgentCheck provides a reproduction and intervention workbench for MCP agents ([Mazumder and Lia, 2026](https://arxiv.org/abs/2607.11098)). MCP-Injector studies protocol-aware fault injection ([Iannillo et al., 2026](https://arxiv.org/abs/2610.32555)). These works are close in motivation. We do not claim that replay-based agent testing, MCP fault injection, or mutation testing for agents is novel.

General evaluation systems have potentially compatible deterministic capabilities. Promptfoo documents output assertions and trace-related assertions ([deterministic metrics](https://www.promptfoo.dev/docs/configuration/expected-outputs/deterministic/)). DeepEval supports custom metrics, including metrics that do not use an LLM ([custom metrics](https://deepeval.com/docs/metrics-custom)). Inspect AI scores task samples with configurable scorers ([standard scorers](https://inspect.aisi.org.uk/standard-scorers.html)). A small output-only conformance run is described below; broader trajectory, retrieval, mutation, and usability equivalence remains unexecuted. The [comparison protocol](EXTERNAL_COMPARISON_PROTOCOL.md) defines an equivalence gate before any external score comparison.

## 3. Research questions

- **RQ1:** How do four deterministic assertion styles respond to the suite's predeclared trace mutations?
- **RQ2:** How often do they reject the suite's benign telemetry alternative?
- **RQ3:** Can a local runner produce inspectable, repeatable per-task and aggregate outcomes without paid APIs or network access?
- **RQ4 (future):** Do results hold for independently authored task contracts, live buggy agents, diverse valid trajectories, and external testing systems?

RQ1–RQ3 are answered only descriptively for the checked-in fixture set. RQ4 is unanswered. No inferential hypotheses or significance tests are made.

## 4. Benchmark design and methodology

### 4.1 Tasks and fixtures

Dataset v1 contains 15 JSON fixtures: three each for tool use, RAG, customer support, multi-step workflows, and MCP. Each includes a request, written specification, deterministic baseline tool sequence and results, expected output, claim fields, three mutations, and one benign output variation. RAG tasks attach local deterministic evidence metadata. MCP tasks represent interactions as captured tool events; they do not start an MCP server. Individual Markdown task cards summarize the contracts.

Task IDs, categories, fixture paths, and quotas are in `research/stepfork_bench/dataset/manifest.json`. The runner checks manifest consistency, task uniqueness, category counts, provenance, baseline trace validity, and baseline acceptance. Fixture SHA-256 digests and experiment-config hash are included in the raw result. Execution uses fixed timestamps and local data; no model, network service, GPU, paid API, or external tool is required.

### 4.2 Provenance and review

The author field is `project_maintainer`; reviewer is null and status is `pending_independent_review` for all tasks. We do not represent the tasks as independently authored. Mutation rationales and expected outcomes are predeclared, but share the same author as the task and evaluation mapping. They are hypotheses awaiting independent review, not independently established ground truth.

### 4.3 Strategies

1. **Frozen replay control:** executes the baseline calls through a saved Stepfork trace, verifies completion, and checks that live tool bodies do not execute. It has no mutation detection score because replay substitutes dependency outputs but does not classify task correctness without an assertion oracle.
2. **Output-only:** checks the task-relevant `message` or `answer` subset.
3. **Trajectory:** checks the ordered tool-name sequence.
4. **Run-pinned:** checks exact final output, call order, tool arguments, and tool results from the recorded baseline.
5. **Claim-pinned:** checks the structured task output, required call sequence, arguments, results, and retrieval evidence when required.

The strategy mapping is not an isolated experiment. Claim-pinned checks are generated from `claims` fields colocated with the baseline fixture and assert exact baseline tool values. On the chosen mutations, they are therefore close to run-pinned checks. The perfect claim-pinned score is partly a consequence of construction and should not be read as evidence of superior oracle quality.

### 4.4 Mutations and benign alternative

Each task has three trace-level mutations: alter one required argument, alter one required tool response, and remove one required tool call together with its paired response. Each mutation has a stable ID, rationale, `spec_violation` label, and expected claim-pinned rejection. A mutant must remain structurally valid; invalid cases are tracked separately and excluded from detection and survival rates. The present 45 candidates were all valid.

Each task has one benign alternative that adds `_debug_ref` output metadata while retaining the stated result and tool behavior. It is accepted by output, trajectory, and claim-pinned checks, and rejected by exact run-pinned output equality. This is a designed single type of alternative, not a representative sample of valid behavior.

### 4.5 Metrics and analysis

For `k` killed, `s` survived, and `i` invalid cases, detection is `k/(k+s)`, survival is `s/(k+s)`, and invalid rate is `i/(k+s+i)`. Survival of a pre-labeled violation is also the false-negative rate. Rejection of a benign case is a false positive. Invalid mutations do not enter kill/survival denominators. Results are reported per task and mutation kind as well as aggregated.

The fixed suite is a convenience dataset, not a random sample. Mutations are nested within tasks, and task fixtures share an author and compact trace representation. We report descriptive counts and proportions without confidence intervals. Repeated evaluator decisions test determinism; they are not independent observations. Timing uses `time.perf_counter_ns`, is host-dependent, and is excluded from deterministic result comparisons.

## 5. Experimental results

The checked-in raw output is `research/stepfork_bench/dataset/results.json`. It contains 15 tasks, 45 valid mutants, 180 task-mutation-strategy rows, 60 benign-alternative outcomes, and one frozen-replay control summary for each task. There were no invalid mutations.

| Strategy | Killed / 45 | Survived | Detection | Survival / false-negative | Benign rejected / 15 |
|---|---:|---:|---:|---:|---:|
| Output-only | 0 | 45 | 0% | 100% | 0 (0%) |
| Trajectory | 15 | 30 | 33.3% | 66.7% | 0 (0%) |
| Run-pinned | 45 | 0 | 100% | 0% | 15 (100%) |
| Claim-pinned | 45 | 0 | 100% | 0% | 0 (0%) |
| Frozen replay | Not applicable | Not applicable | Not defined | Not defined | Not an assertion strategy |

By mutation class, trajectory assertions detected all 15 missing-call mutations and none of the 15 argument changes or 15 tool-response changes. Output-only assertions detected none of these three classes. Run-pinned and claim-pinned assertions detected all 15 in each class. These perfect results are explained by evaluator construction: both specs constrain the exact values changed by these operators. The outcomes demonstrate expected sensitivity in the implemented harness, not independent behavioral correctness. Per-task values, timings, environment metadata, and exact decisions are available in JSON.

The earlier one-task pilot under `research/stepfork_bench/results.json` is a separate experiment with six different mutation classes and is not pooled with this dataset. DeepEval, Promptfoo, and Inspect AI were each run only on the one-task, three-output conformance experiment described in Section 6; no broader baseline detection comparison was run.

## 6. External scorer comparison

We ran a deliberately small conformance comparison on the same three precomputed outputs for `rag.numeric_citation.v1`. DeepEval 4.3.7 used a custom `BaseMetric`; Inspect AI 0.3.295 used a custom scorer; Promptfoo 0.126.0 used its local echo provider and a JavaScript assertion. All checked the same two-field JSON subset (`answer`, `citation`) and allowed additional fields. Python was 3.12.14 on Linux x86_64; the Promptfoo run used the locally installed Node.js runtime. The exact environment, configuration, commands, outputs, and timings are recorded in `external_baselines/comparison_results.json` and `external_baselines/raw/`.

All three adapters accepted the baseline, rejected the changed numeric answer, and accepted the benign extra telemetry field. DeepEval and Inspect exited successfully with 2/3 cases accepted and one expected rejection. Promptfoo likewise reported 2 passed and 1 failed assertion, and returned its expected nonzero test-failure exit status (100); the runner verified that the case-level decision matched the fixture label. Per-case scorer medians were 17.0 μs for DeepEval and 291.9 μs for Inspect in this run; Promptfoo reported 18 ms aggregate provider latency. These are single-run measurements with different boundaries and are not performance comparisons. Whole-process runtimes also include framework startup and JSON reporting.

This experiment establishes that each chosen extension point can express this tiny deterministic output oracle. It does not compare the frameworks' native task formats, usability, trajectory support, tracing, mutation generation, runtime performance, or agent quality. The oracle and case labels remain maintainer-authored, and the comparison is not independent ground truth. Promptfoo 0.126.0 was pinned because the available Node runtime in the experiment environment did not satisfy the newer package's declared runtime range. No broader score or superiority claim is made. The [external comparison protocol](EXTERNAL_COMPARISON_PROTOCOL.md) describes the scope and reproduction process.

## 7. Threats to validity

- **Oracle circularity:** one maintainer wrote task statements, baseline fixtures, claims, mutation labels, and evaluator mapping. Claim checks partially restate baseline values.
- **Mutation validity:** trace-field changes do not demonstrate that a real agent can produce, or would be affected by, the altered behavior.
- **Task diversity:** the scenarios differ in domain and behavior, but all use a compact event-fixture interface and share three mutation templates. Independent similarity review has not occurred.
- **Ground truth:** no independent reviewer has adjudicated specifications, mutations, or benign alternatives.
- **False positives:** one telemetry addition type per task is too narrow to estimate general false-positive behavior.
- **Treatment confounding:** the assertion strategies constrain different dimensions; claim-pinned and run-pinned both cover the changed values.
- **Implementation coupling:** Stepfork's evaluator and trace models implement the measured assertions.
- **External validity:** no production tasks, independently authored agent implementations, paid-model variability, or independently reviewed tasks were evaluated. The three external frameworks were exercised only as deterministic output scorers on one task's three outputs.
- **Statistical conclusion:** fixed convenience tasks and within-task mutations do not support population confidence intervals or significance tests.
- **Performance:** local evaluation and replay timings depend on machine, interpreter, filesystem, and load.

## 8. Limitations and next steps

The dataset meets the requested count and category quota but not independent authorship or review. The internal adversarial report `stepfork_bench/INDEPENDENT_AUDIT.md` identifies circular label checks, evaluator leakage from baseline fields, repeated mutation templates, narrowly synthetic benign variants, and task-specific semantic gaps. The challenge packet is a submission format only: because the current scorer is public, an actually blind round requires a separate custodian to keep a new task's scorer private. The three adoption pilots demonstrate red/green regression examples over local fixtures; they do not establish production deployment or broad framework coverage. The external scorer experiment found equivalent decisions on the shared micro-case but cannot compare whole platforms. It is not yet a benchmark for comparing systems. The claim-pinned score in particular should be treated as a harness check, not as evidence that specification-pinned testing is 100% effective. Mutation candidates are hand-authored trace changes rather than actual buggy programs. The original pilot and 15-task suite have different configurations and estimands and remain separate.

Before a confirmatory study, recruit independent authors and reviewers, test similarity and task ambiguity, pre-register claims before trace construction, add multiple genuinely valid trajectories, implement live deterministic agents with controlled faults, blind evaluators to outcomes, establish inter-rater agreement, and extend external comparisons only after a conformance gate. A larger independently sampled task collection should then use task-clustered analysis and publish exclusions and adapter failures.

## 9. Conclusion

We provide a runnable 15-task offline artifact and transparent per-case outcomes. In this constructed suite, run-pinned and claim-pinned evaluators reject all selected trace mutations, while only run-pinned rejects the selected benign telemetry changes. Because the same maintainer authored the tasks, fixtures, labels, and evaluator mapping, and because the claims constrain the mutated fixture values, these results cannot establish comparative test effectiveness. The main contribution at this stage is inspectable benchmark infrastructure and an explicit path toward independent review, not a scientific conclusion.

## References

- Chawla, T., and Koul, S. “Chronicle: Cut-Point Replay for Regression Testing of LLM Agents.” 2026. [arXiv:2609.20625](https://arxiv.org/abs/2609.20625).
- Mazumder, A., and Lia, N. J. “AgentCheck: A Reproduce-Intervene-Mitigate Workbench for LLM Agents over MCP.” 2026. [arXiv:2607.11098](https://arxiv.org/abs/2607.11098).
- Iannillo, A. K. et al. “Tool-Calling LLM Agents Under Realistic MCP Faults: Scale Does Not Purchase Fault Tolerance.” 2026. [arXiv:2610.32555](https://arxiv.org/abs/2610.32555).
- Liu, X. et al. “AgentBench: Evaluating LLMs as Agents.” 2023 preprint, ICLR 2024. [arXiv:2308.03688](https://arxiv.org/abs/2308.03688).
- Yao, S. et al. “τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.” 2024. [arXiv:2406.12045](https://arxiv.org/abs/2406.12045).
- Le Sellier De Chezelles, T. et al. “The BrowserGym Ecosystem for Web Agent Research.” 2024. [arXiv:2412.05467](https://arxiv.org/abs/2412.05467).
- Promptfoo. [Deterministic metrics documentation](https://www.promptfoo.dev/docs/configuration/expected-outputs/deterministic/), accessed 2026-12-06.
- DeepEval. [Custom metrics documentation](https://deepeval.com/docs/metrics-custom), accessed 2026-12-06.
- Inspect AI. [Standard scorers documentation](https://inspect.aisi.org.uk/standard-scorers.html), accessed 2026-12-06.
