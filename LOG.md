# Log

One line per session: what I did, what broke, decisions made.

- 2026-12-10: Repo layout from PLAN.md section 3; shared tools venv with uv (Python 3.12). Decision: pylidc in an `eval` dependency group so the service image can skip it. Broke: PyPI pylidc 0.2.3 fails on numpy 2 (`np.int`) and modern setuptools (`pkg_resources`); fixed by pinning upstream commit 2cb87f1 plus `setuptools<81`, checked that consensus masks work.
- 2026-12-23: Phase 0 environments and smoke test; all three models give masks on the same two Pancreas-CT scans. Wrote and tested the RECIST measurement (step 3.5) early, since it needs no data. Broke: Comp2Comp has no arm64 `tensorflow` 2.12 wheel (use `tensorflow-macos`), leaves its `models` folder out when installed (use a source checkout), and reads background as muscle with v0.0.1 (select channels in our runner). Found: on PANCREAS_0080 the arm is in view and adds about 14 of 182 cm2 to muscle area; both scans end at L3, so they can't be the demo study. Open: `tissue_types` license, MPS vs CPU agreement.
