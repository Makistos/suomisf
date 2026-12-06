#!/usr/bin/env python3
""" One-off: adaptations' Wikidata links become Wikipedia links (Sovitukset, 2026-12-06).

Each Wikidata link of a film or series becomes the item's Finnish, else
English, Wikipedia article (deleted when the work already has it); book items
and items without an article stay. Shows what it would do unless --apply is
given; --apply needs the admin user id the work histories name. Running it
again does nothing. See docs/adaptations-job.md, "Wikipedia links".

    pdm run python scripts/convert_wikidata_adaptation_links.py                  # dev, dry run
    pdm run python scripts/convert_wikidata_adaptation_links.py --apply --user-id 2
    pdm run python scripts/convert_wikidata_adaptation_links.py --prod           # production, dry run
"""

import argparse
import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.impl_adaptations import convert_wikidata_links  # noqa: E402  pylint: disable=wrong-import-position


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Convert adaptation Wikidata links to Wikipedia links.')
    parser.add_argument('--prod', action='store_true',
                        help='production database (DATABASE_URL_TAG_SIMILARITY_PROD in .env)')
    parser.add_argument('--apply', action='store_true', help='write the changes (default: only show them)')
    parser.add_argument('--user-id', type=int, help='admin user id named in the work histories (with --apply)')
    args = parser.parse_args(argv)
    if args.apply and not args.user_id:
        parser.error('--apply needs --user-id')
    var = 'DATABASE_URL_TAG_SIMILARITY_PROD' if args.prod else 'DATABASE_URL'
    db_url = os.environ.get(var)
    if not db_url:
        print(f'{var} is not set (.env).', file=sys.stderr)
        return 2
    database = (make_url(db_url).database or '?') + (' (production)' if args.prod else '')
    print(f'{database}: connecting…', flush=True)
    try:
        # an unreachable host (tunnel not open) fails in 10 s instead of hanging on the TCP timeout
        session = sessionmaker(bind=create_engine(db_url, connect_args={'connect_timeout': 10}))()
        session.execute(text('SET search_path TO suomisf, public'))
    except OperationalError as exp:
        print(f'No connection to {database}: {str(exp.orig).strip().splitlines()[0]}', file=sys.stderr)
        return 3
    print(f"{database}: looking up the films' and series' Wikipedia articles…", flush=True)
    report = convert_wikidata_links(session, apply=args.apply, user_id=args.user_id,
                                    out=lambda line: print(line, flush=True))
    done = sum(1 for line in report if line.startswith(('converted', 'removed')))
    print(f"{database}: {done} {'changed' if args.apply else 'to change (dry run)'}, "
          f"{len(report) - done} kept or failed.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
