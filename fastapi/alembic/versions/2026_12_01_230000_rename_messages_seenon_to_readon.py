"""rename messages.seenon to readon (verb consistency with readbyparticipantid)

Revision ID: a5c9e2f81b37
Revises: e9bcb26794c1
Create Date: 2026-12-01 23:00:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a5c9e2f81b37'
down_revision: Union[str, None] = 'e9bcb26794c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # #420 renamed the reader column to readbyparticipantid but left the
    # timestamp column as seenon, so the two "read" indicators disagreed on
    # the verb. The rest of the app already says "read" — the model attribute
    # is readOn, the API payload field is readOn, the frontend checks readOn,
    # and this column's sibling is readbyparticipantid — so the DB column is
    # the odd one out. Rename it to readon.
    #
    # Driven as explicit DDL (op.execute) rather than op.alter_column /
    # op.create_index: both are metadata-only and instant, and they preserve
    # the data. A column rename leaves the dependent index's NAME untouched in
    # Postgres (the index silently keeps tracking the renamed column), so the
    # index is renamed with ALTER INDEX to match the ix_messages_readon that
    # index=True in the model declares.
    op.execute('ALTER TABLE messages RENAME COLUMN seenon TO readon')
    op.execute('ALTER INDEX ix_messages_seenon RENAME TO ix_messages_readon')


def downgrade() -> None:
    op.execute('ALTER INDEX ix_messages_readon RENAME TO ix_messages_seenon')
    op.execute('ALTER TABLE messages RENAME COLUMN readon TO seenon')
