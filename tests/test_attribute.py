"""Unit tests for the cwd → repo attribution rule."""

import importlib
import pytest

lib = importlib.import_module("_devkit_usage_lib")


PARENTS = ["/Users/dat/Projects/acme"]
PATHS = ["/Users/dat/work/special-repo"]


@pytest.mark.unit
def test_explicit_path_match_wins():
    assert lib.attribute("/Users/dat/work/special-repo", PARENTS, PATHS) == "special-repo"
    assert lib.attribute("/Users/dat/work/special-repo/sub/dir", PARENTS, PATHS) == "special-repo"


@pytest.mark.unit
def test_parent_match_returns_first_child_dir():
    assert lib.attribute("/Users/dat/Projects/acme/web", PARENTS, PATHS) == "web"
    assert lib.attribute("/Users/dat/Projects/acme/web/serverless/foo", PARENTS, PATHS) == "web"
    assert lib.attribute("/Users/dat/Projects/acme/mobile", PARENTS, PATHS) == "mobile"


@pytest.mark.unit
def test_parent_root_when_cwd_equals_parent():
    assert lib.attribute("/Users/dat/Projects/acme", PARENTS, PATHS) == "(parent-root)"


@pytest.mark.unit
def test_unmatched_cwd_returns_other():
    assert lib.attribute("/some/random/path", PARENTS, PATHS) == "(other)"
    assert lib.attribute("/", PARENTS, PATHS) == "(other)"


@pytest.mark.unit
def test_explicit_path_wins_over_parent():
    parents = ["/Users/dat/Projects/acme"]
    paths = ["/Users/dat/Projects/acme/web-fork"]
    assert lib.attribute("/Users/dat/Projects/acme/web-fork/sub", parents, paths) == "web-fork"


@pytest.mark.unit
def test_longest_parent_match_wins():
    parents = ["/a", "/a/b"]
    assert lib.attribute("/a/b/web", parents, []) == "web"
    assert lib.attribute("/a/x/web", parents, []) == "x"


@pytest.mark.unit
def test_empty_parents_and_paths_all_other():
    assert lib.attribute("/anything/at/all", [], []) == "(other)"


@pytest.mark.unit
def test_none_cwd_returns_other():
    assert lib.attribute(None, PARENTS, PATHS) == "(other)"
    assert lib.attribute("", PARENTS, PATHS) == "(other)"
