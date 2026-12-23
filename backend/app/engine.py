"""Camera loop: capture, find hands, recognise gestures, trigger actions."""
import logging
import queue
import threading
import time
from collections.abc import Callable
from math import dist

import cv2
import mediapipe as mp

from . import actions, pointer
from .camera import CameraError, open_camera
from .config import config
from .gestures import (
    DEFAULT_MAPPINGS, DEFAULT_PROFILE, WRIST, Point, Stabilizer, classify, pinch_percent,
)
from .mouse import MouseController
from .signs import SignModel, SignReader, features

log = logging.getLogger("aircontrol")
mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils

TOGGLE_COOLDOWN = 1.5  # seconds
VOLUME_STEP = 2  # ignore smaller changes, they are hand jitter


class Recording:
    """Collects hand positions for one calibration step or one letter."""

    def __init__(self, count: int):
        self.count, self.done = count, threading.Event()
        self.samples: list[list[Point]] = []
        self.vectors: list[list[float]] = []

    def add(self, points: list[Point], vector: list[float]) -> None:
        if not self.done.is_set():
            self.samples.append(points)
            self.vectors.append(vector)
            if len(self.samples) >= self.count:
                self.done.set()


def pick_hand(hands: list[list[Point]], last_wrist: Point | None) -> int:
    """Keeps following the same hand; starts with the one nearest to the camera."""
    if last_wrist:
        return min(range(len(hands)), key=lambda i: dist(hands[i][WRIST], last_wrist))

    def size(p: list[Point]) -> float:
        xs, ys = [x for x, _ in p], [y for _, y in p]
        return (max(xs) - min(xs)) * (max(ys) - min(ys))

    return max(range(len(hands)), key=lambda i: size(hands[i]))


class ActionWorker(threading.Thread):
    """Runs system commands off the camera thread so video never stalls."""

    def __init__(self, on_result: Callable[[str, str], None], on_error: Callable[[str], None]):
        super().__init__(daemon=True)
        self.jobs: queue.Queue[tuple[str, int | None]] = queue.Queue(maxsize=1)
        self.on_result, self.on_error = on_result, on_error
        self.enabled = False

    def submit(self, action: str, value: int | None = None) -> bool:
        try:
            self.jobs.put_nowait((action, value))
            return True
        except queue.Full:
            return False  # still busy; a newer value follows on the next frame

    def run(self) -> None:
        while True:
            action, value = self.jobs.get()
            if not self.enabled:  # stopped after this was queued
                continue
            try:
                if action == "volume":
                    actions.set_volume(value or 0)
                    self.on_result(action, f"{value}%")
                elif action == "mute_toggle":
                    self.on_result(action, "muted" if actions.toggle_mute() else "unmuted")
            except Exception as exc:
                log.warning("Action %s failed: %s", action, exc)
                self.on_error(f"{action}: {exc}")


