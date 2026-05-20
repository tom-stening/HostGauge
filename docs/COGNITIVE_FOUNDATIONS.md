# runtime-guard Cognitive Foundations

_Document type: Living research and reasoning compendium_
_Status: Active_
_Last updated: 2026-05-18_

## Purpose

Capture the theoretical basis, assumptions, and evidence that justify architecture and
design decisions in runtime-guard — an attribution-aware resource-pressure monitor for
Python projects.

## Foundation Areas

- System model assumptions (OS memory semantics, proc interface stability)
- Cross-platform resource measurement theory
- Attribution and budget tracking invariants
- Open research questions

## Foundation 1: OS Memory Interface Semantics

### Concept

Each operating system exposes memory metrics through a different interface with
different units, refresh rates, and definitions. `/proc/meminfo` (Linux), `vm_stat`
(macOS), and `wmic`/PowerShell (Windows) return overlapping but non-identical views of
system memory. Any monitor that treats these as equivalent will produce incorrect
pressure assessments.

### Application to runtime-guard

- `IMPLEMENTED`: per-platform snapshot readers (`_read_snapshot()`) normalise to a
  common `MemorySnapshot` schema.
- `CANDIDATE`: automated cross-platform snapshot comparison in CI via matrix runners.
- `LIMITATION`: kernel field semantics can change between major releases; the monitor
  must be re-validated against the relevant kernel changelog on each major OS upgrade.

*_Confidence:_* High (cross-platform design is load-bearing; deviations cause silent
measurement error)

---

## Foundation 2: Memory Pressure as a Continuous Signal

### Concept

Treating memory pressure as a binary threshold (warn / no-warn) discards information.
A graded pressure signal (idle → elevated → critical) allows callers to react
proportionally and reduces alert fatigue.

### Application to runtime-guard

- `IMPLEMENTED`: three-tier pressure classification in `PressureClassifier`.
- `CANDIDATE`: calibrate tier boundaries from real production workloads rather than
  hand-tuned defaults.
- `OPEN_QUESTION`: What hysteresis window prevents tier oscillation under bursty
  allocation patterns?

*_Confidence:_* Medium-high (tier model is well-established in OS scheduler literature;
exact boundaries are empirical)

---

## Foundation 3: Attribution-Aware Budgeting

### Concept

Resource monitors that report aggregate usage cannot distinguish which component of a
multi-tenant or multi-library process is responsible for pressure. Attribution-aware
monitoring annotates each measurement with a call-site label, enabling per-component
budgets and targeted remediation.

### Application to runtime-guard

- `IMPLEMENTED`: budget context manager with label propagation.
- `CANDIDATE`: hierarchical budget trees (parent/child component attribution).
- `OPEN_QUESTION`: Performance overhead of label propagation under high-frequency
  sampling (>100 Hz).

*_Confidence:_* Medium (attribution value is high; overhead model needs benchmarking)

---

## §4 AI Output Verification and Hallucination Mitigation

This section records the research basis and operational posture for controlling
AI-assisted code quality in this repository.

### §4.1 AI Failure Taxonomy

AI-assisted code generation can fail in several ways relevant to a low-level system
monitor:

| Failure mode | Example in this codebase |
|---|---|
| Hallucinated OS API | Fabricated `/proc/meminfo` field that does not exist on target kernels |
| Incorrect platform branch | Code that calls `vm_stat` on Linux without a guard |
| Missing edge case | Pressure classifier not tested against `MemTotal = 0` (containerised cgroup limits) |
| Type coercion error | `int` parsed from a `/proc` field treated as `float` without bounds check |
| False benchmark claim | Claiming <1 ms overhead without measuring on the target hardware |

### §4.2 Mitigations Adopted

1. **Reasoning traces**: before generating OS-interface or threshold code, the agent
   must state the target platform, the exact proc/API field being read, and the source
   of truth (kernel docs, Apple TN, Microsoft API docs).
2. **Type safety**: all code passes `mypy --strict`; no implicit `Any` in OS interface
   layers.
3. **Cross-platform test matrix**: unit tests cover Linux, macOS, and Windows
   paths using mocked snapshots; at least one platform runs in CI.
4. **Benchmark evidence**: any claim about measurement overhead must be supported by
   a `pytest-benchmark` result checked into `reports/`.
5. **Code review**: generated OS interface code requires explicit review confirming
   the proc/API field semantics match the cited documentation.

### §4.3 Current Posture

| Control | Status | Notes |
|---|---|---|
| `mypy --strict` | IMPLEMENTED | enforced in CI |
| Cross-platform mocked tests | IMPLEMENTED | Linux/macOS paths covered |
| Windows path tests | CANDIDATE | requires Windows runner |
| Benchmark regression gate | CANDIDATE | `reports/` populated manually |
| Quarterly AI audit | CANDIDATE | see `MAINTENANCE.md` §M1-AI |

### §4.4 Research References

- Jimenez et al. (2024) "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?" — evidence that LLMs misinterpret OS-level error semantics.
- Wei et al. (2023) "Chain-of-Thought Prompting Elicits Reasoning in Large Language Models." _NeurIPS 2023._ — reasoning traces reduce platform-specific hallucinations.
- Xu et al. (2021) "Automated Testing of Software that Uses Machine Learning APIs." _ICSE 2021._ — differential testing methodology for API-boundary correctness.

---

## Research-to-Roadmap Links

| Foundation Topic | Current Decision | Related Roadmap ID | Confidence |
| --- | --- | --- | --- |
| Cross-platform snapshot normalisation | Per-platform readers with common schema | milestone-1 | High |
| Graded pressure signal | Three-tier classifier with hysteresis | milestone-2 | Medium-high |
| Attribution-aware budgeting | Budget context manager with labels | milestone-3 | Medium |
| AI output verification | mypy + mocked cross-platform tests | §4 above | Medium |

## Open Research Questions

1. What is the correct tier boundary calibration for containerised workloads where
   cgroup limits differ from host `MemTotal`?
2. What hysteresis window prevents pressure-tier oscillation under bursty allocators?
3. Is per-label attribution overhead acceptable at >100 Hz sampling rates?
4. Can the Windows path be adequately tested without a native Windows CI runner?
