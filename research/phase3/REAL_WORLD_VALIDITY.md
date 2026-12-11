# Real-World Validity Plan

**Date:** 2026-12-11  
**Status:** Planning only. No external datasets downloaded or introduced. No licenses/provenance accepted implicitly.

## Why this matters

The Phase 2 pilot uses synthetic, deterministic, maintainer-authored agent variants with mock tools. This is acceptable for harness validation but insufficient for claims about real agent regressions. Confirmatory evidence needs variants grounded in realistic failure modes and, ideally, real implementation histories.

## Options

| Source | What it provides | Validity benefit | Risks / constraints | Feasibility |
|---|---|---|---|---|
| Historical open-source agent bugs | Real bug/fix pairs from agent repos | High ecological validity | License/provenance review required; reproduction often brittle; may lack deterministic fixtures | Medium-low |
| Reproducible bug-fix commits | Before/after code with known failure | Strong regression realism | Need runnable environment, pinned deps, secrets/models; nondeterminism | Medium-low |
| Controlled source-code mutations in real agent implementations | Known injected faults in real codebases | Better than trace edits; controllable | Still synthetic fault injection; may not match field bugs | Medium |
| Independently implemented reference agents | Same spec, different implementations/benign variants | Strong for benign-variation realism | Engineering cost; needs reviewer adjudication | Medium |
| Maintainer-authored deterministic cases (current) | Fast, controlled, reproducible | Good for infrastructure debugging | Low ecological validity; author bias/leakage | High |

## Recommended path

1. **Short term (confirmatory minimum):** keep deterministic local fixtures but move from "mock function variants" to small runnable agent implementations (real control flow, tool dispatch, state) with independently authored specs. Use controlled source-code mutations/bug injections reviewed against spec.
2. **Medium term:** collect reproducible bug-fix pairs from open-source agent projects with permissive licenses. Only after license/provenance check and deterministic replay packaging.
3. **Benign realism:** include independently implemented variants (different prompting/control-flow/order) that satisfy the same spec.

## Candidate real-world regression sources (to evaluate, not imported)

Do not download without license/provenance review:
- LangGraph/LangChain agent example regressions (check repo license per case).
- OpenAI/Anthropic tool-use sample apps with issue/PR history (license and reproducibility vary).
- AutoGen/crewAI-style workflow bugs (verify license and runnable state).
- Internal Stepfork issue/PR history only where reproducible and not circular.

## Selection criteria for real-world cases

- License permits research use and redistribution of derived benchmark artifacts.
- Bug is behavioral (wrong tool call, wrong state transition, wrong output, missed constraint).
- Can be reproduced deterministically with fixtures/mocks or recorded boundaries.
- Expected behavior can be specified independently of the buggy trace.
- Fix or benign alternative is identifiable.
- Provenance recorded: source URL/commit, license, author, extraction notes.

## What not to do

- Do not copy proprietary or unclearly licensed agent traces/code into benchmark.
- Do not treat GitHub issue text as ground-truth spec without adjudication.
- Do not use live model calls as the only reproducibility path.
- Do not claim "real-world" validity from synthetic fixture-only cases.

## Minimum real-world validity package for paper

- At least one domain with tasks derived from documented real bug/fix histories or independently implemented agents.
- Explicit provenance table per case.
- Separation between synthetic pilot and any real-world subset in analysis/reporting.
