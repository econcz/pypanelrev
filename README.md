# pypanelrev — Reverse the Order of Values of Time Series and Panels

**pypanelrev** reverses the order of values of selected variables within every time series of a panel, either by replacing them or by creating new variables with a prefix, optionally within a subset of the observations. A model estimated on the reversed data turns forecasts into **backcasts**: its lags are leads of the original series. The package can estimate such a model in one call, add its predictions (the linear prediction, the residuals and the standard error of the prediction, as Stata's `predict`), and reverse the outputs back to the original time order, so that backcasts line up with the original data.

Version 1.0.0 corresponds to the R package [rpanelrev](https://github.com/econcz/rpanelrev) 1.1.0, to the Julia package [PanelRev.jl](https://github.com/econcz/PanelRev.jl) 1.0.0 and to Stata's [`xtrevu`](https://github.com/econcz/stata-xtrevu) 1.2.0; it complements [pypanelauto](https://github.com/econcz/pypanelauto) (Stata: [`xtarimau`](https://github.com/econcz/stata-xtarimau) and [`xtetsu`](https://github.com/econcz/stata-xtetsu)), whose `reverse=True` estimates every series of a panel in reverse time order. Changes between versions are listed in [CHANGELOG.md](https://github.com/econcz/pypanelrev/blob/main/CHANGELOG.md).

## Contents

- [Installation](#installation)
- [How pypanelrev Works](#how-pypanelrev-works): [In Plain Terms](#in-plain-terms), [Notation](#notation), [The Algorithm](#the-algorithm), [Backcasting](#backcasting)
- [Examples](#examples):
  [1. Quick Example](#1-quick-example),
  [2. A Subset of the Observations](#2-a-subset-of-the-observations-rows),
  [3. Estimation, Predictions and Restore](#3-estimation-predictions-and-restore),
  [4. Replacing the Variables](#4-replacing-the-variables-replacetrue),
  [5. A Panel Index](#5-a-panel-index),
  [6. Pre- and Post-Estimation](#6-pre--and-post-estimation),
  [7. Backcasting](#7-backcasting-a-period-before-the-sample)
- [User Reference](#user-reference)
- [Warnings and Troubleshooting](#warnings-and-troubleshooting)
- [Correspondence with R, Python, Julia and Stata](#correspondence-with-r-python-julia-and-stata)
- [Limitations](#limitations)
- [What's New in 1.0.0](#whats-new-in-100)
- [Citing](#citing) · [Acknowledgements](#acknowledgements) · [License](#license)

## Installation

```bash
pip install pypanelrev
pip install "pypanelrev[statsmodels]"     # with statsmodels for the examples
```

The package requires Python ≥ 3.11, NumPy and pandas. Any estimator called as `estimate(formula=..., data=...)` can be used, e.g. `statsmodels.formula.api.ols`.

## How pypanelrev Works

### In Plain Terms

Time-series models look forward: an ARIMA or exponential smoothing model forecasts the values after the last observation. Many questions look backward instead: what were the values *before* the first observation (backcasting, e.g. to extend a short series of a new country or product to the past), or how does a series depend on its *future* values (leads). Reversing the order of the values within every series answers both with the usual tools: a model fitted to the reversed series forecasts the past, and its lags are leads of the original series.

pypanelrev reverses the values of selected variables within every panel of a data set in long format, keeps the original variables (new variables with a prefix) or replaces them, and can restrict the reversal to a subset of the observations. It can then estimate a model on the reversed data in the same call, add its predictions as new variables and reverse these outputs back to the original time order, so that backcasts appear next to the observations they precede.

### Notation

| Symbol | Meaning | In the package |
|---|---|---|
| i | a panel: one combination of the grouping dimensions | all `dimensions` but the last |
| t = 1, …, T_i | time, ordered within panel i | the last of `dimensions` |
| S_i | the observations of panel i selected by the subset (all by default) | `rows` |
| x_{i,t} | a variable to reverse | `vars` |
| x̃_{i,t} | the reversed variable: x̃_{i,t} = x_{i, τ(t)}, where τ reverses the order of S_i | `prefix + var`, or `var` with `replace=True` |
| ŷ, e, s | linear prediction, residual and standard error of the prediction of the model | `predict={"xb": …, "residuals": …, "stdp": …}` |

### The Algorithm

1. **Panels and time order.** The last of the dimensions is the time dimension, the others define the panels; every combination must identify one observation, and the dimensions must not be missing. Within every panel, the observations are ordered by time and restricted to the subset S_i.
2. **Reversal.** Within S_i, the k-th observation receives the value of the k-th observation from the end: for T observations, x̃_t = x_{T+1−t}. Observations outside S_i and panels with one selected observation keep their values. Reversing twice returns the original values.
3. **Storage.** The reversed values are stored as new variables named prefix + variable (prefix `rev_` by default; an error if they exist) or replace the variables.
4. **Pre-estimation.** A user function may transform the reversed data (e.g. create lags, which are leads of the original series).
5. **Estimation.** A model is estimated on the reversed data with a formula (R `lm()`, statsmodels `ols`, GLM.jl `lm`, or any Stata estimation command after the colon). A message reminds once per session that lags are leads of the original series.
6. **Post-estimation.** A user function may add variables or replace the model.
7. **Predictions.** The linear prediction ŷ = x′β̂ (*xb*), the residual e = y − ŷ (*residuals*, for a numeric or logical response, in R and Python also a factor or categorical one: 0 for the first level, 1 otherwise) and the standard error of the linear prediction s = √(x′ V̂ x) (*stdp*) are added, as Stata's `predict` does.
8. **Restore.** Optionally, the reversed variables, the predictions and every variable added by the pre- and post-estimation are reversed back within the same panels and subset. A model of the reversed series then gives fitted values and backcasts in the original time order.

### Backcasting

A forecast h periods after the end of the reversed series is a backcast h periods before the start of the original one. Two routes give it:

- **pypanelrev**: reverse, estimate, predict and restore in one call; the backcasts of the periods before the sample need rows for these periods (e.g. appended missing values).
- **panelauto (`reverse = TRUE` in R, `reverse=True` in Python, `reverse = true` in Julia, option `reverse` of Stata's `xtarimau` and `xtetsu`)**: every series of a panel is estimated in reverse time order and `panelauto_forecast()` (Stata: `r(forecasts)`) returns the backcasts directly, with step 1 the period before the first observation.

## Examples

The examples use three firms of the Grunfeld investment data (`company`, `year` 1935–1954, `invest`, `mvalue`, `kstock`) in `tests/data/grunfeld3full.csv` (all ten firms are in `tests/data/grunfeld.csv`, Stata's `webuse grunfeld`). Examples 3 and 7 reproduce Examples 4 and 5 of the help file of Stata's [`xtrevu`](https://github.com/econcz/stata-xtrevu) (the same coefficients, predictions and backcasts); Examples 1, 2 and 4 correspond to its Example 1 (`prefix()`, `if` and `in`, `replace`), and Example 6 to its Example 3 (pre- and post-estimation).

### 1. Quick Example

```python
import pandas as pd
import panelrev as pr

d = pd.read_csv("tests/data/grunfeld3full.csv")
r = pr.panelrev(d, "invest", ["company", "year"])
r
r.data[["company", "year", "invest", "rev_invest"]].iloc[18:21]
```

```text
panelrev: 1 variable(s) reversed along 'year' in 3 group(s); 60 of 60 observations reversed
  variables:   invest
  stored as:   rev_invest
  model:       none
    company  year      invest  rev_invest
18        1  1953  1304.40000   391.79999
19        1  1954  1486.70000   317.60001
20        2  1935   209.89999   459.29999
```

### 2. A Subset of the Observations: `rows`

```python
pr.panelrev(d, "invest", ["company", "year"], rows="year >= 1940")
```

```text
panelrev: 1 variable(s) reversed along 'year' in 3 group(s); 45 of 60 observations reversed
```

`rows` is a boolean vector or an expression of `DataFrame.eval()` (Stata's `if` and `in`); observations outside it keep their values.

### 3. Estimation, Predictions and Restore

```python
import statsmodels.formula.api as smf

r = pr.panelrev(d, ["invest", "mvalue"], ["company", "year"],
                estimate=smf.ols, formula="rev_invest ~ rev_mvalue",
                predict={"xb": "yhat", "residuals": "e", "stdp": "se"},
                restore=True)
r
r.model.params
r.data.head(3)
```

```text
panelrev: the data are reversed in time, so lags in the model are leads of the original series (and leads are lags).
panelrev: 2 variable(s) reversed along 'year' in 3 group(s); 60 of 60 observations reversed
  variables:   invest, mvalue
  stored as:   rev_invest, rev_mvalue
  predictions: xb -> yhat, residuals -> e, stdp -> se
  restored to the original time order: rev_invest, rev_mvalue, yhat, e, se
  model:       RegressionResultsWrapper
{'Intercept': -65.2923106, 'rev_mvalue': 0.1596535}
   company  year     invest     mvalue      kstock  rev_invest  rev_mvalue        yhat           e         se
0        1  1935  317.60001  3078.5000    2.800000   317.60001   3078.5000  426.201106 -108.601096  26.677774
1        1  1936  391.79999  4661.7002   52.599998   391.79999   4661.7002  678.964620 -287.164630  46.820833
2        1  1937  410.60001  5387.1001  156.899990   410.60001   5387.1001  794.777281 -384.177271  59.740720
```

The same coefficients, predictions and standard errors as R:

```r
rpanelrev::panelrev(d, c("invest", "mvalue"), c("company", "year"),
                    estimate = lm, formula = rev_invest ~ rev_mvalue,
                    predict = c(xb = "yhat", residuals = "e", stdp = "se"),
                    restore = TRUE)
```

and Stata (with the panel `xtset company year`): `xtrevu invest mvalue, prefix(rev_) xb(yhat) residuals(e) stdp(se) restore: regress rev_invest rev_mvalue`.

### 4. Replacing the Variables: `replace=True`

```python
once  = pr.panelrev(d, "invest", ["company", "year"], replace=True).data
twice = pr.panelrev(once, "invest", ["company", "year"], replace=True).data
(twice["invest"] == d["invest"]).all()          # True: reversing twice is the identity
```

### 5. A Panel Index

```python
r = pr.panelrev(d.set_index(["company", "year"]), "invest")
```

With a named `MultiIndex`, `dimensions` defaults to its levels (as R reads the panel structure of a `pdata.frame`, `tsibble` or keyed `data.table`); the result keeps the index.

### 6. Pre- and Post-Estimation

```python
import numpy as np

r = pr.panelrev(d, "invest", ["company", "year"],
                preestimation=lambda x: x.assign(log_rev=np.log(x["rev_invest"])),
                postestimation=lambda x, m: x.assign(flag=x["year"] > 1950),
                restore=True)
```

`preestimation(data)` returns the transformed data; `postestimation(data, model)` returns the data alone or a dict with `data` and `model`. With `restore=True`, the variables they add are reversed back as well (here `rev_invest`, `log_rev` and `flag`).

### 7. Backcasting a Period Before the Sample

```python
d0 = d[d["year"] == 1935].assign(year=1934, invest=float("nan"))   # rows for 1934
d1 = pd.concat([d0, d]).sort_values(["company", "year"], ignore_index=True)
lag1 = lambda x: x.assign(lag_rev=x.groupby("company")["rev_invest"].shift(1))
r = pr.panelrev(d1, "invest", ["company", "year"], preestimation=lag1,
                estimate=smf.ols, formula="rev_invest ~ lag_rev",
                predict={"xb": "backcast"}, restore=True)
r.model.params
r.data[r.data["year"].isin([1934, 1935])][["company", "year", "invest", "backcast"]]
```

```text
{'Intercept': 42.450103, 'lag_rev': 0.817221}
    company  year      invest    backcast
0         1  1934         NaN  301.999464
1         1  1935  317.600010  362.637237
21        2  1934         NaN  213.984758
22        2  1935  209.899990  332.808675
42        3  1934         NaN   69.500113
43        3  1935   33.099998   79.225043
```

After the reversal, the empty 1934 rows are the last periods of the reversed series; the lag of the reversed series (a lead of the original one) predicts them, and `restore=True` moves the predictions back to 1934. The same backcasts in R (`ave()` for the lag), Julia and Stata (`xtrevu invest, prefix(r_) xb(backcast) restore: regress r_invest L.r_invest`).

## User Reference

The docstring of `panelrev()` (`help(panelrev.panelrev)`) describes its parameters and result; this section summarizes them.

### Reversal and Estimation: `panelrev()`

```python
panelrev(data, vars, dimensions=None, replace=False, prefix="rev_",
         preestimation=None, estimate=None, formula=None,
         postestimation=None, rows=None, predict=None, overwrite=False,
         restore=False, **kwargs) -> PanelRevResult
```

**Parameters:**
`data` : *pandas.DataFrame*<br>
the data in long format (at least one row).

`vars` : *str* or *list* of *str*<br>
the variables to reverse (unique, not dimensions).

`dimensions` : *str*, *list* of *str* or *None*, default = *None*<br>
the grouping dimensions followed by the time dimension; their combinations must be unique and not missing. *None* uses the level names of a named `MultiIndex` (the result keeps the index).

`replace` : *bool*, default = *False*<br>
replace the variables instead of creating new ones.

`prefix` : *str*, default = *"rev_"*<br>
prefix of the new variables; they must not exist (with `replace=False`).

`preestimation` : *callable* or *None*<br>
a function of the data returning a data frame.

`estimate` : *callable* or *None*<br>
an estimator called as `estimate(formula=formula, data=data, **kwargs)`; a returned statsmodels model class (with `fit()` and without `params`) is fitted.

`formula` : *str* or *None*<br>
the formula of `estimate`; required with `estimate` and not allowed without it.

`postestimation` : *callable* or *None*<br>
a function of (data, model) returning the data alone or `{"data": ..., "model": ...}`.

`rows` : *array_like* of *bool*, *str* or *None*<br>
the observations to reverse: a boolean vector with one element per row (missing = *False*) or an expression of `DataFrame.eval()`, e.g. `"year >= 1940"`.

`predict` : *str*, *list*, *dict* or *None*<br>
predictions to add: *"xb"*, *"residuals"* and *"stdp"*, each at most once, as a list (named after the type) or a dict `{type: name}`; requires `estimate`. *"stdp"* requires a model with `get_prediction()` (statsmodels).

`overwrite` : *bool*, default = *False*<br>
allow the predictions to replace existing variables (Stata's `force`).

`restore` : *bool*, default = *False*<br>
reverse the reversed variables, the predictions and the variables added by pre- and post-estimation back to the original time order; requires the returned data to keep the rows and dimensions.

`**kwargs`<br>
further arguments of `estimate`.

**Returns:**
*PanelRevResult*, a *dict* with attribute access: `data` (the result), `model` (the estimated model or *None*) and `info` (`vars`, `output_vars`, `dimensions`, `groups`, `reversed` = number of reversed observations, `observations`, `predictions` = `{type: name}`, `restored`). Its `repr()` prints a summary as R's `print.panelrev()`.

## Warnings and Troubleshooting

| Message | Cause and remedy |
|---|---|
| *panelrev: the data are reversed in time, so lags in the model are leads of the original series (and leads are lags).* | printed once per session when a model is estimated. |
| *Variables not found in 'data': …*, *Dimension variables not found in 'data': …* | misspelled names. |
| *'dimensions' must be supplied unless 'data' has a named MultiIndex.* | give `dimensions` or set a named index. |
| *Each combination of dimension variables must identify a unique observation.* | duplicate keys; add a dimension. |
| *The following output variables already exist: …* | use `replace=True` or another `prefix`. |
| *'formula' must be supplied when 'estimate' is used.*, *'predict' requires 'estimate'.* | incomplete estimation arguments. |
| *The following prediction variables already exist: …* | use `overwrite=True` or other names. |
| *'predict = "stdp"' requires a model with get_prediction()* | the estimator has no standard errors of predictions. |
| *'restore = True' requires the returned data to keep the rows and the dimension variables of 'data'.* | a pre- or post-estimation function dropped or reordered rows. |

## Correspondence with R, Python, Julia and Stata

| Feature | R (rpanelrev 1.1.0) | Python (pypanelrev 1.0.0) | Julia (PanelRev.jl 1.0.0) | Stata (xtrevu 1.2.0) |
|---|---|---|---|---|
| reverse within panels | `panelrev(data, vars, dimensions)` | `panelrev(data, vars, dimensions)` | `panelrev(data, vars, dimensions)` | `xtrevu varlist` (after `xtset`) |
| new variables / in place | `prefix`, `replace` | `prefix`, `replace` | `prefix`, `replace` | `prefix()`, `replace` |
| subset | `rows` (logical or expression) | `rows` (boolean or `DataFrame.eval()` string) | `rows` (`Bool` vector or function) | `if`, `in` |
| dimensions from the data | pdata.frame, tsibble, keyed data.table | named MultiIndex | — | `xtset` / `tsset` |
| pre-/post-estimation | functions | functions | functions | `preestimation()`, `postestimation()` |
| estimation | `estimate`, `formula`, `...` | `estimate`, `formula`, `**kwargs` | `estimate`, `formula`, `kwargs...` | `: stata_cmd` |
| predictions | `predict = c(xb =, residuals =, stdp =)` | `predict={"xb": …}` | `predict = ["xb" => …]` | `xb()`, `residuals()`, `stdp()`, `type()` |
| replace predictions | `overwrite` | `overwrite` | `overwrite` | `force` |
| restore | `restore` | `restore` | `restore` | `restore` |

On three firms of the Grunfeld data, the reversed variables, the coefficients of `rev_invest ~ rev_mvalue` (−65.2923106, 0.1596535), *xb*, the residuals and *stdp* (426.2011, −108.6011, 26.67777 in the first row) agree in all four languages to every printed digit; the test suites assert agreement with R to 10⁻⁶.

## Limitations

- `stdp` requires a model with `get_prediction()` (statsmodels); other estimators provide `xb` and `residuals` only.
- The residuals use the left-hand side of the formula (a column or an expression of `DataFrame.eval()`).

## What's New in 1.0.0

The first release: `panelrev()` of the R package rpanelrev 1.1.0 and Stata's `xtrevu` in Python. See [CHANGELOG.md](https://github.com/econcz/pypanelrev/blob/main/CHANGELOG.md).

## Citing

Bolotov, I. (2026). *pypanelrev: Reverse the Order of Values of Time Series and Multidimensional Panels*. Python package version 1.0.0. <https://github.com/econcz/pypanelrev>

## Acknowledgements

The port of rpanelrev — code, tests and documentation — was prepared with the assistance of Claude (Anthropic), an AI assistant.

## License

MIT © Ilya Bolotov. See [LICENSE](LICENSE).
