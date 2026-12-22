from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MapRecord(Base):
    __tablename__ = "maps"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    mode: Mapped[str] = mapped_column(String(80), index=True)
    sets: Mapped[int] = mapped_column(Integer, default=0)

    stats: Mapped[list["BrawlerMapStat"]] = relationship(back_populates="map")


class BrawlerRecord(Base):
    __tablename__ = "brawlers"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    stats: Mapped[list["BrawlerMapStat"]] = relationship(back_populates="brawler")


class BrawlerMapStat(Base):
    __tablename__ = "brawler_map_stats"
    __table_args__ = (UniqueConstraint("map_id", "brawler_id", name="uq_map_brawler"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    map_id: Mapped[int] = mapped_column(ForeignKey("maps.id"), index=True)
    brawler_id: Mapped[int] = mapped_column(ForeignKey("brawlers.id"), index=True)
    picks: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    pick_rate: Mapped[float] = mapped_column(Float, default=0.0)
    win_rate: Mapped[float] = mapped_column(Float, default=0.5)
    data_version: Mapped[str] = mapped_column(String(120), index=True)

    map: Mapped[MapRecord] = relationship(back_populates="stats")
    brawler: Mapped[BrawlerRecord] = relationship(back_populates="stats")


class ModelVersionRecord(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(120), unique=True)
    model_type: Mapped[str] = mapped_column(String(120))
    data_version: Mapped[str] = mapped_column(String(160))
    metrics_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedDraft(Base):
    __tablename__ = "saved_drafts"

    id: Mapped[int] = mapped_column(primary_key=True)
    map_name: Mapped[str] = mapped_column(String(120))
    ally_picks_json: Mapped[str] = mapped_column(Text, default="[]")
    enemy_picks_json: Mapped[str] = mapped_column(Text, default="[]")
    bans_json: Mapped[str] = mapped_column(Text, default="[]")
    first_pick_team: Mapped[str] = mapped_column(String(20), default="ally")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
