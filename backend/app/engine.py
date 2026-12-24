"""Camera loop: capture, find hands, recognise gestures, trigger actions."""
import logging
import threading
import time
from collections.abc import Callable
from math import dist

import cv2
import mediapipe as mp

from . import actions, pointer
from .camera import CameraError, open_camera
from .config import config
from .dial import Dial
from .gestures import (
    DEFAULT_MAPPINGS, DEFAULT_PROFILE, LEVEL_ACTIONS, LEVEL_GESTURES, WRIST, Point, Stabilizer,
    classify, palm_length, pinch_percent,
)
from .mouse import MouseController
from .signs import SignModel, SignReader, features
from .words import MAX_EXAMPLES, TARGET_EXAMPLES, Face, WordModel, WordReader

log = logging.getLogger("aircontrol")
mp_hands = mp.solutions.hands
mp_faces = mp.solutions.face_detection
mp_draw = mp.solutions.drawing_utils

FIST_HOLD = 0.4  # seconds a fist must be held to mute
# Closing a pinch can look like a fist, so right after one the fist must be held longer.
FIST_HOLD_AFTER_LEVEL = 1.2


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
        self.jobs: dict[str, int | None] = {}  # only the newest value of each action counts
        self.waiting = threading.Condition()
        self.on_result, self.on_error = on_result, on_error
        self.enabled = False

    def submit(self, action: str, value: int | None = None) -> None:
        with self.waiting:
            self.jobs[action] = value
            self.waiting.notify()

    def run(self) -> None:
        while True:
            with self.waiting:
                self.waiting.wait_for(lambda: self.jobs)
                action = next(iter(self.jobs))
                value = self.jobs.pop(action)
            if not self.enabled:  # stopped after this was queued
                continue
            try:
                if action == "volume":
                    actions.set_volume(value or 0)
                    self.on_result(action, f"{value}%")
                elif action == "brightness":
                    actions.set_brightness(value or 0)
                    self.on_result(action, f"{value}%")
                elif action == "mute_toggle":
                    self.on_result(action, "muted" if actions.toggle_mute() else "unmuted")
            except Exception as exc:
                log.warning("Action %s failed: %s", action, exc)
                self.on_error(f"{action}: {exc}")


