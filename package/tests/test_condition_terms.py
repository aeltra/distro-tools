# -*- encoding: utf-8 -*-
#
# A condition (an "if" attribute) uses a closed vocabulary: the kind of
# build, the machine of the tools, the machine of the target, the C
# library and whether the build runs in a build-box target. A term that
# is misspelt was false without a word, on every machine but the one it
# was meant for. Now it fails the recipe wherever it is read.

import os

import pytest

from aeltra.error import MalformedSpecfile
from aeltra.miscellaneous.platform import Platform
from aeltra.package.aeltrapack.filterparser import FilterParser
from aeltra.package.aeltrapack.packagecontrol import PackageControl
from aeltra.package.aeltrapack.specfile import Specfile

CONTROL = """\
<?xml version="1.0" encoding="utf-8"?>
<control xmlns:xi="http://www.w3.org/2001/XInclude">
    <source name="a" repo="core" architecture-independent="false"
            if="{source_if}">
        <description><summary>A</summary><p>A.</p></description>
        <requires>
            <package name="b" if="{requires_if}"/>
            <package name="c"/>
        </requires>
        <rules/>
    </source>
    <xi:include href="a-dev.xml"/>
    <changelog>
        <release version="1.0" revision="1" maintainer="M" email="m@a.org"
                date="2026-12-07 12:00:00+03:00">
            <changeset><li>A</li></changeset>
        </release>
    </changelog>
</control>
"""

PACKAGE = """\
<?xml version="1.0" encoding="utf-8"?>
<package name="a-dev" section="libdevel">
    <description><summary>A</summary><p>A.</p></description>
    <requires>
        <package name="d" if="{package_if}"/>
    </requires>
    <contents/>
</package>
"""

PPC64LE = "((target-build and powerpc64le) or " \
    "(tools-build and tools-powerpc64le)) and musl"


def recipe(tmp_path, source_if="true", requires_if="true",
        package_if="true"):
    (tmp_path / "package.xml").write_text(CONTROL.format(
        source_if=source_if, requires_if=requires_if
    ))
    (tmp_path / "a-dev.xml").write_text(PACKAGE.format(
        package_if=package_if
    ))
    return Specfile(os.path.join(str(tmp_path), "package.xml"))


def names(specfile, xpath):
    return [node.get("name") for node in specfile.xml_doc.xpath(xpath)]


def test_the_vocabulary():
    terms = Specfile.condition_terms()

    for term in ("target-build", "tools-build", "cross-tools-build",
            "aarch64", "loongarch64", "powerpc64le", "riscv64", "s390x",
            "x86_64", "tools-aarch64", "tools-x86_64", "glibc", "musl",
            "build-box"):
        assert term in terms

    assert len(terms) == len(set(terms))


def test_parser_without_a_vocabulary_takes_any_term():
    assert FilterParser(["aarch64"]).parse("aarch64 and !ppc64le") is True


def test_parser_knows_true_terms_and_true_and_false():
    parser = FilterParser(["some-term"], known_terms=[])

    assert parser.parse("some-term and true and !false") is True


def test_parser_names_the_unknown_term_and_where_it_is():
    parser = FilterParser(["aarch64"], known_terms=["musl"])

    with pytest.raises(FilterParser.SyntaxError) as info:
        parser.parse("aarch64 and (musl or ppc64le)")

    assert str(info.value) == 'unknown term "ppc64le" at position 22'


def test_known_terms_validate(tmp_path):
    specfile = recipe(
        tmp_path,
        source_if="(tools-build or target-build) and !(s390x and musl)",
        requires_if=PPC64LE, package_if=PPC64LE
    )

    assert specfile.validate() is specfile


def test_misspelt_term_fails_the_validation(tmp_path):
    specfile = recipe(tmp_path, requires_if="ppc64le and musl")

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert str(info.value) == (
        "condition errors:\n"
        "* package/@if on line 7 of source 'a': 'ppc64le and musl': "
        'unknown term "ppc64le" at position 1.'
    )


def test_validation_names_the_part_the_condition_is_in(tmp_path):
    # The line is one of the file that was included.
    specfile = recipe(tmp_path, package_if="target-build and mussl")

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert "* package/@if on line 5 of package 'a-dev': " in str(info.value)
    assert 'unknown term "mussl" at position 18' in str(info.value)


def test_validation_lists_every_condition_that_is_wrong(tmp_path):
    specfile = recipe(
        tmp_path, source_if="target", requires_if="musl and",
        package_if="tools-ppc64le"
    )

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    message = str(info.value)

    assert message.count("\n* ") == 3
    assert "* source/@if on line 4 of source 'a': 'target': " in message
    assert 'operator "and" at position 6 is missing its right' in message
    assert 'unknown term "tools-ppc64le"' in message


