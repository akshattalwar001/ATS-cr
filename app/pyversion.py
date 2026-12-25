"""The Python version the fixed package lists were made and tested for."""
import sys

NEEDED = (3, 12)


def require(found=None) -> None:
    found = tuple(found or sys.version_info)[:2]
    if found != NEEDED:
        sys.exit(f"The ATS needs Python {NEEDED[0]}.{NEEDED[1]}. This is Python {found[0]}.{found[1]}. "
                 "See README, \"Setup steps\".")
