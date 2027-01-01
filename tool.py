#!/usr/bin/env python3
"""Checks an OpenCore folder before you restart: missing files, wrong order, and settings that do not fit your macOS."""
import argparse
import json
import sys
import efi as E


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('folder', help='the EFI folder, or the disk that holds it')
    a.add_argument('--macos', choices=list(E.KERNEL), help='the macOS version you want to start, for example 26')
    a.add_argument('--json', action='store_true')
    a.add_argument('--quiet', action='store_true', help='leave out the notes')
    o = a.parse_args(argv)
    try:
        c = E.Check(o.folder, o.macos)
    except E.Problem as e:
        sys.exit(f'Error: {e}')
    rows = sorted(c.found, key=lambda r: ('error', 'warning', 'note').index(r[0]))
    rows = [r for r in rows if not (o.quiet and r[0] == 'note')]
    bad = sum(r[0] == 'error' for r in rows)
    if o.json:
        print(json.dumps([dict(zip(('level', 'where', 'text'), r)) for r in rows], indent=2))
        return 1 if bad else 0
    for level, where, text in rows:
        print(f'{level.upper():8}{where}: {text}')
    warn = sum(r[0] == 'warning' for r in rows)
    print(f'\n{bad} error{"" if bad == 1 else "s"}, {warn} warning{"" if warn == 1 else "s"}.' + ('' if o.macos else ' Add --macos to check the settings for one version as well.'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
