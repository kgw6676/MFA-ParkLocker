import config
from pathlib import Path


class Camera:
    def __init__(self):
        self.observations = {
            n: False
            for n in range(1, config.NUM_BAYS + 1)
        }

        self.stable = self.observations.copy()
        self.counts = {
            n: 0 for n in self.observations
        }

        self.ratios = {
            n: 0.0 for n in self.observations
        }

        self.wrong_bays = set()
        self.line_stable = {}
        self.line_changed_at = {}
        self.line_masks = {}
        self.baseline = None
        self.cap = None

        if not config.CAMERA_SIMULATION:
            import cv2
            import numpy as np

            self.cv2 = cv2
            self.np = np

            path = Path(__file__).resolve().parent
            path = path / config.CAMERA_BASELINE

            reference = cv2.imread(str(path))

            if reference is None:
                raise RuntimeError(
                    '빈 주차장 기준 이미지가 없습니다.'
                )

            self.baseline = self.preprocess(reference)

            for name, points in config.LINE_ROIS.items():
                mask = np.zeros(
                    (config.CAMERA_HEIGHT,
                     config.CAMERA_WIDTH),
                    dtype=np.uint8
                )

                cv2.fillPoly(
                    mask,
                    [np.array(points, dtype=np.int32)],
                    255
                )

                self.line_masks[name] = mask > 0
                self.line_stable[name] = False
                self.line_changed_at[name] = None

            self.cap = cv2.VideoCapture(
                config.USB_CAMERA_INDEX,
                cv2.CAP_V4L2
            )

            self.cap.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                config.CAMERA_WIDTH
            )

            self.cap.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                config.CAMERA_HEIGHT
            )

            if not self.cap.isOpened():
                self.cap.release()
                raise RuntimeError(
                    'USB 카메라를 열 수 없습니다.'
                )

            # Allow camera exposure to stabilize.
            for _ in range(90):
                ok, frame = self.cap.read()

            if not ok:
                self.cap.release()
                raise RuntimeError(
                    'USB 카메라 초기 촬영 실패'
                )

            print(
                'Parking camera ready',
                flush=True
            )

    def preprocess(self, frame):
        cv2 = self.cv2

        frame = cv2.resize(
            frame,
            (
                config.CAMERA_WIDTH,
                config.CAMERA_HEIGHT
            )
        )

        gray = cv2.cvtColor(
            frame, cv2.COLOR_BGR2GRAY
        )

        return cv2.GaussianBlur(
            gray, (5, 5), 0
        )

    def calibrate_empty(self):
        # Call only when all bays are empty.
        if config.CAMERA_SIMULATION:
            return True

        ok, frame = self.cap.read()

        if not ok:
            raise RuntimeError(
                '기준 영상 촬영 실패'
            )

        self.baseline = self.preprocess(frame)
        return True

    def predict(self):
        if config.CAMERA_SIMULATION:
            return self.observations.copy()

        cv2 = self.cv2
        np = self.np

        ok, frame = self.cap.read()

        if not ok:
            raise RuntimeError(
                'USB 카메라 프레임 읽기 실패'
            )

        frame = cv2.resize(
            frame,
            (
                config.CAMERA_WIDTH,
                config.CAMERA_HEIGHT
            )
        )

        gray = self.preprocess(frame)

        diff = cv2.absdiff(
            self.baseline, gray
        )

        self.detect_wrong_parking(gray)

        result = {}

        for number, roi in config.BAY_ROIS.items():
            x1, y1, x2, y2 = roi

            if number == 3:
                region = cv2.cvtColor(
                    frame[y1:y2, x1:x2],
                    cv2.COLOR_BGR2GRAY
                )

                region = cv2.GaussianBlur(
                    region, (5, 5), 0
                )

                edges = cv2.Canny(
                    region,
                    config.CAMERA_EDGE_LOW,
                    config.CAMERA_EDGE_HIGH
                )

                ratio = float(
                    np.mean(edges > 0)
                )

                occupied = (
                    ratio >= config.CAMERA_EDGE_RATIO
                )

            else:
                region = diff[y1:y2, x1:x2]

                threshold = (
                    config.CAMERA_DIFF_THRESHOLDS[number]
                )

                ratio = float(
                    np.mean(region > threshold)
                )

                occupied = (
                    ratio >= config.CAMERA_AREA_RATIO
                )

            self.ratios[number] = ratio
            result[number] = bool(occupied)

        return result

    def detect_wrong_parking(self, gray):
        import time

        now = time.monotonic()
        wrong = set()

        np = self.np

        baseline = self.baseline.astype(np.float32)
        current = gray.astype(np.float32)

        # Estimate global lighting change from
        # bright background pixels.
        background = baseline > 150

        if np.any(background):
            light_shift = float(np.median(
                current[background]
                - baseline[background]
            ))
        else:
            light_shift = 0.0

        # Ignore darkening caused by shadows.
        brighter = current - baseline - light_shift

        for name, mask in self.line_masks.items():

            # Monitor dark parking-line pixels only.
            line_mask = mask & (baseline < 100)

            if not np.any(line_mask):
                raise RuntimeError(
                    f"Empty line mask: {name}"
                )

            ratio = float(np.mean(
                brighter[line_mask]
                > config.LINE_DIFF_THRESHOLD
            ))

            detected = ratio >= config.LINE_AREA_RATIO

            if detected == self.line_stable[name]:
                self.line_changed_at[name] = None

            elif self.line_changed_at[name] is None:
                self.line_changed_at[name] = now

            elif (
                now - self.line_changed_at[name]
                >= config.LINE_STABLE_SECONDS
            ):
                self.line_stable[name] = detected
                self.line_changed_at[name] = None

                print(
                    f"Line {name}: "
                    f"{'WRONG' if detected else 'OK'} "
                    f"{ratio*100:.1f}%",
                    flush=True
                )

            # Protect bays during pending detection too.
            if detected or self.line_stable[name]:
                wrong.update(map(int, name.split("-")))

        self.wrong_bays = wrong

        self.confirmed_wrong_bays = {
            int(n)
            for name, active in self.line_stable.items()
            if active
            for n in name.split("-")
        }

    def get_occupancy(self):
        try:
            current = self.predict()
        except Exception:
            for number in self.counts:
                self.counts[number] = 0
            raise

        if set(current) != set(self.stable):
            raise ValueError(
                '주차칸 번호가 올바르지 않습니다.'
            )

        for number, value in current.items():
            if value == self.stable[number]:
                self.counts[number] = 0

            else:
                self.counts[number] += 1

                if (
                    self.counts[number]
                    >= config.STABLE_FRAMES
                ):
                    self.stable[number] = value
                    self.counts[number] = 0

                    print(
                        f'Bay {number}: '
                        f'{"FULL" if value else "EMPTY"} '
                        f'({self.ratios[number]*100:.1f}%)',
                        flush=True
                    )

        return self.stable.copy()

    def simulate(self, number, occupied):
        if not config.CAMERA_SIMULATION:
            raise RuntimeError(
                '실제 카메라 모드입니다.'
            )

        if number not in self.observations:
            raise ValueError(
                '없는 주차칸입니다.'
            )

        self.observations[number] = bool(occupied)

    def release(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None
