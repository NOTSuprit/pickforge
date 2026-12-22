from typing import Literal

from pydantic import BaseModel, Field, field_validator

Team = Literal["ally", "enemy"]


class MapOut(BaseModel):
    slug: str
    name: str
    mode: str
    sets: int


class BrawlerOut(BaseModel):
    slug: str
    name: str
    image_url: str | None = None


class TierEntry(BaseModel):
    brawler: str
    picks: int
    pick_rate: float
    win_rate: float
    tier: str
    trap_pick: bool


class DraftRequest(BaseModel):
    map: str
    ally_picks: list[str] = Field(default_factory=list, max_length=3)
    enemy_picks: list[str] = Field(default_factory=list, max_length=3)
    bans: list[str] = Field(default_factory=list, max_length=6)
    first_pick_team: Team = "ally"
    current_turn: Team = "ally"
    avg_elo: float = Field(default=14.66, ge=0, le=30)
    limit: int = Field(default=10, ge=1, le=109)

    @field_validator("ally_picks", "enemy_picks", "bans", mode="before")
    @classmethod
    def normalise_names(cls, value):
        if value is None:
            return []
        return [str(item).strip().upper() for item in value]


class Recommendation(BaseModel):
    rank: int
    brawler: str
    predicted_win_probability: float
    probability_delta: float
    draft_score: float
    map_win_rate: float
    pick_rate: float
    counter_win_rate: float | None
    synergy_win_rate: float | None
    sample_picks: int
    confidence: Literal["high", "medium", "low"]
    trap_pick: bool
    reasons: list[str]


class RecommendationResponse(BaseModel):
    map: str
    current_turn: Team
    baseline_win_probability: float
    recommendations: list[Recommendation]
    model_version: str
    model_type: str
    data_version: str


class EvaluateResponse(BaseModel):
    map: str
    ally_win_probability: float
    enemy_win_probability: float
    heuristic_draft_edge: float
    model_version: str
    data_version: str


class BanRecommendation(BaseModel):
    rank: int
    brawler: str
    ban_score: float
    map_win_rate: float
    pick_rate: float
    opponent_first_pick_win_probability: float
    reasons: list[str]


class BanRecommendationResponse(BaseModel):
    map: str
    recommendations: list[BanRecommendation]
    model_version: str
    data_version: str


class SavedDraftCreate(BaseModel):
    map: str
    ally_picks: list[str] = Field(default_factory=list, max_length=3)
    enemy_picks: list[str] = Field(default_factory=list, max_length=3)
    bans: list[str] = Field(default_factory=list, max_length=6)
    first_pick_team: Team = "ally"


class SavedDraftOut(SavedDraftCreate):
    id: int
