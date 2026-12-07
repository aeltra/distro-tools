# -*- encoding: utf-8 -*-
#
# The list of machines is what a condition of a recipe may name. Each of
# them has a triplet.

import pytest

from aeltra.error import AeltraError
from aeltra.miscellaneous.platform import Platform


@pytest.mark.parametrize("machine", Platform.MACHINES)
@pytest.mark.parametrize("libc, vendor", [("musl", "musl"), ("glibc", "gnu")])
def test_every_machine_has_a_triplet(machine, libc, vendor):
    assert Platform.target_for_machine(machine, libc) == \
        "{}-linux-{}".format(machine, vendor)


def test_a_machine_that_is_not_listed_has_none():
    with pytest.raises(AeltraError):
        Platform.target_for_machine("sparc64", "musl")
