from __future__ import annotations

import json
from contextlib import asynccontextmanager
from urllib.parse import quote

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from pickforge_core.model import DraftModel

from .config import get_settings
from .database import SessionLocal, get_db
from .models import BrawlerRecord, MapRecord, SavedDraft
from .schemas import (
    BanRecommendationResponse,
    BrawlerOut,
    DraftRequest,
    EvaluateResponse,
    MapOut,
    RecommendationResponse,
    SavedDraftCreate,
    SavedDraftOut,
    TierEntry,
)
from .seed import seed_database
from .services import RecommendationService, TTLCache, slugify

settings = get_settings()
model = DraftModel(settings.artifact_dir)
service = RecommendationService(model, TTLCache(settings.redis_url))


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_seed:
        with SessionLocal() as db:
            seed_database(db, model)
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Brawl Stars ranked draft recommendations powered by a trained win-probability model.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "model_version": model.model_version,
        "model_type": model.model_type,
        "data_version": model.data_version,
    }


@app.get("/api/v1/model")
def model_info() -> dict:
    return model.metadata


@app.get("/api/v1/maps", response_model=list[MapOut])
def list_maps(db: Session = Depends(get_db)) -> list[MapOut]:
    rows = db.scalars(select(MapRecord).order_by(MapRecord.mode, MapRecord.name)).all()
    if rows:
        return [MapOut(slug=row.slug, name=row.name, mode=row.mode, sets=row.sets) for row in rows]
    return [
        MapOut(slug=slugify(name), name=name, mode=model.stats.modes[i], sets=int(model.stats.map_sets[i]))
        for i, name in enumerate(model.stats.maps)
    ]


@app.get("/api/v1/brawlers", response_model=list[BrawlerOut])
def list_brawlers(db: Session = Depends(get_db)) -> list[BrawlerOut]:
    rows = db.scalars(select(BrawlerRecord).order_by(BrawlerRecord.name)).all()
    if rows:
        return [BrawlerOut(slug=row.slug, name=row.name, image_url=row.image_url) for row in rows]
    return [BrawlerOut(slug=slugify(name), name=name) for name in model.stats.brawlers]


@app.get("/api/v1/maps/{map_name}/tier-list", response_model=list[TierEntry])
def tier_list(map_name: str) -> list[TierEntry]:
    # Accept either the display name or slug from clients.
    resolved = map_name
    if resolved not in service.builder.map_to_idx:
        for name in model.stats.maps:
            if slugify(name) == map_name:
                resolved = name
                break
    try:
        return service.tier_list(resolved)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/v1/drafts/recommend", response_model=RecommendationResponse)
def recommend(request: DraftRequest) -> RecommendationResponse:
    try:
        return service.recommend(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/drafts/evaluate", response_model=EvaluateResponse)
def evaluate(request: DraftRequest) -> EvaluateResponse:
    try:
        return service.evaluate(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/drafts/ban-recommendations", response_model=BanRecommendationResponse)
def ban_recommendations(request: DraftRequest) -> BanRecommendationResponse:
    try:
        return service.ban_recommendations(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/drafts/saved", response_model=SavedDraftOut, status_code=201)
def save_draft(payload: SavedDraftCreate, db: Session = Depends(get_db)) -> SavedDraftOut:
    # Reuse draft validation without requiring a current turn.
    try:
        service._validate(
            DraftRequest(
                map=payload.map,
                ally_picks=payload.ally_picks,
                enemy_picks=payload.enemy_picks,
                bans=payload.bans,
                first_pick_team=payload.first_pick_team,
                current_turn="ally" if len(payload.ally_picks) < 3 else "enemy",
            ),
            allow_complete=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    row = SavedDraft(
        map_name=payload.map,
        ally_picks_json=json.dumps(payload.ally_picks),
        enemy_picks_json=json.dumps(payload.enemy_picks),
        bans_json=json.dumps(payload.bans),
        first_pick_team=payload.first_pick_team,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return SavedDraftOut(
        id=row.id,
        map=row.map_name,
        ally_picks=json.loads(row.ally_picks_json),
        enemy_picks=json.loads(row.enemy_picks_json),
        bans=json.loads(row.bans_json),
        first_pick_team=row.first_pick_team,
    )


@app.get("/api/v1/drafts/saved/{draft_id}", response_model=SavedDraftOut)
def get_saved_draft(draft_id: int, db: Session = Depends(get_db)) -> SavedDraftOut:
    row = db.get(SavedDraft, draft_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Saved draft not found")
    return SavedDraftOut(
        id=row.id,
        map=row.map_name,
        ally_picks=json.loads(row.ally_picks_json),
        enemy_picks=json.loads(row.enemy_picks_json),
        bans=json.loads(row.bans_json),
        first_pick_team=row.first_pick_team,
    )


@app.get("/api/v1/players/{player_tag}")
async def player_lookup(player_tag: str) -> dict:
    """Optional official Brawl Stars API proxy.

    The token stays server-side.  Without BRAWL_STARS_API_TOKEN the endpoint
    deliberately returns 501 instead of pretending personalisation exists.
    """
    if not settings.brawl_stars_api_token:
        raise HTTPException(
            status_code=501,
            detail="Player lookup is not configured. Set BRAWL_STARS_API_TOKEN on the backend.",
        )
    tag = player_tag.strip().upper()
    if not tag.startswith("#"):
        tag = f"#{tag}"
    url = f"{settings.brawl_stars_api_base_url}/players/{quote(tag, safe='')}"
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(
            url,
            headers={"Authorization": f"Bearer {settings.brawl_stars_api_token}"},
        )
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Player not found")
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail="Brawl Stars API request failed")
    return response.json()
