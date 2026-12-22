from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from pickforge_core.model import DraftModel

from .database import Base, engine
from .models import BrawlerMapStat, BrawlerRecord, MapRecord, ModelVersionRecord
from .services import slugify


def seed_database(db: Session, model: DraftModel) -> None:
    """Create tables and seed reference/aggregate data from model artifacts."""
    Base.metadata.create_all(bind=engine)
    stats = model.stats

    existing_maps = {row.name: row for row in db.scalars(select(MapRecord)).all()}
    map_records: dict[str, MapRecord] = {}
    for idx, name in enumerate(stats.maps):
        record = existing_maps.get(name)
        if record is None:
            record = MapRecord(slug=slugify(name), name=name, mode=stats.modes[idx])
            db.add(record)
        record.mode = stats.modes[idx]
        record.sets = int(stats.map_sets[idx])
        map_records[name] = record

    existing_brawlers = {row.name: row for row in db.scalars(select(BrawlerRecord)).all()}
    brawler_records: dict[str, BrawlerRecord] = {}
    for name in stats.brawlers:
        record = existing_brawlers.get(name)
        if record is None:
            record = BrawlerRecord(slug=slugify(name), name=name)
            db.add(record)
        brawler_records[name] = record
    db.flush()

    existing_stats = {
        (row.map_id, row.brawler_id): row for row in db.scalars(select(BrawlerMapStat)).all()
    }
    for map_idx, map_name in enumerate(stats.maps):
        map_record = map_records[map_name]
        for brawler_idx, brawler_name in enumerate(stats.brawlers):
            brawler_record = brawler_records[brawler_name]
            key = (map_record.id, brawler_record.id)
            row = existing_stats.get(key)
            if row is None:
                row = BrawlerMapStat(map_id=map_record.id, brawler_id=brawler_record.id)
                db.add(row)
            row.picks = int(stats.map_picks[map_idx, brawler_idx])
            row.wins = int(stats.map_wins[map_idx, brawler_idx])
            row.pick_rate = float(stats.map_pick_rate[map_idx, brawler_idx])
            row.win_rate = float(stats.map_win_rate[map_idx, brawler_idx])
            row.data_version = model.data_version

    version = db.scalar(
        select(ModelVersionRecord).where(ModelVersionRecord.version == model.model_version)
    )
    if version is None:
        version = ModelVersionRecord(version=model.model_version)
        db.add(version)
    version.model_type = model.model_type
    version.data_version = model.data_version
    version.metrics_json = json.dumps(model.metadata.get("metrics", {}))
    db.commit()
