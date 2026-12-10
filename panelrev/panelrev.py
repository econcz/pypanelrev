import re
import warnings
import numpy  as np
import pandas as pd
from .errors import PanelRevError

# panelrev() of the R package rpanelrev (1.1.0) and Stata's xtrevu: reverse
# the order of values of time series and multidimensional panels, optionally
# estimate a model on the reversed data (forecasts become backcasts), add its
# predictions and reverse the outputs back to the original time order.

_LEAD_MESSAGE_SHOWN = False


class PanelRevResult(dict):
    """
    The result of `panelrev()`: `data` (the data with the reversed
    variables and predictions), `model` (the estimated model or None) and
    `info` (the variables, output variables, dimensions, numbers of groups
    and reversed observations, predictions and restored variables).
    """
    __getattr__ = dict.get

    def __repr__(self) -> str:
        info = self["info"]
        text = (f"panelrev: {len(info['vars'])} variable(s) reversed along "
                f"'{info['dimensions'][-1]}' in {info['groups']} group(s); "
                f"{info['reversed']} of {info['observations']} observations "
                f"reversed\n  variables:   {', '.join(info['vars'])}")
        if info["output_vars"] != info["vars"]:
            text += f"\n  stored as:   {', '.join(info['output_vars'])}"
        if info["predictions"]:
            text += "\n  predictions: " + ", ".join(
                f"{k} -> {v}" for k, v in info["predictions"].items())
        if info["restored"]:
            text += ("\n  restored to the original time order: "
                     + ", ".join(info["restored"]))
        model = self["model"]
        return text + "\n  model:       " +                                  \
               ("none" if model is None else type(model).__name__)


def _parse_predict(predict) -> dict:
    # 'predict' as {type: variable name}: a list of types (named after the
    # type) or a dict {type: name}
    if predict is None:
        return {}
    if isinstance(predict, str):
        predict = [predict]
    pairs = list(predict.items()) if isinstance(predict, dict) else           \
            [(p, p) for p in predict]
    types = [t for t, _ in pairs]
    names = [n for _, n in pairs]
    if not pairs or any(t not in ("xb", "residuals", "stdp") for t in types)  \
       or len(set(types)) != len(types):
        raise PanelRevError("'predict' must name each of \"xb\", "
                            "\"residuals\" and \"stdp\" at most once.")
    if len(set(names)) != len(names) or any(not n for n in names):
        raise PanelRevError("'predict' must use distinct variable names.")
    return dict(pairs)


def _reverse_values(x: np.ndarray, ordered_groups) -> np.ndarray:
    y = x.copy()
    for rows in ordered_groups:
        if len(rows) > 1:
            y[rows] = x[rows[::-1]]
    return y


def _response(formula, data: pd.DataFrame) -> np.ndarray:
    # the left-hand side of a formula "y ~ x", evaluated in the data; a
    # boolean or categorical response is 0 for its first level, 1 otherwise
    text = formula if isinstance(formula, str) else str(formula)
    if "~" not in text:
        raise PanelRevError("'predict = \"residuals\"' requires a two-sided "
                            "formula.")
    lhs = text.split("~", 1)[0].strip()
    y   = data[lhs] if lhs in data.columns else data.eval(lhs)
    y   = pd.Series(y)
    if y.dtype == bool:
        return y.astype(float).to_numpy()
    if isinstance(y.dtype, pd.CategoricalDtype) or y.dtype == object:
        levels = pd.Series(y.dropna().unique()).sort_values()
        return (y != levels.iloc[0]).astype(float).to_numpy()
    if not pd.api.types.is_numeric_dtype(y):
        raise PanelRevError("'predict = \"residuals\"' requires a numeric, "
                            "logical or categorical response.")
    return y.to_numpy(dtype=float)


