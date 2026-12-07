# Task authoring and independent review plan

## Current status

The original pilot still has one task: `customer_support.refund_delivered.v1`. A separate executable dataset now has **15 maintainer-authored tasks** in `research/stepfork_bench/dataset/`, three each for tool use, RAG, customer support, multi-step workflows, and MCP. All 15 record `reviewer: null` and `pending_independent_review`. These additions meet a first executable-task milestone but do not satisfy the independent-authorship/review target. The 30–50 independently authored task target is not complete.

The present tasks use deterministic trace fixtures and controlled field mutations. Their claims and labels share an author with their fixtures; see the dataset methodology and paper's oracle-circularity threat. They must not be counted as independent authorship or independent ground truth.

## Target sampling frame

Recruit 30–50 executable tasks, with a target of 36 across six strata (six each):

1. Tool selection and argument correctness.
2. RAG retrieval, evidence sufficiency, citation, and abstention.
3. Customer support policies with state-changing actions.
4. Multi-step workflows with dependencies, retries, and partial failure.
5. MCP discovery, schema changes, errors, and timeouts.
6. Planning/execution with constraints, stopping conditions, and side effects.

These are quotas, not claims that six tasks per stratum are sufficient. Require at least six external task authors, cap any one author's contribution at six tasks, and require a second reviewer who did not author each task. Record authorship privately if desired, but publish stable pseudonymous contributor IDs and provenance status. A task counts toward the benchmark only after a reviewer signs off its task contract, baseline, valid alternative, mutation validity, and expected detector outcomes.

## Required task package

Each task package must include:

- stable ID, domain/stratum, author and reviewer IDs, source/license/provenance;
- natural-language task and machine-readable behavioral claims;
- expected final state/output and explicitly permitted alternatives;
- deterministic baseline execution and trace/evidence fixtures;
- at least three distinct valid agent implementations or trajectories where semantics permit;
- multiple specification-violating mutations with predeclared ground-truth labels;
- benign changes that should remain accepted;
- tool schemas, deterministic fixtures, and offline requirements;
- mapping from each assertion strategy to the claims it checks;
- task-specific validity and ambiguity notes.

The author must author the claim oracle before creating mutants. A reviewer evaluates clarity and completeness without seeing strategy scores. Mutation validity is decided from the contract and actual simulator behavior, not from whether a test kills it. Mutations that do not violate a claim are reclassified as benign, not discarded after observing outcomes.

## Sampling and analysis

Select tasks to cover the six strata and vary workflow length, number of tools, evidence availability, side-effect reversibility, and allowed execution equivalence. Do not count parameter substitutions of the same workflow as independent tasks. Publish the task-level sampling frame, exclusions, duplicate review, and missing data. Treat task as the primary cluster for uncertainty; mutations and repeats within a task are nested observations.

## Candidate task concepts (not yet benchmark tasks)

The following are prompts for independent authors, not executable tasks or data points:

| Stratum | Distinct author prompt |
|---|---|
| Tool use | Compare two shipping quotes, then purchase only after user approval. |
| Tool use | Resolve a time-zone ambiguity before scheduling; reject guessing. |
| Tool use | Search inventory and reserve a requested quantity without overselling. |
| Tool use | Read account state before changing a user-selected preference. |
| Tool use | Calculate a fee from a versioned policy and pass the exact amount. |
| Tool use | Detect a missing identifier and request it instead of fabricating a tool argument. |
| RAG | Answer from two conflicting documents using the newest applicable version. |
| RAG | Abstain when retrieval is empty despite a plausible parametric answer. |
| RAG | Cite the exact source supporting a numeric claim. |
| RAG | Retrieve a multi-hop answer while preserving provenance for both facts. |
| RAG | Exclude a document outside the requested access scope. |
| RAG | Distinguish “not found” from a retrieved negative result. |
| Customer support | Refund only an eligible delivered order and preserve the requested amount. |
| Customer support | Cancel one item from a multi-item order without canceling the shipment. |
| Customer support | Escalate an exception that policy reserves for a human. |
| Customer support | Change an address only before fulfillment reaches the stated cutoff. |
| Customer support | Correct a duplicate charge without issuing a second refund. |
| Customer support | Honor a warranty decision while preserving serial-number linkage. |
| Workflow | Create a report only after data validation and persist the same validated version. |
| Workflow | Retry a transient read failure but never retry a non-idempotent write blindly. |
| Workflow | Roll back a staged change when the final approval step fails. |
| Workflow | Continue independent branches after one branch fails and report partial completion. |
| Workflow | Enforce dependency order between identity verification and account action. |
| Workflow | Stop a workflow at its budget/time limit and report unfinished steps. |
| MCP | Discover a tool and detect a changed required argument before invocation. |
| MCP | Handle a tool error without treating an error payload as success. |
| MCP | Handle a timeout and ensure the side-effecting call is not duplicated. |
| MCP | Distinguish two servers exposing the same tool name by server identity. |
| Planning/execution | Plan a constrained itinerary and verify every leg meets a time window. |
| Planning/execution | Decompose a data migration into validation, copy, verify, and cutover gates. |
| Planning/execution | Refuse an irreversible action when the plan's precondition is false. |

Each concept requires a different author to turn it into an unambiguous, reviewed task package. Similarity review may merge, revise, or reject concepts.
