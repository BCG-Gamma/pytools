# Copyright (C) 2019-2026 Boston Consulting Group

"""
Utilities for creating simulated data sets.
"""

from collections.abc import Sequence
from typing import cast

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.linalg import toeplitz

from pytools.api import AllTracker

__all__ = ["sim_data"]


__tracker = AllTracker(globals())


# sim_data mirrors the many parameters of caret's twoClassSim; all but the first are
# keyword-only, which keeps the call sites readable
def sim_data(  # noqa: PLR0913
    n: int = 100,
    *,
    intercept: float = -5,
    two_way_coef: tuple[float, float, float] | None = None,
    linear_vars: int = 10,
    linear_var_coef: Sequence[float] | None = None,
    noise_vars: int = 0,
    corr_vars: int = 0,
    corr_type: str = "AR1",
    corr_value: float = 0,
    surg_err: float = 0.05,
    bin_var_p: float = 0,
    bin_coef: float = 0,
    outcome: str = "classification",
    regression_err: float | None = None,
    seed_val: int = 4763546,
) -> pd.DataFrame:
    """
    Simulate data for classification or regression.

    The data includes an interaction between two linear features, and some non-linear
    and linear features.

    Noise variables, correlated variables that are not predictive and surrogate features
    which are just derived from features that are predictive are also added.

    This function is for the most part a direct translation of the ``twoClassSim``
    function from the R package caret -- the option for an ordinal outcome and binary
    outcome mis-labelling were omitted. Full credit for the approach used for simulating
    binary classification data goes to the authors and contributors of caret
    [`Kuhn, M. (2008). Caret package. Journal of Statistical Software, 28(5).
    <https://rdrr.io/cran/caret/man/twoClassSim.html>`_]

    Key modifications compared to the *R* implementation:

    1.  The ordinal outcome option has not been translated
    2.  Mis-labelling of the binary outcome has not been translated
    3.  The addition of a linear feature that is a copy of another used in the linear
        predictor with a small amount of noise has been added to allow for the study
        of variable surrogacy
    4.  Option for a binary predictor and surrogate has been added
    5.  Toggle option for regression versus classification has been added
    6.  Arguments for the coefficients of primary predictors of interest has been added

    :param n: number of observations
    :param intercept: value for the intercept which can be modified to generate class
        imbalance
    :param two_way_coef: tuple of three coefficients: two linear terms and an
        interaction effect
    :param linear_vars: number of linear features
    :param linear_var_coef: an optional list of coefficients for linear features if
        the default is not desired
    :param noise_vars: number of unrelated independent noise features (do not
        contribute to the linear predictor)
    :param corr_vars: number of unrelated correlated noise features (do not contribute
        to the linear predictor)
    :param corr_type: type of correlation (exchangeable or auto-regressive) for
        correlated noise features
    :param corr_value: correlation for correlated noise features
    :param surg_err: degree of noise added to first linear predictor
    :param bin_var_p: prevalence for a binary feature to include in linear predictor
    :param bin_coef: coefficient for the impact of binary feature on linear predictor
    :param outcome: can be either classification for a binary outcome or regression
        for a continuous outcome
    :param regression_err: the error to be used in simulating a regression outcome
    :param seed_val: set a seed for reproducibility
    :return: data frame containing the simulated features and target for classification
    """
    # use a local random state, seeded for reproducibility; it produces the same
    # numbers as the legacy global generator seeded with the same value
    rng = np.random.RandomState(seed=seed_val)

    data = _simulate_predictors(
        rng,
        n=n,
        linear_vars=linear_vars,
        noise_vars=noise_vars,
        corr_vars=corr_vars,
        corr_type=corr_type,
        corr_value=corr_value,
    )
    _add_surrogate_and_binary_features(
        rng, data, linear_vars=linear_vars, surg_err=surg_err, bin_var_p=bin_var_p
    )

    lp = _linear_predictor(
        data,
        intercept=intercept,
        two_way_coef=two_way_coef,
        linear_vars=linear_vars,
        linear_var_coef=linear_var_coef,
        bin_var_p=bin_var_p,
        bin_coef=bin_coef,
    )

    # add the complement of the binary feature
    if bin_var_p > 0:
        data["Binary1_prime"] = 1 - data["Binary1"]

    # create classification outcome from linear predictor
    if outcome == "classification":
        # convert to a probability
        prob = 1 / (1 + np.exp(-lp))

        # generate target
        data["target"] = np.where(prob <= rng.uniform(size=n), 0, 1)

    # create regression outcome
    elif outcome == "regression":
        # continuous outcome based on linear predictor
        data["target"] = (
            rng.normal(lp, size=n)
            if regression_err is None
            else rng.normal(lp, regression_err, size=n)
        )

    return data


def _append_features(
    data: pd.DataFrame, values: npt.NDArray[np.float64], *, prefix: str
) -> pd.DataFrame:
    # append the columns of the given array to the data frame, naming the columns
    # prefix1, prefix2, ...
    columns = [f"{prefix}{i}" for i in range(1, values.shape[1] + 1)]
    return pd.concat([data, pd.DataFrame(values, columns=columns)], axis=1)


