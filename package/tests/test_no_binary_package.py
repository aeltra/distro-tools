# -*- encoding: utf-8 -*-
#
# A recipe is there to make binary packages. One without any was valid,
# and one whose packages are all left out by their conditions was built
# from start to end and then packed nothing, with success. Now the first
# fails where the recipe is read, and the second before the build starts.

import os

import pytest

from aeltra.error import MalformedSpecfile, PackagingError, SkipBuild
from aeltra.package.aeltrapack.packagecontrol import PackageControl
from aeltra.package.aeltrapack.specfile import Specfile

CONTROL = """\
<?xml version="1.0" encoding="utf-8"?>
<control>
    <source name="a" repo="core" architecture-independent="false"
            if="{source_if}">
        <description><summary>A</summary><p>A.</p></description>
        <rules/>
    </source>
{packages}
    <changelog>
        <release version="1.0" revision="1" maintainer="M" email="m@a.org"
                date="2026-12-24 12:00:00+03:00">
            <changeset><li>A</li></changeset>
        </release>
    </changelog>
</control>
"""

PACKAGE = """\
    <package name="{name}" section="libs" if="{package_if}">
        <description><summary>A</summary><p>A.</p></description>
        <contents/>
    </package>
"""


def recipe(tmp_path, packages, source_if="true"):
    filename = os.path.join(str(tmp_path), "package.xml")

    with open(filename, "w", encoding="utf-8") as f:
        f.write(CONTROL.format(
            source_if=source_if,
            packages="".join(
                PACKAGE.format(name=name, package_if=package_if)
                for name, package_if in packages
            )
        ))
    #end with

    return filename


def build(tmp_path, monkeypatch, packages, action="build",
        source_if="true", **kwargs):
    """Runs an action that is replaced by a note that it was reached."""
    reached = []

    monkeypatch.setattr(
        PackageControl, action, lambda self: reached.append(action)
    )

    parms = {
        "build_for": "target", "arch": "aarch64", "tools_arch": "x86_64",
        "libc_name": "musl", "ignore_deps": True
    }
    parms.update(kwargs)

    PackageControl(recipe(tmp_path, packages, source_if), **parms)(action)

    return reached


def test_a_recipe_with_a_package_validates(tmp_path):
    specfile = Specfile(recipe(tmp_path, [("a", "true")]))

    assert specfile.validate() is specfile


def test_a_recipe_without_packages_fails_the_validation(tmp_path):
    specfile = Specfile(recipe(tmp_path, []))

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert "RELAX NG validation failed" in str(info.value)


def test_a_package_that_is_left_is_built(tmp_path, monkeypatch):
    packages = [("a", "glibc"), ("a-dev", "musl")]

    assert build(tmp_path, monkeypatch, packages) == ["build"]


def test_no_package_left_fails_before_the_build(tmp_path, monkeypatch):
    packages = [("a", "glibc"), ("a-dev", "glibc")]

    with pytest.raises(PackagingError) as info:
        build(tmp_path, monkeypatch, packages)

    assert str(info.value) == (
        "nothing to build: every binary package is disabled or left out "
        "by its condition."
    )

    # The same recipe has packages where the condition holds.
    assert build(tmp_path, monkeypatch, packages, libc_name="glibc") == \
        ["build"]


def test_no_package_left_fails_before_the_sources_are_fetched(
        tmp_path, monkeypatch):
    # The first step of a build that is not allowed without packages.
    with pytest.raises(PackagingError):
        build(tmp_path, monkeypatch, [("a", "glibc")],
            action="fetch_sources")


def test_all_packages_disabled_fails_too(tmp_path, monkeypatch):
    with pytest.raises(PackagingError):
        build(tmp_path, monkeypatch, [("a", "true"), ("a-dev", "true")],
            disable_packages=["a", "a-dev"])


def test_a_source_that_is_skipped_is_still_skipped(tmp_path, monkeypatch):
    # The condition of the source comes first: nothing is wrong with a
    # recipe that is not built here at all.
    with pytest.raises(SkipBuild):
        build(tmp_path, monkeypatch, [("a", "glibc")], source_if="glibc")


def test_actions_that_build_nothing_are_not_refused(tmp_path, monkeypatch):
    packages = [("a", "glibc")]

    assert build(tmp_path, monkeypatch, packages, action="unpack") == \
        ["unpack"]
    assert build(tmp_path, monkeypatch, packages, action="clean") == \
        ["clean"]
