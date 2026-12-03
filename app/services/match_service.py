from sqlalchemy import case, func, literal, or_, select, union_all
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import Goal, Match, Player, Team


class MatchValidationError(Exception):
    """Erro de validação de negócio ao criar/editar uma partida."""
    pass


def _match_detail_options():
    return (
        joinedload(Match.home_team),
        joinedload(Match.away_team),
        joinedload(Match.motm_player),
        selectinload(Match.match_goals).options(
            joinedload(Goal.team),
            joinedload(Goal.scorer),
            joinedload(Goal.assister),
        ),
    )


def _attach_match_scores(matches):
    for match in matches:
        match.home_score = sum(
            1 for goal in match.match_goals
            if goal.team_id == match.home_team_id
        )
        match.away_score = sum(
            1 for goal in match.match_goals
            if goal.team_id == match.away_team_id
        )
    return matches


def _apply_match_period(query, start_at, end_at):
    if start_at is not None:
        query = query.where(Match.created_at >= start_at)
    if end_at is not None:
        query = query.where(Match.created_at < end_at)
    return query


def list_matches(page=1, per_page=10):
    pagination = db.paginate(
        select(Match)
        .options(*_match_detail_options())
        .order_by(Match.created_at.desc(), Match.id.desc()),
        page=page,
        per_page=per_page,
        error_out=False,
    )

    _attach_match_scores(pagination.items)

    return pagination


def get_recent_matches(limit=5, start_at=None, end_at=None):
    query = _apply_match_period(
        select(Match)
        .options(*_match_detail_options())
        .order_by(Match.created_at.desc(), Match.id.desc()),
        start_at,
        end_at,
    )
    matches = db.session.scalars(query.limit(limit)).all()
    return _attach_match_scores(matches)


def get_dashboard_stats(start_at=None, end_at=None):
    match_scores = _apply_match_period(
        select(
            Match.id,
            Team.name.label("home_team_name"),
            func.sum(
                case((Goal.team_id == Match.home_team_id, 1), else_=0)
            ).label("home_score"),
            func.sum(
                case((Goal.team_id == Match.away_team_id, 1), else_=0)
            ).label("away_score"),
        )
        .join(Team, Team.id == Match.home_team_id)
        .outerjoin(Goal, Goal.match_id == Match.id),
        start_at,
        end_at,
    ).group_by(Match.id, Team.name).subquery()

    cesar_score = case(
        (match_scores.c.home_team_name == "César", match_scores.c.home_score),
        else_=match_scores.c.away_score,
    )
    breno_score = case(
        (match_scores.c.home_team_name == "César", match_scores.c.away_score),
        else_=match_scores.c.home_score,
    )
    stats = db.session.execute(
        select(
            func.count(match_scores.c.id),
            func.coalesce(func.sum(case((cesar_score > breno_score, 1), else_=0)), 0),
            func.coalesce(func.sum(case((breno_score > cesar_score, 1), else_=0)), 0),
            func.coalesce(func.sum(case((cesar_score == breno_score, 1), else_=0)), 0),
            func.coalesce(func.sum(cesar_score), 0),
            func.coalesce(func.sum(breno_score), 0),
        )
    ).one()

    return {
        "total_matches": stats[0],
        "cesar_wins": stats[1],
        "breno_wins": stats[2],
        "cesar_goals": stats[4],
        "breno_goals": stats[5],
        "draws": stats[3],
    }


def get_leaderboard_stats(limit=10, start_at=None, end_at=None):
    """
    Calcula os rankings de jogadores pro dashboard:
    artilharia, assistências, MOTM e participações em gol (gols + assistências).

    Gol contra não conta na artilharia pessoal do jogador nem nas participações.
    """
    scorer_query = (
        select(
            literal("top_scorers").label("category"),
            Player.id.label("player_id"),
            Player.name,
            Team.name.label("team_name"),
            func.count(Goal.id).label("value"),
        )
        .join(Goal, Goal.scorer_id == Player.id)
        .join(Match, Match.id == Goal.match_id)
        .join(Team, Team.id == Player.team_id)
        .where(or_(Goal.own_goal.is_(False), Goal.own_goal.is_(None)))
        .group_by(Player.id, Player.name, Team.name)
    )
    assister_query = (
        select(
            literal("top_assisters").label("category"),
            Player.id.label("player_id"),
            Player.name,
            Team.name.label("team_name"),
            func.count(Goal.id).label("value"),
        )
        .join(Goal, Goal.assister_id == Player.id)
        .join(Match, Match.id == Goal.match_id)
        .join(Team, Team.id == Player.team_id)
        .group_by(Player.id, Player.name, Team.name)
    )
    motm_query = (
        select(
            literal("top_motm").label("category"),
            Player.id.label("player_id"),
            Player.name,
            Team.name.label("team_name"),
            func.count(Match.id).label("value"),
        )
        .join(Match, Match.man_of_the_match == Player.id)
        .join(Team, Team.id == Player.team_id)
        .group_by(Player.id, Player.name, Team.name)
    )
    participation_query = (
        select(
            literal("top_participations").label("category"),
            Player.id.label("player_id"),
            Player.name,
            Team.name.label("team_name"),
            func.count(Goal.id).label("value"),
        )
        .join(
            Goal,
            (Goal.scorer_id == Player.id)
            | (Goal.assister_id == Player.id),
        )
        .join(Match, Match.id == Goal.match_id)
        .join(Team, Team.id == Player.team_id)
        .where(
            (Goal.assister_id == Player.id)
            | ((Goal.scorer_id == Player.id)
               & or_(Goal.own_goal.is_(False), Goal.own_goal.is_(None)))
        )
        .group_by(Player.id, Player.name, Team.name)
    )

    scorer_query = _apply_match_period(scorer_query, start_at, end_at)
    assister_query = _apply_match_period(assister_query, start_at, end_at)
    motm_query = _apply_match_period(motm_query, start_at, end_at)
    participation_query = _apply_match_period(
        participation_query, start_at, end_at
    )

    def top_rows(query):
        limited_rows = (
            query.order_by(db.desc("value"), Player.id)
            .limit(limit)
            .subquery()
        )
        return select(
            limited_rows.c.category,
            limited_rows.c.player_id,
            limited_rows.c.name,
            limited_rows.c.team_name,
            limited_rows.c.value,
        )

    ranking_rows = union_all(
        top_rows(scorer_query),
        top_rows(assister_query),
        top_rows(motm_query),
        top_rows(participation_query),
    ).subquery()

    leaderboard = {
        "top_scorers": [],
        "top_assisters": [],
        "top_motm": [],
        "top_participations": [],
    }
    rows = db.session.execute(
        select(
            ranking_rows.c.category,
            ranking_rows.c.name,
            ranking_rows.c.team_name,
            ranking_rows.c.value,
        )
        .order_by(
            ranking_rows.c.category,
            ranking_rows.c.value.desc(),
            ranking_rows.c.player_id,
        )
    )
    for category, player_name, team_name, value in rows:
        leaderboard[category].append(
            {
                "player_name": player_name,
                "team_name": team_name,
                "value": value,
            }
        )

    return leaderboard


