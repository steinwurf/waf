#!/usr/bin/env python
# encoding: utf-8

import sys
import os
from types import SimpleNamespace

import pytest

# Mock waflib module to avoid import errors


class MockWaflib:
    class Context:
        class Context:
            pass

    class Utils:
        @staticmethod
        def nada():
            pass

    class Logs:
        @staticmethod
        def make_logger(path, name):
            pass


sys.modules["waflib"] = MockWaflib()
sys.modules["waflib.Context"] = MockWaflib.Context
sys.modules["waflib.Utils"] = MockWaflib.Utils
sys.modules["waflib.Logs"] = MockWaflib.Logs

# Add the tools directory to the path so we can import cmake
tools_dir = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "tools"
)
sys.path.insert(0, tools_dir)

import cmake  # noqa: E402


class MockEnv(SimpleNamespace):
    def __contains__(self, key):
        return hasattr(self, key)


class MockContext:
    def __init__(self, tmp_path, generator="Ninja", jobs=None):
        self.options = SimpleNamespace(
            cmake_generator=generator,
            cmake_jobs=jobs,
            cmake_verbose=False,
            cmake_build_dir=None,
            cmake_build_type="Debug",
            cmake_toolchain=None,
            ctest_valgrind=False,
        )
        self.env = MockEnv(
            CMAKE_BUILD_DIR=str(tmp_path),
            CMAKE_SRC_DIR=str(tmp_path),
            CMAKE_BUILD_TYPE="Debug",
        )
        self.path = SimpleNamespace(abspath=lambda: str(tmp_path))

    def is_toplevel(self):
        return True

    def find_program(self, name, mandatory):
        pass

    def fatal(self, message):
        raise ValueError(message)


@pytest.fixture(autouse=True)
def build_environment(monkeypatch):
    monkeypatch.setattr(cmake.platform, "system", lambda: "Linux")
    monkeypatch.delenv("CMAKE_BUILD_PARALLEL_LEVEL", raising=False)


@pytest.mark.parametrize(
    "generator", ["Ninja", "Ninja Multi-Config", "Unix Makefiles", ""]
)
def test_explicit_jobs(tmp_path, generator):
    ctx = MockContext(tmp_path, generator, jobs="3")
    cmake.build(ctx)
    assert ctx.env.CMAKE_BUILD == ["cmake", "--build", str(tmp_path), "--parallel", "3"]


def test_configured_jobs_and_one_build_override(tmp_path, monkeypatch):
    ctx = MockContext(tmp_path, jobs="2")
    cmake.configure(ctx)

    monkeypatch.setenv("CMAKE_BUILD_PARALLEL_LEVEL", "4")
    for override, expected in [(None, "2"), ("1", "1"), (None, "2")]:
        ctx.options.cmake_jobs = override
        cmake.build(ctx)
        assert ctx.env.CMAKE_BUILD[-2:] == ["--parallel", expected]


def test_reconfigure_without_jobs_clears_the_limit(tmp_path):
    ctx = MockContext(tmp_path, jobs="2")
    cmake.configure(ctx)
    ctx.options.cmake_jobs = None
    cmake.configure(ctx)
    cmake.build(ctx)
    assert "--parallel" not in ctx.env.CMAKE_BUILD


@pytest.mark.parametrize("level", [None, "", "2"])
def test_no_jobs_uses_cmake_default(tmp_path, monkeypatch, level):
    if level is not None:
        monkeypatch.setenv("CMAKE_BUILD_PARALLEL_LEVEL", level)
    ctx = MockContext(tmp_path)
    cmake.configure(ctx)
    cmake.build(ctx)
    assert ctx.env.CMAKE_BUILD == ["cmake", "--build", str(tmp_path)]


@pytest.mark.parametrize("jobs", ["0", "-1", "", "abc", "1.5", "2147483648"])
@pytest.mark.parametrize("command", [cmake.configure, cmake.build])
def test_invalid_jobs(tmp_path, jobs, command):
    ctx = MockContext(tmp_path, jobs=jobs)
    with pytest.raises(ValueError, match="--cmake_jobs"):
        command(ctx)


@pytest.mark.parametrize(
    "generator", ["Ninja", "Ninja Multi-Config", "NMake Makefiles"]
)
def test_windows_other_generators_do_not_get_msbuild_flags(
    tmp_path, monkeypatch, generator
):
    monkeypatch.setattr(cmake.platform, "system", lambda: "Windows")
    (tmp_path / "CMakeCache.txt").write_text(f"CMAKE_GENERATOR:INTERNAL={generator}\n")
    ctx = MockContext(tmp_path, generator="", jobs="2")
    cmake.build(ctx)
    assert ctx.env.CMAKE_BUILD == ["cmake", "--build", str(tmp_path), "--parallel", "2"]


@pytest.mark.parametrize(
    "jobs,level,parallel",
    [(None, None, ["--parallel"]), (None, "3", []), ("2", "3", ["--parallel", "2"])],
)
def test_msbuild_keeps_native_flags(tmp_path, monkeypatch, jobs, level, parallel):
    monkeypatch.setattr(cmake.platform, "system", lambda: "Windows")
    if level is not None:
        monkeypatch.setenv("CMAKE_BUILD_PARALLEL_LEVEL", level)
    (tmp_path / "CMakeCache.txt").write_text(
        "CMAKE_GENERATOR:INTERNAL=Visual Studio 17 2022\n"
    )
    ctx = MockContext(tmp_path, generator="", jobs=jobs)
    ctx.options.cmake_verbose = True
    cmake.build(ctx)
    assert ctx.env.CMAKE_BUILD == [
        "cmake",
        "--build",
        str(tmp_path),
        *parallel,
        "--verbose",
        "--",
        "/p:UseMultiToolTask=true",
        "/p:EnforceProcessCountAcrossBuilds=true",
    ]
