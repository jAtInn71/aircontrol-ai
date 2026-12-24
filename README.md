# AirControl AI

Control your computer with hand gestures. Requirements and roadmap: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Run it

You need Docker Desktop (running), Python 3.12 and Node.js. In this folder:

```bash
./start.sh
```

Open http://localhost:5173 and press **Start camera**. Press Ctrl+C in the terminal to stop.
The database keeps running in Docker; stop it with `docker compose stop`. Saved data is kept.

## Modes

- **Media:** pinch changes the volume, two fingers moved up or down change the screen brightness, and a fist held for a moment mutes or unmutes. You can change this in Settings.
- **Mouse:** move, click, double-click, drag, right-click and scroll. The Control page shows each gesture.

Switching mode always turns computer control off. Gestures change nothing until you press **Turn control on**.

## Words and sentences

Open **Sign** > **Words and sentences**. Choose a word, sign it 5 times and lower your hands after each one.
Then sign word by word, lowering your hands in between. The words become a simple sentence that can be spoken.
When the app is unsure it offers its best guesses; your choice is kept as a new example.

It recognises only the words you taught it. It is not a sign language translator.

## Finger-spelling (ASL letters)

Open **Sign** > **Letters**, start the camera and press **Teach remaining**. The app learns each letter from your own hand.
Then hold a letter still for about a second to add it to the text. Lower your hand to repeat a letter.
J is the I shape drawn as a hook; Z is drawn as a zigzag.
**Type into other apps too** needs Accessibility access, like Mouse mode.

The hand pictures are original drawings in `frontend/src/HandShape.tsx`. They are simplified; check signs with a Deaf signer.

## Calibration

Open **Calibrate** and hold five hand shapes. The app fits its limits to your hand, checks them on frames
it did not use for fitting, and tells you which shape to repeat if two look alike.

## macOS permissions

The first time, macOS asks for camera access for the app you started it from (for example Terminal).
Mouse mode also needs **Accessibility** access for the same app (System Settings > Privacy & Security).
Restart AirControl after allowing it.

## Parts

| Part | Where it runs | Address |
|---|---|---|
| PostgreSQL | Docker | 127.0.0.1:5433 |
| OpenCV + MediaPipe engine, FastAPI | Directly on the computer | 127.0.0.1:8010 |
| React dashboard | Directly on the computer | localhost:5173 |

The engine is not in Docker because containers on a Mac cannot reach the webcam or change the volume.

## Tests

```bash
cd backend && .venv/bin/python -m pytest
```

To run without a webcam, set `AIRCONTROL_VIDEO_SOURCE=/path/to/video` before starting.

## License

[MIT](LICENSE)
