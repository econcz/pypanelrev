import pathlib
import numpy  as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf
import panelrev as pr

# reference results of R 4.5.3 with rpanelrev 1.1.0 on three firms of the
# Grunfeld data

DATA = pathlib.Path(__file__).parent / "data"
D    = pd.read_csv(DATA / "grunfeld3full.csv")


def test_reverse_within_rows_as_r():
    r   = pr.panelrev(D, "invest", ["company", "year"], rows="year >= 1940")
    ref = pd.read_csv(DATA / "ref_rows.csv")
    np.testing.assert_allclose(r.data["rev_invest"], ref["rev_invest"])
    assert r.info["reversed"] == 45


def test_estimate_predict_restore_as_r():
    r = pr.panelrev(D, ["invest", "mvalue"], ["company", "year"],
                    estimate=smf.ols, formula="rev_invest ~ rev_mvalue",
                    predict={"xb": "yhat", "residuals": "e", "stdp": "se"},
                    restore=True)
    ref = pd.read_csv(DATA / "ref_restore.csv")
    np.testing.assert_allclose(r.model.params, [-65.2923106, 0.1596535],
                               rtol=1e-6)
    for c in ("rev_invest", "rev_mvalue", "yhat", "e", "se"):
        np.testing.assert_allclose(r.data[c], ref[c], rtol=1e-6)
    assert r.info["restored"] == ["rev_invest", "rev_mvalue", "yhat", "e",
                                  "se"]


def test_replace_reverses_twice_to_identity():
    once  = pr.panelrev(D, "invest", ["company", "year"], replace=True).data
    twice = pr.panelrev(once, "invest", ["company", "year"],
                        replace=True).data
    np.testing.assert_allclose(twice["invest"], D["invest"])


def test_multiindex_dimensions():
    r = pr.panelrev(D.set_index(["company", "year"]), "invest")
    assert list(r.data.index.names) == ["company", "year"]
    assert r.data["rev_invest"].iloc[0] == D["invest"].iloc[19]


def test_input_checks():
    with pytest.raises(pr.PanelRevError):
        pr.panelrev(D, "nope", ["company", "year"])
    with pytest.raises(pr.PanelRevError):
        pr.panelrev(D, "invest", ["company", "year"], formula="y ~ x")
    with pytest.raises(pr.PanelRevError):
        pr.panelrev(D, "invest", ["company", "year"], predict=["xb"])
    with pytest.raises(pr.PanelRevError):
        pr.panelrev(D.assign(rev_invest=0), "invest", ["company", "year"])


def test_backcast_with_missing_predictors_as_r():
    d0 = D[D["year"] == 1935].assign(year=1934, invest=np.nan)
    d1 = pd.concat([d0, D]).sort_values(["company", "year"],
                                        ignore_index=True)
    lag1 = lambda x: x.assign(
        lag_rev=x.groupby("company")["rev_invest"].shift(1))
    r = pr.panelrev(d1, "invest", ["company", "year"], preestimation=lag1,
                    estimate=smf.ols, formula="rev_invest ~ lag_rev",
                    predict={"xb": "backcast"}, restore=True)
    np.testing.assert_allclose(r.model.params, [42.450103, 0.817221],
                               rtol=1e-6)
    np.testing.assert_allclose(r.data.loc[d1["year"] == 1934, "backcast"],
                               [301.999464, 213.984758, 69.500113],
                               rtol=1e-6)


def test_glm_xb_on_link_scale_as_r():
    # R: predict(glm(..., binomial)) is the linear predictor, here log(1/3)
    import statsmodels.api as sm
    d = pd.DataFrame({"id": 1, "t": range(8),
                      "y": [0, 1, 0, 0, 0, 1, 0, 0]})
    r = pr.panelrev(d, "y", ["id", "t"], estimate=smf.glm,
                    formula="rev_y ~ 1", family=sm.families.Binomial(),
                    predict={"xb": "xb", "residuals": "e", "stdp": "se"})
    np.testing.assert_allclose(r.data["xb"], np.log(1 / 3))
    np.testing.assert_allclose(r.data["se"], np.sqrt(1 / (8 * .25 * .75)),
                               rtol=1e-5)
    np.testing.assert_allclose(r.data["e"], r.data["rev_y"] - np.log(1 / 3))


def test_prediction_names_not_dimensions():
    d = pd.DataFrame({"id": [1] * 4 + [2] * 4, "t": [1, 2, 3, 4] * 2,
                      "y": [1, 3, 2, 5, 4, 6, 8, 7]})
    with pytest.raises(pr.PanelRevError,
                       match="Prediction variables cannot be dimension"):
        pr.panelrev(d, "y", ["id", "t"], estimate=smf.ols,
                    formula="rev_y ~ 1", predict={"xb": "t"}, overwrite=True)


def test_stdp_with_missing_regressors_as_r():
    # get_prediction() drops the rows with missing regressors; they get
    # missing predictions, as in R (lm, predict(se.fit = TRUE))
    d = pd.DataFrame({"id": [1, 1, 1, 1], "t": [1, 2, 3, 4],
                      "y": [10.0, 22.0, 29.0, 41.0],
                      "x": [1.0, 2.0, np.nan, 4.0]})
    r = pr.panelrev(d, ["y", "x"], ["id", "t"], estimate=smf.ols,
                    formula="rev_y ~ rev_x", predict=["xb", "stdp"],
                    restore=True)
    np.testing.assert_allclose(r["data"]["xb"],
                               [10.71429, 20.92857, np.nan, 41.35714],
                               atol=1e-5)
    np.testing.assert_allclose(r["data"]["stdp"],
                               [1.1293849, 0.7985957, np.nan, 1.2876969],
                               atol=1e-7)


def test_rows_with_missing_values_as_r():
    # a missing value in rows counts as False, as NA in R
    d = pd.DataFrame({"id": [1, 1, 1], "t": [1, 2, 3],
                      "y": [10.0, 20.0, 30.0]})
    r = pr.panelrev(d, "y", ["id", "t"], rows=[True, None, True])
    assert r["data"]["rev_y"].tolist() == [30.0, 20.0, 10.0]
    r = pr.panelrev(d, "y", ["id", "t"],
                    rows=pd.array([True, pd.NA, True], dtype="boolean"))
    assert r["data"]["rev_y"].tolist() == [30.0, 20.0, 10.0]
    with pytest.raises(pr.PanelRevError):
        pr.panelrev(d, "y", ["id", "t"], rows=[1, 0, 1])
