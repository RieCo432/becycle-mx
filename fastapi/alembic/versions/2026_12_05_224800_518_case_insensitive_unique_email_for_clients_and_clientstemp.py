"""#518 case-insensitive unique email for clients and clientstemp

Adds UNIQUE (lower(emailaddress)) expression indexes so the database itself
enforces one client per email regardless of casing. The existing plain unique
constraints compare exact strings, so Colin@x.com and colin@x.com could
legally be two clients (duplicate identity, failed logins, missed links).

E-4: this migration NEVER mutates data. It checks BOTH tables for case-variant
duplicates before creating EITHER index (so a failure never leaves a
half-applied state), and fails loudly, naming the conflicts.

Pre-flight check (run in psql before applying; must return zero rows for
both tables). Note: the plain ``SELECT emailaddress ... GROUP BY
lower(emailaddress)`` form is rejected by Postgres (the selected column is not
functionally dependent on the grouped expression) — use this one:

    SELECT lower(emailaddress) AS email,
           array_agg(emailaddress ORDER BY emailaddress) AS stored_casings
    FROM clients
    GROUP BY lower(emailaddress)
    HAVING COUNT(DISTINCT emailaddress) > 1;

    -- and the same query for clientstemp

If rows come back, dedupe per table: for each conflicting `email`, keep ONE
of the `stored_casings` rows (prefer the one with the most linked data, e.g.

    SELECT clientid, count(*) FROM contracts GROUP BY clientid ORDER BY 2 DESC;

), re-point the kept row's dependents to it, and delete the other:

    UPDATE contracts        SET clientid = <keep> WHERE clientid = <drop>;
    UPDATE appointments     SET clientid = <keep> WHERE clientid = <drop>;
    UPDATE clientidentities SET clientid = <keep> WHERE clientid = <drop>;
    UPDATE clientlogins     SET clientid = <keep> WHERE clientid = <drop>;
    DELETE FROM clients     WHERE id = <drop>;

(clientstemp rows have no dependents — just delete the unwanted row.)
Re-run the check until both tables are clean, then apply.

Revision ID: 9e41b7c3a2f8
Revises: 277989531287
Create Date: 2026-12-05 22:48:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9e41b7c3a2f8'
down_revision: Union[str, None] = '277989531287'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _case_variant_conflicts(table: str) -> dict[str, list[str]]:
    """#518 E-4: emails stored in more than one casing in `table`.

    Returns {lowercased email: [stored casings]} — an empty dict when clean.
    """
    rows = op.get_bind().execute(sa.text(
        "SELECT lower(emailaddress) AS email, "
        "array_agg(emailaddress ORDER BY emailaddress) AS casings "
        f"FROM {table} GROUP BY lower(emailaddress) "
        "HAVING COUNT(DISTINCT emailaddress) > 1"
    )).all()
    return {row.email: row.casings for row in rows}


def upgrade() -> None:
    # #518 E-4: check BOTH tables before creating EITHER index, so a failure
    # never leaves a half-applied state.
    conflicts = {
        table: case_variants
        for table in ("clients", "clientstemp")
        for case_variants in [_case_variant_conflicts(table)]
        if case_variants
    }

    if conflicts:
        detail = "; ".join(
            f"{table}: " + ", ".join(
                f"{email} ({', '.join(casings)})"
                for email, casings in sorted(case_variants.items())
            )
            for table, case_variants in sorted(conflicts.items())
        )
        raise ValueError(
            "#518: refusing to create the case-insensitive unique email "
            "index(es). The following email(s) exist in more than one casing — "
            "dedupe per the procedure in this revision's docstring, then "
            f"re-apply. Conflicts — {detail}"
        )

    op.create_index(
        "uq_clients_emailaddress_lower", "clients",
        [sa.text("lower(emailaddress)")], unique=True)
    op.create_index(
        "uq_clientstemp_emailaddress_lower", "clientstemp",
        [sa.text("lower(emailaddress)")], unique=True)


def downgrade() -> None:
    op.drop_index("uq_clientstemp_emailaddress_lower", table_name="clientstemp")
    op.drop_index("uq_clients_emailaddress_lower", table_name="clients")
