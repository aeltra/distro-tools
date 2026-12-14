###############################################################################
#
# CMake does not read CPPFLAGS, only CFLAGS and CXXFLAGS. Every call of cmake
# in the rules of a recipe gets CPPFLAGS added to both, so that a project
# built with CMake is compiled with the same preprocessor flags as the others
# (-D_FORTIFY_SOURCE, -Wdate-time). The variables of the rules themselves are
# not changed.
#
###############################################################################
cmake()
{
    (
        export CFLAGS="$CFLAGS $CPPFLAGS"
        export CXXFLAGS="$CXXFLAGS $CPPFLAGS"
        exec cmake "$@"
    )
}
