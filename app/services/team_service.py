from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import Team


def get_teams():
    return db.session.scalars(
        select(Team).options(selectinload(Team.players))
    ).all()


def get_team(team_id):
    return Team.query.get_or_404(team_id)