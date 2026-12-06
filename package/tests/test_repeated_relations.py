# -*- encoding: utf-8 -*-
#
# An entry that a recipe names twice is in the relations once. Two entries
# for the same package are how a recipe asks for one package of the tools
# folder and one of the cross tools. In a build for the target, where
# neither prefix applies, they are the same.

from lxml import etree

from aeltra.package.aeltrapack.basepackage import BasePackage
from aeltra.package.aeltrapack.binarypackage import BinaryPackage

PACKAGE = """\
<package name="a" version="1.0" revision="1" maintainer="M" email="m@a"
        section="devel" architecture="{arch}" source="a">
    <description><summary>A</summary><p>A.</p></description>
    <requires>
        <package name="autotools-dev" tools-prefix=""/>
        <package name="binutils" tools-prefix="tools-target-"/>
        <package name="binutils" tools-prefix="tools-"/>
        <package name="patch"/>
    </requires>
    <contents/>
</package>
"""


def spec(xml):
    return BasePackage.DependencySpecification.from_xml(xml)


def requires(build_for):
    arch = "tools" if build_for == "tools" else "aarch64"
    node = etree.fromstring(PACKAGE.format(arch=arch))
    return str(BinaryPackage(node, build_for=build_for).relations["requires"])


def test_target_build_names_the_package_once():
    assert requires("target") == "autotools-dev, binutils, patch"


def test_tools_build_keeps_both():
    assert requires("tools") == \
        "autotools-dev, tools-target-binutils, tools-binutils, tools-patch"


def test_the_first_place_is_kept():
    xml = """\
<requires>
    <package name="b"/>
    <package name="a"/>
    <package name="b"/>
</requires>
"""
    assert str(spec(xml)) == "b, a"


def test_other_versions_are_other_entries():
    xml = """\
<requires>
    <package name="a" version="&gt;= 1"/>
    <package name="a" version="&lt;&lt; 2"/>
    <package name="a" version="&gt;= 1"/>
    <package name="a"/>
</requires>
"""
    assert str(spec(xml)) == "a (>= 1), a (<< 2), a"


def test_choices():
    xml = """\
<requires>
    <choice><package name="a"/><package name="b"/></choice>
    <choice><package name="a"/><package name="b"/></choice>
    <choice><package name="b"/><package name="a"/></choice>
    <package name="a"/>
</requires>
"""
    assert str(spec(xml)) == "a | b, b | a, a"
