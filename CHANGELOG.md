# Changelog

All notable changes to this project are documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [1.1.0] – 2026-12-11

The first release: the Python implementation of `panelrev()` of the R package rpanelrev (1.1.0) and of Stata's `xtrevu`. The preparation of version 1.1.0 — code, tests and documentation — was assisted by Claude (Anthropic), an AI assistant.

### Added

- `panelrev()`, `PanelRevResult` and `PanelRevError`: the reversal of the order of values of variables within every panel of a data frame in long format (new prefixed variables or `replace`), within a subset of the observations (`rows`), with `preestimation`, `estimate` with `formula`, `postestimation`, the predictions `xb`, `residuals` and `stdp` (`predict`, `overwrite`) and the reversal of the outputs back to the original time order (`restore`).
- A message, once per session, that lags in the estimated model are leads of the original series.
- Tests against the results of rpanelrev 1.1.0 (R 4.5.3, `lm`) on the Grunfeld data, with statsmodels as the estimator.
- The Grunfeld investment data (ten firms) in the test data; the docstring of `panelrev()` and the README reproduce Examples 4 and 5 of the help file of Stata's `xtrevu`, and the README maps its other examples to those of `xtrevu`.

### Fixed

- `predict = "stdp"` with missing regressors in some rows: statsmodels' `get_prediction()` leaves these rows out, which stopped `panelrev()` with "'predict' did not return one prediction per row"; they now get missing predictions, as in R and Stata (e.g. the first reversed row of a backcast on a lag).
- `rows` with missing values (a list with `None`, a nullable boolean array): missing values count as `False`, as `NA` in R; under pandas 3 they were rejected.
- A variable of `predict` may not be a dimension variable, as in Stata's `xtrevu` and R: with `overwrite`, an `xb` named after the time variable replaced it.
- `predict`: for a GLM (statsmodels), `xb` and `stdp` are on the scale of the linear predictor, as R's `predict.glm()` and Stata's `xb`, not the mean response; `residuals` follow.

