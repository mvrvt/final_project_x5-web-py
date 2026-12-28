"""Create the equipment catalog and room assignments."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    equipment = op.create_table(
        "equipment",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.UniqueConstraint("name", name="uq_equipment_name"),
    )
    op.bulk_insert(
        equipment,
        [
            {"name": "Проектор"},
            {"name": "Доска"},
            {"name": "ВКС"},
            {"name": "Телевизор"},
        ],
    )
    op.create_table(
        "resource_equipment",
        sa.Column(
            "resource_id",
            sa.BigInteger(),
            sa.ForeignKey("resources.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "equipment_id",
            sa.BigInteger(),
            sa.ForeignKey("equipment.id"),
            primary_key=True,
        ),
    )
    op.create_index(
        "ix_resource_equipment_equipment_resource",
        "resource_equipment",
        ["equipment_id", "resource_id"],
    )


def downgrade() -> None:
    op.drop_table("resource_equipment")
    op.drop_table("equipment")
