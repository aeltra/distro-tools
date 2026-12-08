# -*- encoding: utf-8 -*-
#
# A package with a script that runs with /bin/sh requires the package that
# provides the shell. Without the dependency, it can be configured before
# the shell when a system is installed, and its script cannot run.

from lxml import etree

from aeltra.package.aeltrapack.binarypackage import BinaryPackage

PACKAGE = """\
<package name="a" version="1.0" revision="1" maintainer="M" email="m@a"
        section="admin" architecture="{arch}" source="a">
    <description><summary>A</summary><p>A.</p></description>
    {relations}
    <contents/>
    <maintainer-scripts>{scripts}</maintainer-scripts>
</package>
"""

TRIGGER = """\
<trigger>
    <interest path="/usr/share/a"/>
    <script{interpreter}>true</script>
</trigger>
"""


def requires(scripts, relations="", build_for="target"):
    arch = "tools" if build_for == "tools" else "aarch64"
    node = etree.fromstring(PACKAGE.format(
        arch=arch, relations=relations, scripts=scripts
    ))
    spec = BinaryPackage(node, build_for=build_for).relations.get("requires")
    return str(spec) if spec is not None else ""


def test_a_script_for_sh_requires_the_shell():
    assert requires("<postinst>true</postinst>") == "posix-shell"


def test_each_kind_of_script_counts():
    for tag in ["preinst", "postinst", "prerm", "postrm"]:
        assert requires("<%s>true</%s>" % (tag, tag)) == "posix-shell"


def test_a_trigger_for_sh_requires_the_shell():
    assert requires(TRIGGER.format(interpreter="")) == "posix-shell"


def test_the_shell_is_named_once():
    scripts = "<postinst>true</postinst><prerm>true</prerm>" + \
        TRIGGER.format(interpreter="")
    assert requires(scripts) == "posix-shell"


def test_scripts_for_busybox_do_not():
    scripts = '<postinst interpreter="busybox">true</postinst>' + \
        TRIGGER.format(interpreter=' interpreter="busybox"')
    assert requires(scripts) == ""


def test_one_script_for_sh_is_enough():
    scripts = '<postinst interpreter="busybox">true</postinst>' + \
        "<prerm>true</prerm>"
    assert requires(scripts) == "posix-shell"


def test_no_scripts_no_shell():
    assert requires("") == ""


def test_other_requirements_stay():
    relations = '<requires><package name="usign"/></requires>'
    assert requires("<postinst>true</postinst>", relations) == \
        "usign, posix-shell"


def test_the_tools_folder_uses_the_same_shell():
    relations = '<requires><package name="usign"/></requires>'
    assert requires("<postinst>true</postinst>", relations, "tools") == \
        "tools-usign, posix-shell"


def test_the_provider_does_not_require_itself():
    relations = '<provides><package name="posix-shell"/></provides>'
    assert requires("<postinst>true</postinst>", relations) == ""
