# AGENTS.md

This file provides guidance to coding agents when working with code in
this repository.

## Project Overview

The Python tools that build and assemble Aeltra OS, packaged for Debian
as `aeltra-distro-tools`:

* `aeltra-pack` builds binary packages from the recipes in
  `../aeltra-ports`, `deb2aeltra` imports Debian source packages into
  recipes.
* `aeltra-repo-index` writes the indexes of a package repository.
* `aeltra-distro-info` reads the list of releases and mirrors.
* `aeltra-image` makes system roots and images from spec files,
  including the `build-essential` spec that build-box uses.

How packages report their licences and copyright is being redone, and
the build side of it is work on `aeltra-pack`. The plan is
`../design-docs/PACKAGE-LICENSES.md`, with `SBOMs.md` next to it. Its
"Order of work" says what is done and what comes next. Read it before
working on anything that has to do with `copyright.xml`, the field
`License`, debug information or SBOMs.

## Layout

Each folder at the top is a Python project of its own, with `bin`,
`lib`, `tests`, `setup.py`, `pyproject.toml` and `tox.ini`, and becomes
one Debian package (`python3-aeltra-<project>`). All of them share the
`aeltra` namespace:

* `misc` (`aeltra.miscellaneous`): what the others share: user
  folders, downloads, platform and compiler flags, logging.
* `ffi-libarchive` (`aeltra.ffi`): bindings to libarchive.
* `distro-info` (`aeltra.distro`): `aeltra-distro-info`.
* `package` (`aeltra.package`): `aeltra-pack` and `deb2aeltra`. The
  relaxng schema of the recipes is in
  `package/lib/aeltra/package/aeltrapack/relaxng`, the shell helpers
  for recipes (`bh_*`) in `.../aeltrapack/helpers`.
* `repository` (`aeltra.repository`): `aeltra-repo-index`.
* `image-gen` (`aeltra.osimage`): `aeltra-image` and the spec files
  per release in `.../osimage/customize/<release>`.
* `debian`: the packaging. The version of all projects comes from the
  first line of `debian/changelog` (`AELTRA_DISTRO_TOOLS_VERSION` in
  `debian/rules`).

`. ./environment.sh` in the top folder puts the programs and the source
tree on `PATH` and `PYTHONPATH`, to run them without installing.

## Tests and lint

* Tests: `cd <project> && python3 -m pytest`. The tests import the
  source tree, not an installed package. `repository` has no tests.
* Lint, as in the `lint` environment of `tox.ini`:

      flake8 --ignore=E302,E265,E128,E221,E226,E127,W504,E131,E126,E266,E241,E251,E122,E202 bin lib tests

  run in the folder of the project, without the folders it does not
  have (`misc` has no `bin`). A flake8 is in
  `package/.tox/lint/bin/flake8` once tox has run there.
* A change comes with a test where the project has tests.

## Conventions

* Keep to the style of the code around a change: four spaces, `=`
  aligned in blocks of assignments, and a closing comment after every
  block, `#end function`, `#end if`, `#end for`, `#end while`,
  `#end try`, `#end with`, `#end class`.
* Comments and docstrings say why, in plain sentences. Name a thing by
  what it is, not by the brand of whoever makes it, and do not give a
  tool of Debian as the reason for what the code does.
* Files are replaced atomically (`.new` and `os.replace`) with the mode
  of the old file kept (`shutil.copymode`); check `git diff --summary`
  for mode changes before a commit.
* Inside a build-box target, the home of the host is at
  `<home>/RealHome`. What belongs to the user rather than to the target
  (the cache, `auth.conf`) is looked up there, as aept and build-box do.
* `auth.conf` holds credentials. An agent never reads, prints or copies
  the one of the maintainer (`~/.aeltra/auth.conf`), tests write their
  own.

## Commits and releases

* The subject names the project: `package: <what>`, `misc: <what>`,
  short, a blank line, then a body wrapped at 72 columns that says why.
* **No self-attribution.** Agents do not add `Co-Authored-By`,
  "Generated with" or any other line that names a model, an assistant or
  its provider, in commit messages, changelogs, comments or anywhere
  else. The project does not endorse specific models or providers.
* A release is one commit, `Update debian/changelog, version X.Y.Z`,
  that adds the entry `aeltra-distro-tools (X.Y.Z-1) unstable;
  urgency=medium`. Each change is a bullet that starts with the
  project (`* package: ...`) and says what changed and why. The date
  is the real one (`date -R`), name and email from `git config`.
* Tags are lightweight and plain (`1.20.4`, no `v`), on the release
  commit. An agent asked to prepare a release makes the commit and the
  tag locally. Agents commit only when asked and never push: the
  maintainer pushes the branch and the tag.

## Related repositories (next to this one)

* `../aeltra-ports`: the recipes that `aeltra-pack` builds, among them
  the one for distro-tools itself (`core/d/distro-tools`).
* `../aept`: the package manager.
* `../build-system`: the build server and the package watcher. Both
  decide by the condition of a source which builds it gets, with the
  terms that `aeltra-pack` sets (`packagecontrol.py`), and the server
  has the condition language a second time in C++. A change to the
  terms or to the language (`filterparser.py`, `specfile.py`) has to be
  made there as well, see "Condition Terms" in its `AGENTS.md`.
* `../build-box`: build chroots; uses `aeltra.miscellaneous` and the
  `build-essential` spec of `aeltra-image`.
* `../aeltra-bootstrap`: builds the distribution from scratch with these
  tools.
* `../license-scanner`: `aeltra-license-scan`, which writes the
  `copyright.xml` that `aeltra-pack` reads.
* `../design-docs`: the design documents, among them the plan for
  licences and copyright and the one for SBOMs.
