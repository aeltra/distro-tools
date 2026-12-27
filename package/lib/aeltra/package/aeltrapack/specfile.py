# -*- encoding: utf-8 -*-
#
# The MIT License (MIT)
#
# Copyright (c) 2016-2018 Tobias Koch <tobias.koch@gmail.com>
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

import os
import re

from lxml import etree

from aeltra.error import InvocationError, MalformedSpecfile
from aeltra.miscellaneous.platform import Platform
from aeltra.package.aeltrapack.filterparser import FilterParser
from aeltra.package.aeltrapack.serialize import SpecfileSerializer

class Specfile:

    RELAXNG_FILE = os.path.join(
        os.path.dirname(os.path.realpath(__file__)),
        "relaxng",
        "package.rng.xml"
    )

    BUILD_KINDS = ["target", "tools", "cross-tools"]
    LIBC_NAMES  = ["glibc", "musl"]

    @staticmethod
    def condition_terms():
        """
        The terms that a condition (an "if" attribute) may use, next to
        "true" and "false": the kind of build, the machine of the tools, the
        machine of the target, the C library and whether the build runs in
        a build-box target, where the packages for the tools folder can be
        installed.

        Example: "target-build", "tools-x86_64", "riscv64", "glibc",
        "build-box"
        """
        return [
            *["{}-build".format(kind) for kind in Specfile.BUILD_KINDS],
            *["tools-{}".format(machine) for machine in Platform.MACHINES],
            *Platform.MACHINES,
            *Specfile.LIBC_NAMES,
            "build-box"
        ]
    #end function

    def __init__(self, filename):
        if not os.path.exists(filename):
            raise InvocationError("no such file '%s'." % filename)

        parser = etree.XMLParser(encoding="utf-8", load_dtd=True,
                no_network=True, ns_clean=True, strip_cdata=True,
                resolve_entities=True)

        try:
            xml_doc = etree.parse(filename, parser)
            xml_doc.xinclude()
        except (etree.XMLSyntaxError, etree.XIncludeError) as e:
            raise MalformedSpecfile(str(e))

        self.xml_doc = xml_doc
    #end function

    def preprocess(self, true_terms=None):
        if true_terms is None:
            true_terms = []

        parser = FilterParser(true_terms, known_terms=self.condition_terms())
        nodes_to_remove = set()

        for element in self.xml_doc.getroot().iter():
            expr = element.attrib.get("if")

            # Default is to keep/build element/package.
            if expr is None:
                continue

            try:
                keep = parser.parse(expr)
            except FilterParser.Error as e:
                raise MalformedSpecfile(
                    "condition errors:\n" +
                        self._condition_error(element, expr, e)
                )

            if keep is False:
                if element.tag != "source":
                    nodes_to_remove.add(element)
                else:
                    element.attrib["skip"] = expr
            #end if
        #end for

        for element in nodes_to_remove:
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)
        #end for

        return self
    #end function

    def validate(self):
        self.validate_structure()
        self.validate_format()
        self.validate_conditions()
        return self
    #end function

    def validate_structure(self):
        relaxng = etree.RelaxNG(file=self.RELAXNG_FILE)

        if not relaxng.validate(self.xml_doc):
            errors = []
            for err in relaxng.error_log:
                errors.append("* %s on line %d, column %d: %s" %
                        (os.path.basename(err.filename), err.line,
                            err.column, err.message))
            #end for
            msg = "RELAX NG validation failed:\n" + "\n".join(errors)
            raise MalformedSpecfile(msg)
        #end if

        return True
    #end function

    def validate_format(self):
        errors = []

        specification = [
            ["//patchset/@strip", r"^[1-9]\d*$"],
            ["//patchset/file/@strip", r"^[1-9]\d*$"],
            ["//*[name() = 'source' or name() = 'package']/@name", r"^[a-zA-Z0-9]*(?:(?:\+|-|\.)[a-zA-Z0-9]*)*$" ],  # noqa:
            ["//binary//package/@version", r"(?:^(?:<<|<=|=|>=|>>)\s*(?:(\d+):)?([-.+~a-zA-Z0-9]+?)(?:-([.~+a-zA-Z0-9]+)){0,1}$)|(?:^==$)"],  # noqa:
            ["//source//package/@version", r"(?:^(?:<<|<=|=|>=|>>)\s*(?:(\d+):)?([-.+~a-zA-Z0-9]+?)(?:-([.~+a-zA-Z0-9]+)){0,1}$)"],  # noqa:
            ["//changelog/release/@epoch", r"^\d+$"],
            ["//changelog/release/@version", r"^([-.+~a-zA-Z0-9]+?)(?:-([.~+a-zA-Z0-9]+)){0,1}$"],  # noqa:
            ["//changelog/release/@revision", r"^[.~+a-zA-Z0-9]+$"],
            ["//changelog/release/@email", r"^[-_%.a-zA-Z0-9]+@[-.a-z0-9]+\.[a-z]{2,63}$"],  # noqa:
            ["//changelog/release/@date", r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\s*(?:((?:-|\+)\d{2}:?\d{2})|(?:(?:GMT|UTC)(?:(?:-|\+)\d{1,2}))|[a-zA-Z]+)$"]  # noqa:
        ]

        for xpath, regexp in specification:
            for attr in self.xml_doc.xpath(xpath):
                if not re.match(regexp, attr):
                    path = attr.getparent().tag + "/@" + attr.attrname
                    line = attr.getparent().sourceline
                    errors.append("* %s on line %s: '%s' does not match '%s'."
                            % (path, line, attr, regexp))
                #end if
            #end for
        #end for

        if errors:
            msg = "format errors:\n" + "\n".join(errors)
            raise MalformedSpecfile(msg)
        #end if

        return True
    #end function

    def validate_conditions(self):
        """
        Checks every condition, whatever the build is for: a term that is
        misspelt is found on any machine, and not only where it would have
        been true.

        A condition must not make a target build depend on the machine of
        the tools either. The tools only make a build faster, and what is
        built for a target is the same whichever machine did it. That goes
        for the builds a condition is reached in: one that is inside another
        only counts where the other one holds.
        """
        errors = []
        parser = FilterParser([], known_terms=self.condition_terms())

        for element in self.xml_doc.xpath("//*[@if]"):
            expr = element.attrib["if"]

            try:
                parser.parse(expr)
            except FilterParser.Error as e:
                errors.append(self._condition_error(element, expr, e))
                continue
            #end try

            try:
                term = self._tools_term_deciding_a_target_build(element)
            except FilterParser.Error:
                # A condition around this one is broken, and is reported
                # where it is.
                continue
            #end try

            if term:
                errors.append(self._condition_error(
                    element, expr,
                    'a target build must not depend on the machine of the '
                    'tools, which "%s" makes it do' % term
                ))
            #end if
        #end for

        if errors:
            msg = "condition errors:\n" + "\n".join(errors)
            raise MalformedSpecfile(msg)
        #end if

        return True
    #end function

    def serialize(self):
        return SpecfileSerializer().serialize(self)

    @property
    def source_name(self):
        return self.xml_doc.xpath("/control/source/@name")[0]

    @property
    def maintainer(self):
        maintainer = ""

        try:
            maintainer = self.xml_doc\
                .xpath("/control/changelog/release[1]/@maintainer")[0]
        except IndexError:
            pass

        return maintainer
    #end function

    @property
    def date(self):
        date = ""

        try:
            date = self.xml_doc\
                .xpath("/control/changelog/release[1]/@date")[0]
        except IndexError:
            pass

        return date
    #end function

    @property
    def source_version(self):
        return self.xml_doc.xpath("/control/changelog/release[1]/@version")[0]

    @property
    def latest_version(self):
        epoch   = ""
        version = ""
        rev     = ""

        try:
            epoch = self.xml_doc\
                .xpath("/control/changelog/release[1]/@epoch")[0]
        except IndexError:
            pass

        version = self.xml_doc\
            .xpath("/control/changelog/release[1]/@version")[0]

        try:
            rev = self.xml_doc\
                .xpath("/control/changelog/release[1]/@revision")[0]
        except IndexError:
            pass

        if epoch:
            version = epoch + ":" + version
        if rev:
            version = version + "-" + rev

        return version
    #end function

    @property
    def binary_packages(self):
        pkg_names = []

        for pkg_node in self.xml_doc.xpath("/control/package"):
            pkg_names.append(pkg_node.attrib["name"])

        return pkg_names
    #end function

    @property
    def upstream_version(self):
        try:
            return self.xml_doc.xpath(
                "/control/changelog/release[1]/@upstream-version")[0]
        except IndexError:
            return None
    #end function

    @property
    def summary(self):
        return self.xml_doc.xpath(
            "string(/control/source/description/summary)"
        )
    #end function

    @property
    def build_if(self):
        return self.xml_doc.xpath(
            "string(/control/source/@if)"
        )
    #end function

    # PRIVATE

    def _condition_with_those_around_it(self, element):
        """
        Returns the condition of an element together with the ones it only
        counts under: those of the elements it is in, and that of the source,
        which decides for the whole recipe.
        """
        around = [element, *element.iterancestors()]
        source = self.xml_doc.getroot().find("source")

        if source is not None and source not in around:
            around.append(source)

        return " and ".join(
            "({})".format(part.get("if"))
                for part in reversed(around) if part.get("if")
        )
    #end function

    def _tools_term_deciding_a_target_build(self, element):
        """
        Returns the first term for a machine of the tools that changes what
        the condition of an element says in a target build, and None when
        there is none.
        """
        tools_terms = [
            "tools-{}".format(machine) for machine in Platform.MACHINES
        ]

        if not any(term in element.get("if") for term in tools_terms):
            return None

        expr = self._condition_with_those_around_it(element)

        for machine in Platform.MACHINES:
            for libc_name in Specfile.LIBC_NAMES:
                for build_box in ([], ["build-box"]):
                    true_terms = \
                        ["target-build", machine, libc_name, *build_box]

                    # What the condition says for tools that it knows
                    # nothing about.
                    expected = FilterParser(true_terms).parse(expr)

                    for term in tools_terms:
                        if FilterParser([*true_terms, term]).parse(expr) \
                                is not expected:
                            return term
                    #end for
                #end for
            #end for
        #end for

        return None
    #end function

    def _condition_error(self, element, expr, error):
        # The line is one of the file the element was written in, which for
        # a part that is included is not the file that was opened. The part
        # (the source, a binary package) says which one it is.
        part = element

        while part.getparent() is not None \
                and part.getparent().getparent() is not None:
            part = part.getparent()

        where = part.tag

        if part.get("name"):
            where += " '%s'" % part.get("name")

        return "* %s/@if on line %s of %s: '%s': %s." % (
            element.tag, element.sourceline, where, expr, error
        )
    #end function

#end class
