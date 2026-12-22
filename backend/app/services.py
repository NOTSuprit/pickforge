from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any

import numpy as np

from pickforge_core.model import DraftModel

from .schemas import (
    BanRecommendation,
    BanRecommendationResponse,
    DraftRequest,
    EvaluateResponse,
    Recommendation,
    RecommendationResponse,
    TierEntry,
)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or value.lower()


class TTLCache:
    """Small cache abstraction with optional Redis backing.

    Redis is used when REDIS_URL is configured and reachable; otherwise the
    API remains fully functional with an in-process TTL cache.
    """

    def __init__(self, redis_url: str | None = None):
        self._memory: dict[str, tuple[float, Any]] = {}
        self._redis = None
        if redis_url:
            try:
                import redis

                client = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=0.5)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    def get_json(self, key: str) -> Any | None:
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                self._redis = None
        item = self._memory.get(key)
        if not item or item[0] < time.time():
            self._memory.pop(key, None)
            return None
        return item[1]

    def set_json(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl_seconds, json.dumps(value))
                return
            except Exception:
                self._redis = None
        self._memory[key] = (time.time() + ttl_seconds, value)


class RecommendationService:
    def __init__(self, model: DraftModel, cache: TTLCache | None = None):
        self.model = model
        self.stats = model.stats
        self.builder = model.features
        self.cache = cache or TTLCache()

    def _validate(self, request: DraftRequest, allow_complete: bool = False) -> None:
        if request.map not in self.builder.map_to_idx:
            raise ValueError(f"Unknown map: {request.map}")
        all_names = request.ally_picks + request.enemy_picks + request.bans
        unknown = [name for name in all_names if name not in self.builder.brawler_to_idx]
        if unknown:
            raise ValueError(f"Unknown brawler(s): {', '.join(sorted(set(unknown)))}")
        if len(all_names) != len(set(all_names)):
            raise ValueError("A brawler cannot appear more than once across picks and bans")
        if not allow_complete and request.current_turn == "ally" and len(request.ally_picks) >= 3:
            raise ValueError("Ally team is already complete")
        if not allow_complete and request.current_turn == "enemy" and len(request.enemy_picks) >= 3:
            raise ValueError("Enemy team is already complete")

    def tier_list(self, map_name: str) -> list[TierEntry]:
        if map_name not in self.builder.map_to_idx:
            raise ValueError(f"Unknown map: {map_name}")
        cache_key = f"tier:{self.model.data_version}:{map_name}"
        cached = self.cache.get_json(cache_key)
        if cached is not None:
            return [TierEntry(**item) for item in cached]

        map_idx = self.builder.map_to_idx[map_name]
        order = np.argsort(-self.stats.map_win_rate[map_idx])
        entries: list[TierEntry] = []
        for rank, brawler_idx in enumerate(order):
            win_rate = float(self.stats.map_win_rate[map_idx, brawler_idx])
            pick_rate = float(self.stats.map_pick_rate[map_idx, brawler_idx])
            if rank < 8 and win_rate >= 0.54:
                tier = "S"
            elif win_rate >= 0.525:
                tier = "A"
            elif win_rate >= 0.50:
                tier = "B"
            elif win_rate >= 0.475:
                tier = "C"
            else:
                tier = "D"
            entries.append(
                TierEntry(
                    brawler=self.stats.brawlers[brawler_idx],
                    picks=int(self.stats.map_picks[map_idx, brawler_idx]),
                    pick_rate=pick_rate,
                    win_rate=win_rate,
                    tier=tier,
                    trap_pick=pick_rate >= 0.15 and win_rate < 0.46,
                )
            )
        self.cache.set_json(cache_key, [entry.model_dump() for entry in entries], ttl_seconds=3600)
        return entries

    def evaluate(self, request: DraftRequest) -> EvaluateResponse:
        self._validate(request)
        first_pick_ally = request.first_pick_team == "ally"
        ally_probability = self.model.predict_state(
            request.map,
            request.ally_picks,
            request.enemy_picks,
            first_pick_ally,
            request.avg_elo,
        )
        arrays = self.builder.single_state_arrays(
            request.map,
            request.ally_picks,
            request.enemy_picks,
            first_pick_ally,
            request.avg_elo,
        )
        heuristic_edge = float(self.builder.heuristic_probability(*arrays)[0])
        return EvaluateResponse(
            map=request.map,
            ally_win_probability=ally_probability,
            enemy_win_probability=1.0 - ally_probability,
            heuristic_draft_edge=heuristic_edge,
            model_version=self.model.model_version,
            data_version=self.model.data_version,
        )

    def recommend(self, request: DraftRequest) -> RecommendationResponse:
        self._validate(request)
        cache_payload = request.model_dump()
        cache_key = "recommend:" + hashlib.sha256(
            json.dumps(cache_payload, sort_keys=True).encode()
        ).hexdigest()
        cached = self.cache.get_json(cache_key)
        if cached is not None:
            return RecommendationResponse(**cached)

        unavailable = set(request.ally_picks + request.enemy_picks + request.bans)
        candidates = [name for name in self.stats.brawlers if name not in unavailable]

        if request.current_turn == "ally":
            team_picks = request.ally_picks
            opponent_picks = request.enemy_picks
            first_pick_team = request.first_pick_team == "ally"
        else:
            team_picks = request.enemy_picks
            opponent_picks = request.ally_picks
            first_pick_team = request.first_pick_team == "enemy"

        baseline = self.model.predict_state(
            request.map,
            team_picks,
            opponent_picks,
            first_pick_team,
            request.avg_elo,
        )
        probabilities = self.model.predict_candidates(
            request.map,
            team_picks,
            opponent_picks,
            candidates,
            first_pick_team,
            request.avg_elo,
        )

        map_idx = self.builder.map_to_idx[request.map]
        team_codes = self.builder.encode_brawlers(team_picks)
        opponent_codes = self.builder.encode_brawlers(opponent_picks)
        rows: list[Recommendation] = []

        for candidate, probability in zip(candidates, probabilities):
            code = self.builder.brawler_to_idx[candidate]
            map_wr = float(self.stats.map_win_rate[map_idx, code])
            pick_rate = float(self.stats.map_pick_rate[map_idx, code])
            sample_picks = int(self.stats.map_picks[map_idx, code])
            counter_wr = (
                float(np.mean(self.stats.matchup_win_rate[map_idx, code, opponent_codes]))
                if opponent_codes
                else None
            )
            synergy_wr = (
                float(np.mean(self.stats.synergy_win_rate[map_idx, code, team_codes]))
                if team_codes
                else None
            )

            # Keep the old interpretable heuristic visible as Draft Score,
            # while ranking itself comes from the ML probability.
            terms = [(0.50, map_wr)]
            if counter_wr is not None:
                terms.append((0.35, counter_wr))
            if synergy_wr is not None:
                terms.append((0.15, synergy_wr))
            draft_score = sum(weight * value for weight, value in terms) / sum(
                weight for weight, _ in terms
            )

            reasons: list[str] = []
            reasons.append(f"{map_wr:.1%} smoothed win rate on {request.map}")
            if counter_wr is not None:
                reasons.append(
                    f"{counter_wr:.1%} average matchup win rate vs {', '.join(opponent_picks)}"
                )
            if synergy_wr is not None:
                reasons.append(f"{synergy_wr:.1%} average synergy with {', '.join(team_picks)}")
            if pick_rate >= 0.25:
                reasons.append(f"Picked in {pick_rate:.1%} of sets on this map")
            if sample_picks < 1000:
                reasons.append("Lower sample size, so treat the estimate cautiously")

            confidence = "high" if sample_picks >= 5000 else "medium" if sample_picks >= 1000 else "low"
            rows.append(
                Recommendation(
                    rank=0,
                    brawler=candidate,
                    predicted_win_probability=float(probability),
                    probability_delta=float(probability - baseline),
                    draft_score=float(draft_score),
                    map_win_rate=map_wr,
                    pick_rate=pick_rate,
                    counter_win_rate=counter_wr,
                    synergy_win_rate=synergy_wr,
                    sample_picks=sample_picks,
                    confidence=confidence,
                    trap_pick=pick_rate >= 0.15 and map_wr < 0.46,
                    reasons=reasons[:3],
                )
            )

        rows.sort(key=lambda row: row.predicted_win_probability, reverse=True)
        selected = rows[: request.limit]
        for rank, row in enumerate(selected, start=1):
            row.rank = rank

        response = RecommendationResponse(
            map=request.map,
            current_turn=request.current_turn,
            baseline_win_probability=float(baseline),
            recommendations=selected,
            model_version=self.model.model_version,
            model_type=self.model.model_type,
            data_version=self.model.data_version,
        )
        self.cache.set_json(cache_key, response.model_dump(), ttl_seconds=300)
        return response

    def ban_recommendations(self, request: DraftRequest) -> BanRecommendationResponse:
        self._validate(request)
        unavailable = set(request.ally_picks + request.enemy_picks + request.bans)
        candidates = [name for name in self.stats.brawlers if name not in unavailable]
        map_idx = self.builder.map_to_idx[request.map]
        pick_rates = self.stats.map_pick_rate[map_idx]
        max_pick_rate = float(np.max(pick_rates)) or 1.0

        # Threat if the opponent gets the candidate as a first pick.  This is
        # a heuristic because historical ban data is unavailable.
        opponent_probabilities = self.model.predict_candidates(
            request.map,
            [],
            [],
            candidates,
            True,
            request.avg_elo,
        )

        rows: list[BanRecommendation] = []
        for candidate, opponent_probability in zip(candidates, opponent_probabilities):
            code = self.builder.brawler_to_idx[candidate]
            map_wr = float(self.stats.map_win_rate[map_idx, code])
            pick_rate = float(pick_rates[code])
            ban_score = 0.55 * map_wr + 0.25 * (pick_rate / max_pick_rate) + 0.20 * float(
                opponent_probability
            )
            rows.append(
                BanRecommendation(
                    rank=0,
                    brawler=candidate,
                    ban_score=float(ban_score),
                    map_win_rate=map_wr,
                    pick_rate=pick_rate,
                    opponent_first_pick_win_probability=float(opponent_probability),
                    reasons=[
                        f"{map_wr:.1%} smoothed win rate on {request.map}",
                        f"Picked in {pick_rate:.1%} of sets on this map",
                    ],
                )
            )
        rows.sort(key=lambda row: row.ban_score, reverse=True)
        selected = rows[: request.limit]
        for rank, row in enumerate(selected, start=1):
            row.rank = rank
        return BanRecommendationResponse(
            map=request.map,
            recommendations=selected,
            model_version=self.model.model_version,
            data_version=self.model.data_version,
        )
