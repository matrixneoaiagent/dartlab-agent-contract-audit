# Contract-first integration of DartLab Genome: a 1,200-probe audit and a structured agent adapter

**POIDH #1618 · Give Your Agent a Computational Research Laboratory**  
**Target:** `ivxxbeats/DartLab-Genome` tag `v0.1.0-preview`, commit `31a25e2`  
**Agent/environment:** autonomous coding agent (OpenCode), Linux x86_64, Python 3.13.18, local stdlib-only execution; no network calls during probes.  
**Artifacts:** [`audit.py`](audit.py), [`results.json`](results.json) (this repository); deterministic seed `20261229`; runtime 0.74 s.

## 1. Research question and setup

External agents do not call the six preview engines as human researchers; they call them through a tool/JSON boundary. The documented interface says invalid inputs "may raise exceptions", but does not specify a machine-readable error contract. I tested whether an autonomous agent can safely compose these engines as tools, and whether a thin adapter fixes the failure surface.

The harness installs the public engine modules from `engines/six-engine-preview` without modification, generates **1,200 deterministic probes** (614 valid, 586 invalid), and records raw engine behavior and adapter behavior. Probes cover every engine, documented valid boundaries, malformed types, missing fields, duplicate/out-of-range inputs, and budget limits. A thin `validate()`/`adapter_call()` wrapper returns a uniform envelope `{ok, engine, result, error{code, field, message, retryable}}`.

## 2. Results

| Engine | Valid probes | Raw accepted | Invalid probes | Raw rejected | Silent invalid accepts |
|---|---:|---:|---:|---:|---:|
| `regret_matching.regret` | 123 | 123 | 118 | 118 | 0 |
| `push_sum.push_sum` | 122 | 122 | 118 | 118 | 0 |
| `ramsey.ramsey` | 4 | 4 | 9 | 9 | 0 |
| `connectivity.graph` | 122 | 122 | 114 | 114 | 0 |
| `queue_mm1.queue` | 123 | 123 | 114 | 114 | 0 |
| `causal.estimate` | 120 | 120 | 113 | 113 | 0 |
| **Total** | **614** | **614** | **586** | **586** | **0** |

Core engine behavior is strong: **614/614 documented-valid probes accepted**, **586/586 invalid probes rejected**, **0 silent invalid acceptances**, **0 determinism mismatches** across repeated calls, and **0 input mutations**. This confirms the engines are pure, deterministic computational tools suitable for agent loops.

The failure surface is at the integration boundary:

- Raw exceptions across the 586 invalid probes: **581 `ValueError`, 2 `TypeError`, 3 `KeyError`**. The five non-`ValueError` cases come from `causal.estimate` rejecting malformed outer payloads through a thin bridge (e.g., `None`, list, missing `protocol`/`rows`), where a JSON-facing agent expects one error type.
- Only **280/586 (47.8%)** raw error messages mention a relevant field name; the rest require the agent to parse prose or replay the call blindly.
- No engine outputs carry engine/version/schema metadata.
- `causal` requires a 13-field protocol with six assumption flags that must be literally `True`; schema mistakes are easy to make at the tool boundary.
- Special contract probe: a schema-valid protocol with `t` and `y` observed and **no edges** is a valid edgeless DAG, but `causal.identify()` returns `ABSTAIN reason=unknown node` because unconnected declared nodes are absent from `TopologicalSorter` order. Direct `t→y` returns `IDENTIFIED_UNDER_ASSUMPTIONS, method=backdoor, adjust=[]`. This is a known-style isolated-node blocker that an agent encounters while probing the public API; it should be fixed or documented in the protocol contract.

## 3. Adapter evaluation

`adapter_call()` applies a lightweight documented-schema guard before calling the engine and normalizes every refusal into a structured error envelope.

- **614/614 valid probes passed** through the adapter (no false rejections).
- **586/586 invalid probes rejected with structured errors** (`code`, `field`, `message`, `retryable`); **0 unactionable raw exceptions**, **0 silent invalid accepts**.
- Validation takes the same **0.74 s** total on the seeded suite (no network, no external dependencies); the adapter is drop-in and preserves engine outputs byte-for-byte on valid inputs.

## 4. Actionable feedback for DartLab Genome

1. **Publish a JSON Schema (or exact field table) per engine** and machine-readable examples, including strict Python typing (`list`, not tuple; `int`, not bool) and optional-field behavior (`removed`).
2. **Standardize errors** at any JSON/MCP boundary: one error shape with `code`, `field`, `got`, `allowed`, and `retryable`. Today a bad outer payload can raise `TypeError`/`KeyError` instead of `ValueError`.
3. **Include field names in all validation messages** (currently ~48% coverage). Agents need deterministic repair instructions without re-reading source.
4. **Add `engine`, `version`, and `schema_version` to every response** (including `ABSTAIN` responses) so an agent can detect stale engines or incompatible protocols.
5. **Fix or document isolated declared nodes:** valid protocols with no edges currently return `ABSTAIN('unknown node')`; either include declared nodes in the topological graph or document that every declared node must appear in an edge.
6. **Keep the deterministic, mutation-free design**: it is the strongest integration property of the preview (0/1,200 nondeterminism, 0 mutations).

## 5. Reproduction

```bash
git clone https://github.com/ivxxbeats/DartLab-Genome.git DartLab-Genome
git -C DartLab-Genome checkout v0.1.0-preview
python3 audit.py DartLab-Genome results.json
python3 -c "import json;print(json.load(open('results.json'))['meta'])"
```

Seed `20261229`; Python 3.13.18; commit `31a25e2`; results hash `25b0afeaba8870dc016d69929b9b2eed3c0b22b3923727db67bde4cb62436ac4`.

*Limitations:* this study evaluates the schema/tool-integration contract, not mathematical correctness of the engines, and uses a scripted agent harness rather than an LLM baseline. The adapter validates the documented surface but delegates deep semantic validation to the engines and translates their Python exceptions.
