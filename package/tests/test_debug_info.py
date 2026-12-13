# -*- encoding: utf-8 -*-
#
# The debug information of programs and shared libraries goes into a file
# of its own below /usr/lib/debug. Its debug sections are compressed only
# if aeltra-pack is given --compress-debug-sections.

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

    def __init__(self, basedir, *files, compress_debug_sections=None):
        self.basedir  = str(basedir)
        self.contents = {}

        self.compress_debug_sections = compress_debug_sections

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


def compression(path, name):
    # The line after the name of the section, then "[flags]: COMPRESSED"
    # and "ZLIB, size, alignment" if it is compressed.
    lines = run("readelf", "-tW", str(path)).splitlines()
    for i, line in enumerate(lines):
        if line.split()[-1:] == [name] and "]" in line:
            if "COMPRESSED" in lines[i + 2]:
                return lines[i + 3].split(",")[0].strip()
            return None
    raise AssertionError("no section " + name)


def program(root, *ldflags):
    # Enough debug information that compressing it saves space, objcopy
    # does not compress a section otherwise.
    source = "".join(
        "struct s{0} {{ int a; long b; char c[8]; }};\n"
        "int f{0}(struct s{0} *p) {{ return p->a + (int) p->b; }}\n"
        .format(i) for i in range(50)
    )

    (root / "usr/bin").mkdir(parents=True)
    (root / "m.c").write_text(source + "int main() { return 0; }\n")
    run("cc", "-g", "m.c", *ldflags, "-o", "usr/bin/m", cwd=root)
    assert compression(root / "usr/bin/m", ".debug_info") is None
    return "/usr/bin/m"


@pytest.mark.parametrize("compress, expected", [
    (None,   None  ),
    ("zlib", "ZLIB"),
    ("zstd", "ZSTD"),
])
def test_debug_file_with_build_id(tmp_path, compress, expected):
    src     = program(tmp_path, "-Wl,--build-id")
    package = Package(tmp_path, src, compress_debug_sections=compress)
    BinaryPackage.strip_debug_symbols_and_unarm_rpath(package)

    dbg_info = package.contents[src].dbg_info
    assert dbg_info.startswith("/usr/lib/debug/.build-id/")
    assert compression(tmp_path / dbg_info.lstrip("/"),
                       ".debug_info") == expected
    assert section_flags(tmp_path / "usr/bin/m", ".debug_info") is None
    run(str(tmp_path / "usr/bin/m"))


@pytest.mark.parametrize("compress, expected", [
    (None,   None  ),
    ("zlib", "ZLIB"),
])
def test_debug_file_without_build_id(tmp_path, monkeypatch, compress,
                                     expected):
    # The debug file is made in the current directory and moved.
    monkeypatch.chdir(tmp_path)
    src     = program(tmp_path, "-Wl,--build-id=none")
    package = Package(tmp_path, src, compress_debug_sections=compress)
    BinaryPackage.strip_debug_symbols_and_unarm_rpath(package)

    dbg_info = package.contents[src].dbg_info
    assert dbg_info == "/usr/lib/debug/usr/bin/m.debug"
    assert compression(tmp_path / dbg_info.lstrip("/"),
                       ".debug_info") == expected
    assert section_flags(tmp_path / "usr/bin/m", ".gnu_debuglink") == ""
    run(str(tmp_path / "usr/bin/m"))
