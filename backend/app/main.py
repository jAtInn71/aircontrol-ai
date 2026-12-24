import asyncio
import logging
import queue
import threading
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import actions, db
from .calibration import STEPS, CalibrationError, calibrate
from .engine import Engine
from .gestures import DEFAULT_PROFILE, Profile, LEVEL_ACTIONS, LEVEL_GESTURES
from .sentences import make_sentence
from .signs import TAUGHT, SignModel, evaluate
from .words import MAX_EXAMPLES, WordModel

log = logging.getLogger("aircontrol")
ALLOWED_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}

# Rows waiting to be saved, so the camera never waits for the database.
events: queue.Queue[db.Base | None] = queue.Queue(maxsize=500)


def save_later(row: db.Base) -> None:
    try:
        events.put_nowait(row)
    except queue.Full:
        log.warning("Too much waiting to be saved, dropping an entry")


def write_events() -> None:
    while (row := events.get()) is not None:
        try:
            with Session(db.engine) as s:
                s.add(row)
                s.commit()
        except Exception as exc:
            log.warning("Could not save: %s", exc)


engine = Engine(
    lambda kind, name, detail: save_later(db.ActivityLog(kind=kind, name=name, detail=detail)),
    lambda word, sequence: save_later(db.WordExample(word=word, sequence=sequence)),
)


KEEP_TAKES = 3  # newest recordings kept for each letter


def load_signs(s: Session) -> dict[str, list]:
    takes: dict[str, list] = {}
    for row in s.scalars(select(db.SignTake).order_by(db.SignTake.id)):
        takes.setdefault(row.sign, []).append(row.vectors)
    engine.signs = SignModel({n: [v for t in ts for v in t] for n, ts in takes.items()})
    return takes


def load_settings() -> None:
    db.init_db()
    with Session(db.engine) as s:
        row = s.get(db.SystemSettings, 1)
        engine.camera_index = row.camera_index
        engine.threshold = row.recognition_threshold
        engine.mappings = {m.gesture: m.action for m in s.scalars(select(db.GestureMapping))}
        saved = s.get(db.Calibration, 1)
        engine.profile = Profile(**saved.profile) if saved else DEFAULT_PROFILE
        load_signs(s)


def load_words() -> None:
    with Session(db.engine) as s:
        rows = s.scalars(select(db.WordExample).order_by(db.WordExample.id))
        engine.words = WordModel([(r.word, r.sequence) for r in rows])


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await asyncio.to_thread(load_settings)
        await asyncio.to_thread(load_words)
    except OperationalError:
        log.error("Database is not reachable. Run: docker compose up -d")
    writer = threading.Thread(target=write_events, daemon=True)
    writer.start()
    yield
    await asyncio.to_thread(engine.stop)
    events.put(None)
    await asyncio.to_thread(writer.join, 3)


