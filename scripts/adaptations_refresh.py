#!/usr/bin/env python3
""" The daily Sovitukset job: re-reads running series and failed reads.

Re-reads TMDb and Wikidata items of series still running whose reading is
over 30 days old, items whose last read failed, and links of tagged works
that were never read (e.g. TMDb was down during the save). Runs on the
workstation through scripts/adaptations_job.sh and its systemd timer; see
docs/adaptations-job.md. Prints one line per item and a summary.

    pdm run python scripts/adaptations_refresh.py          # dev database
    pdm run python scripts/adaptations_refresh.py --prod   # production
"""

import argparse
import datetime
import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.impl_adaptations import refresh  # noqa: E402  pylint: disable=wrong-import-position

# pg_advisory_lock key: one adaptations run per database at a time.
RUN_LOCK = 7301003


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Refresh Sovitukset data (TMDb, Wikidata).')
    parser.add_argument('--prod', action='store_true',
                        help='production database (DATABASE_URL_TAG_SIMILARITY_PROD in .env)')
    args = parser.parse_args(argv)
    var = 'DATABASE_URL_TAG_SIMILARITY_PROD' if args.prod else 'DATABASE_URL'
    db_url = os.environ.get(var)
    if not db_url:
        print(f'{var} is not set (.env).', file=sys.stderr)
        return 2
    database = (make_url(db_url).database or '?') + (' (production)' if args.prod else '')
    engine = create_engine(db_url)
    try:
        lock = engine.connect()
    except OperationalError as exp:
        print(f'No connection to {database}: {str(exp.orig).strip().splitlines()[0]}', file=sys.stderr)
        return 3
    try:
        if not lock.execute(text('SELECT pg_try_advisory_lock(:k)'), {'k': RUN_LOCK}).scalar():
            print(f'{database}: another run is going; nothing done.')
            return 0
        session = sessionmaker(bind=engine)()
        session.execute(text('SET search_path TO suomisf, public'))
        report = refresh(session, datetime.datetime.now())
        for line in report:
            print(line)
        failed = sum(1 for line in report if line.startswith('failed'))
        print(f'{database}: {len(report)} read, {failed} failed.')
        return 0
    finally:
        lock.execute(text('SELECT pg_advisory_unlock_all()'))
        lock.close()


if __name__ == '__main__':
    sys.exit(main())
