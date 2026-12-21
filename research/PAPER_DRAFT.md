# Does Your Agent Regression Test Test the Specification or the Accident?

*An Exploratory Benchmark for Behavioral Regression Testing in AI Agents*

**Status:** Exploratory manuscript draft. The v1 dataset is maintainer-authored and awaiting independent review.

## 1. Abstract

Agent regression tests can preserve details of one recorded execution without establishing that those details express the task specification. We present Stepfork-Bench v1, an offline, deterministic fixture benchmark for examining four assertion strategies: output-only, trajectory, run-pinned, and claim-pinned. Its 15 synthetic tasks cover tool use, retrieval-augmented generation, customer support, multi-step workflows, and MCP. Across 45 valid recorded-output perturbations, the strategies rejected 0/45, 15/45, 45/45, and 45/45, respectively. On the 15 designed benign alternatives, run-pinned assertions rejected 15/15, while the other strategies rejected 0/15. These are descriptive outcomes of a convenience dataset, not estimates of general test quality. The task fixtures, claims, mutation labels, and evaluator mappings share maintainer authorship; the claim evaluator is fixture-derived, and the perturbations do not execute independently mutated agent implementations. We also report a narrow deterministic JSON-subset conformance experiment in DeepEval, Promptfoo, and Inspect AI on one task and three precomputed outputs. The frameworks made the same decisions in that experiment, which does not compare their broader capabilities. This exploratory artifact exposes evaluator leakage and task-semantic limitations rather than establishing superiority or independent ground truth. Its fixtures, runner, raw results, audit, and protocols are provided for scrutiny and future independent review.

## 2. Introduction

Agent executions combine model decisions, tool calls, retrieved evidence, application state, and orchestration. Output checks, trajectory checks, and dependency replay therefore answer different questions. A reproducible replay can help isolate changed behavior, but it does not establish that the recorded behavior is correct. Conversely, a plausible final answer can conceal an unsafe or unnecessary tool interaction.

This is a form of the classical test-oracle problem: a test must decide whether an observed result is acceptable, and producing an expected result does not by itself establish that the expectation is correct (Barr et al., 2015). Regression testing and mutation analysis can probe whether tests react to changes, but a score is only informative about the faults and expectations actually encoded (Jia and Harman, 2011). Agent testing adds further questions about nondeterministic boundaries, external side effects, and alternative valid trajectories.

This paper asks whether agent regression tests check a task specification or merely reproduce details of one execution. It makes three bounded contributions:

1. It describes an executable, offline benchmark artifact with 15 synthetic tasks and four assertion strategies.
2. It reports the checked-in outcomes for three repeated recorded-trace transformation operators and one designed benign output variation per task, while auditing the evaluator's shared provenance and task semantics.
3. It records a narrow conformance experiment in which DeepEval, Promptfoo, and Inspect AI evaluate the same deterministic JSON subset.

The study is exploratory. All benchmark tasks and expected labels are maintainer-authored, no independent oracle review has occurred, and the fixture runner does not execute mutated agent implementations. The findings do not establish real-world agent correctness or general framework performance.

The exploratory research questions are:

- **RQ1:** How do different assertion strategies respond to controlled changes in recorded agent execution outcomes?
- **RQ2:** How do assertion strategies respond to the benchmark's designed benign execution variations?
- **RQ3:** Can external agent evaluation frameworks express equivalent deterministic JSON-oracle behavior under a controlled conformance protocol?

Section 3 positions the work among software testing and agent evaluation research. Sections 4 through 7 define the task, strategies, and experimental method. Sections 8 and 9 report the benchmark and external-framework outcomes. Sections 10 through 14 discuss interpretation, validity, limitations, conclusions, and artifact availability.

## 3. Related Work

### Classical testing, regression, and test oracles

