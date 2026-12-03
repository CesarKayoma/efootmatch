"""Add indexes for common backend queries and foreign keys.

Revision ID: 91d55a6ce3b1
Revises: 8c0c4e6f8d1a
"""
from alembic import op


revision = "91d55a6ce3b1"
down_revision = "8c0c4e6f8d1a"
branch_labels = None
depends_on = None


_INDEXES = (
    ("ix_matches_created_at_id", "matches", ["created_at", "id"]),
    ("ix_matches_man_of_the_match", "matches", ["man_of_the_match"]),
    ("ix_matches_home_team_id", "matches", ["home_team_id"]),
    ("ix_matches_away_team_id", "matches", ["away_team_id"]),
    ("ix_goals_scorer_id", "goals", ["scorer_id"]),
    ("ix_goals_assister_id", "goals", ["assister_id"]),
    ("ix_goals_team_id", "goals", ["team_id"]),
    ("ix_goals_match_id", "goals", ["match_id"]),
    ("ix_players_team_id", "players", ["team_id"]),
)


def upgrade():
    context = op.get_context()
    if context.dialect.name == "postgresql":
        with context.autocommit_block():
            for name, table, columns in _INDEXES:
                op.create_index(
                    name,
                    table,
                    columns,
                    postgresql_concurrently=True,
                )
    else:
        for name, table, columns in _INDEXES:
            op.create_index(name, table, columns)


def downgrade():
    context = op.get_context()
    if context.dialect.name == "postgresql":
        with context.autocommit_block():
            for name, table, _ in reversed(_INDEXES):
                op.drop_index(
                    name,
                    table_name=table,
                    postgresql_concurrently=True,
                )
    else:
        for name, table, _ in reversed(_INDEXES):
            op.drop_index(name, table_name=table)
