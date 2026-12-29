"""Shared fixtures. The full pipeline runs once per test worker, in a temporary folder."""

from __future__ import annotations

import pandas as pd
import pytest

from canteen import clean, generate, pipeline
from canteen import config as cfg


@pytest.fixture(scope="session")
def paths(tmp_path_factory: pytest.TempPathFactory) -> cfg.Paths:
    """Generated and loaded data, without touching the project's own outputs."""
    where = cfg.Paths(root=tmp_path_factory.mktemp("canteen")).ensure()
    generate.run(where)
    pipeline.step_load(where)
    return where


@pytest.fixture(scope="session")
def raw(paths: cfg.Paths) -> pd.DataFrame:
    return clean.read_raw(paths)[0]


@pytest.fixture(scope="session")
def calendar(paths: cfg.Paths) -> pd.DataFrame:
    return clean.read_raw(paths)[2]


@pytest.fixture(scope="session")
def cleaned(raw: pd.DataFrame, calendar: pd.DataFrame) -> clean.CleanResult:
    return clean.clean_bookings(raw, calendar)
