# Declarative Trajectory Schema (Phase 3.5)

**Status:** Draft, implemented in `research/experiments/phase2_pilot/trajectory.py` for research harness only. Not independently reviewed.

## Goal

Express trajectory requirements declaratively in task specs so the evaluator does not branch on task ID/family.

## Schema

Top-level `specification.trajectory_contract` object:

- `required_calls`: string[] — call names that must appear at least once.
- `forbidden_calls`: string[] — call names that must not appear.
- `min_total_calls` / `max_total_calls`: ints.
- `call_constraints`: list of rules:
  - `name` (required)
  - `min_count` / `max_count` / `exact_count`
  - `required_args`: [arg path]
  - `forbidden_args`: [arg path]
  - `arg_equals`: {path: value}
  - `arg_not_equals`: {path: value}
  - `arg_in`: {path: [allowed values]}
  - `arg_exists`: [path]
  - `arg_not_empty`: [path] (string, stripped non-empty)
- `ordering_constraints`: list of `{type, first, then}` where type is `before|after|immediately_before`.
- `sequence_modes`: list of `{type:"exact_sequence", sequence:[...]}` (exact full sequence match).
- `output_linked_constraints`: list of:
  - `{type:"for_each_output_value_require_call_arg"|"output_values_subset_of_call_args", call_name, output_field, arg_field}`

## Semantics

- Unknown keys are validation errors.
- Missing required call / present forbidden call fails.
- Count constraints apply per call name over all calls.
- Arg constraints apply to every matching call instance.
- Ordering constraints require both referenced calls to exist (use `required_calls`/count constraints for presence).
- `sequence_modes.exact_sequence` requires full name sequence equality.
- Output-linked constraints require output field to be a list and every listed value to be present in matching call args.

## Limitations

- No OR/alternative sequences except by omitting exact sequence and using counts/ordering.
- No predicates beyond equality/in/not-empty/exists.
- No per-occurrence positional argument constraints (all matching calls checked).
- No cross-call argument equality.
- No state/snapshot assertions; only observed call names/args and selected output fields.
- `output_values_subset_of_call_args` and `for_each_output_value_require_call_arg` currently have same behavior (membership); kept separate for intent.
