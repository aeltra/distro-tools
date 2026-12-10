# -*- encoding: utf-8 -*-

import os

import pytest

from aeltra.miscellaneous.userinfo import UserInfo


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home" / "user"
    home.mkdir(parents=True)

    monkeypatch.setattr(UserInfo, "homedir", staticmethod(lambda: str(home)))
    monkeypatch.setattr(UserInfo, "TARGET_MARKER",
        str(tmp_path / "etc" / "target"))
    monkeypatch.setattr(os, "getuid", lambda: 1000)
    return home


def make_target(home):
    marker = home.parent.parent / "etc" / "target"
    marker.parent.mkdir()
    marker.write_text("TARGET_ID=test\n")


def test_outside_a_target_the_cache_is_in_the_home(home):
    (home / "RealHome" / ".aeltra").mkdir(parents=True)
    assert UserInfo.cache_dir() == str(home / ".aeltra" / "cache")


def test_inside_a_target_the_cache_is_in_the_home_of_the_host(home):
    make_target(home)
    (home / "RealHome" / ".aeltra").mkdir(parents=True)
    assert UserInfo.cache_dir() == \
        str(home / "RealHome" / ".aeltra" / "cache")


def test_inside_a_target_without_the_home_of_the_host_mounted(home):
    make_target(home)
    (home / "RealHome").mkdir()
    assert UserInfo.cache_dir() == str(home / ".aeltra" / "cache")


def test_root_inside_a_target_keeps_its_own_cache(home, monkeypatch):
    make_target(home)
    (home / "RealHome" / ".aeltra").mkdir(parents=True)
    monkeypatch.setattr(os, "getuid", lambda: 0)
    assert UserInfo.cache_dir() == str(home / ".aeltra" / "cache")


def test_no_cache_without_a_home(home, monkeypatch):
    make_target(home)
    monkeypatch.setattr(UserInfo, "homedir", staticmethod(lambda: None))
    assert UserInfo.cache_dir() is None
