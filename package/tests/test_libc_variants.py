# -*- encoding: utf-8 -*-
#
# In a build-box target the C library is a variant with the exec redirect
# (musl-libc-bbox). A package built there depends on the clean package
# (musl-libc), which the variant provides with the same version.

import shutil
import subprocess

import pytest

from aeltra.package.aeltrapack.basepackage import BasePackage
from aeltra.package.aeltrapack.binarypackage import BinaryPackage
from aeltra.package.aeltrapack.filestats import FileStats
from aeltra.package.aeltrapack.shlibcache import ShlibCache

from aeltra.miscellaneous.packagemanager import PackageManager


class Manager:
    """The package manager of a build-box target."""

    def which_package_provides(self, path):
        return "musl-libc-bbox" if path == "/usr/lib/libc.so" else None

    def installed_version_of_package(self, name):
        return "1.2.6-3" if name == "musl-libc-bbox" else None


class Cache:

    def __init__(self, *shared_objs):
        self.shared_objs = list(shared_objs)

    def get(self, lib_name, default=None, fallback=None):
        return self.shared_objs


class Package:
    """What _find_and_register_dependency() uses of a package."""

    version = "1.0-1"

    def __init__(self, name):
        self.name      = name
        self.relations = {}

    def requires(self):
        if "requires" not in self.relations:
            return ""
        return str(self.relations["requires"])


def libc_in_target(monkeypatch):
    monkeypatch.setattr(PackageManager, "instance", classmethod(
        lambda klass: Manager()
    ))
    return ShlibCache.SharedObject("/usr/lib/libc.so")


def register(package, shared_obj):
    BinaryPackage._find_and_register_dependency(
        package, "libc.so", Cache(shared_obj), []
    )


def test_installed_variant_is_named_as_clean_package(monkeypatch):
    shared_obj = libc_in_target(monkeypatch)
    assert shared_obj.package_owner() == "musl-libc-bbox"
    assert shared_obj.package_name_and_version() == ("musl-libc", "1.2.6-3")


def test_dependency_names_clean_package(monkeypatch):
    package = Package("libfoo1")
    register(package, libc_in_target(monkeypatch))

    assert package.requires() == "musl-libc (>= 1.2.6-3)"


def test_variant_does_not_depend_on_clean_package(monkeypatch):
    for name in ["musl-libc", "musl-libc-bbox"]:
        package = Package(name)
        register(package, libc_in_target(monkeypatch))
        assert package.requires() == ""


@pytest.mark.skipif(not shutil.which("cc"), reason="no compiler")
def test_variant_built_alongside_is_named_as_clean_package(tmp_path):
    # The libraries of the packages of the same source that are being built
    # are put in front of those installed.
    (tmp_path / "usr/lib").mkdir(parents=True)
    (tmp_path / "c.c").write_text("int f(void) { return 0; }\n")
    subprocess.run(["cc", "-shared", "-fPIC", "c.c", "-o", "usr/lib/libc.so"],
                   cwd=tmp_path, check=True)

    variant = BasePackage.__new__(BasePackage)
    variant.name     = "libc6-bbox"
    variant.version  = "2.42-1"
    variant.basedir  = str(tmp_path)
    variant.contents = {
        "/usr/lib/libc.so": BinaryPackage.EntryAttributes({
            "stats": FileStats.detect_from_filename(
                str(tmp_path / "usr/lib/libc.so")
            )
        })
    }

    shlib_cache = ShlibCache.__new__(ShlibCache)
    shlib_cache.map = {}
    shlib_cache.overlay_package(variant)

    shared_obj = shlib_cache.map["libc.so"][0]
    assert shared_obj.package_owner() == "libc6-bbox"
    assert shared_obj.package_name_and_version() == ("libc6", "2.42-1")


def test_other_packages_keep_their_names():
    for name in ["musl-libc", "libc6", "tools-musl-libc", "libfoo1"]:
        assert ShlibCache.clean_package_name(name) == name


def test_linker_script_of_variant_built_alongside():
    variant = BasePackage.__new__(BasePackage)
    variant.name     = "musl-libc-bbox"
    variant.contents = {"libc.so": None}
    package = Package("musl-libc-dev")

    BinaryPackage._find_and_register_dependency(
        package, "libc.so", Cache(), [variant]
    )
    assert package.requires() == "musl-libc (>= 1.0-1)"
