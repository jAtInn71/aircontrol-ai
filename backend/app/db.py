from datetime import datetime

from sqlalchemy import JSON, DateTime, String, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .config import config
from .gestures import DEFAULT_MAPPINGS

engine = create_engine(
    config.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 3}
)


class Base(DeclarativeBase):
    pass


class SystemSettings(Base):
    __tablename__ = "system_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    camera_index: Mapped[int] = mapped_column(default=0)
    recognition_threshold: Mapped[float] = mapped_column(default=0.7)


class GestureMapping(Base):
    __tablename__ = "gesture_mappings"
    gesture: Mapped[str] = mapped_column(String(40), primary_key=True)
    action: Mapped[str] = mapped_column(String(40))


class Calibration(Base):
    """One row, present only after the user has calibrated."""

    __tablename__ = "calibration"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile: Mapped[dict] = mapped_column(JSON)
    before: Mapped[dict] = mapped_column(JSON)
    after: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SignTake(Base):
    """One recording of one letter, as measurements of the hand (no pictures)."""

    __tablename__ = "sign_takes"
    id: Mapped[int] = mapped_column(primary_key=True)
    sign: Mapped[str] = mapped_column(String(10), index=True)
    vectors: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WordExample(Base):
    """One example of a word sign, as movement numbers (no pictures)."""

    __tablename__ = "word_examples"
    id: Mapped[int] = mapped_column(primary_key=True)
    word: Mapped[str] = mapped_column(String(40), index=True)
    sequence: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # gesture | action
    name: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


def init_db() -> None:
    """Create missing tables and default rows. Safe to run repeatedly."""
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        if s.get(SystemSettings, 1) is None:
            s.add(SystemSettings(id=1))
        existing = set(s.scalars(select(GestureMapping.gesture)))
        for gesture, action in DEFAULT_MAPPINGS.items():
            if gesture not in existing:
                s.add(GestureMapping(gesture=gesture, action=action))
        s.commit()
