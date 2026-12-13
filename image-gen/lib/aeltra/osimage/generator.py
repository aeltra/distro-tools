# -*- encoding: utf-8 -*-
#
# The MIT License (MIT)
#
# Copyright (c) 2021 Tobias Koch <tobias.koch@gmail.com>
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.
#

import collections
import json
import logging
import os
import re
import shutil
import textwrap

from aeltra.distro.config.distroinfo import DistroInfo, Source
from aeltra.error import AeltraError
from aeltra.miscellaneous.platform import Platform
from aeltra.osimage.specfile import SpecfileParser
from aeltra.osimage.subprocess import Subprocess
from aeltra.osimage.util import ImageGeneratorUtils

LOGGER = logging.getLogger(__name__)

class ImageGenerator:

    AEPT_CONFIG_TEMPLATE = textwrap.dedent(
        """\
        {sources}

        {archs}

        {opt_check_sig}
        """
    )

    # Every spec is applied with these; its preamble adds more.
    DEFAULT_REPOSITORY = "core"
    DEFAULT_POCKET     = "main"

    # The sources each spec was applied with, one JSON object per line, so
    # that the finished image gets every source something came from.
    SOURCES_LEDGER = "/var/lib/image-gen/sources"

    DIRS_TO_CREATE = [
        (0o0755, "/dev"),
        (0o0755, "/etc"),
        (0o0755, "/etc/aept"),
        (0o0755, "/etc/aept/usign"),
        (0o0755, "/etc/aept/usign/trustdb"),
        (0o0755, "/proc"),
        (0o0755, "/run"),
        (0o0755, "/sys"),
        (0o1777, "/tmp"),
        (0o0755, "/usr"),
        (0o0755, "/usr/bin"),
        (0o0755, "/var"),
    ]

    DIRS_TO_CLEAN = [
        "/tmp",
        "/var/tmp",
    ]

    ETC_PASSWD = textwrap.dedent(
        """\
        root:x:0:0:root:/root:/bin/sh
        daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
        bin:x:2:2:bin:/bin:/usr/sbin/nologin
        sys:x:3:3:sys:/dev:/usr/sbin/nologin
        sync:x:4:65534:sync:/bin:/bin/sync
        games:x:5:60:games:/usr/games:/usr/sbin/nologin
        man:x:6:12:man:/var/cache/man:/usr/sbin/nologin
        lp:x:7:7:lp:/var/spool/lpd:/usr/sbin/nologin
        mail:x:8:8:mail:/var/mail:/usr/sbin/nologin
        news:x:9:9:news:/var/spool/news:/usr/sbin/nologin
        uucp:x:10:10:uucp:/var/spool/uucp:/usr/sbin/nologin
        proxy:x:13:13:proxy:/bin:/usr/sbin/nologin
        www-data:x:33:33:www-data:/var/www:/usr/sbin/nologin
        backup:x:34:34:backup:/var/backups:/usr/sbin/nologin
        list:x:38:38:Mailing List Manager:/var/list:/usr/sbin/nologin
        irc:x:39:39:ircd:/var/run/ircd:/usr/sbin/nologin
        nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin
        """
    )

    ETC_GROUP = textwrap.dedent(
        """\
        root:x:0:
        daemon:x:1:
        bin:x:2:
        sys:x:3:
        adm:x:4:
        tty:x:5:
        disk:x:6:
        lp:x:7:
        mail:x:8:
        news:x:9:
        uucp:x:10:
        man:x:12:
        proxy:x:13:
        kmem:x:15:
        dialout:x:20:
        fax:x:21:
        voice:x:22:
        cdrom:x:24:
        floppy:x:25:
        tape:x:26:
        sudo:x:27:
        audio:x:29:
        dip:x:30:
        www-data:x:33:
        backup:x:34:
        operator:x:37:
        list:x:38:
        irc:x:39:
        src:x:40:
        shadow:x:42:
        utmp:x:43:
        video:x:44:
        sasl:x:45:
        plugdev:x:46:
        staff:x:50:
        games:x:60:
        users:x:100:
        nogroup:x:65534:
        """
    )

    # What makes a root a build-box target for aept, aeltra-pack and the
    # uname wrapper. In such a root aept installs the variant of the C
    # library with the exec redirect.
    ETC_TARGET_TEMPLATE = textwrap.dedent(
        """\
        TARGET_ID={target_id}
        TARGET_MACHINE={machine}
        TARGET_TYPE={target_type}
        TOOLS_TYPE={tools_type}
        """
    )

    ETC_HOSTS = textwrap.dedent(
        """\
        127.0.0.1 localhost

        ::1     localhost ip6-localhost ip6-loopback
        ff02::1 ip6-allnodes
        ff02::2 ip6-allrouters
        """
    )

    class Error(AeltraError):
        pass

    def __init__(
        self,
        release,
        arch,
        libc="musl",
        verify=True,
        build_box_target=None,
        **kwargs
    ):
        self._release          = release
        self._arch             = arch
        self._libc             = libc
        self._verify           = verify
        self._build_box_target = build_box_target

        opt_check_sig = "option check_signature {}".format(
            1 if self._verify else 0
        )
        uname_m = Platform.uname("-m")

        tools_type = Platform.target_for_machine(uname_m, self._libc)
        if "tools" not in tools_type.split("-"):
            tools_type = tools_type.replace("-", "-tools-", 1)

        self.context = {
            "release":
                self._release,
            "libc":
                self._libc,
            "arch":
                self._arch,
            "host_arch":
                uname_m,
            "machine":
                self._arch,
            "target_type":
                Platform.target_for_machine(self._arch, self._libc),
            "tools_type":
                tools_type,
            "opt_check_sig":
                opt_check_sig,
        }
    #end function

    def prepare(self, sysroot):
        if not os.path.isdir(sysroot):
            raise ImageGenerator.Error("no such directory: {}".format(sysroot))

        LOGGER.info("preparing system root.")

        sysroot = os.path.realpath(sysroot)

        for mode, dirname in self.DIRS_TO_CREATE:
            full_path = sysroot + dirname
            os.makedirs(full_path, exist_ok=True)
            os.chmod(full_path, mode)
        #end for

        # Before the first package: aept decides by it which C library a
        # root gets, and a root cannot keep the other one.
        if self._build_box_target:
            with open(sysroot + "/etc/target", "w", encoding="utf-8") as f:
                f.write(
                    self.ETC_TARGET_TEMPLATE.format(
                        target_id=self._build_box_target, **self.context
                    )
                )
        #end if

        self._write_config_files(sysroot)
        self._write_aept_config(sysroot, self._lookup_sources())

        files_to_copy = [
            "/etc/hosts",
            "/etc/resolv.conf",
        ]

        for file_ in files_to_copy:
            shutil.copy2(file_, sysroot + file_)

        aept_cmd = ["aept", "-o", sysroot] \
            + self._aept_options(sysroot) + ["update"]
        Subprocess.run(sysroot, aept_cmd[0], aept_cmd)
    #end function

    def customize(self, sysroot, specfile):
        if not os.path.isdir(sysroot):
            raise ImageGenerator.Error("no such directory: {}".format(sysroot))
        if not os.path.isfile(specfile):
            raise ImageGenerator.Error("no such file: {}".format(specfile))

        LOGGER.info("================")
        LOGGER.info("loading specfile {}".format(specfile))
        LOGGER.info("================")

        sysroot = os.path.realpath(sysroot)

        with open(specfile, "r", encoding="utf-8") as f:
            repositories, pockets, parts = SpecfileParser.load(f)

        # The spec gets exactly the sources its preamble asks for, whatever
        # earlier specs used: it must not depend on them.
        sources = self._lookup_sources(repositories, pockets)
        self._use_sources(sysroot, sources)
        self._record_sources(sysroot, sources)

        env = self._prepare_environment(sysroot)
        aept_options = self._aept_options(sysroot)
        host_env = self._host_env(sysroot)

        for start_line, end_line, p in parts:
            what = re.sub(
                r"([a-z])([A-Z])", r"\1 \2",
                p.__class__.__name__
            ).lower()

            LOGGER.info(
                "applying {} from line {} to {}.".format(
                    what, start_line, end_line
                )
            )

            p.apply(
                sysroot, env=dict(env),
                aept_options=aept_options,
                host_env=host_env,
            )
        #end for
    #end function

    def finalize_aept_config(self, sysroot, repositories=None):
        """Write the aept.conf the finished image keeps: every source a
        spec was applied with, so that whatever was installed can be
        kept up to date, and the given repositories besides, with the
        pockets the image uses where they have them."""
        sysroot = os.path.realpath(sysroot)
        sources = self._recorded_sources(sysroot)

        if not sources:
            sources = self._lookup_sources()

        known   = [s.repository for s in sources]
        extra   = [r for r in repositories or [] if r not in known]
        pockets = [p for p in DistroInfo.POCKETS
                   if any(s.pocket == p for s in sources)]

        if extra:
            try:
                sources += DistroInfo().repository_sources(
                    release=self._release,
                    repositories=extra,
                    arch=self._arch,
                    libc=self._libc,
                    host_arch=self.context["host_arch"],
                    pockets=pockets,
                )
            except AeltraError as e:
                raise ImageGenerator.Error(str(e))
        #end if

        self._write_aept_config(sysroot, sources)
    #end function

    def cleanup(self, sysroot, repositories=None):
        if not os.path.isdir(sysroot):
            raise ImageGenerator.Error("no such directory: {}".format(sysroot))

        sysroot = os.path.realpath(sysroot)

        if os.path.exists(sysroot + "/usr/bin/aept"):
            aept_cmd = ["aept", "-o", sysroot] \
                + self._aept_options(sysroot) + ["clean"]
            Subprocess.run(sysroot, aept_cmd[0], aept_cmd, check=False)
        #end if

        self._write_config_files(sysroot)
        self.finalize_aept_config(sysroot, repositories)

        try:
            os.unlink(sysroot + "/etc/resolv.conf")
        except OSError:
            pass

        for directory in self.DIRS_TO_CLEAN:
            full_path = sysroot + directory

            stat = os.lstat(full_path)
            shutil.rmtree(full_path)

            os.makedirs(full_path)
            os.chown(full_path, stat.st_uid, stat.st_gid)
            os.chmod(full_path, stat.st_mode)
        #end for
    #end function

    def package(self, format_, sysroot, *args):
        script = ImageGeneratorUtils.find_package_script(
            format_, self._release, self._libc, self._arch
        )

        if not script:
            raise ImageGenerator.Error(
                'could not find a package script for format "{}"'
                .format(format_)
            )
        #end if

        env = self._prepare_environment(sysroot)

        args = list(args)
        args.insert(0, script)
        args.append(sysroot)

        os.execve(script, args, env)
    #end function

    # HELPERS

    def _aept_options(self, sysroot):
        return []

    def _host_env(self, sysroot):
        return {}

    def _prepare_environment(self, sysroot):
        env = {}

        entries_to_keep = {
            "BUILD_BOX_WRAPPER_A883DAFC",
            "DISPLAY",
            "SSH_CONNECTION",
            "SSH_CLIENT",
            "SSH_TTY",
            "USER",
            "TERM",
            "HOME",
            "PYTHONPATH",
            "PYTHONUNBUFFERED",
        }

        for key in list(os.environ.keys()):
            if not (key.startswith("AELTRA_") or key in entries_to_keep):
                continue
            env[key] = os.environ[key]

        # These cannot be overridden by user.
        env["AELTRA_SYSROOT"]   = sysroot
        env["AELTRA_RELEASE"]   = self.context["release"]
        env["AELTRA_ARCH"]      = self.context["arch"]
        env["AELTRA_LIBC"]      = self.context["libc"]
        env["AELTRA_HOST_ARCH"] = self.context["host_arch"]

        return env
    #end function

    def _write_config_files(self, sysroot):
        conffile_list = [
            "/etc/passwd",
            "/etc/group",
            "/etc/hosts",
        ]

        template_list = [
            self.ETC_PASSWD,
            self.ETC_GROUP,
            self.ETC_HOSTS,
        ]

        for conffile, template in zip(conffile_list, template_list):
            self._write_config_file(sysroot, conffile, template)
    #end function

    def _write_config_file(self, sysroot, conffile, template):
        with open(sysroot + conffile, "w+", encoding="utf-8") as f:
            f.write(template.format(**self.context))
    #end function

    def _lookup_sources(self, repositories=(), pockets=()):
        """The sources for the default repository and pocket plus the given
        ones, as distro-info lays them out."""
        wanted_repositories = [self.DEFAULT_REPOSITORY]
        for name in repositories:
            if name not in wanted_repositories:
                wanted_repositories.append(name)

        try:
            return DistroInfo().repository_sources(
                release=self._release,
                repositories=wanted_repositories,
                arch=self._arch,
                libc=self._libc,
                host_arch=self.context["host_arch"],
                pockets=[self.DEFAULT_POCKET] + list(pockets),
            )
        except AeltraError as e:
            raise ImageGenerator.Error(str(e))
    #end function

    def _use_sources(self, sysroot, sources):
        """Point aept at the sources and update the package lists on the
        host, where the aept options -- the shared cache, the credentials
        -- apply. Unchanged sources need no update."""
        if not self._write_aept_config(sysroot, sources):
            return

        aept_cmd = ["aept", "-o", sysroot] \
            + self._aept_options(sysroot) + ["update"]
        Subprocess.run(sysroot, aept_cmd[0], aept_cmd)
    #end function

    def _write_aept_config(self, sysroot, sources):
        """Write aept.conf for the sources; returns whether it changed."""
        archs = ["arch {}".format(self._arch), "arch all"]
        if any(s.pocket in ("tools", "cross-tools") for s in sources):
            archs.append("arch tools")

        context = dict(self.context)
        context.update({
            "sources":
                "\n".join("src/gz {} {}".format(s.name, s.url)
                          for s in sources),
            "archs":
                "\n".join(archs),
        })
        text = self.AEPT_CONFIG_TEMPLATE.format(**context)

        path = sysroot + "/etc/aept/aept.conf"
        try:
            with open(path, "r", encoding="utf-8") as f:
                if f.read() == text:
                    return False
        except OSError:
            pass

        with open(path, "w+", encoding="utf-8") as f:
            f.write(text)
        return True
    #end function

    def _record_sources(self, sysroot, sources):
        path = sysroot + self.SOURCES_LEDGER
        os.makedirs(os.path.dirname(path), exist_ok=True)

        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "sources": [s._asdict() for s in sources],
            }) + "\n")
    #end function

    def _recorded_sources(self, sysroot):
        """Every source the ledger names, once, in the order first used."""
        sources = collections.OrderedDict()

        try:
            with open(sysroot + self.SOURCES_LEDGER, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return []

        for line in lines:
            try:
                entry = json.loads(line)
                for item in entry["sources"]:
                    source = Source(**item)
                    sources.setdefault(source.name, source)
            except (ValueError, KeyError, TypeError) as e:
                raise ImageGenerator.Error(
                    "malformed entry in {}: {}".format(self.SOURCES_LEDGER, e)
                )
        #end for

        return list(sources.values())
    #end function

#end class
