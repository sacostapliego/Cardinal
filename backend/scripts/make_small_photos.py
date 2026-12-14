"""
Make the small copy of every item photo uploaded before small copies existed.

New uploads get one automatically (see design/backend/improving-performance.md);
this catches up the old ones. Safe to run more than once: a photo that already
has a small copy is skipped. Until a photo has one, rows and grids just load
the full photo, so nothing breaks while this has not run.

Run from backend/, with the production .env in place:

    venv/bin/python scripts/make_small_photos.py --dry-run   # count only
    venv/bin/python scripts/make_small_photos.py
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from botocore.exceptions import ClientError  # noqa: E402
from sqlalchemy import text  # noqa: E402

from models.base import engine  # noqa: E402
from services.s3_service import (  # noqa: E402
    BUCKET_NAME, s3_client, s3_key, small_key, store_small_image
)

def has_small_copy(key: str) -> bool:
    try:
        s3_client.head_object(Bucket=BUCKET_NAME, Key=small_key(key))
        return True
    except ClientError as e:
        if e.response.get('Error', {}).get('Code') in ('404', 'NoSuchKey', 'NotFound'):
            return False
        raise

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--dry-run', action='store_true', help='count what is missing, change nothing')
    args = parser.parse_args()

    with engine.connect() as connection:
        urls = [row[0] for row in connection.execute(
            text('SELECT DISTINCT image FROM wishlist_items WHERE image IS NOT NULL')
        )]

    made = skipped = failed = 0
    for url in urls:
        try:
            key = s3_key(url)
            if has_small_copy(key):
                skipped += 1
                continue
            if args.dry_run:
                made += 1
                continue
            original = s3_client.get_object(Bucket=BUCKET_NAME, Key=key)['Body'].read()
            if store_small_image(key, original):
                made += 1
            else:
                failed += 1
        except Exception as e:
            print(f"Skipped {url}: {str(e)}")
            failed += 1

    verb = 'Would make' if args.dry_run else 'Made'
    print(f"{verb} {made} small copies; {skipped} already had one; {failed} failed, of {len(urls)} photos")

if __name__ == '__main__':
    main()