def _predictions(model, data, formula, predictions, overwrite):
    # xb, residuals and stdp (as Stata's predict) from one prediction
    existing = [v for v in predictions.values() if v in data.columns]
    if not overwrite and existing:
        raise PanelRevError("The following prediction variables already "
                            "exist: " + ", ".join(existing) + ". Use "
                            "'overwrite = True' or choose other names.")
    # a GLM predicts on the link scale (R's predict.glm default, Stata's xb)
    kw = {"which": "linear"} if hasattr(getattr(model, "model", None),
                                        "family") else {}
    try:
        if "stdp" in predictions and hasattr(model, "get_prediction"):
            # get_prediction() leaves out the rows with missing regressors;
            # they get missing predictions, as in R and Stata
            dd = data.reset_index(drop=True)
            pr = model.get_prediction(dd, **kw)
            xb = np.asarray(getattr(pr, "predicted_mean", None)
                            if hasattr(pr, "predicted_mean") else
                            pr.predicted, dtype=float)
            se = np.asarray(pr.se_mean if hasattr(pr, "se_mean") else
                            pr.se, dtype=float)
            labels = getattr(pr, "row_labels", None)
            if xb.size != len(dd) and labels is not None and                  \
               len(labels) == xb.size:
                pos = np.asarray(labels, dtype=int)
                full_xb = np.full(len(dd), np.nan)
                full_se = np.full(len(dd), np.nan)
                full_xb[pos], full_se[pos] = xb, se
                xb, se = full_xb, full_se
        else:
            xb = np.asarray(model.predict(data, **kw), dtype=float)
            se = None
    except Exception as e:
        raise PanelRevError(f"'predict' failed: {e}") from e
    if xb.size != len(data):
        raise PanelRevError("'predict' did not return one prediction per "
                            "row.")
    if "stdp" in predictions and se is None:
        raise PanelRevError("'predict = \"stdp\"' requires a model with "
                            "get_prediction() (e.g. statsmodels).")
    out = {}
    for t, name in predictions.items():
        out[name] = xb if t == "xb" else se if t == "stdp" else               \
                    _response(formula, data) - xb
    data = data.copy()
    for name, v in out.items():
        data[name] = v
    return data


