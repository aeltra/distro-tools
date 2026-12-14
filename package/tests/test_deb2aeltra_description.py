# -*- encoding: utf-8 -*-
#
# A control file can keep the description in its source paragraph and
# refer to it from the binary packages with ${source:Synopsis} and
# ${source:Extended-Description}. deb2aeltra copied the references into
# the recipe as they were, now it fills them in.

import os

from aeltra.package.aeltrapack.debianpackagemetadata import (
    DebianPackageMetaData, DebianPackageVersion
)
from aeltra.package.deb2aeltra.debiansource import DebianSource

CONTROL = """\
Source: libfoo
Section: libs
Description: library for foo
 libfoo does foo
 and bar.

Package: libfoo1
Architecture: any
Description: ${source:Synopsis}
 ${source:Extended-Description}

Package: libfoo-dev
Architecture: any
Section: libdevel
Description: ${source:Synopsis} - development files
 ${source:Extended-Description}
 .
 This package contains the headers.

Package: foo-tools
Architecture: any
Description: tools for foo
 Programs that use libfoo.
"""


class FakeCache:

    def __init__(self, names):
        self.binary = {
            name: {"1.0-1": DebianPackageMetaData("Package: " + name)}
                for name in names
        }
    #end function

#end class


def make_source(tmp_path):
    source = DebianSource.__new__(DebianSource)
    source.name     = "libfoo"
    source.version  = DebianPackageVersion("1.0-1")
    source.release  = "forky"
    source.arch     = "amd64"
    source.work_dir = str(tmp_path)
    source.packages = []
    source._cache   = FakeCache(["libfoo1", "libfoo-dev", "foo-tools"])
    return source
#end function


def parse(tmp_path):
    control = os.path.join(str(tmp_path), "control")
    with open(control, "w", encoding="utf-8") as f:
        f.write(CONTROL)

    source = make_source(tmp_path)
    source.parse_control_file(control)

    return {
        pkg.name: pkg.metadata.to_aeltra() for pkg in source.packages
    }
#end function


def test_synopsis_and_extended_description_are_filled_in(tmp_path):
    meta = parse(tmp_path)

    assert meta["libfoo1"]["Summary"] == "library for foo"
    assert meta["libfoo1"]["Description"].split() == \
        "libfoo does foo and bar.".split()
#end function


def test_own_text_around_the_references_is_kept(tmp_path):
    meta = parse(tmp_path)
    desc = meta["libfoo-dev"]["Description"]

    assert meta["libfoo-dev"]["Summary"] == \
        "library for foo - development files"
    assert "libfoo does foo" in desc
    assert "This package contains the headers." in desc
    assert desc.index("libfoo does foo") < desc.index("This package")
#end function


def test_no_reference_is_left(tmp_path):
    for fields in parse(tmp_path).values():
        assert "${source:" not in fields["Summary"]
        assert "${source:" not in fields["Description"]
#end function


def test_description_without_references_is_unchanged(tmp_path):
    meta = parse(tmp_path)

    assert meta["foo-tools"]["Summary"] == "tools for foo"
    assert "Programs that use libfoo." in meta["foo-tools"]["Description"]
#end function