Regression testing checks whether changes preserve expected behavior. Capture-and-replay approaches can help construct executable regression tests, as illustrated by KeYGenU (Beckert et al., 2011), while systems such as rr provide deterministic process-level replay for debugging (O'Callahan et al., 2017). Delta debugging reduces failure-inducing inputs under a repeatable oracle (Zeller and Hildebrandt, 2002). These systems operate at different boundaries from agent traces, but they underscore that replay, reduction, and regression testing are established ideas.

The test-oracle problem is directly relevant: oracle quality and availability constrain what automated tests can establish (Barr et al., 2015). Mutation analysis evaluates whether tests reject seeded changes, subject to the design and representativeness of those changes (Jia and Harman, 2011). A high rejection count over maintainer-authored trace perturbations is not evidence that the underlying expectations are correct.

### Agent evaluation and regression systems

AgentBench evaluates language models across interactive environments (Liu et al., 2024). Tau-bench studies tool-agent-user interactions under domain rules (Yao et al., 2024). BrowserGym provides an ecosystem for web-agent tasks and experiments (Le Sellier De Chezelles et al., 2024). These benchmarks inform task design, but their principal outcomes concern agent task performance rather than the adequacy of regression-test oracles.

Chronicle studies record and replay for regression testing of LLM agents (Chawla and Koul, 2026). AgentCheck provides a reproduction and intervention workbench for agents using MCP tools (Mazumder and Lia, 2026). MCP-Injector studies protocol-aware fault injection for tool-calling agents (Iannillo et al., 2026). These works overlap with the motivation for reproducible agent testing. Stepfork-Bench does not claim that agent replay, fault injection, or mutation analysis is novel.

### Evaluation frameworks

DeepEval supports user-defined metrics, Promptfoo supports deterministic output assertions, and Inspect AI supports custom scorers. These systems can express deterministic checks, but a shared output oracle does not compare their native task formats, tracing, trajectory support, or broader evaluation capabilities. Section 9 reports only the checked-in JSON-subset conformance experiment.

## 4. Problem Formulation

Let a task fixture specify a request, a recorded baseline trace, a final output, and a set of fixture-derived claims. An assertion strategy maps the recorded observation to accept or reject. The benchmark applies predeclared transformations to the recorded trace and evaluates each transformed observation against each strategy. It also evaluates a designed benign output variation.

The unit represented in the v1 aggregate is a task-transformation-strategy case. The 45 transformed traces are 15 tasks crossed with three repeated transformation operators. They are not 45 independent fault designs. The 15 benign cases are one repeated type of alternative per task. The study is a fixed convenience dataset and does not sample a population of tasks or implementations.

Terminology is intentionally narrow:

- **Detection of predeclared trace mutations** means rejection of these authored recorded-trace perturbations by a particular evaluator.
- **Survival rate of predeclared mutations** means the proportion of those perturbations accepted by that evaluator.
- **Rejection rate of the designed benign alternative** is the proportion of the 15 `_debug_ref` additions rejected by an evaluator.
- **Claim-pinned fixture sensitivity** is the claim-pinned evaluator's response to perturbations selected to change fixture values that its claims check.
- **Fixture-derived expectation evaluator** describes the provenance of the claim evaluator. It is not an independent specification oracle.

These terms distinguish outcomes in this harness from evidence about real implementation faults, general valid behavior, or specification correctness.

## 5. Stepfork-Bench Design

### 5.1 Tasks and fixtures

Dataset v1 contains 15 JSON fixtures, with three tasks in each of five categories: tool use, RAG, customer support, multi-step workflows, and MCP. Fixtures contain a request, written task specification, deterministic tool calls and responses, final output, structured claims, three predeclared trace transformations, and one designed benign output alternative. Task cards accompany the fixtures.

The runner constructs traces from fixture data. It does not invoke an LLM, network service, GPU, external MCP server, or independently implemented agent. RAG evidence is deterministic local metadata. MCP interactions are represented as trace events, not live protocol sessions.

### 5.2 Provenance and evaluator independence

The dataset manifest and provenance record identify all 15 tasks as maintainer-authored and awaiting independent review. There are no independent task authors or reviewers recorded. The task text, fixture values, claims, transformation rationales, expected labels, and scoring mappings therefore share a source.

The claim evaluator checks values derived from the same fixture construction process. In several cases, the perturbations change fields that the evaluator explicitly checks. Agreement between the evaluator and the authored labels is consequently a circular consistency check, not independent evidence that the task specification is correct. Claim-pinned fixture sensitivity must not be interpreted as oracle quality or general behavioral correctness.

The audit also identified gaps between some scenario descriptions and the state transitions actually represented. For example, the shipping task records `approved: true` in a purchase argument but has no separate approval interaction; the duplicate-charge task records one refund response but does not check a ledger state; and the rollback task records a `rolled_back` result without independently checking post-rollback state. These fixtures do not fully exercise the corresponding scenario contracts.

### 5.3 Recorded trace transformations

Each task has one transformation from each of three reused operator families:

1. Change a tool argument.
2. Change a tool response.
3. Remove a required tool call and its paired response.

The runner alters recorded trace data. It does not change application source, execute a faulty agent implementation, or demonstrate that a live agent would generate the altered behavior. All 45 transformed traces in the checked-in dataset were valid according to the runner.

The term *expectation-leaf perturbation* refers to a different capability in Stepfork's export scoring utilities. Those utilities derive value-level cases from expectation data and score supplied outcomes; they are not the source of the 45 v1 transformations and do not execute a modified agent. *Actual implementation mutation* would modify executable agent or application logic and run that changed program. The v1 experiment does not do this.

### 5.4 Designed benign alternative

The v1 benign alternative adds a `_debug_ref` field to the final output while leaving the recorded tool calls and results unchanged. It is one repeated, fixture-authored alternative, not a sample of arbitrary valid implementations, reordered trajectories, or naturally occurring telemetry. Its observed results support claims only about this exact addition.

## 6. Assertion Strategies

The benchmark compares four evaluators and one control:

1. **Output-only:** checks the `answer` field when present, otherwise the `message` field. If neither field exists, the constructed output subset is empty.
2. **Trajectory:** checks the ordered tool-name sequence. Exact sequence requirements may reject a valid alternative ordering; v1 does not test such reorderings.
3. **Run-pinned:** checks the recorded final output, call order, arguments, and tool results.
4. **Claim-pinned:** checks structured output, required call sequence, arguments, results, and retrieval evidence when specified. These claims are colocated with the fixture and are not independently authored.
5. **Frozen replay control:** replays recorded dependency outputs and verifies replay completion without executing live dependency bodies. It is an environment control, not an assertion strategy and has no trace-mutation score.

Run-pinned and claim-pinned evaluators overlap on the selected perturbations because both constrain fields changed by the transformations. Their outcomes should not be read as a comparison between an independent specification oracle and exact trace matching.

## 7. Experimental Methodology

### 7.1 Execution and outcomes

The reproducible runner is `research/stepfork_bench/run_dataset.py`. It validates the task manifest, fixture structure, provenance, baseline traces, and baseline evaluator outcomes before applying the predeclared transformations. Experiment configuration records five evaluator repetitions per case and five frozen-replay repetitions per task. Repetitions are used to inspect determinism, not as independent observations.

The fixed experiment uses local data, fixed timestamps, and no model or network access. The raw output records fixture digests, configuration metadata, outcomes, and timing from `time.perf_counter_ns`. Timing depends on the host and is not used to compare deterministic evaluator outcomes.

### 7.2 Outcome summaries

For each strategy, the report gives the number of predeclared trace mutations rejected and accepted, out of 45. It separately gives the number of designed benign alternatives rejected, out of 15. Invalid transformations are reported separately and excluded from these denominators; the checked-in v1 dataset has none.

No confidence intervals or significance tests are computed. The tasks are a maintainer-authored convenience set, the transformations repeat three operator families, and evaluator repetitions do not create independent task samples.

### 7.3 Figure specifications

Figure 1 depicts the fixture-to-trace-to-evaluator workflow and makes the shared fixture and claim provenance visible. Figure 2 compares strategy outcomes for trace perturbations and the designed benign alternative. Figure 3 breaks trace-perturbation outcomes down by the three operator families. Figure 4 shows accepted and rejected benign alternatives. Figures 2 through 4 are generated from the checked-in `dataset/results.json`; their denominators are shown in the captions.

![Figure 1. Workflow from maintainer-authored fixtures through trace transformations and evaluator outcomes, including the shared fixture and claim provenance.](paper_figures/stepfork_bench_workflow.svg)

**Figure 1.** Benchmark workflow. Fixture-derived claims and recorded traces share maintainer authorship; the diagram does not depict an independent oracle.

## 8. Results

The checked-in raw output is `research/stepfork_bench/dataset/results.json`. It contains 15 tasks, 45 valid recorded-trace perturbations, 180 task-transformation-strategy outcomes, 60 benign-alternative outcomes, and 15 frozen-replay task controls. The 45 perturbations are 15 repetitions of each of three operator families, not 45 independent fault designs.

| Assertion strategy | Detection of predeclared trace mutations | Survival rate of predeclared mutations | Rejection rate of the designed benign alternative |
|---|---:|---:|---:|
| Output-only | 0/45 (0%) | 45/45 (100%) | 0/15 (0%) |
| Trajectory | 15/45 (33.3%) | 30/45 (66.7%) | 0/15 (0%) |
| Run-pinned | 45/45 (100%) | 0/45 (0%) | 15/15 (100%) |
| Claim-pinned | 45/45 (100%) | 0/45 (0%) | 0/15 (0%) |
| Frozen replay control | Not applicable | Not applicable | Not applicable |

![Figure 2. Rejection proportions for predeclared trace perturbations and the designed benign alternative, by assertion strategy.](paper_figures/stepfork_bench_strategy_outcomes.svg)

**Figure 2.** Strategy outcomes. Trace perturbation denominator is 45 per strategy; designed benign alternative denominator is 15 per strategy. Claim-pinned fixture sensitivity is 45/45 for this authored set only.

Trajectory assertions rejected all 15 missing-call transformations and accepted all 15 argument changes and all 15 tool-response changes. Output-only assertions accepted all 45 transformations. Run-pinned and claim-pinned assertions rejected all 15 transformations in each operator family. These results follow from how the operators and evaluators share fixture fields; they do not establish independent task-semantic validity.

![Figure 3. Counts of predeclared trace perturbations rejected by strategy and operator family.](paper_figures/stepfork_bench_mutation_classes.svg)

**Figure 3.** Rejection counts by transformation family. Each strategy-operator cell has a denominator of 15 tasks.

For the designed `_debug_ref` alternative, output-only, trajectory, and claim-pinned evaluators accepted 15/15 cases. Run-pinned rejected 15/15 because the final output no longer exactly matched the recorded output.

![Figure 4. Accepted and rejected outcomes for the designed benign alternative, by assertion strategy.](paper_figures/stepfork_bench_benign_outcomes.svg)

**Figure 4.** Designed benign alternative outcomes. Each strategy has 15 cases, one per task. This single repeated alternative does not estimate tolerance of arbitrary valid executions.

The separate one-task result at `research/stepfork_bench/results.json` is not pooled with v1. The S1 exploratory refund pilot is also a separate artifact and is not used to compute these counts.

## 9. External Framework Comparison

The external comparison is a deterministic JSON-subset conformance experiment, not a general framework comparison. It uses configuration version 1.0 and three precomputed outputs for `rag.numeric_citation.v1`: a baseline, a changed numeric answer, and an output with an additional telemetry field. Each adapter checks the same `answer` and `citation` fields and permits additional fields.

| Framework | Version and capability | Decisions: baseline, changed answer, benign field | Recorded timing |
|---|---|---|---|
| DeepEval | 4.3.7, custom `BaseMetric` | Accept, reject, accept | Median metric call: 16,411 ns; process wall time: 2.729 s |
| Inspect AI | 0.3.295, custom scorer invoked directly | Accept, reject, accept | Median scorer call: 281,744 ns; process wall time: 2.625 s |
| Promptfoo | 0.126.0, local echo provider and JavaScript assertion | Accept, reject, accept | Aggregate provider latency: 26 ms; reported evaluation duration: 88 ms; process wall time: 22.213 s; expected test-failure exit code: 100 |

The three adapters made the same decisions on these inputs. The recorded environment is Python 3.12.14 on Linux x86_64; the exact Node.js version was not captured. Promptfoo 0.126.0 was selected because the available Node.js runtime did not satisfy the newer package's declared runtime range, so this is not a claim about the newest Promptfoo version. Timing boundaries differ: the DeepEval and Inspect per-call measurements include different work, Promptfoo reports aggregate framework metrics, and whole-process times include startup and reporting. They are not directly comparable performance measurements. The versions, recorded environment, commands, configurations, and raw outputs are in `research/stepfork_bench/external_baselines/`. These outcomes establish only that the selected deterministic JSON oracle can be expressed through each chosen interface. They do not compare native capabilities, usability, trajectory assertions, retrieval evaluation, mutation generation, tracing, or agent quality. The oracle and labels are maintainer-authored.

## 10. Discussion

Output-only assertions accepted all selected trace perturbations because the changes did not alter the checked final message or answer. For `workflow.rollback_failed_approval.v1` and `workflow.partial_branch_failure.v1`, neither field exists and the output-only subset is empty, so this check is vacuous. For the other tasks, acceptance is expected for an output projection that ignores the changed tool fields. These results do not show that output assertions are generally inadequate.

Trajectory assertions responded only to missing calls because the other two operators preserved tool names and ordering. Exact trajectory matching can also reject valid executions with reordered independent calls or different but specification-compliant paths. The current dataset contains no such alternative-order test, so that concern is methodological rather than an observed v1 outcome.

Run-pinned assertions rejected every perturbation and every `_debug_ref` alternative. Their exactness preserves recorded details, including details not required by the task. This is the intended tradeoff of the implemented check, not a general measure of over-restriction.

Claim-pinned assertions also rejected every selected perturbation and accepted every designed benign alternative. However, the claims were generated alongside the fixtures and check many of the same values the transformations change. The observed 45/45 is claim-pinned fixture sensitivity, not evidence that a specification oracle independently identifies faulty behavior. Independent task authorship, oracle review, and live implementation faults are needed before stronger claims can be tested.

## 11. Threats to Validity

- **Evaluator leakage:** Task descriptions, fixtures, claims, transformation rationales, expected labels, and scoring mappings share maintainer authorship. The fixture-derived expectation evaluator does not independently validate the specification.
- **Transformation validity:** Recorded-output perturbations do not demonstrate that a live agent would produce the altered trace or that executable implementation faults are detected.
- **Operator dependence:** The 45 cases are three repeated operator families applied to 15 tasks. They are not 45 independent fault designs.
- **Benign variation coverage:** The only v1 alternative is a repeated `_debug_ref` addition. Its outcomes do not establish tolerance for arbitrary valid outputs or trajectories.
- **Trajectory strictness:** Exact ordered-call checks may reject valid alternative execution orders. V1 does not test reordered trajectories.
- **Vacuous output checks:** The output-only specification is empty for the rollback and partial-branch fixtures because neither has an `answer` nor a `message` field. Their acceptance outcomes do not exercise a final-output assertion.
- **Task semantics:** Some fixtures record outputs without checking the implied state transition. The approval, refund-ledger, and rollback examples in Section 5.2 illustrate this limitation.
- **Strategy confounding:** Strategies constrain different fields, and run-pinned and claim-pinned checks overlap on the fields selected by the transformations.
- **Implementation coupling:** The local runner and trace representation are Stepfork-specific. External systems were compared only on a shared output oracle.
- **Sampling and inference:** The task set is fixed, synthetic, and maintainer-authored. No population inference, confidence interval, or significance claim is supported.
- **Timing:** Measurements are host-dependent, and the framework comparison uses non-equivalent timing boundaries.

## 12. Limitations

The dataset meets its declared size and category quotas but has not received independent task authorship, oracle review, or mutation adjudication. Its fixtures are compact serialized traces rather than executions of independent agent programs. Several scenario descriptions imply state transitions that are not verified by the corresponding fixture. The three reused perturbation operators, the single `_debug_ref` alternative, and the evaluator's dependence on fixture fields limit the scope of all aggregate outcomes.

The public challenge packet provides a submission format, not a completed blinded study. Because the current evaluator is public, an actually blind challenge would require a separate custodian to withhold the scorer for new tasks. The external framework experiment covers one output-only JSON oracle and three cases. It is not evidence of framework superiority or broad semantic equivalence.

Local adoption examples in `examples/langgraph_agent/` and `examples/adoption_pilots/` demonstrate regression checks over deterministic fixtures, including refund eligibility, a refund argument, and a stale RAG citation. They do not use paid APIs or establish production adoption. The LangGraph and adoption examples are separate from the 15-task benchmark and the S1 exploratory pilot.

Future work should use independently authored task contracts, independent adjudication, live deterministic agents with controlled implementation faults, multiple genuinely valid trajectories, and a blinded evaluator custodian. Broader framework comparisons should begin only after adapters pass a shared conformance gate. Any confirmatory study would require a new preregistered design and should report exclusions, invalid cases, and adapter failures.

## 13. Conclusion

Stepfork-Bench v1 is a reproducible fixture artifact for inspecting assertion behavior on a small, maintainer-authored set. In this set, run-pinned and claim-pinned evaluators rejected all 45 predeclared trace perturbations, while only run-pinned rejected the 15 designed `_debug_ref` alternatives. The claim evaluator shares fixture provenance, and the transformations do not execute mutated agents. The results therefore describe this harness and do not establish independent specification correctness, real-world fault detection, or superiority over other frameworks. The present contribution is an inspectable exploratory benchmark, its audit trail, and a protocol for future independent review.

## 14. Artifact Availability

The v1 dataset, provenance, configuration, raw results, runner, task cards, and independent audit are in `research/stepfork_bench/`. The narrow external comparison and reproduction files are in `research/stepfork_bench/external_baselines/`. The challenge submission format is in `research/stepfork_bench/challenge/`. The local integration examples and tests are in `examples/langgraph_agent/`, `examples/adoption_pilots/`, and `tests/integration/`.

All reported v1 counts in this manuscript are taken from the checked-in `research/stepfork_bench/dataset/results.json`. These artifacts are maintainer-produced. Independent reproduction or review has not been reported here.

Regenerate the figures from the raw results with `uv run python research/paper_figures/generate_stepfork_bench_figures.py`.

## References

- Barr, E. T., Harman, M., McMinn, P., Shahbaz, M., and Yoo, S. (2015). “The Oracle Problem in Software Testing: A Survey.” *IEEE Transactions on Software Engineering*, 41(5), 507-525. [DOI: 10.1109/TSE.2014.2372785](https://doi.org/10.1109/TSE.2014.2372785).
- Beckert, B., Gladisch, C., Tyszberowicz, S., and Yehudai, A. (2011). “KeYGenU: Combining Verification-Based and Capture and Replay Techniques for Regression Unit Testing.” *International Journal of System Assurance Engineering and Management*, 2(2), 97-113. [DOI: 10.1007/s13198-011-0068-3](https://doi.org/10.1007/s13198-011-0068-3).
- Chawla, T., and Koul, S. (2026). “Chronicle: Cut-Point Replay for Regression Testing of LLM Agents.” *Proceedings of the Second Workshop for REsearch on Agent Language Models (REALM 2026)*, 1026-1031. [DOI: 10.18653/2026.realm-1.71](https://doi.org/10.18653/2026.realm-1.71).
- DeepEval. “Custom Metrics Documentation.” [https://deepeval.com/docs/metrics-custom](https://deepeval.com/docs/metrics-custom).
- Iannillo, A. K., et al. (2026). “Tool-Calling LLM Agents Under Realistic MCP Faults: Scale Does Not Purchase Fault Tolerance.” [arXiv:2610.32555](https://arxiv.org/abs/2610.32555).
- Inspect AI. “Standard Scorers.” [https://inspect.aisi.org.uk/standard-scorers.html](https://inspect.aisi.org.uk/standard-scorers.html).
- Jia, Y., and Harman, M. (2011). “An Analysis and Survey of the Development of Mutation Testing.” *IEEE Transactions on Software Engineering*, 37(5), 649-678. [DOI: 10.1109/TSE.2010.62](https://doi.org/10.1109/TSE.2010.62).
- Le Sellier De Chezelles, T., et al. (2024). “The BrowserGym Ecosystem for Web Agent Research.” [arXiv:2412.05467](https://arxiv.org/abs/2412.05467).
- Liu, X., et al. (2024). “AgentBench: Evaluating LLMs as Agents.” *International Conference on Learning Representations*. [arXiv:2308.03688](https://arxiv.org/abs/2308.03688).
- Mazumder, A., and Lia, N. J. (2026). “AgentCheck: A Reproduce-Intervene-Mitigate Workbench for LLM Agents over MCP.” *Proceedings of the 2026 Conference on Empirical Methods in Natural Language Processing: System Demonstrations*, 674-684. [DOI: 10.18653/2026.emnlp-demos.64](https://doi.org/10.18653/2026.emnlp-demos.64).
- O'Callahan, R., Jones, C., Froyd, N., Huey, K., Noll, A., and Partush, N. (2017). “Engineering Record and Replay for Deployability.” *USENIX Annual Technical Conference*. [USENIX publication page](https://www.usenix.org/conference/atc17/technical-sessions/presentation/ocallahan).
- Promptfoo. “Deterministic Metrics Documentation.” [https://www.promptfoo.dev/docs/configuration/expected-outputs/deterministic/](https://www.promptfoo.dev/docs/configuration/expected-outputs/deterministic/).
- Yao, S., et al. (2024). “Tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.” [arXiv:2406.12045](https://arxiv.org/abs/2406.12045).
- Zeller, A., and Hildebrandt, R. (2002). “Simplifying and Isolating Failure-Inducing Input.” *IEEE Transactions on Software Engineering*, 28(2), 183-200. [DOI: 10.1109/32.988498](https://doi.org/10.1109/32.988498).
