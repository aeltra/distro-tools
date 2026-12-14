# -*- encoding: utf-8 -*-
#
# The C library of a system is the one that its libc.name file names. The
# packages that are installed do not say it: a second C library may be
# there next to the one of the system.

import os

import pytest

from aeltra.miscellaneous.platform import Platform


@pytest.mark.parametrize("name", ["musl", "glibc"])
def test_the_file_names_the_c_library(tmp_path, monkeypatch, name):
    libc_name = tmp_path / "libc.name"
    libc_name.write_text(name + "\n")
    monkeypatch.setattr(Platform, "LIBC_NAME_FILE", str(libc_name))

    assert Platform.libc_name() == name


def test_without_the_file_it_is_glibc(tmp_path, monkeypatch):
    monkeypatch.setattr(Platform, "LIBC_NAME_FILE",
        str(tmp_path / "libc.name"))

    assert Platform.libc_name() == "glibc"


def test_no_other_file_says_it(tmp_path, monkeypatch):
    # Every file but libc.name is there, as the control file of an
    # installed musl-libc would be.
    libc_name = str(tmp_path / "libc.name")
    monkeypatch.setattr(Platform, "LIBC_NAME_FILE", libc_name)
    monkeypatch.setattr(os.path, "exists", lambda path: path != libc_name)

    assert Platform.libc_name() == "glibc"
