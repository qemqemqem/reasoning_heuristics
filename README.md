# reasoning_heuristics

**Heuristics Under Hardness: how do language models answer problems they cannot solve exactly?**

Many reasoning tasks are NP-hard or coNP-hard in general, and language models answer them with bounded computation. So on hard instances they must be using heuristics. This project tries to identify which heuristics, by:
- discriminating between competing candidate heuristics using models' answers, especially their errors;
- looking for the same heuristics inside open-weight models;
- situating them in RASP-L.

Reports and results are published at **https://qemqemqem.github.io/reasoning_heuristics/**: the [results of the pre-registered rerun (PDF)](https://qemqemqem.github.io/reasoning_heuristics/reports/2026-12-04-rerun-results/report.pdf), [what the first evidence says (PDF)](https://qemqemqem.github.io/reasoning_heuristics/reports/2026-12-02-heuristics-evidence/report.pdf), the [overview report (PDF)](https://qemqemqem.github.io/reasoning_heuristics/reports/2026-11-30-overview/report.pdf) and the [preliminary results](https://qemqemqem.github.io/reasoning_heuristics/results/2026-11-18-results.html). Their sources are in [docs/reports/](docs/reports/) and [docs/results/](docs/results/). The rerun's pre-registration, frozen at the tag `prereg-2026-12-02` before any model call, is [docs/preregistration/2026-12-02-rerun.md](docs/preregistration/2026-12-02-rerun.md).

For where the work stands now, see [docs/STATUS.md](docs/STATUS.md). Start with the design document, [docs/DESIGN.md](docs/DESIGN.md). The literature review behind it is [docs/LITERATURE.md](docs/LITERATURE.md), and [docs/PAPER_SKELETON.md](docs/PAPER_SKELETON.md) sketches the paper we expect to write.

The per-heuristic eval designs and example question libraries are in [docs/verticals/](docs/verticals/) and [data/examples/](data/examples/). Every one of the 55 designed evals has an item generator; [docs/GENERATORS.md](docs/GENERATORS.md) says how to run them and lists each eval's cells and known deviations. The Phase 1 scope and costs are in [docs/SCOPE.md](docs/SCOPE.md).

Theoretical priors for each heuristic family, written before any data, are in [docs/theory/](docs/theory/README.md): what transformers can compute, what RASP-L simplicity predicts they learn, and what LLMs are already known to do.

[docs/HEURISTIC_TAXONOMY.md](docs/HEURISTIC_TAXONOMY.md) classes every heuristic by the research tradition it comes from (Simple baselines, SAT and constraint solving, graph theory, operations research, local search, message passing, psychology of reasoning, LLM-specific), reviews the families the zoo lacks, and proposes evals for the ones worth adding.

This follows on from the 2025 ETR study ([arXiv 2506.11128](https://arxiv.org/abs/2506.11128)). Its code is in [Oxford-HAI-Lab/etr_case_generator](https://github.com/Oxford-HAI-Lab/etr_case_generator).
