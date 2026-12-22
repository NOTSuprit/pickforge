import os
import tempfile
from pathlib import Path

# Configure an isolated SQLite database before importing the app.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["AUTO_SEED"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_health_maps_and_recommendations():
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        maps = client.get("/api/v1/maps")
        assert maps.status_code == 200
        assert len(maps.json()) == 24

        response = client.post(
            "/api/v1/drafts/recommend",
            json={
                "map": "Kaboom Canyon",
                "ally_picks": [],
                "enemy_picks": ["EDGAR", "COLETTE"],
                "bans": [],
                "first_pick_team": "enemy",
                "current_turn": "ally",
                "limit": 5,
            },
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert len(payload["recommendations"]) == 5
        assert payload["recommendations"][0]["rank"] == 1
        assert 0 < payload["recommendations"][0]["predicted_win_probability"] < 1


def test_evaluate_bans_tier_list_and_saved_draft():
    with TestClient(app) as client:
        payload = {
            "map": "Kaboom Canyon",
            "ally_picks": ["MELODIE"],
            "enemy_picks": ["EDGAR"],
            "bans": ["NORI"],
            "first_pick_team": "ally",
            "current_turn": "enemy",
            "limit": 5,
        }
        evaluated = client.post("/api/v1/drafts/evaluate", json=payload)
        assert evaluated.status_code == 200, evaluated.text
        assert abs(
            evaluated.json()["ally_win_probability"]
            + evaluated.json()["enemy_win_probability"]
            - 1.0
        ) < 1e-9

        bans = client.post("/api/v1/drafts/ban-recommendations", json=payload)
        assert bans.status_code == 200, bans.text
        assert len(bans.json()["recommendations"]) == 5

        tier = client.get("/api/v1/maps/kaboom-canyon/tier-list")
        assert tier.status_code == 200, tier.text
        assert len(tier.json()) == 109

        saved = client.post(
            "/api/v1/drafts/saved",
            json={
                "map": "Kaboom Canyon",
                "ally_picks": ["MELODIE"],
                "enemy_picks": ["EDGAR"],
                "bans": ["NORI"],
                "first_pick_team": "ally",
            },
        )
        assert saved.status_code == 201, saved.text
        fetched = client.get(f"/api/v1/drafts/saved/{saved.json()['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["ally_picks"] == ["MELODIE"]


def test_invalid_draft_is_rejected():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/drafts/recommend",
            json={
                "map": "Kaboom Canyon",
                "ally_picks": ["EDGAR"],
                "enemy_picks": ["EDGAR"],
                "current_turn": "ally",
            },
        )
        assert response.status_code == 422
