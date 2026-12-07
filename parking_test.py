import cv2
import numpy as np
import config
import time

WIDTH = 640
HEIGHT = 480

ROIS = config.BAY_ROIS

# Parking line polygons
LINE_ROIS = {
    "1-2": [
        (169, 195),
        (217, 195),
        (226, 470),
        (181, 470)
    ],
    "2-3": [
        (463, 185),
        (512, 185),
        (517, 280),
        (505, 470),
        (459, 470),
        (469, 280)
    ]
}

LINE_DIFF_THRESHOLD = 30
LINE_AREA_RATIO = 0.15
LINE_STABLE_SECONDS = 1.5

def preprocess(frame):
    gray = cv2.cvtColor(
        frame, cv2.COLOR_BGR2GRAY
    )
    return cv2.GaussianBlur(gray, (5, 5), 0)

reference = cv2.imread(
    "parking_current_empty.png"
)

if reference is None:
    raise RuntimeError("Reference image not found")

reference = cv2.resize(
    reference, (WIDTH, HEIGHT)
)
reference = preprocess(reference)

masks = {}
stable = {}
changed_at = {}

for name, points in LINE_ROIS.items():
    mask = np.zeros(
        (HEIGHT, WIDTH), dtype=np.uint8
    )

    cv2.fillPoly(
        mask,
        [np.array(points, dtype=np.int32)],
        255
    )

    masks[name] = mask > 0
    stable[name] = False
    changed_at[name] = None

cap = cv2.VideoCapture(
    config.USB_CAMERA_INDEX,
    cv2.CAP_V4L2
)

cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)

if not cap.isOpened():
    cap.release()
    raise RuntimeError("Camera open failed")

for _ in range(30):
    cap.read()

try:
    while True:
        ret, frame = cap.read()

        if not ret:
            print("Capture failed")
            break

        frame = cv2.resize(
            frame, (WIDTH, HEIGHT)
        )

        gray = preprocess(frame)
        diff = cv2.absdiff(reference, gray)

        display = frame.copy()
        wrong_bays = set()
        now = time.monotonic()

        # Parking line detection
        for name, points in LINE_ROIS.items():

            ratio = float(np.mean(
                diff[masks[name]]
                > LINE_DIFF_THRESHOLD
            ))

            detected = ratio >= LINE_AREA_RATIO

            if detected == stable[name]:
                changed_at[name] = None

            elif changed_at[name] is None:
                changed_at[name] = now

            elif (
                now - changed_at[name]
                >= LINE_STABLE_SECONDS
            ):
                stable[name] = detected
                changed_at[name] = None

                print(
                    f"Line {name}: "
                    f"{'WRONG' if detected else 'OK'} "
                    f"{ratio*100:.1f}%",
                    flush=True
                )

            if stable[name]:
                wrong_bays.update(
                    map(int, name.split("-"))
                )
                color = (0, 0, 255)
            else:
                color = (0, 255, 255)

            cv2.polylines(
                display,
                [np.array(points, dtype=np.int32)],
                True, color, 2
            )

            x, y = points[0]

            cv2.putText(
                display,
                f"L{name}: {ratio*100:.1f}%",
                (x-20, y-12),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45, color, 1
            )

        # Existing parking bay detection
        for n, roi in ROIS.items():
            x1, y1, x2, y2 = roi

            if n == 3:
                region = preprocess(
                    frame[y1:y2, x1:x2]
                )

                edges = cv2.Canny(
                    region, 20, 50
                )

                ratio = np.mean(edges > 0)
                occupied = ratio >= 0.01

            else:
                region = diff[y1:y2, x1:x2]

                ratio = np.mean(
                    region >
                    config.CAMERA_DIFF_THRESHOLDS[n]
                )

                occupied = ratio >= 0.30

            if n in wrong_bays:
                color = (0, 165, 255)
                status = "WRONG"

            elif occupied:
                color = (0, 0, 255)
                status = "FULL"

            else:
                color = (0, 255, 0)
                status = "EMPTY"

            cv2.rectangle(
                display,
                (x1, y1),
                (x2-1, y2-1),
                color, 2
            )

            cv2.putText(
                display,
                f"{n}: {status} {ratio*100:.1f}%",
                (min(x1, 480), y1-10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45, color, 1
            )

        cv2.imshow(
            "Parking Detection", display
        )

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    cap.release()
    cv2.destroyAllWindows()