# =========================
# CRUD de partidas
# =========================

def get_cesar_breno_teams(load_players=False):
    """Retorna (time_cesar, time_breno). A liga é fixa entre esses dois times."""
    query = select(Team).where(Team.name.in_(("César", "Breno")))
    if load_players:
        query = query.options(selectinload(Team.players))
    teams = {
        team.name: team
        for team in db.session.scalars(query)
    }
    cesar = teams.get("César")
    breno = teams.get("Breno")

    if not cesar or not breno:
        raise MatchValidationError(
            "Times 'César' e 'Breno' precisam existir cadastrados no banco."
        )

    return cesar, breno


def get_match_or_404(match_id, include_details=False):
    options = _match_detail_options() if include_details else ()
    return db.get_or_404(Match, match_id, options=options)


def get_form_context():
    """
    Monta os dados que o template do formulário precisa:
    times fixos, jogadores por time e lista completa de jogadores (pro MOTM).
    """
    cesar, breno = get_cesar_breno_teams(load_players=True)

    players_by_team = {
        cesar.id: [{"id": p.id, "name": p.name} for p in cesar.players],
        breno.id: [{"id": p.id, "name": p.name} for p in breno.players],
    }

    all_players = [
        {
            "id": player["id"],
            "name": player["name"],
            "label": f'{player["name"]} - {team.name}',
        }
        for team in (cesar, breno)
        for player in players_by_team[team.id]
    ]

    return {
        "cesar_team": cesar,
        "breno_team": breno,
        "players_by_team": players_by_team,
        "all_players": all_players,
    }


def _validate_goals(goals, cesar_id, breno_id):
    if not isinstance(goals, list):
        raise MatchValidationError("Formato de gols inválido.")

    valid_team_ids = (cesar_id, breno_id)

    for goal in goals:
        team_id = goal.get("team_id")
        scorer_id = goal.get("scorer_id")
        assister_id = goal.get("assister_id")

        if team_id not in valid_team_ids:
            raise MatchValidationError("Um dos gols tem um time inválido.")

        if not scorer_id:
            raise MatchValidationError("Todo gol precisa de um autor.")

        if assister_id and assister_id == scorer_id:
            raise MatchValidationError(
                "O autor do gol não pode ser também o assistente."
            )


def _replace_goals(match, goals):
    Goal.query.filter_by(match_id=match.id).delete()

    for goal in goals:
        own_goal = bool(goal.get("own_goal", False))

        db.session.add(Goal(
            match_id=match.id,
            team_id=goal["team_id"],
            scorer_id=goal["scorer_id"],
            # Gol contra não carrega assistência
            assister_id=None if own_goal else goal.get("assister_id"),
            own_goal=own_goal,
        ))


def create_match(motm_player_id, goals):
    cesar, breno = get_cesar_breno_teams()
    _validate_goals(goals, cesar.id, breno.id)

    match = Match(
        man_of_the_match=motm_player_id,
        home_team_id=cesar.id,
        away_team_id=breno.id,
    )

    db.session.add(match)
    db.session.flush()  # garante match.id antes de criar os gols

    _replace_goals(match, goals)

    db.session.commit()
    return match


def update_match(match_id, motm_player_id, goals):
    cesar, breno = get_cesar_breno_teams()
    _validate_goals(goals, cesar.id, breno.id)

    match = get_match_or_404(match_id)
    match.man_of_the_match = motm_player_id

    _replace_goals(match, goals)

    db.session.commit()
    return match


def delete_match(match_id):
    match = get_match_or_404(match_id)

    Goal.query.filter_by(match_id=match.id).delete()
    db.session.delete(match)
    db.session.commit()