class Engine:
    def __init__(
        self,
        on_event: Callable[[str, str, str], None],
        on_example: Callable[[str, list], None] = lambda word, sequence: None,
    ):
        self.on_event, self.on_example = on_event, on_example
        self.mappings = dict(DEFAULT_MAPPINGS)
        self.threshold = 0.7
        self.camera_index = 0
        self.mode = "media"
        self.profile = DEFAULT_PROFILE
        self.recording: Recording | None = None
        self.signs = SignModel({})
        self._typed = {"id": 0, "sign": None}
        self._capital = True  # the next letter typed into another app starts a sentence
        self.words = WordModel()
        self.words_lock = threading.Lock()
        self.teaching: dict | None = None  # {"word", "count", "target"}
        self._signed: dict = {"id": 0, "word": None, "guesses": []}
        self._last_sequence = None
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
            "words": None,
        }

    def _set(self, **changes) -> None:
        with self._lock:
            self._state.update(changes)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _action_done(self, action: str, detail: str) -> None:
        self._set(last_action={"name": action, "detail": detail, "at": time.time()}, error=None)
        if action not in LEVEL_ACTIONS:  # these change many times a second; logged on release
            self.on_event("action", action, detail)

    def set_mode(self, mode: str) -> None:
        """Control goes off so a new mode never starts acting by surprise."""
        self.set_control(False)
        self.mode = mode
        self.teaching = None
        self._set(mode=mode, gesture=None, confidence=0.0, pinch=None, sign=None, words=None)

    def set_control(self, enabled: bool) -> None:
        if enabled and self.mode in ("mouse", "sign"):
            pointer.ensure_permission()
        self._capital = True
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

    def teach_word(self, word: str) -> None:
        with self.words_lock:
            count = self.words.words.count(word)
            target = min(count + TARGET_EXAMPLES, MAX_EXAMPLES)
            self.teaching = {"word": word, "count": count, "target": target}

    def add_example(self, word: str, sequence) -> None:
        with self.words_lock:
            self.words.add(word, sequence)
        self.on_example(word, sequence.tolist())

    def confirm_word(self, signed_id: int, word: str) -> bool:
        """The user says what the last sign meant, so it becomes one more example."""
        if signed_id != self._signed["id"] or self._last_sequence is None:
            return False
        sequence, self._last_sequence = self._last_sequence, None
        if self.words.words.count(word) < MAX_EXAMPLES:
            self.add_example(word, sequence)
        return True

    def forget_word(self, word: str) -> None:
        with self.words_lock:
            if self.teaching and self.teaching["word"] == word:
                self.teaching = None
            self.words = self.words.without(word)

    def _read_word(self, reader: WordReader, hands, labels, face, now: float) -> dict:
        sequence = reader.update(hands, labels, face, now)
        teaching = self.teaching
        if sequence is not None:
            if teaching:
                self.add_example(teaching["word"], sequence)
                count = teaching["count"] + 1
                done = count >= teaching["target"]
                teaching = self.teaching = None if done else {**teaching, "count": count}
            else:
                with self.words_lock:
                    word, guesses = self.words.predict(sequence)
                self._last_sequence = sequence
                self._signed = {"id": self._signed["id"] + 1, "word": word, "guesses": guesses}
        return {
            "signing": reader.segmenter.signing,
            "too_long": reader.segmenter.too_long,
            "face": reader.face_visible(now),
            "teaching": teaching,
            "signed": self._signed,
        }

    def _read_sign(self, reader: SignReader, vector, points, now: float) -> dict:
        state = reader.update(self.signs, vector, points if vector else None, now)
        if sign := state.pop("typed"):
            self._typed = {"id": self._typed["id"] + 1, "sign": sign}
            if self.worker.enabled:
                if len(sign) == 1:
                    sign, self._capital = (sign if self._capital else sign.lower()), False
                pointer.type_sign(sign)
        # The page compares the id, so every letter is added exactly once.
        return {**state, "typed": self._typed}

    def _start_dial(self, action: str, now: float) -> Dial | None:
        try:
            level = actions.get_volume()[0] if action == "volume" else actions.get_brightness()
            if level is None:
                raise RuntimeError("This sound output has no volume control. Use its own buttons.")
            return Dial(level, now)
        except Exception as exc:
            log.warning("Cannot read the %s: %s", action, exc)
            self._set(error=str(exc))
            return None

    def _loop(self, cap: cv2.VideoCapture, mouse: MouseController) -> None:
        stabilizer = Stabilizer()
        reader = SignReader()
        word_reader: WordReader | None = None
        current: str | None = None
        smooth: float | None = None
        dial: Dial | None = None
        dial_action = ""
        dial_tried = False
        sent: int | None = None
        level_ended = gesture_started = float("-inf")
        muted = False  # this fist has already muted or unmuted
        last_wrist: Point | None = None
        lost_frames = 0
        failures, fps, previous = 0, 0.0, time.monotonic()

        with mp_hands.Hands(
            max_num_hands=2, min_detection_confidence=0.6, min_tracking_confidence=0.6
        ) as hands, mp_faces.FaceDetection(min_detection_confidence=0.5) as faces:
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
                picture = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                found = hands.process(picture)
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
                sign = words = None
                if self.mode == "words":
                    if word_reader is None:
                        word_reader = WordReader()
                    face = None
                    if detected := faces.process(picture).detections:
                        box = max(
                            (d.location_data.relative_bounding_box for d in detected),
                            key=lambda b: b.width,
                        )
                        face = Face(
                            (box.xmin + box.width / 2) * width,
                            (box.ymin + box.height / 2) * height,
                            max(box.width * width, 1),
                        )
                    sides = [
                        h.classification[0].label for h in found.multi_handedness or []
                    ]
                    words = self._read_word(
                        word_reader, all_points if hand_list else [], sides, face, now
                    )
                else:
                    word_reader = None
                if mouse_mode:
                    sure = points if score >= self.threshold else None
                    mouse.profile = self.profile
                    gesture = mouse.update(
                        sure, (width, height), now, self.worker.enabled
                    )
                    raw = None
                elif self.mode == "words":
                    mouse.release()
                    gesture = raw = None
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

                action = self.mappings.get(gesture or "", "none") if self.mode == "media" else "none"
                controlling = self.worker.enabled
                if dial and (gesture != current or not controlling):  # let go
                    if sent is not None:
                        level = dial.release()
                        if controlling and level != sent:
                            self.worker.submit(dial_action, level)
                            sent = level
                        self.on_event("action", dial_action, f"{sent}%")
                    dial = sent = None
                    level_ended = now
                if gesture != current:
                    current, smooth = gesture, None
                    gesture_started, muted, dial_tried = now, False, False
                    if gesture and not mouse_mode:  # mouse poses change too often to log
                        self.on_event("gesture", gesture, f"{confidence:.0%}")

                if not controlling:
                    dial_tried = False
                elif action == "mute_toggle" and not muted:
                    after_level = gesture_started - level_ended < 0.8
                    if now - gesture_started >= (FIST_HOLD_AFTER_LEVEL if after_level else FIST_HOLD):
                        self.worker.submit("mute_toggle")
                        muted = True
                elif action in LEVEL_ACTIONS and gesture in LEVEL_GESTURES and not dial_tried:
                    dial_action, dial_tried = action, True
                    dial = self._start_dial(action, now)

                if gesture == "pinch" and raw == "pinch":
                    pinch = pinch_percent(points, self.profile)
                    smooth = pinch if smooth is None else smooth * 0.7 + pinch * 0.3
                if dial and raw == gesture:
                    level = (
                        dial.pinch(smooth, now) if gesture == "pinch"
                        else dial.slide(points[WRIST][1], palm_length(points), now)
                    )
                    if dial_action == "brightness":
                        level = max(level, actions.MIN_BRIGHTNESS)
                    if level != (dial.start if sent is None else sent):
                        self.worker.submit(dial_action, level)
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
                    sign=sign, words=words,
                )
