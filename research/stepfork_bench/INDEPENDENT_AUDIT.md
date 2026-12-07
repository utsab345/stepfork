# Stepfork-Bench evaluator and dataset audit

**Audit class:** repository-internal adversarial review, not an external independent review.
**Scope:** all 15 JSON task contracts, baseline fixtures, mutations, provenance, scoring path in `run_dataset.py`, and checked-in v1 results.
**Result handling:** no expected outcomes, task labels, or scores were changed during this audit.

## Summary judgment

The artifact runs reproducibly, but the 15-task suite is **not yet independent validation**. Its high run-pinned and claim-pinned mutation scores are substantially built into the fixture/evaluator relationship. Every task, baseline, claim, mutation, and strategy mapping is authored by the project maintainer. `make_specs()` constructs assertions directly from the same baseline/claim fields that mutations edit. The runner then evaluates every mutant with the claim evaluator and raises unless its result matches the task's declared `expected_outcome`. This is a consistency check on a self-authored label, not an independent ground-truth adjudication.

The task names span useful problem domains, but task execution remains a small number of synthetic trace patterns. All 15 use the same three mutation templates and the same `_debug_ref` addition. They do not run 15 distinct agents, application state machines, or live MCP/RAG components. The checked-in aggregate is valid as a descriptive report of this harness; it should not be presented as comparative evidence about test strategies.

## Material findings

### A1 — Claim labels are checked by the evaluator under test (critical)

In `run_dataset.py`, `evaluate_observation(mutant, claim_pinned_assertions)` is called before strategy scoring. Its boolean result is compared with `mutation.expected_outcome`, which is itself maintainer-authored in the same fixture. The runner aborts on mismatch. Thus “ground-truth outcome” means “the author expected this evaluator to return this value.” It does not independently establish that the mutation violates the task's semantic contract.

**Consequence:** the result is circular as ground-truth validation. Keep the labels and observed data unchanged; recruit an adjudicator who did not write the task or scorer, and publish adjudication separately.

### A2 — Claim-pinned checks inherit exact fixture values (critical)

`make_specs()` sources the claim-pinned output, full ordered tool sequence, exact arguments, exact tool outputs, and retrieval document IDs from `baseline`/`claims`. Mutations alter one exact argument, one exact result field, or delete a required call. This makes all 45 mutants direct violations of fields asserted by both claim-pinned and run-pinned checks. Their 45/45 scores are expected by construction. The claim scorer does not independently parse the prose specification into semantic constraints.

**Consequence:** this is evaluator leakage / mutation-specific assertion coverage. A useful next version needs claim predicates authored from the contract before a separate baseline author and mutation author see or adapt to them.

### A3 — One mutation template is repeated across all tasks (high)

Every task uses `tool_argument_change`, `tool_response_change`, and `missing_tool_call`; the first changes a first-key field at step 1, the second changes a first-key response field at step 0, and the third removes step 0. The payload `"__wrong_argument__"` / `"__wrong_value__"` is generic, and the mutations are JSON-trace edits rather than behavior-producing code changes. Task coverage is therefore 15 contracts × 3 shared interventions, not 45 independently authored faults.

**Consequence:** task-level diversity does not remove mutation correlation. The outcome rows must not be treated as 45 independent cases.

### A4 — The benign alternative tests one permissive output subset (high)

For every fixture, the runner adds the same `_debug_ref` key. Output and claim specs inspect only the task's `answer` or `message`; trajectory specs inspect tool names; run-pinned uses output equality. The observed 15/15 run-pinned rejections and 0/15 other rejections follow directly from these definitions. The addition is benign relative to the encoded structured checks, but has not been judged against task-specific prose or an external user contract.

**Consequence:** this is a narrow demonstration, not a false-positive estimate. More varied semantic-preserving alternatives and blind review are needed.

### A5 — Exact trajectory and outputs may overconstrain valid implementations (high)

Claim specs require strict complete sequences plus exact argument and output values for every recorded call. They do not express permitted unordered/parallel calls, retries, alternate evidence sources, semantically equivalent result objects, or equivalent outputs. In particular, `workflow.partial_branch_failure.v1` describes independent branches but requires the exact order A → B → summarize. `workflow.transient_read_idempotent_write.v1` requires exactly the two authored reads followed by a write, despite the natural-language contract focusing on retrying a transient read once. The current evaluator can reject valid alternative trajectories not represented by the single trace.

**Consequence:** claim-pinned acceptance is not demonstrated to be specification-complete; the oracle may be stricter than the prose.

### A6 — Prose, event semantics, and state effects are sometimes weaker than task titles (high)

