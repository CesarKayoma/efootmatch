import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Goal, Match, Player, Team, User
from app.services.match_service import (
    get_dashboard_stats,
    get_form_context,
    get_leaderboard_stats,
    get_match_or_404,
)
from app.services.team_service import get_teams
from app.time_utils import format_local_date, utc_month_bounds


class DashboardMonthTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {"SECRET_KEY": "test-secret", "DATABASE_URL": "sqlite://"},
        )
        self.environment.start()
        self.app = create_app()
        self.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()

        self.cesar = Team(name="César")
        self.breno = Team(name="Breno")
        db.session.add_all([self.cesar, self.breno])
        db.session.flush()
        self.cesar_player = Player(name="Jogador César", team_id=self.cesar.id)
        self.breno_player = Player(name="Jogador Breno", team_id=self.breno.id)
        self.user = User(
            email="test@example.com",
            password_hash="unused",
            role="admin",
        )
        db.session.add_all([self.cesar_player, self.breno_player, self.user])
        db.session.commit()

        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.user.id)
            session["_fresh"] = True

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()
        self.environment.stop()

    def add_match(self, created_at, home_goals, away_goals):
        match = Match(
            created_at=created_at,
            man_of_the_match=self.cesar_player.id,
            home_team_id=self.cesar.id,
            away_team_id=self.breno.id,
        )
        db.session.add(match)
        db.session.flush()
        db.session.add_all(
            [
                Goal(
                    match_id=match.id,
                    scorer_id=self.cesar_player.id,
                    team_id=self.cesar.id,
                )
                for _ in range(home_goals)
            ]
            + [
                Goal(
                    match_id=match.id,
                    scorer_id=self.breno_player.id,
                    team_id=self.breno.id,
                )
                for _ in range(away_goals)
            ]
        )
        db.session.commit()

    def test_utc_timestamp_is_shown_as_local_game_date(self):
        utc_timestamp = datetime(2026, 11, 14, 1, 0, tzinfo=timezone.utc)
        naive_utc_timestamp = datetime(2026, 11, 14, 1, 0)

        self.assertEqual(format_local_date(utc_timestamp), "13/11/2026")
        self.assertEqual(format_local_date(naive_utc_timestamp), "13/11/2026")

    def test_month_filter_uses_local_calendar_boundaries(self):
        self.add_match(datetime(2026, 11, 1, 2, 59), 0, 1)
        self.add_match(datetime(2026, 11, 1, 3, 0), 1, 0)
        self.add_match(datetime(2026, 11, 14, 1, 0), 2, 1)

        start_at, end_at = utc_month_bounds(datetime(2026, 11, 1).date())
        stats = get_dashboard_stats(start_at=start_at, end_at=end_at)
        leaderboard = get_leaderboard_stats(
            start_at=start_at,
            end_at=end_at,
        )

        self.assertEqual(start_at, datetime(2026, 11, 1, 3, 0))
        self.assertEqual(end_at, datetime(2026, 12, 1, 3, 0))
        self.assertEqual(stats["total_matches"], 2)
        self.assertEqual(stats["cesar_wins"], 2)
        self.assertEqual(stats["breno_wins"], 0)
        self.assertEqual(stats["cesar_goals"], 3)
        self.assertEqual(stats["breno_goals"], 1)
        self.assertEqual(leaderboard["top_scorers"][0]["value"], 3)

        response = self.client.get("/?month=2026-11")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Dados de 11/2026.", response.text)
        self.assertIn("13/11/2026", response.text)
        self.assertNotIn("31/10/2026", response.text)
        self.assertNotIn("0 : 1", response.text)

        match_list = self.client.get("/matches/")
        self.assertIn("13/11/2026", match_list.text)
        self.assertNotIn("14/11/2026", match_list.text)

    def test_leaderboard_uses_one_query_for_all_categories(self):
        self.add_match(datetime(2026, 11, 10), 2, 1)
        statements = []

        def capture_selects(connection, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith(("SELECT", "WITH")):
                statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", capture_selects)
        try:
            leaderboard = get_leaderboard_stats()
        finally:
            event.remove(db.engine, "before_cursor_execute", capture_selects)

        self.assertEqual(len(statements), 1)
        self.assertEqual(leaderboard["top_scorers"][0]["value"], 2)
        self.assertEqual(leaderboard["top_assisters"], [])
        self.assertEqual(leaderboard["top_motm"][0]["value"], 1)
        self.assertEqual(leaderboard["top_participations"][0]["value"], 2)

    def test_team_list_batches_player_loading(self):
        statements = []

        def capture_selects(connection, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith(("SELECT", "WITH")):
                statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", capture_selects)
        try:
            teams = get_teams()
            player_names = [player.name for team in teams for player in team.players]
        finally:
            event.remove(db.engine, "before_cursor_execute", capture_selects)

        self.assertEqual(len(statements), 2)
        self.assertEqual(len(player_names), 2)

    def test_match_detail_eager_loads_related_data(self):
        self.add_match(datetime(2026, 11, 10), 1, 1)
        db.session.expire_all()
        statements = []

        def capture_selects(connection, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith(("SELECT", "WITH")):
                statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", capture_selects)
        try:
            match = get_match_or_404(1, include_details=True)
            detail = (
                match.home_team.name,
                match.away_team.name,
                match.motm_player.name,
                [
                    (goal.team.name, goal.scorer.name)
                    for goal in match.match_goals
                ],
            )
        finally:
            event.remove(db.engine, "before_cursor_execute", capture_selects)

        self.assertEqual(len(statements), 2)
        self.assertEqual(len(detail[3]), 2)

    def test_invalid_month_returns_bad_request(self):
        response = self.client.get("/?month=2026-13")
        self.assertEqual(response.status_code, 400)

    def test_login_loads_the_shared_design_tokens(self):
        login = self.app.test_client().get("/login")
        self.assertEqual(login.status_code, 200)
        self.assertIn("css/tokens.css", login.text)
        self.assertIn("css/login.css", login.text)

    def test_shared_layout_uses_accessible_landmarks_and_static_styles(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            '<a class="skip-link" href="#main-content">Pular para o conteúdo</a>',
            response.text,
        )
        self.assertIn(
            '<nav class="navbar" aria-label="Navegação principal">',
            response.text,
        )
        self.assertIn(
            'aria-current="page">Início</a>',
            response.text,
        )
        self.assertEqual(response.text.count('id="main-content"'), 1)
        self.assertIn("css/tokens.css", response.text)
        self.assertIn("css/app.css", response.text)

        stylesheet = self.client.get("/static/css/app.css")
        self.assertEqual(stylesheet.status_code, 200)
        self.assertIn("@media (prefers-reduced-motion: reduce)", stylesheet.text)
        stylesheet.close()

        for path in ("/matches/", "/matches/new", "/players/", "/teams/"):
            with self.subTest(path=path):
                page = self.client.get(path)
                self.assertEqual(page.status_code, 200)
                self.assertEqual(page.text.count('id="main-content"'), 1)
                if path.startswith("/matches"):
                    self.assertIn(
                        'aria-current="page">Partidas</a>',
                        page.text,
                    )

    def test_dashboard_shows_proportional_team_wins_bars(self):
        self.add_match(datetime(2026, 11, 10), 1, 0)
        self.add_match(datetime(2026, 11, 11), 0, 1)
        self.add_match(datetime(2026, 11, 12), 2, 0)

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            'aria-label="Vitórias: César 2, Breno 1"',
            response.text,
        )
        self.assertIn(
            'class="wins-chart-bar wins-chart-bar-cesar"\n'
            '                        style="height: 100.0%"',
            response.text,
        )
        self.assertIn(
            'class="wins-chart-bar wins-chart-bar-breno"\n'
            '                        style="height: 50.0%"',
            response.text,
        )

    def test_dashboard_chart_renders_when_there_are_no_wins(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn('aria-label="Vitórias: César 0, Breno 0"', response.text)
        self.assertIn('style="height: 0%"', response.text)
        self.assertNotIn("NaN", response.text)

    def test_match_form_focus_order_stays_keyboard_friendly(self):
        response = self.client.get("/matches/new")
        self.assertEqual(response.status_code, 200)

        control_ids = [
            "team-cesar",
            "scorer-input",
            "own-goal-checkbox",
            "add-goal-btn",
            "assist-input",
            "motm-input",
            "submit",
        ]
        positions = [response.text.index(f'id="{control_id}"') for control_id in control_ids]
        self.assertEqual(positions, sorted(positions))

    def test_motm_options_include_the_player_team(self):
        context = get_form_context()

        self.assertEqual(
            context["all_players"],
            [
                {
                    "id": self.cesar_player.id,
                    "name": self.cesar_player.name,
                    "label": "Jogador César - César",
                },
                {
                    "id": self.breno_player.id,
                    "name": self.breno_player.name,
                    "label": "Jogador Breno - Breno",
                },
            ],
        )


if __name__ == "__main__":
    unittest.main()