def test_preprocess_fails_too_when_nothing_validated(tmp_path):
    specfile = recipe(tmp_path, requires_if="ppc64le")

    with pytest.raises(MalformedSpecfile) as info:
        specfile.preprocess(
            true_terms=["target-build", "tools-x86_64", "aarch64", "musl"]
        )

    assert 'unknown term "ppc64le" at position 1' in str(info.value)


def test_preprocess_applies_the_conditions(tmp_path):
    on_ppc64le = recipe(tmp_path, requires_if=PPC64LE, package_if=PPC64LE)
    on_ppc64le.preprocess(
        true_terms=["target-build", "tools-x86_64", "powerpc64le", "musl"]
    )

    assert names(on_ppc64le, "/control/source/requires/package") == ["b", "c"]
    assert names(on_ppc64le, "/control/package/requires/package") == ["d"]

    on_aarch64 = recipe(tmp_path, requires_if=PPC64LE, package_if=PPC64LE)
    on_aarch64.preprocess(
        true_terms=["target-build", "tools-x86_64", "aarch64", "musl"]
    )

    assert names(on_aarch64, "/control/source/requires/package") == ["c"]
    assert names(on_aarch64, "/control/package/requires/package") == []


def test_a_machine_given_on_the_command_line_is_a_term(tmp_path):
    # --arch and --tools-arch take any name. What is true is known.
    specfile = recipe(tmp_path, requires_if="new-machine")
    specfile.preprocess(
        true_terms=["target-build", "tools-new-machine", "new-machine", "musl"]
    )

    assert names(specfile, "/control/source/requires/package") == ["b", "c"]


def build_requirements(tmp_path, **kwargs):
    recipe(tmp_path, requires_if="target-build and build-box")
    control = PackageControl(
        os.path.join(str(tmp_path), "package.xml"), build_for="target",
        arch="aarch64", tools_arch="x86_64", libc_name="musl", **kwargs
    )
    return str(control.src_pkg.build_dependencies())


def test_build_box_is_true_inside_a_target(tmp_path):
    # A recipe can install the packages for the tools folder there, and
    # has to do without them everywhere else.
    assert build_requirements(tmp_path, build_box=True) == "b, c"
    assert build_requirements(tmp_path, build_box=False) == "c"


def test_build_box_is_found_from_etc_target(tmp_path, monkeypatch):
    monkeypatch.setattr(Platform, "is_build_box_target",
        staticmethod(lambda: True))
    assert build_requirements(tmp_path) == "b, c"

    monkeypatch.setattr(Platform, "is_build_box_target",
        staticmethod(lambda: False))
    assert build_requirements(tmp_path) == "c"


# A target build is the same whichever machine built it: the tools only
# make it faster. A condition that looks at the machine of the tools in
# a target build would make the builder decide what comes out, so it is
# turned down, on every machine and for every kind of build.

@pytest.mark.parametrize("condition", [
    "tools-x86_64",
    "target-build and tools-x86_64",
    "target-build and !tools-aarch64",
    "(tools-build or target-build) and tools-s390x",
    "tools-x86_64 or tools-aarch64",
    "!tools-build and tools-riscv64 and musl",
    "tools-x86_64 and build-box",
])
def test_a_target_build_must_not_depend_on_the_tools_machine(tmp_path,
        condition):
    for where in ("source_if", "requires_if", "package_if"):
        specfile = recipe(tmp_path, **{where: condition})

        with pytest.raises(MalformedSpecfile) as info:
            specfile.validate()

        assert "a target build must not depend on the machine of the " \
            "tools" in str(info.value)


@pytest.mark.parametrize("condition", [
    "tools-build and tools-x86_64",
    "cross-tools-build and tools-aarch64 and riscv64",
    "(target-build and x86_64) or (tools-build and tools-x86_64)",
    "(target-build and (x86_64 or powerpc64le)) or "
        "(tools-build and (tools-x86_64 or tools-powerpc64le))",
    "!target-build and !tools-s390x",
    "target-build or tools-x86_64",
    "target-build and (tools-x86_64 or !tools-x86_64)",
    PPC64LE,
])
def test_the_tools_machine_may_decide_any_other_build(tmp_path, condition):
    specfile = recipe(
        tmp_path, source_if=condition, requires_if=condition,
        package_if=condition
    )

    assert specfile.validate() is specfile


def test_the_error_names_the_term_and_where_it_is(tmp_path):
    specfile = recipe(
        tmp_path, package_if="target-build and !tools-aarch64 and musl"
    )

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert str(info.value) == (
        "condition errors:\n"
        "* package/@if on line 5 of package 'a-dev': "
        "'target-build and !tools-aarch64 and musl': "
        "a target build must not depend on the machine of the tools, "
        'which "tools-aarch64" makes it do.'
    )