class Engine:
    def __init__(self, on_event: Callable[[str, str, str], None]):
        self.on_event = on_event
        self.mappings = dict(DEFAULT_MAPPINGS)
        self.threshold = 0.7
        self.camera_index = 0
        self.mode = "media"
        self.profile = DEFAULT_PROFILE
        self.recording: Recording | None = None
        self.signs = SignModel({})
        self._typed = {"id": 0, "sign": None}
        self.pointer = pointer.MacPointer()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.jpeg: bytes | None = None
        self.frame_id = 0
        self._state = {
            "mode": self.mode, "control_enabled": False, "last_action": None,
            **self._idle("stopped"),
        }
        self.worker = ActionWorker(self._action_done, lambda m: self._set(error=m))
        self.worker.start()

    @staticmethod
    def _idle(status: str, error: str | None = None) -> dict:
        return {
            "status": status, "error": error, "fps": 0, "hands": 0,
            "gesture": None, "confidence": 0.0, "pinch": None, "sign": None,
        }

    def _set(self, **changes) -> None:
        with self._lock:
            self._state.update(changes)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _action_done(self, action: str, detail: str) -> None:
        self._set(last_action={"name": action, "detail": detail, "at": time.time()}, error=None)
        if action != "volume":  # volume changes many times a second; logged on release
            self.on_event("action", action, detail)

    def set_mode(self, mode: str) -> None:
        """Control goes off so a new mode never starts acting by surprise."""
        self.set_control(False)
        self.mode = mode
        self._set(mode=mode, gesture=None, confidence=0.0, pinch=None, sign=None)

    def set_control(self, enabled: bool) -> None:
        if enabled and self.mode in ("mouse", "sign"):
            pointer.ensure_permission()
        self.worker.enabled = enabled
        self._set(control_enabled=enabled)

    def record(self, count: int = 40, timeout: float = 8) -> Recording:
        """Waits until the camera has seen a hand in `count` frames, or the time is up."""
        self.set_control(False)
        recording = self.recording = Recording(count)
        recording.done.wait(timeout)
        recording.done.set()
        self.recording = None
        return recording

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._state.update(self._idle("starting"))
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """Emergency stop: control goes off first, then the camera."""
        self.set_control(False)
        self._stop.set()
        thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout=3)

    def _run(self) -> None:
        error = None
        cap = None
        try:
            cap = open_camera(self.camera_index)
            mouse = MouseController(self.pointer, lambda name: self._action_done(name, ""))
            try:
                self._loop(cap, mouse)
            finally:
                mouse.release()  # never leave the mouse button pressed
        except CameraError as exc:
            error = str(exc)
        except Exception:
            log.exception("Camera loop crashed")
            error = "The camera stopped unexpectedly. See the backend log for details."
        finally:
            if cap is not None:
                cap.release()
            self.jpeg = None
            if error:
                self.set_control(False)
            self._set(**self._idle("error" if error else "stopped", error))

    def _read_sign(self, reader: SignReader, vector, points, now: float) -> dict:
        state = reader.update(self.signs, vector, points if vector else None, now)
        if sign := state.pop("typed"):
            self._typed = {"id": self._typed["id"] + 1, "sign": sign}
            if self.worker.enabled:
                pointer.type_sign(sign)
        # The page compares the id, so every letter is added exactly once.
        return {**state, "typed": self._typed}

    def _loop(self, cap: cv2.VideoCapture, mouse: MouseController) -> None:
        stabilizer = Stabilizer()
        reader = SignReader()
        current: str | None = None
        smooth: float | None = None
        sent: int | None = None
        last_toggle = 0.0
        last_wrist: Point | None = None
        lost_frames = 0
        failures, fps, previous = 0, 0.0, time.monotonic()

        with mp_hands.Hands(
            max_num_hands=2, min_detection_confidence=0.6, min_tracking_confidence=0.6
        ) as hands:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    if config.aircontrol_video_source:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # loop the test video
                    failures += 1
                    if failures > 30:
                        raise CameraError("The camera stopped sending pictures. Is it still connected?")
                    time.sleep(0.03)
                    continue
                failures = 0

                frame = cv2.flip(frame, 1)
                height, width = frame.shape[:2]
                found = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                hand_list = found.multi_hand_landmarks or []
                for hand in hand_list:
                    mp_draw.draw_landmarks(frame, hand, mp_hands.HAND_CONNECTIONS)

                raw = points = vector = None
                score = 0.0
                if hand_list:  # one hand controls; a second one is only drawn
                    all_points = [
                        [(lm.x * width, lm.y * height) for lm in h.landmark] for h in hand_list
                    ]
                    chosen = pick_hand(all_points, last_wrist)
                    points, lost_frames = all_points[chosen], 0
                    last_wrist = points[WRIST]
                    score = found.multi_handedness[chosen].classification[0].score
                    if score >= self.threshold:
                        raw = classify(points, self.profile)
                        if self.recording or self.mode == "sign":
                            vector = features(hand_list[chosen].landmark, width, height)
                        if recording := self.recording:
                            recording.add(points, vector)
                else:
                    lost_frames += 1
                    if lost_frames > 15:
                        last_wrist = None

                now = time.monotonic()
                mouse_mode = self.mode == "mouse"
                sign_mode = self.mode == "sign"
                sign = None
                if mouse_mode:
                    sure = points if score >= self.threshold else None
                    mouse.profile = self.profile
                    gesture = mouse.update(
                        sure, (width, height), now, self.worker.enabled
                    )
                    raw = None
                elif sign_mode:
                    mouse.release()
                    gesture = raw = None
                    if self.recording:
                        reader.reset()
                    else:
                        sign = self._read_sign(reader, vector, points, now)
                else:
                    mouse.release()
                    gesture = stabilizer.update(raw)
                confidence = round(score, 2)

                action = "none" if mouse_mode or sign_mode else self.mappings.get(gesture or "", "none")
                if gesture != current:
                    if sent is not None:  # the volume gesture was released
                        self.on_event("action", "volume", f"{sent}%")
                    smooth = sent = None
                    current = gesture
                    if gesture and not mouse_mode:  # mouse poses change too often to log
                        self.on_event("gesture", gesture, f"{confidence:.0%}")
                    if (
                        action == "mute_toggle"
                        and self.worker.enabled
                        and now - last_toggle > TOGGLE_COOLDOWN
                        and self.worker.submit("mute_toggle")
                    ):
                        last_toggle = now

                pinch = pinch_percent(points, self.profile) if points and raw == "pinch" else None
                if gesture == "pinch" and pinch is not None:
                    smooth = pinch if smooth is None else smooth * 0.7 + pinch * 0.3
                    level = round(smooth)
                    if (
                        action == "volume"
                        and self.worker.enabled
                        and (sent is None or abs(level - sent) >= VOLUME_STEP)
                        and self.worker.submit("volume", level)
                    ):
                        sent = level

                fps = fps * 0.9 + (1 / max(now - previous, 1e-3)) * 0.1
                previous = now
                encoded, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if encoded:
                    self.jpeg = jpg.tobytes()
                    self.frame_id += 1
                self._set(
                    status="running", fps=round(fps), hands=len(hand_list), gesture=gesture,
                    confidence=confidence if gesture else 0.0,
                    pinch=round(smooth) if smooth is not None else None,
                    sign=sign,
                )
