# -*- encoding: utf-8 -*-
#
# The MIT License (MIT)
#
# Copyright (c) 2016-2022 Tobias Koch <tobias.koch@gmail.com>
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
import logging
import os
import re
import subprocess

from aeltra.package.aeltrapack.filestats import FileStats

from aeltra.miscellaneous.packagemanager import PackageManager
from aeltra.miscellaneous.platform import Platform

LOGGER = logging.getLogger(__name__)

class ShlibCache:

    # The variants of the C libraries with the exec redirect, for build-box
    # targets. A variant provides its clean package with the same version, a
    # library dependency on it is written against the clean package, so that
    # a package built in a build-box target installs anywhere.
    LIBC_VARIANTS = {
        "musl-libc-bbox": "musl-libc",
        "libc6-bbox":     "libc6",
    }

    @classmethod
    def clean_package_name(cls, name):
        return cls.LIBC_VARIANTS.get(name, name)

    class SharedObject:

        def __init__(self, lib_path):
            self.lib_path    = lib_path
            self.pkg_owner   = None
            self.pkg_name    = None
            self.pkg_version = None
            self.word_size   = None
        #end function

        def package_owner(self):
            """The package that has the library, a variant of a C library
            included."""
            if self.pkg_owner is None:
                pkg_manager = PackageManager.instance()

                self.pkg_owner = (
                    pkg_manager.which_package_provides(self.lib_path) or
                    pkg_manager.which_package_provides(
                        os.path.realpath(self.lib_path)
                    )
                )

            return self.pkg_owner
        #end function

        def package_name(self):
            """The package that a dependency on the library names."""
            if self.pkg_name is None:
                owner = self.package_owner()
                if owner:
                    self.pkg_name = ShlibCache.clean_package_name(owner)

            return self.pkg_name
        #end function

        def package_version(self):
            if self.pkg_version is None:
                pkg_manager = PackageManager.instance()
                self.pkg_version = pkg_manager\
                        .installed_version_of_package(self.package_owner())
            return self.pkg_version
        #end function

        def package_name_and_version(self):
            return self.package_name(), self.package_version()

        def arch_word_size(self):
            if self.word_size is None:
                self.word_size = FileStats\
                        .detect_from_filename(os.path.realpath(self.lib_path))\
                        .arch_word_size
            return self.word_size
        #end function

    #end class

    def __init__(self, prefix="/usr"):
        self.prefixes = [prefix]
        self.map = {}
        self.have_ldconfig = False

        if Platform.is_aeltra():
            return

        ldconfig = Platform.find_executable("ldconfig")
        if not ldconfig:
            return

        try:
            procinfo = subprocess.run(
                [ldconfig, "-p"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                check=True
            )

            self.have_ldconfig = True

            output_lines = procinfo\
                    .stdout\
                    .decode(locale.getpreferredencoding(False))\
                    .splitlines()

            for line in output_lines:
                m = re.match(r"^\s*(\S+) \((.*)\) => (\S+)", line)
                if not m:
                    continue
                if "hwcap" in m.group(2):
                    continue

                lib_name = m.group(1)
                lib_path = m.group(3)

                self.map.setdefault(lib_name, [])\
                        .append(ShlibCache.SharedObject(lib_path))
            #end for
        except subprocess.CalledProcessError:
            LOGGER.warning(
                'Running "ldconfig -p" failed, falling back to path based lookups.'  # noqa
            )
        #end try
    #end function

    def get(self, lib_name, default=None, fallback=None):
        if os.path.isabs(lib_name):
            lib_path = lib_name
            lib_name = os.path.basename(lib_name)
        else:
            lib_path = None
        #end if

        try:
            if self.have_ldconfig:
                return self.map[lib_name]
            else:
                if lib_path:
                    for shared_obj in self._find_object(lib_name, fallback):
                        if shared_obj.lib_path == lib_path:
                            return [shared_obj]
                else:
                    return self.map.get(lib_name) or \
                            self._find_object(lib_name)
        except KeyError:
            pass

        return default
    #end function

    def overlay_package(self, binary_package):
        for src, attr in binary_package.contents.items():
            lib_name = os.path.basename(src)

            if not re.match(r'^(?:lib|ld|ld64).*?\.so.*$', lib_name):
                continue

            if attr.stats.is_symbolic_link:
                abs_path = os.path.normpath(
                        binary_package.basedir + os.sep + src)
                if not os.path.exists(abs_path):
                    continue
                stats = FileStats.detect_from_filename(
                        os.path.realpath(abs_path))
            else:
                stats = attr.stats
            #end if

            if not stats.is_dynamically_linked:
                continue

            new_shared_obj             = ShlibCache.SharedObject(src)
            new_shared_obj.pkg_owner   = binary_package.name
            new_shared_obj.pkg_name    = ShlibCache.clean_package_name(
                binary_package.name
            )
            new_shared_obj.pkg_version = binary_package.version
            new_shared_obj.word_size   = stats.arch_word_size

            shared_obj_list = self.map.setdefault(lib_name, [])

            for i in range(len(shared_obj_list)):
                tmp_shared_obj = shared_obj_list[i]

                if new_shared_obj.arch_word_size() == \
                        tmp_shared_obj.arch_word_size():
                    shared_obj_list[i] = new_shared_obj
                    new_shared_obj = None
                    break
                #end if
            #end for

            # wasn't there before, so add it!
            if new_shared_obj is not None:
                shared_obj_list.append(new_shared_obj)
        #end for
    #end function

    # PRIVATE

    def _find_object(self, lib_name, fallback=None):
        lib_path = [p + os.sep + "lib" for p in self.prefixes]

        if fallback and fallback not in self.prefixes:
            lib_path.append(fallback + os.sep + "lib")

        for path in lib_path:
            object_path = path + os.sep + lib_name
            if os.path.isfile(object_path):
                self.map.setdefault(lib_name, []) \
                        .append(ShlibCache.SharedObject(object_path))
            #end if
        #end for

        return self.map[lib_name]
    #end function

#end class