def panelrev(data: pd.DataFrame, vars, dimensions=None, replace: bool = False,
             prefix: str = "rev_", preestimation=None, estimate=None,
             formula=None, postestimation=None, rows=None, predict=None,
             overwrite: bool = False, restore: bool = False,
             **kwargs) -> PanelRevResult:
    """
    Reverse the order of values of time series and multidimensional panels.

    Parameters
    ----------
    data : pandas.DataFrame
        Data in long format. With a named MultiIndex, `dimensions` defaults
        to its level names.
    vars : str or list of str
        Variables to reverse.
    dimensions : str or list of str, optional
        Grouping dimensions followed by the time dimension (the last one).
    replace : bool
        Replace the variables (True) or create new ones with `prefix`.
    prefix : str
        Prefix of the new variables (default "rev_").
    preestimation : callable, optional
        A function of the data returning the transformed data.
    estimate : callable, optional
        An estimator called as estimate(formula=formula, data=data,
        **kwargs), e.g. statsmodels.formula.api.ols.
    formula : str or object, optional
        The formula of `estimate`.
    postestimation : callable, optional
        A function of (data, model) returning the data alone or a dict with
        `data` and `model`.
    rows : array_like of bool or str, optional
        The observations to reverse (Stata's if and in): a boolean vector or
        an expression evaluated in the data (DataFrame.eval), e.g.
        "year >= 1940".
    predict : list or dict, optional
        Predictions to add: "xb", "residuals", "stdp", or {type: name}.
    overwrite : bool
        Allow the predictions to replace existing variables (Stata's force).
    restore : bool
        Reverse the reversed variables, the predictions and the variables
        added by pre- and post-estimation back to the original time order.
    **kwargs
        Further arguments of `estimate`.

    Returns
    -------
    PanelRevResult

    Examples
    --------
    Example 4 of Stata's xtrevu, on the first three firms of the Grunfeld
    data (``tests/data/grunfeld.csv`` of the repository):

    >>> import pandas as pd
    >>> import statsmodels.formula.api as smf
    >>> import panelrev as pr
    >>> d = pd.read_csv("tests/data/grunfeld.csv")
    >>> d = d[d["company"] <= 3]

    xtrevu invest mvalue, prefix(rev_) xb(yhat) residuals(e) stdp(se)
    restore: regress rev_invest rev_mvalue

    >>> r = pr.panelrev(d, ["invest", "mvalue"], ["company", "year"],
    ...                 estimate=smf.ols, formula="rev_invest ~ rev_mvalue",
    ...                 predict={"xb": "yhat", "residuals": "e", "stdp": "se"},
    ...                 restore=True)  # doctest: +ELLIPSIS
    panelrev: ...
    >>> r.model.params.round(4).tolist()
    [-65.2923, 0.1597]
    >>> r.data.loc[0, ["yhat", "e", "se"]].astype(float).round(4).tolist()
    [426.2011, -108.6011, 26.6778]
    """
    global _LEAD_MESSAGE_SHOWN
    if not isinstance(data, pd.DataFrame):
        raise PanelRevError("'data' must be a data frame.")
    if len(data) == 0:
        raise PanelRevError("'data' must contain at least one observation.")
    indexed = None
    if dimensions is None:
        if isinstance(data.index, pd.MultiIndex) and                          \
           all(n is not None for n in data.index.names):
            indexed    = list(data.index.names)
            dimensions = indexed
            data       = data.reset_index()
        else:
            raise PanelRevError("'dimensions' must be supplied unless 'data' "
                                "has a named MultiIndex.")
    vars       = [vars] if isinstance(vars, str) else list(vars)
    dimensions = [dimensions] if isinstance(dimensions, str) else             \
                 list(dimensions)
    if not vars or len(set(vars)) != len(vars):
        raise PanelRevError("'vars' must be unique variable names.")
    if not dimensions or len(set(dimensions)) != len(dimensions):
        raise PanelRevError("'dimensions' must be unique variable names.")
    missing = [v for v in vars if v not in data.columns]
    if missing:
        raise PanelRevError("Variables not found in 'data': "
                            + ", ".join(missing) + ".")
    missing = [v for v in dimensions if v not in data.columns]
    if missing:
        raise PanelRevError("Dimension variables not found in 'data': "
                            + ", ".join(missing) + ".")
    if set(vars) & set(dimensions):
        raise PanelRevError("Variables in 'vars' cannot also be dimension "
                            "variables.")
    if data[dimensions].isna().any().any():
        raise PanelRevError("Missing values are not permitted in dimension "
                            "variables.")
    if data.duplicated(subset=dimensions).any():
        raise PanelRevError("Each combination of dimension variables must "
                            "identify a unique observation.")
    if rows is None:
        in_subset = np.ones(len(data), dtype=bool)
    else:
        in_subset = data.eval(rows) if isinstance(rows, str) else rows
        # missing values count as False, as NA in R
        sub  = pd.Series(in_subset)
        miss = sub.isna().to_numpy()
        vals = sub.to_numpy(dtype=object)
        if all(isinstance(v, (bool, np.bool_))
               for v, m in zip(vals, miss) if not m):
            in_subset = np.array([not m and bool(v)
                                  for v, m in zip(vals, miss)], dtype=bool)
        else:
            in_subset = np.asarray(in_subset)
        if in_subset.dtype != bool or in_subset.size != len(data):
            raise PanelRevError("'rows' must be None, a boolean vector with "
                                "one element per row of 'data', or an "
                                "expression evaluating to one.")
    if not replace and (not isinstance(prefix, str) or prefix == ""):
        raise PanelRevError("'prefix' must be a non-empty string when "
                            "'replace = False'.")
    if estimate is None and formula is not None:
        raise PanelRevError("'formula' cannot be supplied when 'estimate' is "
                            "None.")
    if estimate is not None and formula is None:
        raise PanelRevError("'formula' must be supplied when 'estimate' is "
                            "used.")
    for name, fn in (("preestimation", preestimation),
                     ("estimate", estimate),
                     ("postestimation", postestimation)):
        if fn is not None and not callable(fn):
            raise PanelRevError(f"'{name}' must be None or a function.")
    predictions = _parse_predict(predict)
    if predictions and estimate is None:
        raise PanelRevError("'predict' requires 'estimate'.")
    clash = [v for v in predictions.values() if v in dimensions]
    if clash:
        raise PanelRevError("Prediction variables cannot be dimension "
                            "variables: " + ", ".join(clash) + ".")
    output_vars = vars if replace else [prefix + v for v in vars]
    if len(set(output_vars)) != len(output_vars):
        raise PanelRevError("The prefix produces duplicated output variable "
                            "names.")
    existing = [v for v in output_vars if v in data.columns]
    if not replace and existing:
        raise PanelRevError("The following output variables already exist: "
                            + ", ".join(existing) + ". Use 'replace = True' "
                            "or choose another prefix.")
    # the rows of every group in time order, within 'rows' (positions)
    time_dim, group_dims = dimensions[-1], dimensions[:-1]
    pos = np.arange(len(data))
    if group_dims:
        groups = [np.asarray(g) for _, g in
                  pd.Series(pos).groupby([data[c].to_numpy() for c in
                                          group_dims], sort=True)]
    else:
        groups = [pos]
    times = data[time_dim].to_numpy()
    ordered_groups = []
    for g in groups:
        g = g[np.argsort(times[g], kind="stable")]
        ordered_groups.append(g[in_subset[g]])
    # perform the reversal
    result = data.copy()
    for v, out in zip(vars, output_vars):
        result[out] = _reverse_values(data[v].to_numpy(), ordered_groups)
    if preestimation is not None:
        result = preestimation(result)
        if not isinstance(result, pd.DataFrame):
            raise PanelRevError("'preestimation' must return a data frame.")
    model = None
    if estimate is not None:
        if not _LEAD_MESSAGE_SHOWN:
            print("panelrev: the data are reversed in time, so lags in the "
                  "model are leads of the original series (and leads are "
                  "lags).")
            _LEAD_MESSAGE_SHOWN = True
        model = estimate(formula=formula, data=result, **kwargs)
        if hasattr(model, "fit") and not hasattr(model, "params"):
            model = model.fit()                  # statsmodels model classes
    out = {"data": result, "model": model}
    if postestimation is not None:
        r = postestimation(result, model)
        if isinstance(r, pd.DataFrame):
            r = {"data": r, "model": model}
        if not isinstance(r, dict) or "data" not in r or "model" not in r:
            raise PanelRevError("'postestimation' must return a data frame "
                                "or a dict containing 'data' and 'model'.")
        if not isinstance(r["data"], pd.DataFrame):
            raise PanelRevError("The 'data' component returned by "
                                "'postestimation' must be a data frame.")
        out = {"data": r["data"], "model": r["model"]}
    if predictions:
        out["data"] = _predictions(out["model"], out["data"], formula,
                                   predictions, overwrite)
    restored = []
    if restore:
        d = out["data"]
        if len(d) != len(data) or not all(c in d.columns for c in dimensions)\
           or not d[dimensions].reset_index(drop=True).equals(
               data[dimensions].reset_index(drop=True)):
            raise PanelRevError("'restore = True' requires the returned data "
                                "to keep the rows and the dimension "
                                "variables of 'data'.")
        cand = list(dict.fromkeys(output_vars + list(predictions.values())
                                  + [c for c in d.columns
                                     if c not in data.columns]))
        restored = [c for c in cand if c not in dimensions]
        d = d.copy()
        for c in restored:
            d[c] = _reverse_values(d[c].to_numpy(), ordered_groups)
        out["data"] = d
    if indexed is not None:
        out["data"] = out["data"].set_index(indexed)
    info = dict(vars=vars, output_vars=output_vars, dimensions=dimensions,
                groups=len(groups),
                reversed=int(sum(len(g) for g in ordered_groups)),
                observations=len(data), predictions=predictions,
                restored=restored)
    return PanelRevResult(data=out["data"], model=out["model"], info=info)
