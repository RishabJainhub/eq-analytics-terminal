# Contributing to Nexus Equity Terminal

First off, thank you for considering contributing to the Nexus Equity Terminal! It's people like you that make the open-source community around AI-driven financial analytics such a great place to learn, inspire, and create.

## How Can I Contribute?

### Reporting Bugs
If you find a bug in LLM output parsing, the forecasting engine, or a UI component failing to render, please submit an Issue on GitHub with your error logs and the ticker you were analysing.

### Proposing Enhancements
We are always looking to expand the quantitative capabilities of the terminal. If you have a suggestion:
- Expand the `simulate_dcf()` function to include WACC calculation from raw Beta, Risk-Free Rate, and Equity Risk Premium.
- Add new assets or drivers to `forecasting/assets.py` (e.g. platinum, real yields), and include their `scripts/backtest.py` results in the PR.
- Introduce additional Large Language Models via HuggingFace's Inference API.

### Pull Requests
1. Fork the repo and create your branch from `main`.
2. If you've added code that should be tested, add tests and make sure `pytest -q` passes. Forecasting changes must not reduce out-of-sample coverage or remove the baseline comparison.
3. Keep your PRs highly focused. Do not mix unrelated changes in the same Pull Request.
4. Ensure the UI aesthetic (dark-mode, dense metric cards) is maintained.
5. Issue that pull request!

## Academic Contributions
If you are extending this platform for an academic thesis at a business school (like Warwick), feel free to open a Discussion regarding your methodology prior to submitting code.

Thank you!
