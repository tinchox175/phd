# Project Instructions
@[PANI:PSSa Research Plan](./pani_pssa_research_plan.md)

- Keep video extraction (saving .npz) separate from physics analysis.
- Update `pani_pssa_research_plan.md` when new results or RQs are completed.
- Never use R² for goodness-of-fit or statistical tests; always use χ² and reduced χ²_r = χ² / dof with an explicit noise estimate σ (passing `sigma` and `absolute_sigma=True` to `curve_fit`).
