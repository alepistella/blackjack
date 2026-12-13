#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Check that new chapter links resolve to files in the accompanying repository."""
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PREFIX = '/alepistella/blackjack/'


class Links(HTMLParser):
    """Collect actual anchor destinations, excluding text and example URLs."""

    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.urls.extend(value for key, value in attrs if key == 'href' and value)


def main():
    """Validate the four chapter destinations and their new manual links."""
    errors = []
    checked = set()
    for path in sorted((ROOT / 'site/content/posts').glob('*.html')):
        if not re.match(r'(10|11|12|13)-', path.name):
            continue
        parser = Links()
        parser.feed(path.read_text())
        for url in parser.urls:
            parsed = urlsplit(url)
            if parsed.hostname != 'github.com' or not parsed.path.startswith(PREFIX):
                continue
            tail = parsed.path[len(PREFIX):]
            if not tail.startswith(('blob/main/', 'tree/main/')):
                continue
            target = unquote(tail.split('/', 2)[2])
            checked.add(target)
            if not (ROOT / target).exists():
                errors.append(f'{path.name}: {target}')
    manuals = list((ROOT / 'docs/engineering').glob('BJ-F*/BJ-*.md'))
    guides = [ROOT / 'README.md', ROOT / 'docs/engineering/README.md',
              ROOT / 'firmware/ugv02/README.md', ROOT / 'firmware/ugv02/toolchain/README.md']
    for path in manuals + guides:
        if not path.exists():
            errors.append(f'Missing guide: {path.relative_to(ROOT)}')
            continue
        for url in re.findall(r'!?\[[^\]]*\]\(([^ )]+)\)', path.read_text()):
            parsed = urlsplit(url)
            if parsed.scheme or not parsed.path:
                continue
            dest = path.parent / unquote(parsed.path)
            if not dest.exists():
                errors.append(f'{path.relative_to(ROOT)}: {url}')
    if errors:
        raise SystemExit('Missing repository destinations:\n' + '\n'.join(errors))
    print(f'{len(checked)} chapter repository targets, {len(manuals)} firmware manuals: all present')


if __name__ == '__main__':
    main()
