# -*- encoding: utf-8 -*-
#
# CMake does not read CPPFLAGS. The helper adds them to CFLAGS and
# CXXFLAGS for every call of cmake in the rules, as they would reach the
# compiler with any other build system.

import os
import subprocess

import pytest

import aeltra.package.aeltrapack as aeltrapack

HELPER = os.path.join(
    os.path.dirname(os.path.abspath(aeltrapack.__file__)),
    "helpers", "cmake.sh"
)

# Stands in for cmake: prints the flags it gets and its arguments.
FAKE_CMAKE = """\
#!/bin/sh
echo "CFLAGS=$CFLAGS"
echo "CXXFLAGS=$CXXFLAGS"
echo "ARGS=$*"
exit ${FAKE_CMAKE_STATUS:-0}
"""


@pytest.fixture
def rules(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "cmake").write_text(FAKE_CMAKE)
    (bindir / "cmake").chmod(0o755)

    def run(script, status=0):
        return subprocess.run(
            ["sh", "-e", "-c", '. "$0"\n' + script, HELPER],
            env={
                "PATH": str(bindir) + os.pathsep + os.environ["PATH"],
                "CFLAGS": "-O2",
                "CXXFLAGS": "-O3",
                "CPPFLAGS": "-D_FORTIFY_SOURCE=2",
                "FAKE_CMAKE_STATUS": str(status),
            },
            capture_output=True,
            text=True
        )
    #end function

    return run
#end function


def test_cppflags_reach_cmake(rules):
    out = rules('cmake -DFOO="a b" ..').stdout.splitlines()

    assert out == [
        "CFLAGS=-O2 -D_FORTIFY_SOURCE=2",
        "CXXFLAGS=-O3 -D_FORTIFY_SOURCE=2",
        "ARGS=-DFOO=a b ..",
    ]
#end function


def test_flags_of_the_rules_are_unchanged(rules):
    out = rules('cmake .\necho "AFTER=$CFLAGS"').stdout.splitlines()

    assert out[-1] == "AFTER=-O2"
#end function


def test_exit_status_of_cmake_is_kept(rules):
    result = rules("cmake .", status=3)

    assert result.returncode == 3
#end function
