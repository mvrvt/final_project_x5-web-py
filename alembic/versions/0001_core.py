"""Create core tables and demo users."""

import sqlalchemy as sa
from alembic import op
from argon2 import PasswordHasher
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def id_column() -> sa.Column:
    return sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True)


def created_at_column() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


def seed_users() -> None:
    users = sa.table(
        "users",
        sa.column("username", sa.String()),
        sa.column("password_hash", sa.String()),
        sa.column("role", sa.String()),
    )
    hasher = PasswordHasher()
    demo_users = [
        ("alice", "alice-secret", "employee"),
        ("bob", "bob-secret", "employee"),
        ("admin", "admin-secret", "admin"),
    ]
    op.bulk_insert(
        users,
        [
            {
                "username": username,
                "password_hash": hasher.hash(password),
                "role": role,
            }
            for username, password, role in demo_users
        ],
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "users",
        id_column(),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.CheckConstraint("role IN ('employee', 'admin')", name="ck_users_role"),
    )
    op.create_table(
        "resources",
        id_column(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        created_at_column(),
        sa.CheckConstraint("capacity BETWEEN 1 AND 500", name="ck_resources_capacity"),
    )
    op.create_table(
        "bookings",
        id_column(),
        sa.Column(
            "resource_id", sa.BigInteger(), sa.ForeignKey("resources.id"), nullable=False
        ),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status", sa.String(16), server_default=sa.text("'pending'"), nullable=False
        ),
        sa.Column("comment", sa.String(500), nullable=True),
        created_at_column(),
        sa.Column(
            "calendar_data_stale",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled')",
            name="ck_bookings_status",
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_bookings_interval"),
    )
    op.create_table(
        "idempotency_records",
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("key", UUID(as_uuid=True), primary_key=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column(
            "booking_id", sa.BigInteger(), sa.ForeignKey("bookings.id"), nullable=False
        ),
        sa.Column("response_body", JSONB(), nullable=False),
    )

    op.create_index("ix_resources_active_id", "resources", ["is_active", "id"])
    op.create_index("ix_bookings_user_start", "bookings", ["user_id", "starts_at"])
    op.create_index("ix_bookings_user_created", "bookings", ["user_id", "created_at"])
    op.create_index("ix_bookings_resource_start", "bookings", ["resource_id", "starts_at"])
    op.create_index("ix_bookings_status_created", "bookings", ["status", "created_at"])

    op.execute("""
        ALTER TABLE bookings
        ADD CONSTRAINT ex_bookings_no_overlap
        EXCLUDE USING gist (
            resource_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        )
        WHERE (status IN ('pending', 'confirmed'))
    """)
    seed_users()


def downgrade() -> None:
    op.drop_table("idempotency_records")
    op.drop_table("bookings")
    op.drop_table("resources")
    op.drop_table("users")
