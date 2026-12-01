"""#515 added the client chat reply email notifications (notified flag, per-client opt-out)

Revision ID: e9bcb26794c1
Revises: c9d3e5b17f42
Create Date: 2026-12-01 20:45:39.800661+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e9bcb26794c1'
down_revision: Union[str, None] = 'c9d3e5b17f42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # #515 E-7: per-client opt-out toggle, default on — a client has to
    # explicitly switch it off to stop receiving the nudge emails. Existing
    # clients pick up the server default (TRUE) in place.
    op.add_column('clients', sa.Column('emailnotificationsenabled', sa.Boolean(), server_default=sa.text('TRUE'), nullable=False))

    # #515 E-2: the "notified" dedup flag on messages — stamped (with the
    # timestamp) when the client's unread reply(ies) are covered by a
    # notification email, so the same reply is never re-sent. Null = not
    # yet notified.
    op.add_column('messages', sa.Column('notifiedon', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('messages', 'notifiedon')
    op.drop_column('clients', 'emailnotificationsenabled')
