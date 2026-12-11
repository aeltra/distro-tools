# -*- encoding: utf-8 -*-
#
# The MIT License (MIT)
#
# Copyright (c) 2019 Tobias Koch <tobias.koch@gmail.com>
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

import locale
import os
import re
import subprocess

from aeltra.error import AeltraError
from aeltra.miscellaneous.packagemanager import PackageManager

class Platform:

    CONFIG_GUESS           = "/usr/share/misc/config.guess"
    LIBC_NAME_FILE         = "/usr/share/misc/libc.name"
    AEPT_MUSL_CONTROL_FILE = "/var/lib/aept/info/musl-libc.control"
    SYSTEM_PATH            = \
        "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    TOOLS_PATH             = "/tools/sbin:/tools/bin"

    # The machines that target_for_machine knows a triplet for.
    MACHINES = [
        "aarch64", "loongarch64", "powerpc64le", "riscv64", "s390x", "x86_64"
    ]

    STACK_CLASH_MACHINES       = ["aarch64", "x86_64"]
    CF_PROTECTION_MACHINES     = ["x86_64"]
    BRANCH_PROTECTION_MACHINES = ["aarch64"]

    @staticmethod
    def config_guess():
        preferred_encoding = locale.getpreferredencoding(False)
        gcc = Platform.find_executable("gcc")

        if gcc:
            return subprocess.run([gcc, "-dumpmachine"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL)\
                            .stdout\
                            .decode(preferred_encoding)\
                            .strip()
        #end if

        if os.path.exists(Platform.CONFIG_GUESS):
            result = subprocess.run([Platform.CONFIG_GUESS],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL)\
                            .stdout\
                            .decode(preferred_encoding)\
                            .strip()
            m = re.match(r"^([^-]+)(?:-([^-]+))?-([^-]+)-([^-]+)$", result)
            if m:
                arch, platform, libc = m.group(1, 3, 4)
                return "-".join([arch, platform, libc])
        #end if

        return ""
    #end function

    @staticmethod
    def default_path():
        result = Platform.SYSTEM_PATH

        if os.path.isdir("/tools"):
            result = Platform.TOOLS_PATH + ":" + result

        return result
    #end function

    @staticmethod
    def find_executable(executable_name, fallback=None):
        search_path = os.environ.get("PATH", "").split(os.pathsep) + \
            Platform.default_path().split(os.pathsep)

        for path in search_path:
            location = os.path.join(path, executable_name)
            if os.path.exists(location):
                return location
        #end for

        return fallback
    #end function

    @staticmethod
    def parallel_jobs(default=None):
        """Return how many jobs to run at once, as a string. The default is
        for what the environment does not say."""
        result = os.environ.get("AELTRA_PARALLEL_JOBS") or default or \
            str(int((os.cpu_count() or 1) * 1.5))

        if not re.match(r"^[0-9]+$", result):
            raise AeltraError(
                "AELTRA_PARALLEL_JOBS is not a number: '%s'" % result
            )

        return result
    #end function

    @staticmethod
    def build_flags(env=None):
        build_flags = {}

        if "linux" in Platform.kernel_name().lower() and \
                os.path.exists("/etc/debian_version"):
            return Platform._dpkg_build_flags()

        # The sources and the build folder are both below the work folder,
        # often next to each other.
        file_prefix_map = ""
        if env:
            work_dir = env.get("AELTRA_WORK_DIR") or \
                env.get("AELTRA_BUILD_DIR")
            if work_dir:
                file_prefix_map = " -ffile-prefix-map=" + work_dir + "=."

        # Not every hardening feature is available on every architecture and
        # passing an unsupported one makes the compiler bail out.
        if env and env.get("AELTRA_HOST_TYPE"):
            machine = env["AELTRA_HOST_TYPE"].split("-")[0]
        else:
            machine = Platform.target_machine()

        stack_clash = ""
        if machine in Platform.STACK_CLASH_MACHINES:
            stack_clash = " -fstack-clash-protection"

        branch_protection = ""
        if machine in Platform.CF_PROTECTION_MACHINES:
            branch_protection = " -fcf-protection"
        elif machine in Platform.BRANCH_PROTECTION_MACHINES:
            branch_protection = " -mbranch-protection=standard"

        build_flags["CFLAGS"] = \
            "-g -O2 -Werror=implicit-function-declaration" \
            + file_prefix_map + \
            " -fstack-protector-strong" + stack_clash + \
            " -Wformat -Werror=format-security" + branch_protection
        build_flags["CXXFLAGS"] = \
            "-g -O2" \
            + file_prefix_map + \
            " -fstack-protector-strong" + stack_clash + \
            " -Wformat -Werror=format-security" + branch_protection
        build_flags["CPPFLAGS"] = \
            "-Wdate-time -D_FORTIFY_SOURCE=2"
        build_flags["FCFLAGS"] = \
            "-g -O2" \
            + file_prefix_map + \
            " -fstack-protector-strong" + stack_clash \
            + branch_protection
        build_flags["FFLAGS"] = \
            "-g -O2" \
            + file_prefix_map + \
            " -fstack-protector-strong" + stack_clash \
            + branch_protection
        build_flags["LDFLAGS"] = \
            "-Wl,-z,relro"
        build_flags["OBJCFLAGS"] = \
            "-g -O2" \
            + file_prefix_map + \
            " -fstack-protector-strong" + stack_clash + \
            " -Wformat -Werror=format-security" + branch_protection
        build_flags["OBJCXXFLAGS"] = \
            "-g -O2" \
            + file_prefix_map + \
            " -fstack-protector-strong" + stack_clash + \
            " -Wformat -Werror=format-security" + branch_protection

        return build_flags
    #end function

    @staticmethod
    def uname(*args):
        uname = Platform.find_executable("uname")
        if not uname:
            raise AeltraError("unable to find the uname executable.")

        return subprocess.run(
            [uname, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ).stdout \
         .decode(locale.getpreferredencoding(False)) \
         .strip()
    #end function

    @staticmethod
    def target_for_machine(machine, libc):
        vendor = "musl" if libc == "musl" else "gnu"

        template = None

        if machine.startswith("aarch64"):
            template = "aarch64-linux-{}"
        elif machine.startswith("loongarch64"):
            template = "loongarch64-linux-{}"
        elif re.match(r"^(?:powerpc64|ppc64)(?:le|el).*$", machine):
            template = "powerpc64le-linux-{}"
        elif machine.startswith("s390x"):
            template = "s390x-linux-{}"
        elif machine.startswith("riscv64"):
            template = "riscv64-linux-{}"
        elif re.match(r"^x86[-_]64$", machine):
            template = "x86_64-linux-{}"

        if not template:
            raise AeltraError(
                'failed to determine target triplet for machine "{}"'
                .format(machine)
            )

        return template.format(vendor)
    #end function

    @staticmethod
    def kernel_name():
        return Platform.uname("-s")

    @staticmethod
    def machine_name():
        return Platform \
            .target_for_machine(Platform.uname("-m"), "musl") \
            .split("-")[0]

    @staticmethod
    def docker_arch():
        machine = Platform.machine_name()

        if machine in ["x86_64", "x86-64", "amd64"]:
            return "amd64"
        if machine in ["aarch64", "arm64"]:
            return "arm64v8"

        return None
    #end function

    @staticmethod
    def libc_name():
        result = "glibc"

        if os.path.exists(Platform.LIBC_NAME_FILE):
            with open(Platform.LIBC_NAME_FILE, "r", encoding="utf-8") as f:
                result = f.read().strip()
        elif os.path.exists(Platform.AEPT_MUSL_CONTROL_FILE):
            result = "musl"

        return result
    #end function

    @staticmethod
    def libc_vendor():
        result = Platform.libc_name()
        if result == "glibc":
            result = "gnu"
        return result
    #end function

    @staticmethod
    def is_aeltra():
        result = Platform._key_value_file_lookup("ID", "/etc/os-release")
        return result.lower() == "aeltra"

    @staticmethod
    def active_release():
        return Platform._key_value_file_lookup(
            "VERSION_CODENAME", "/etc/os-release"
        )

    @staticmethod
    def target_machine():
        result = Platform._key_value_file_lookup(
            "TARGET_MACHINE", "/etc/target"
        )

        if not result:
            result = PackageManager.instance().main_architecture()
        if not result:
            result = Platform.machine_name()
        return result
    #end function

    @staticmethod
    def target_type():
        result = Platform._key_value_file_lookup("TARGET_TYPE", "/etc/target")
        if not result:
            result = Platform.config_guess()
        return result
    #end function

    @staticmethod
    def tools_machine():
        result = Platform._key_value_file_lookup("TOOLS_TYPE", "/etc/target")
        if result:
            result = result.split("-", 1)[0]
        if not result:
            result = Platform.machine_name()
        return result
    #end function

    @staticmethod
    def tools_type():
        result = Platform._key_value_file_lookup("TOOLS_TYPE", "/etc/target")
        if not result:
            result = "{}-tools-linux-{}".format(
                Platform.machine_name(), Platform.libc_vendor()
            )
        return result
    #end function

    @staticmethod
    def is_build_box_target():
        """
        True inside a build-box target. build-box writes /etc/target into
        every target, and aept and the build system look for it as well.
        """
        return os.path.exists("/etc/target")
    #end function

    # HELPERS

    @staticmethod
    def _key_value_file_lookup(attr_name, filename="/etc/target"):
        if os.path.exists(filename):
            with open(filename, "r", encoding="utf-8") as fp:
                for line in fp:
                    try:
                        k, v = [x.strip() for x in line.split("=", 1)]
                    except ValueError:
                        continue
                    if k == attr_name:
                        return v
                #end for
            #end with
        #end if

        return None
    #end function

    @staticmethod
    def _dpkg_build_flags():
        build_flags = {}
        dpkg_buildflags = Platform.find_executable("dpkg-buildflags")

        if not dpkg_buildflags:
            return build_flags

        preferred_encoding = locale.getpreferredencoding(False)

        for flag in subprocess.run([dpkg_buildflags, "--list"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)\
                        .stdout.decode(preferred_encoding).splitlines():
            flag = flag.strip()

            if not flag:
                continue

            value = subprocess.run([dpkg_buildflags, "--get", flag],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)\
                            .stdout.decode(preferred_encoding).strip()

            build_flags[flag] = value
        #end for

        return build_flags
    #end function

#end class