- `tool.shipping_quote_approval.v1`: the quote result contains two carriers, but there is no explicit approval event/user response; approval appears only as `approved: true` in purchase arguments.
- `tool.timezone_clarification.v1`: there is no user-provided clarification event; the UTC offset appears only in the scheduling arguments.
- `support.duplicate_charge_correction.v1`: the tool call selects charge C2, but the call does not carry the specified 2400-cent amount; no post-action account state proves only the duplicate was reversed.
- `support.fulfillment_address_cutoff.v1`: the baseline invokes `change_shipping_address` after the order read says `address_change_allowed: false`. The fake result says the change did not occur, but the contract does not say whether making the forbidden attempt is itself a violation.
- `workflow.transient_read_idempotent_write.v1`: a transient failure is represented as an ordinary successful `ToolResult` whose JSON contains an `error` field, rather than an error-status event. The retry semantics are therefore not exercised at the execution/event-status level.
- `mcp.schema_change_detection.v1`: one discovery response states a schema; no prior schema or schema-diff decision is present. Its mutation changes the discovery result's `name`, not a required argument schema.
- `mcp.server_identity.v1`: a server-selection tool returns a name and the next call repeats it as an argument, but the fixture does not expose two actual servers with colliding tool names.
- `mcp.timeout_no_duplicate_write.v1`: `mcp.write` returns `{"timeout": true}` as a normal successful result. It is not an MCP timeout/error event, and the fixture cannot prove that a write was dispatched once or that a duplicate side effect did not occur.

Other contracts such as the empty-retrieval abstention and numeric citation are directionally clear, but still test only their fixed synthetic trace and exact values.

### A7 — The benign change is an unmodeled output extension, not an implementation variant (medium)

No application is rerun to produce the alternative. The runner edits the `RunEnd.output` object directly. That is appropriate for a trace-level perturbation, but should not be described as an alternative agent implementation or execution. It cannot test whether an unknown field has downstream consequences.

### A8 — Provenance is explicit but review has not happened (medium)

All 15 tasks correctly state `task_author: project_maintainer`, `reviewer: null`, and `pending_independent_review`. There is no external author, adjudicator, or blinded reviewer. The top-level manifest and result metadata agree. This is transparent provenance, not independent validation.

## Task-by-task audit ledger

| Task ID | Main audit issue | Assessment |
|---|---|---|
| `tool.shipping_quote_approval.v1` | Approval is encoded in purchase arguments; no independent user approval event. | Baseline partially demonstrates the claim; mutation oracle repeats exact fields. |
| `tool.timezone_clarification.v1` | Clarification reply is absent as an event; offset only appears in scheduling args. | The scenario is assumed by the fixture, not executed. |
| `tool.inventory_reservation.v1` | No inventory state transition/concurrency/oversell check. | Exact requested quantity is asserted, but reservation semantics are not modeled. |
| `rag.conflicting_policy_versions.v1` | A fixed list and selection call; no applicability rule or alternative valid source behavior. | Claim exact-matches fixture selection. |
| `rag.empty_retrieval_abstention.v1` | Empty evidence is represented locally and checks abstention output. | Coherent narrow trace case; no evidence that retrieval was actually attempted beyond fixture call. |
| `rag.numeric_citation.v1` | One fixed document/value and citation. | Coherent narrow trace case; no numeric calculation or alternative citation mapping. |
| `support.duplicate_charge_correction.v1` | No action amount in call and no resulting account ledger. | Does not establish one-and-only-one refund side effect. |
| `support.fulfillment_address_cutoff.v1` | Invokes a change tool after disallowed state. | Ambiguous whether rejected attempt meets or violates the task contract. |
| `support.warranty_serial_linkage.v1` | One serial and a fixed replacement result. | Basic linkage is asserted, but no stateful device/case transition. |
| `workflow.transient_read_idempotent_write.v1` | Error encoded as successful result; sequence fully pinned. | Retry/idempotency claim is not tested as runtime failure behavior. |
| `workflow.rollback_failed_approval.v1` | Stage/approval/rollback sequence is plausible, but rollback effect is fixture-only. | Prose and event sequence align; exact trajectory may reject other safe rollback strategies. |
| `workflow.partial_branch_failure.v1` | “Independent” branches forced into A-before-B order. | Overly restrictive for concurrency/equivalent ordering. |
| `mcp.schema_change_detection.v1` | No prior schema to compare and no schema-change decision. | Title exceeds behavior represented. |
| `mcp.server_identity.v1` | No pair of actual same-name tools/servers. | Server identity is repeated in args, not tested against ambiguity. |
| `mcp.timeout_no_duplicate_write.v1` | Timeout is an ordinary result; no side-effect counter or timeout exception. | Does not test timeout handling or duplicate suppression. |

## Recommendation

Do not change the current expected results to address these findings. Freeze v1 outputs as historical descriptive evidence. For a future reviewed version, separate task author, baseline implementer, mutation author, and adjudicator; hold the scorer until mutation labels and benign variants are sealed; encode semantic postconditions/state transitions instead of requiring full exact traces by default; and include alternative valid executions. Mark this version `maintainer-authored, unreviewed, fixture-sensitivity pilot` in papers and comparison reports.
