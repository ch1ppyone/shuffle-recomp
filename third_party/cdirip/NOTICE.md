# CDIrip notice

This directory contains the CDIrip 0.6.3 source by DeXT / Lawrence
Williams, obtained from <https://github.com/jozip/cdirip>.

Local changes on 2026-12-26 correct C format specifiers and track counter
types, initialize the sector offset, print error messages literally and
remove an unused AIFF buffer. Track and session filenames now fit all
16-bit indices. Reading the four-byte track mode also clears the upper
bytes on LP64 systems.

On 2026-12-27 the Windows build switched to the CRT directory and
case-insensitive comparison functions for compatibility with MSVC. Conversion
errors now return failure and avoid modal dialogs when the launcher captures
output. Error messages no longer pass through a fixed-size buffer.

CDIrip is licensed under GPL-2.0. See [LICENSE](LICENSE). The project source
and build scripts are included so release users can rebuild the helper for
their platform. Release bundles that include its executable must include the
corresponding source and license.
