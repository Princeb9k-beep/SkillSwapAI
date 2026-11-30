"""Stripe Connect seller accounts, paid-order linkage, and weekly digest prefs

Revision ID: 0037_connect_and_digest
Revises: 0036_stripe_customer
Create Date: 2026-11-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0037_connect_and_digest"
down_revision: Union[str, None] = "0036_stripe_customer"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("stripe_account_id", sa.String(length=64), nullable=True))
    op.add_column(
        "users",
        sa.Column("payouts_enabled", sa.Boolean(), nullable=False, server_default="0"),
    )
    op.add_column(
        "users",
        sa.Column("weekly_digest", sa.Boolean(), nullable=False, server_default="1"),
    )
    op.add_column("users", sa.Column("last_digest_on", sa.Date(), nullable=True))
    op.create_index("ix_users_stripe_account_id", "users", ["stripe_account_id"])
    op.add_column(
        "marketplace_orders",
        sa.Column("stripe_payment_intent_id", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_marketplace_orders_stripe_payment_intent_id",
        "marketplace_orders",
        ["stripe_payment_intent_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_marketplace_orders_stripe_payment_intent_id", table_name="marketplace_orders"
    )
    op.drop_column("marketplace_orders", "stripe_payment_intent_id")
    op.drop_index("ix_users_stripe_account_id", table_name="users")
    op.drop_column("users", "last_digest_on")
    op.drop_column("users", "weekly_digest")
    op.drop_column("users", "payouts_enabled")
    op.drop_column("users", "stripe_account_id")