app = FastAPI(title="AirControl AI", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    """Other websites must not be able to start the camera or show its picture."""
    origin = request.headers.get("origin")
    site = request.headers.get("sec-fetch-site")
    if (origin and origin not in ALLOWED_ORIGINS) or site == "cross-site":
        return JSONResponse({"detail": "Not allowed from this site."}, status_code=403)
    return await call_next(request)


@app.exception_handler(OperationalError)
async def database_down(_: Request, __: OperationalError):
    return JSONResponse(
        {"detail": "The database is not running. Start it with: docker compose up -d"},
        status_code=503,
    )


def session():
    with Session(db.engine) as s:
        yield s


@app.get("/api/health")
def health():
    try:
        with db.engine.connect() as c:
            c.execute(text("select 1"))
        database = True
    except OperationalError:
        database = False
    return {"database": database, "computer_control": actions.SUPPORTED}


@app.post("/api/camera/start")
def camera_start():
    engine.start()
    return engine.snapshot()


@app.post("/api/camera/stop")
def camera_stop():
    engine.stop()
    return engine.snapshot()


class Control(BaseModel):
    enabled: bool


@app.post("/api/control")
def control(body: Control):
    if body.enabled and engine.snapshot()["status"] != "running":
        raise HTTPException(409, "Start the camera first.")
    try:
        engine.set_control(body.enabled)
    except RuntimeError as exc:
        raise HTTPException(403, str(exc))
    return engine.snapshot()


class Mode(BaseModel):
    mode: Literal["media", "mouse", "sign", "words"]


@app.post("/api/mode")
def set_mode(body: Mode):
    engine.set_mode(body.mode)
    return engine.snapshot()


Step = Literal["open_palm", "fist", "point", "pinch_closed", "pinch_open"]
recordings: dict[str, list] = {}
recording_lock = threading.Lock()


@app.get("/api/calibration")
def get_calibration(s: Session = Depends(session)):
    row = s.get(db.Calibration, 1)
    return {"saved": row and {"before": row.before, "after": row.after, "at": row.created_at}}


@app.post("/api/calibration/record/{step}")
def record_step(step: Step):
    recordings[step] = record_hand(40, 8).samples
    return {"ok": True}


def record_hand(count: int, timeout: float):
    if engine.snapshot()["status"] != "running":
        raise HTTPException(409, "Start the camera first.")
    if not recording_lock.acquire(blocking=False):
        raise HTTPException(409, "Another recording is still running.")
    try:
        recording = engine.record(count, timeout)
    finally:
        recording_lock.release()
    if len(recording.samples) < count // 2:
        raise HTTPException(422, "Your hand was not clearly visible. Move into better light and try again.")
    return recording


@app.get("/api/signs")
def get_signs(s: Session = Depends(session)):
    takes = load_signs(s)
    return {"takes": {n: len(t) for n, t in takes.items()}, **evaluate(takes)}


def known_sign(sign: str) -> str:
    if sign not in TAUGHT:
        raise HTTPException(404, "This sign cannot be taught.")
    return sign


@app.post("/api/signs/{sign}")
def teach_sign(sign: str = Depends(known_sign), s: Session = Depends(session)):
    recording = record_hand(60, 10)
    s.add(db.SignTake(sign=sign, vectors=recording.vectors))
    s.flush()
    old = s.scalars(
        select(db.SignTake.id)
        .where(db.SignTake.sign == sign)
        .order_by(db.SignTake.id.desc())
        .offset(KEEP_TAKES)
    ).all()
    s.execute(delete(db.SignTake).where(db.SignTake.id.in_(old)))
    s.commit()
    return get_signs(s)


@app.delete("/api/signs/{sign}")
def forget_sign(sign: str = Depends(known_sign), s: Session = Depends(session)):
    s.execute(delete(db.SignTake).where(db.SignTake.sign == sign))
    s.commit()
    return get_signs(s)


class Word(BaseModel):
    word: str = Field(min_length=1, max_length=40)

    def clean(self) -> str:
        word = " ".join(self.word.lower().split())
        if not word:
            raise HTTPException(422, "Type a word first.")
        return word


@app.get("/api/words")
def get_words():
    with engine.words_lock:
        return {"examples": engine.words.counts(), **engine.words.evaluate()}


@app.post("/api/words/teach")
def teach_word(body: Word):
    snapshot = engine.snapshot()
    if snapshot["status"] != "running" or snapshot["mode"] != "words":
        raise HTTPException(409, "Start the camera first.")
    word = body.clean()
    if engine.words.words.count(word) >= MAX_EXAMPLES:
        raise HTTPException(409, f"\"{word}\" already has {MAX_EXAMPLES} examples. Forget it to start again.")
    engine.teach_word(word)
    return {"ok": True}


@app.post("/api/words/teach/stop")
def stop_teaching():
    engine.teaching = None
    return {"ok": True}


class Confirm(Word):
    id: int


@app.post("/api/words/confirm")
def confirm_word(body: Confirm):
    if not engine.confirm_word(body.id, body.clean()):
        raise HTTPException(409, "That sign is no longer available. Sign it again.")
    return get_words()


@app.post("/api/words/forget")
def forget_word(body: Word, s: Session = Depends(session)):
    word = body.clean()
    s.execute(delete(db.WordExample).where(db.WordExample.word == word))
    s.commit()
    engine.forget_word(word)
    return get_words()


class Words(BaseModel):
    words: list[str] = Field(max_length=50)


@app.post("/api/sentence")
def sentence(body: Words):
    return {"text": make_sentence(body.words)}


@app.post("/api/calibration/finish")
def finish_calibration(s: Session = Depends(session)):
    try:
        result = calibrate(recordings)
    except CalibrationError as exc:
        return {"ok": False, "message": str(exc), "redo": exc.redo}
    s.execute(delete(db.Calibration))
    s.add(
        db.Calibration(
            id=1, profile=result["profile"], before=result["before"], after=result["after"]
        )
    )
    s.commit()
    engine.profile = Profile(**result["profile"])
    recordings.clear()
    return {"ok": True, "changed": result["changed"]}


@app.delete("/api/calibration")
def reset_calibration(s: Session = Depends(session)):
    s.execute(delete(db.Calibration))
    s.commit()
    engine.profile = DEFAULT_PROFILE
    return {"ok": True}


@app.get("/api/levels")
def levels():
    try:
        level, muted = actions.get_volume()
    except Exception as exc:
        raise HTTPException(503, str(exc))
    try:
        brightness = actions.get_brightness()
    except Exception:
        brightness = None  # no built-in screen, for example with the lid closed
    return {"volume": level, "muted": muted, "brightness": brightness}


@app.get("/api/stream")
async def stream(request: Request):
    async def frames():
        seen = -1
        while engine.snapshot()["status"] in ("starting", "running"):
            if await request.is_disconnected():
                return
            jpeg, frame_id = engine.jpeg, engine.frame_id
            if jpeg and frame_id != seen:
                seen = frame_id
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            await asyncio.sleep(0.02)

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@app.websocket("/ws")
async def live(ws: WebSocket):
    if ws.headers.get("origin") not in ALLOWED_ORIGINS:
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        while True:
            await ws.send_json(engine.snapshot())
            await asyncio.sleep(0.1)
    except (WebSocketDisconnect, RuntimeError):
        pass


Gesture = Literal["pinch", "fist", "open_palm", "point", "two_fingers"]
Action = Literal["none", "volume", "brightness", "mute_toggle"]


class SettingsBody(BaseModel):
    camera_index: int = Field(ge=0, le=9)
    recognition_threshold: float = Field(ge=0.5, le=0.95)
    mappings: dict[Gesture, Action]


def read_settings(s: Session) -> dict:
    row = s.get(db.SystemSettings, 1)
    if row is None:
        db.init_db()
        s.expire_all()
        row = s.get(db.SystemSettings, 1)
    return {
        "camera_index": row.camera_index,
        "recognition_threshold": row.recognition_threshold,
        "mappings": {m.gesture: m.action for m in s.scalars(select(db.GestureMapping))},
    }


@app.get("/api/settings")
def get_settings(s: Session = Depends(session)):
    return read_settings(s)


@app.put("/api/settings")
def put_settings(body: SettingsBody, s: Session = Depends(session)):
    for gesture, action in body.mappings.items():
        if action in LEVEL_ACTIONS and gesture not in LEVEL_GESTURES:
            raise HTTPException(422, "Only pinch and two fingers can change volume or brightness.")
    read_settings(s)  # makes sure the rows exist
    row = s.get(db.SystemSettings, 1)
    row.camera_index = body.camera_index
    row.recognition_threshold = body.recognition_threshold
    for gesture, action in body.mappings.items():
        s.merge(db.GestureMapping(gesture=gesture, action=action))
    s.commit()
    load_settings()
    return read_settings(s)


@app.get("/api/activity")
def activity(s: Session = Depends(session)):
    rows = s.scalars(select(db.ActivityLog).order_by(db.ActivityLog.id.desc()).limit(50))
    counts = s.execute(
        select(db.ActivityLog.name, func.count())
        .where(db.ActivityLog.kind == "gesture")
        .group_by(db.ActivityLog.name)
        .order_by(func.count().desc())
    )
    return {
        "recent": [
            {"id": r.id, "kind": r.kind, "name": r.name, "detail": r.detail, "at": r.created_at}
            for r in rows
        ],
        "gesture_counts": [{"name": n, "count": c} for n, c in counts],
    }


@app.delete("/api/activity")
def clear_activity(s: Session = Depends(session)):
    s.execute(delete(db.ActivityLog))
    s.commit()
    return {"ok": True}
