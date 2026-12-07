import cv2
import config

cap = cv2.VideoCapture(
    config.USB_CAMERA_INDEX,
    cv2.CAP_V4L2
)

cases = [
    ("empty", "Remove all cars"),
    ("1", "Park in bay 1"),
    ("2", "Park in bay 2"),
    ("3", "Park in bay 3"),
    ("12", "Park in bays 1 and 2"),
    ("13", "Park in bays 1 and 3"),
    ("23", "Park in bays 2 and 3"),
    ("123", "Park in all bays"),
]

try:
    if not cap.isOpened():
        raise RuntimeError("Camera open failed")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    for _ in range(90):
        ret, frame = cap.read()

    for name, message in cases:
        input(f"\n{message}. Press Enter: ")

        for _ in range(90):
            ret, frame = cap.read()

        if not ret:
            raise RuntimeError("Capture failed")

        frame = cv2.resize(frame, (640, 480))
        filename = f"parking_new_{name}.png"

        if not cv2.imwrite(filename, frame):
            raise RuntimeError("Save failed")

        print(f"Saved: {filename}")

    print("\nAll 8 photos captured!")

finally:
    cap.release()
