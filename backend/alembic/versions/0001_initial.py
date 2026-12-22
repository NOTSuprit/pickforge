"""Initial PickForge schema."""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "maps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(120), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("mode", sa.String(80), nullable=False),
        sa.Column("sets", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_maps_slug", "maps", ["slug"])
    op.create_index("ix_maps_mode", "maps", ["mode"])
    op.create_table(
        "brawlers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(120), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("image_url", sa.String(500), nullable=True),
    )
    op.create_index("ix_brawlers_slug", "brawlers", ["slug"])
    op.create_table(
        "brawler_map_stats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("map_id", sa.Integer(), sa.ForeignKey("maps.id"), nullable=False),
        sa.Column("brawler_id", sa.Integer(), sa.ForeignKey("brawlers.id"), nullable=False),
        sa.Column("picks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wins", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pick_rate", sa.Float(), nullable=False, server_default="0"),
        sa.Column("win_rate", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("data_version", sa.String(120), nullable=False),
        sa.UniqueConstraint("map_id", "brawler_id", name="uq_map_brawler"),
    )
    op.create_index("ix_brawler_map_stats_map_id", "brawler_map_stats", ["map_id"])
    op.create_index("ix_brawler_map_stats_brawler_id", "brawler_map_stats", ["brawler_id"])
    op.create_index("ix_brawler_map_stats_data_version", "brawler_map_stats", ["data_version"])
    op.create_table(
        "model_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version", sa.String(120), nullable=False, unique=True),
        sa.Column("model_type", sa.String(120), nullable=False),
        sa.Column("data_version", sa.String(160), nullable=False),
        sa.Column("metrics_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "saved_drafts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("map_name", sa.String(120), nullable=False),
        sa.Column("ally_picks_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("enemy_picks_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("bans_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("first_pick_team", sa.String(20), nullable=False, server_default="ally"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("saved_drafts")
    op.drop_table("model_versions")
    op.drop_table("brawler_map_stats")
    op.drop_table("brawlers")
    op.drop_table("maps")
