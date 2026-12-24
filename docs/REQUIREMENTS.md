# AirControl AI: requirements

## Goal
Control a computer with hand gestures and voice, and turn a defined set of Indian Sign Language (ISL)
signs into text and speech. Everything runs on the user's own computer.

## Version 1: gesture web app (built)
- Live webcam picture with 21 landmarks per hand, up to two hands (the first one controls)
- Gestures: pinch, fist, open palm, point, two fingers
- Actions: change volume (pinch), change brightness of the Mac's own screen (two fingers up or down), mute or unmute (fist)
- Levels start from the current value, glide, and ignore the movement of letting go
- Choose the action for each gesture, the minimum confidence and the camera
- Activity history and gesture counts in PostgreSQL
- Computer control is off until switched on; "Stop everything" turns off control and camera

## Version 2: Mouse mode (built)
- Move (point), click and double-click (thumb + index), drag (hold the pinch), right-click (thumb + middle)
- Scroll (two fingers): raise or lower the hand from its starting height; further is faster
- The mouse button is released if the hand disappears, control is turned off or the camera stops
- Main display only

## Version 3: accuracy (built)
- Guided calibration with five hand shapes, stored as finger measurements only
- Before and after accuracy, measured on the half of the recording not used for fitting
- Gestures survive brief detection misses; the same hand keeps control when a second one appears

## Version 4: finger-spelling (built)
- 26 one-handed ASL letters, plus optional Space and Delete signs, taught by the user
- J and Z are recognised by movement
- Text box with copy and speech, and optional typing into other apps
- Hand measurements are stored; pictures and signed text are not

## Version 5: words and sentences (built)
- Word signs with movement, one or two hands, placed relative to the face; any sign language
- Taught by the user: 5 examples, recognised from 3; corrections become new examples
- Signed words become a simple English sentence with speech and a conversation box
- Works word by word (hands down in between), not on continuous signing

## Next versions
1. Media keys
2. Voice commands
3. ISL vocabulary recorded with Deaf signers, tested with people the app has not seen; continuous signing
4. Windows adapter
5. Desktop app window and installers

## Decisions
| Topic | Decision | Reason |
|---|---|---|
| Docker | Database only | Containers on a Mac cannot use the webcam or system volume |
| Recognition | Rules on landmarks | No training data needed for these gestures |
| Same gesture for two actions | Separate Media and Mouse modes | The original spec used pinch for volume and click |
| Users table | Left out | One person per computer, no login |
| Video | Never saved | Privacy |

## Not decided yet
- Purpose (college, portfolio, product) and deadline
- ISL dataset, and which signs to support first
- Whether this gets its own Git repository

## Limits
- Accuracy with real people, lighting and backgrounds has not been measured yet.
- ISL also uses the face and body. The first ISL version recognises listed signs, not full sentences.
