"""Divisão da suíte entre as máquinas da CI (`PYTEST_SHARD`, no conftest)."""

import pytest

from conftest import parse_shard, shard_files


def test_every_file_lands_in_exactly_one_group() -> None:
    weights = {f"t{n}.py": n + 1 for n in range(13)}

    groups = shard_files(weights, 4)

    assert sorted(name for group in groups for name in group) == sorted(weights)
    assert sum(len(group) for group in groups) == len(weights)


def test_groups_have_similar_weight() -> None:
    weights = {"db_a.py": 400, "db_b.py": 380, "db_c.py": 200, "db_d.py": 190, "unit.py": 30}

    loads = [sum(weights[name] for name in group) for group in shard_files(weights, 2)]

    assert loads == [590, 610]


def test_same_input_same_split() -> None:
    weights = {"a.py": 5, "b.py": 5, "c.py": 5}

    assert shard_files(weights, 2) == shard_files(dict(reversed(weights.items())), 2)


def test_more_groups_than_files_leaves_some_empty() -> None:
    assert shard_files({"a.py": 1}, 3) == [{"a.py"}, set(), set()]


def test_parse_shard() -> None:
    assert parse_shard("2/4") == (2, 4)


@pytest.mark.parametrize("value", ["0/4", "5/4", "a/4", "2", "2/", "-1/4"])
def test_parse_shard_refuses_bad_values(value: str) -> None:
    with pytest.raises(pytest.UsageError, match="PYTEST_SHARD"):
        parse_shard(value)
