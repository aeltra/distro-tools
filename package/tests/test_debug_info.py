# -*- encoding: utf-8 -*-
#
# The debug information of programs and shared libraries goes into a file
# of its own below /usr/lib/debug, with the debug sections compressed.

import re
import shutil
import subprocess

import pytest

from aeltra.package.aeltrapack.binarypackage import BinaryPackage
from aeltra.package.aeltrapack.filestats import FileStats

pytestmark = pytest.mark.skipif(
    not (shutil.which("cc") and shutil.which("objcopy") and
         shutil.which("readelf") and shutil.which("chrpath")),
    reason="no compiler"
)


class Package:
    """What strip_debug_symbols_and_unarm_rpath() uses of a package."""

    run_program = staticmethod(BinaryPackage.run_program)

    host_type      = "none"
    install_prefix = "/usr"

    def __init__(self, basedir, *files):
        self.basedir  = str(basedir)
        self.contents = {}

        for src in files:
            self.contents[src] = BinaryPackage.EntryAttributes({
                "stats": FileStats.detect_from_filename(str(basedir) + src)
            })


def run(*cmd, cwd=None):
    return subprocess.run(
        cmd, cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def section_flags(path, name):
    # [Nr] Name Type Address Off Size ES Flg Lk Inf Al
    for line in run("readelf", "-SW", str(path)).splitlines():
        m = re.search(r"\]\s+(\S+)\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+([A-Z]*)\s",
                      line)
        if m and m.group(1) == name:
            return m.group(2)
    return None


def program(root, *ldflags):
    (root / "usr/bin").mkdir(parents=True)
    (root / "m.c").write_text("int main() { return 0; }\n")
    run("cc", "-g", "m.c", *ldflags, "-o", "usr/bin/m", cwd=root)
    assert section_flags(root / "usr/bin/m", ".debug_info") == ""
    return "/usr/bin/m"


def test_debug_file_has_compressed_sections(tmp_path):
    src     = program(tmp_path, "-Wl,--build-id")
    package = Package(tmp_path, src)
    BinaryPackage.strip_debug_symbols_and_unarm_rpath(package)

    dbg_info = package.contents[src].dbg_info
    assert dbg_info.startswith("/usr/lib/debug/.build-id/")
    assert "C" in section_flags(tmp_path / dbg_info.lstrip("/"),
                                ".debug_info")
    assert section_flags(tmp_path / "usr/bin/m", ".debug_info") is None
    run(str(tmp_path / "usr/bin/m"))


def test_without_build_id(tmp_path, monkeypatch):
    # The debug file is made in the current directory and moved.
    monkeypatch.chdir(tmp_path)
    src     = program(tmp_path, "-Wl,--build-id=none")
    package = Package(tmp_path, src)
    BinaryPackage.strip_debug_symbols_and_unarm_rpath(package)

    dbg_info = package.contents[src].dbg_info
    assert dbg_info == "/usr/lib/debug/usr/bin/m.debug"
    assert "C" in section_flags(tmp_path / dbg_info.lstrip("/"),
                                ".debug_info")
    assert section_flags(tmp_path / "usr/bin/m", ".gnu_debuglink") == ""
    run(str(tmp_path / "usr/bin/m"))
