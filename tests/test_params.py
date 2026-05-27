from dataclasses import asdict

import pytest

from dam_blocking.params import DamParameters, default_parameters


def test_default_parameters_validate():
    assert default_parameters().validate().dam_height == 80.0


def test_height_must_match_elevation_difference():
    params = default_parameters()
    invalid = DamParameters(**{**asdict(params), "dam_height": 81.0})
    with pytest.raises(ValueError, match="dam_height must equal"):
        invalid.validate()


def test_bench_count_must_match_elevations():
    params = default_parameters()
    invalid = DamParameters(**{**asdict(params), "bench_count": 2})
    with pytest.raises(ValueError, match="bench_count"):
        invalid.validate()


def test_secondary_requires_four_points():
    params = default_parameters()
    invalid = DamParameters(**{**asdict(params), "secondary_rockfill_points": ((0.0, 0.0),)})
    with pytest.raises(ValueError, match="exactly four"):
        invalid.validate()