def _correlation_matrix(
    *, corr_type: str, corr_value: float, corr_vars: int
) -> npt.NDArray[np.float64]:
    # the covariance matrix of the correlated noise features
    if corr_type == "exch":
        vc: npt.NDArray[np.float64] = corr_value * np.ones((corr_vars, corr_vars))
        np.fill_diagonal(vc, 1)
        return vc

    if corr_type == "AR1":
        return cast(
            "npt.NDArray[np.float64]", toeplitz(corr_value ** np.arange(corr_vars))
        )

    msg = f'arg corr_type must be "exch" or "AR1", but got {corr_type!r}'
    raise ValueError(msg)


def _simulate_predictors(
    rng: np.random.RandomState,
    *,
    n: int,
    linear_vars: int,
    noise_vars: int,
    corr_vars: int,
    corr_type: str,
    corr_value: float,
) -> pd.DataFrame:
    # Draw the predictors in a fixed order, since the order of the draws determines
    # the data generated for a given seed.

    # add two correlated normal features for use in creating an interaction term in the
    # linear predictor
    sigma = np.array([[2, 1.3], [1.3, 2]])
    mu = [0, 0]
    data = pd.DataFrame(
        rng.multivariate_normal(mu, sigma, size=n),
        columns=["TwoFactor1", "TwoFactor2"],
    )

    # add independent linear features that contribute to the linear predictor
    if linear_vars > 0:
        data = _append_features(
            data, rng.normal(size=(n, linear_vars)), prefix="Linear"
        )

    # add non-linear features that contribute to the linear predictor
    data["Nonlinear1"] = pd.Series(rng.uniform(low=-1.0, high=1.0, size=n))
    data = pd.concat(
        [
            data,
            pd.DataFrame(
                rng.uniform(size=(n, 2)), columns=["Nonlinear2", "Nonlinear3"]
            ),
        ],
        axis=1,
    )

    # add independent noise features that do not contribute to the linear predictor
    if noise_vars > 0:
        data = _append_features(data, rng.normal(size=(n, noise_vars)), prefix="Noise")

    # add correlated noise features that do not contribute to the linear predictor
    if corr_vars > 0:
        vc = _correlation_matrix(
            corr_type=corr_type, corr_value=corr_value, corr_vars=corr_vars
        )
        data = _append_features(
            data,
            rng.multivariate_normal(np.zeros(corr_vars), vc, size=n),
            prefix="Corr",
        )

    return data


def _add_surrogate_and_binary_features(
    rng: np.random.RandomState,
    data: pd.DataFrame,
    *,
    linear_vars: int,
    surg_err: float,
    bin_var_p: float,
) -> None:
    # continues the sequence of random draws started by _simulate_predictors
    n = len(data)

    # add a surrogate linear feature that does not contribute to the linear predictor
    if linear_vars > 0:
        data["Linear1_prime"] = data["Linear1"] + rng.normal(0, surg_err, size=n)

    # add a binary feature that contributes to the linear predictor
    if bin_var_p > 0:
        data["Binary1"] = np.where(rng.uniform(size=n) <= bin_var_p, 0, 1)


def _linear_predictor(
    data: pd.DataFrame,
    *,
    intercept: float,
    two_way_coef: tuple[float, float, float] | None,
    linear_vars: int,
    linear_var_coef: Sequence[float] | None,
    bin_var_p: float,
    bin_coef: float,
) -> pd.Series:
    if two_way_coef is None:
        two_way_coef = (4.0, 4.0, 2.0)

    lp = (
        intercept
        - two_way_coef[0] * data.TwoFactor1
        + two_way_coef[1] * data.TwoFactor2
        + two_way_coef[2] * data.TwoFactor1 * data.TwoFactor2
        + data.Nonlinear1**3
        + 2 * np.exp(-6 * (data.Nonlinear1 - 0.3) ** 2)
        + 2 * np.sin(np.pi * data.Nonlinear2 * data.Nonlinear3)
    )

    # add independent linear features to the linear predictor if required
    if linear_vars > 0:
        lin_cols = [f"Linear{i}" for i in range(1, linear_vars + 1)]
        if linear_var_coef is None:
            lin_coef = np.linspace(linear_vars, 1, num=linear_vars) / 4
            neg_idx = list(range(1, linear_vars, 2))
            lin_coef[neg_idx] *= -1
            lp += data[lin_cols].dot(lin_coef)
        else:
            if linear_vars != len(linear_var_coef):
                msg = (
                    "User defined linear feature coefficient list must be of length "
                    f"{linear_vars}"
                )
                raise ValueError(msg)
            lp += data[lin_cols].dot(linear_var_coef)

    # add binary feature to the linear predictor if required
    if bin_var_p > 0:
        lp += bin_coef * data["Binary1"]

    return lp


__tracker.validate()