def test_a_misspelt_term_is_reported_once(tmp_path):
    specfile = recipe(tmp_path, requires_if="tools-x86_64 and mussl")

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert str(info.value).count("\n* ") == 1
    assert 'unknown term "mussl"' in str(info.value)


# A condition inside another one only counts where the other one holds.
# In a recipe that is never built for a target, or in a part of it that
# no target build gets to, the machine of the tools may decide.

NESTED = """\
<?xml version="1.0" encoding="utf-8"?>
<control>
    <source name="a" repo="core" architecture-independent="false"
            if="{source_if}">
        <description><summary>A</summary><p>A.</p></description>
        <patches>
            <patchset if="{patchset_if}">
                <file src="a.patch" if="{patch_if}"/>
            </patchset>
        </patches>
        <rules/>
    </source>
    <package name="a-bin" section="utils" if="{binary_if}">
        <description><summary>A</summary><p>A.</p></description>
        <requires>
            <package name="b" if="{depends_if}"/>
        </requires>
        <contents>
            <file src="/usr/bin/a" if="{file_if}"/>
        </contents>
    </package>
    <changelog>
        <release version="1.0" revision="1" maintainer="M" email="m@a.org"
                date="2026-12-07 12:00:00+03:00">
            <changeset><li>A</li></changeset>
        </release>
    </changelog>
</control>
"""


def nested(tmp_path, **conditions):
    for part in ("source", "patchset", "patch", "binary", "depends", "file"):
        conditions.setdefault(part + "_if", "true")

    (tmp_path / "package.xml").write_text(NESTED.format(**conditions))
    return Specfile(os.path.join(str(tmp_path), "package.xml"))


@pytest.mark.parametrize("conditions", [
    # The source decides for everything in the recipe, also for what is
    # not inside its element.
    dict(source_if="tools-build", patchset_if="tools-x86_64"),
    dict(source_if="tools-build", patch_if="tools-x86_64"),
    dict(source_if="tools-build", binary_if="tools-x86_64"),
    dict(source_if="tools-build", depends_if="tools-x86_64"),
    dict(source_if="tools-build", file_if="!tools-aarch64"),
    dict(source_if="tools-build or cross-tools-build",
        file_if="tools-s390x"),
    # A patch set decides for its patches.
    dict(patchset_if="tools-build", patch_if="tools-x86_64"),
    dict(patchset_if="!target-build", patch_if="tools-x86_64 and musl"),
    # A binary package decides for what it needs and for its contents.
    dict(binary_if="tools-build", depends_if="tools-x86_64"),
    dict(binary_if="tools-build", file_if="tools-x86_64"),
    # All of them together.
    dict(source_if="tools-build or target-build", binary_if="!target-build",
        file_if="tools-x86_64"),
])
def test_a_condition_counts_where_those_around_it_hold(tmp_path, conditions):
    specfile = nested(tmp_path, **conditions)

    assert specfile.validate() is specfile


@pytest.mark.parametrize("conditions, element", [
    # The condition around it lets a target build through.
    (dict(source_if="tools-build or target-build",
        depends_if="tools-x86_64"), "package"),
    (dict(patchset_if="musl", patch_if="tools-x86_64"), "file"),
    (dict(binary_if="target-build", file_if="tools-x86_64"), "file"),
    # A patch set has no say over a binary package, nor the other way.
    (dict(patchset_if="tools-build", file_if="tools-x86_64"), "file"),
    (dict(binary_if="tools-build", patch_if="tools-x86_64"), "file"),
])
def test_a_condition_a_target_build_gets_to_is_refused(tmp_path, conditions,
        element):
    specfile = nested(tmp_path, **conditions)

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    message = str(info.value)

    assert message.count("\n* ") == 1
    assert "* %s/@if on line " % element in message
    assert ": 'tools-x86_64': a target build must not depend" in message


def test_the_condition_around_it_is_reported_and_not_the_one_inside(tmp_path):
    specfile = nested(
        tmp_path, binary_if="tools-x86_64", depends_if="musl",
        file_if="x86_64"
    )

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert str(info.value).count("\n* ") == 1
    assert "* package/@if on line 13 of package 'a-bin': 'tools-x86_64': " \
        in str(info.value)


def test_a_broken_condition_around_it_is_reported_once(tmp_path):
    specfile = nested(
        tmp_path, binary_if="tools-build and", file_if="tools-x86_64"
    )

    with pytest.raises(MalformedSpecfile) as info:
        specfile.validate()

    assert str(info.value).count("\n* ") == 1
    assert 'operator "and" at position 13 is missing its right' \
        in str(info.value)
