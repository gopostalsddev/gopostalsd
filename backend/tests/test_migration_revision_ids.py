"""Alembic stores the revision in alembic_version.version_num, a VARCHAR(32).

SQLite does not enforce that length, so a longer id passes every local test and then
fails on PostgreSQL after the DDL has run (the transaction rolls back).
"""

import glob
import os
import re

VERSIONS = os.path.join(os.path.dirname(__file__), '..', 'migrations', 'versions')
REVISION = re.compile(r"""^revision\s*(?::\s*[\w\[\], ]+)?=\s*['"]([^'"]+)['"]""", re.M)


def test_every_revision_id_fits_alembic_version_column():
    ids = {}
    for path in glob.glob(os.path.join(VERSIONS, '*.py')):
        with open(path, encoding='utf-8') as handle:
            match = REVISION.search(handle.read())
        if match:
            ids[match.group(1)] = os.path.basename(path)

    assert ids, 'no migration revisions found'
    too_long = {rev: file for rev, file in ids.items() if len(rev) > 32}
    assert not too_long, f'revision ids longer than 32 characters: {too_long}'
