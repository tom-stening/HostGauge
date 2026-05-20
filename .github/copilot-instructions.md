<!-- runtime-guard-wsl-seed:start -->
## Cross-Repo WSL Crash Resolution Workflow

Use `/home/thomas_stening/runtime-guard` as a reference for WSL crash mitigation patterns.

Rules:
1. Do not copy/paste code from `runtime-guard`.
2. Reimplement ideas natively for this repository and its constraints.
3. Produce concrete output every time this workflow is invoked:
   - One local implementation attempt in this repo
   - One validation result (test/repro/benchmark evidence)
   - One improvement suggestion to feed back into `runtime-guard`

Definition of done:
- Adaptation attempted in this repo
- Evidence captured
- Feedback note prepared for runtime-guard
<!-- runtime-guard-wsl-seed:end -->

---

## AI Output Verification and Hallucination Mitigation

This repository maintains strict quality gates for AI-assisted code and documentation to
prevent hallucinations, incorrect OS API claims, and unverified performance assertions
from reaching production.

### When writing code or documentation:

1. **Reasoning traces**: before generating any OS-interface or threshold code, state the
   target platform, the exact proc/API field being read, and cite the authoritative
   documentation (kernel docs, Apple developer notes, Microsoft API reference).
2. **Library contracts**: do not fabricate `/proc/meminfo` field names, `vm_stat`
   output columns, or PowerShell/WMI property names. Verify against the cited source.
3. **Cross-platform guards**: every OS-specific code path must have an explicit platform
   guard and a corresponding mocked unit test.
4. **Type safety**: all generated code must pass `mypy --strict` with no implicit `Any`.
5. **Test coverage**: all generated code must have unit tests. Modules with < 80% line
   coverage require a documented justification.
6. **Code review**: generated OS interface code requires explicit review confirming
   (a) field semantics match cited documentation, (b) platform guards are exhaustive,
   (c) performance claims have benchmark evidence.

### High-risk code categories requiring extra verification:

- **OS snapshot readers** (`_read_snapshot()` and equivalents): field names, units, and
  availability must be verified against current platform documentation. Kernel upgrades
  may silently change semantics.
- **Pressure threshold logic**: any change to tier boundaries requires a benchmark run
  (`pytest-benchmark`) against a representative workload and the results checked in.
- **Signal handlers and watchdog termination**: incorrect signal delivery can cause data
  loss or zombie processes. Test with subprocess-level injection tests.
- **Attribution / budget accounting**: incorrect label propagation silently attributes
  memory usage to the wrong component. Property-based tests should exercise label
  hierarchies.

### Quarterly / major-release audit:

At each major release, maintainers run an AI output verification audit
(see `MAINTENANCE.md` §M1-AI) covering OS API correctness, benchmark reproducibility,
and citation accuracy. Results are logged in `reports/AI_AUDIT_vX.Y.md`.

**Reference**: `docs/COGNITIVE_FOUNDATIONS.md` §4 for full research context on AI slop
mitigation.
