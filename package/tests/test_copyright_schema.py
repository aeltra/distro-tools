# -*- encoding: utf-8 -*-
#
# The copyright.xml of a recipe takes two forms. The analysis of the
# licence scanner has the licence of the project, sections that say why
# they are what they are, credit sentences and the mark for a section a
# person still has to look at. The form converted from Debian's copyright
# files has none of that and stays valid until every recipe has an
# analysis. The two are not mixed.

import os

import pytest

from aeltra.error import MalformedSpecfile
from aeltra.package.aeltrapack.specfile import Specfile

CONTROL = """\
<?xml version="1.0" encoding="utf-8"?>
<control xmlns:xi="http://www.w3.org/2001/XInclude">
    <source name="a" repo="core" architecture-independent="false">
        <description><summary>A</summary><p>A.</p></description>
        <xi:include href="copyright.xml"/>
        <rules/>
    </source>
    <package name="a" section="libs">
        <description><summary>A</summary><p>A.</p></description>
        <contents/>
    </package>
    <changelog>
        <release version="1.0" revision="1" maintainer="M" email="m@a.org"
                date="2026-12-30 12:00:00+03:00">
            <changeset><li>A</li></changeset>
        </release>
    </changelog>
</control>
"""

ANALYSIS = """\
<copyright version="1.2" generator="aeltra-license-scan 0.9.8"
        date="2026-12-30 09:00:00+00:00"{root}>
    <project license="0BSD" text="0bsd"
            reason="COPYING: the library and the tools">
        <copyright-notice><![CDATA[
Copyright (c) 2026 A Author
        ]]></copyright-notice>
    </project>
    <files license="BSD-4-Clause-UC" text="bsd-uc"{section}>
        <file src="compat/**"/>
        <copyright-notice><![CDATA[
Copyright (c) 1990, 1993 The Regents of the University of California.
        ]]></copyright-notice>
        <attribution><![CDATA[
This product includes software developed by the University of
California, Berkeley and its contributors.
        ]]></attribution>
    </files>
    <files license="LGPL-2.1-or-later" component="getopt"
            component-version="2.1">
        <file src="lib/getopt*.c"/>
        <file src="lib/getopt*.h"/>
    </files>{extra}
    <license handle="0bsd"><![CDATA[
Permission to use, copy, modify, and/or distribute this software ...
    ]]></license>
    <license handle="bsd-uc"><![CDATA[
Redistribution and use in source and binary forms ...
    ]]></license>
</copyright>
"""

CONVERTED = """\
<copyright{root}>
    <files license="PD">
        <file src="*"/>
        <copyright-notice><![CDATA[
2006-2018, A Author
        ]]></copyright-notice>
    </files>
    <files license="GPL-2+">
        <file src="src/scripts/*"/>
        <license><![CDATA[
This program is free software ...
        ]]></license>
    </files>{extra}
    <license handle="GPL-2+"><![CDATA[
On Debian systems ...
    ]]></license>
</copyright>
"""


def recipe(tmp_path, copyright_xml):
    filename = os.path.join(str(tmp_path), "package.xml")

    with open(filename, "w", encoding="utf-8") as f:
        f.write(CONTROL)
    with open(os.path.join(str(tmp_path), "copyright.xml"), "w",
            encoding="utf-8") as f:
        f.write(copyright_xml)

    return filename


def analysis(root="", section="", extra=""):
    return ANALYSIS.format(root=root, section=section, extra=extra)


def converted(root="", extra=""):
    return CONVERTED.format(root=root, extra=extra)


def assert_valid(tmp_path, copyright_xml):
    specfile = Specfile(recipe(tmp_path, copyright_xml))

    assert specfile.validate() is specfile


def assert_invalid(tmp_path, copyright_xml):
    specfile = Specfile(recipe(tmp_path, copyright_xml))

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert "RELAX NG validation failed" in str(info.value)


def test_an_analysis_validates(tmp_path):
    assert_valid(tmp_path, analysis())


def test_an_analysis_with_marks_for_review_validates(tmp_path):
    assert_valid(
        tmp_path,
        analysis(
            root=' tidied="aeltra-copyright-tidy 0.9.8"',
            section=' reason="the advertising clause" review="yes"'
        )
    )


def test_an_analysis_with_only_the_project_validates(tmp_path):
    assert_valid(tmp_path, """\
<copyright>
    <project license="Zlib" review="yes"/>
</copyright>
""")


def test_an_analysis_without_project_is_rejected(tmp_path):
    assert_invalid(tmp_path, """\
<copyright generator="aeltra-license-scan 0.9.8">
    <files license="MIT" text="mit">
        <file src="**"/>
    </files>
    <license handle="mit">Permission is hereby granted ...</license>
</copyright>
""")


def test_a_review_mark_other_than_yes_is_rejected(tmp_path):
    assert_invalid(tmp_path, analysis(section=' review="no"'))


def test_a_component_version_without_component_is_rejected(tmp_path):
    assert_invalid(tmp_path, analysis(section=' component-version="1.0"'))


def test_an_unknown_attribute_is_rejected(tmp_path):
    assert_invalid(tmp_path, analysis(section=' licence="MIT"'))


def test_a_licence_text_inside_a_section_of_an_analysis_is_rejected(
        tmp_path):
    assert_invalid(tmp_path, analysis(extra="""
    <files license="MIT">
        <file src="misc/**"/>
        <license>Permission is hereby granted ...</license>
    </files>"""))


def test_a_section_of_an_analysis_without_files_is_rejected(tmp_path):
    assert_invalid(tmp_path, analysis(extra="""
    <files license="MIT"/>"""))


def test_the_converted_form_validates(tmp_path):
    assert_valid(tmp_path, converted())


def test_the_converted_form_without_sections_is_rejected(tmp_path):
    assert_invalid(tmp_path, """\
<copyright>
    <license handle="GPL-2+">On Debian systems ...</license>
</copyright>
""")


def test_the_converted_form_with_what_an_analysis_has_is_rejected(
        tmp_path):
    assert_invalid(
        tmp_path, converted(root=' generator="aeltra-license-scan 0.9.8"')
    )
    assert_invalid(tmp_path, converted(extra="""
    <files license="MIT" reason="the tests">
        <file src="tests/**"/>
    </files>"""))
