import sys
import threading

import cv2

from .config import config


class CameraError(RuntimeError):
    pass


def _ensure_mac_permission() -> None:
    """OpenCV cannot show the macOS camera prompt from a background thread."""
    from AVFoundation import AVCaptureDevice, AVMediaTypeVideo

    status = AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeVideo)
    if status == 0:  # not decided yet
        answered = threading.Event()
        AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            AVMediaTypeVideo, lambda granted: answered.set()
        )
        answered.wait(60)
        status = AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeVideo)
    if status != 3:
        raise CameraError(
            "Camera access is not allowed. Open System Settings > Privacy & Security > "
            "Camera, turn it on for the app you started AirControl from (for example "
            "Terminal), then restart AirControl."
        )


def open_camera(index: int) -> cv2.VideoCapture:
    if config.aircontrol_video_source:
        cap = cv2.VideoCapture(config.aircontrol_video_source)
    else:
        if sys.platform == "darwin":
            _ensure_mac_permission()
        cap = cv2.VideoCapture(index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not cap.isOpened():
        cap.release()
        raise CameraError(f"Camera {index} could not be opened. Is another app using it?")
    return cap
