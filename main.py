import tkinter as tk
import config

from controller import Controller
from camera import Camera
from face import FaceAuth
from fingerprint import FingerprintAuth
from ui import ParkingUI


class TestStorage:
    def load(self):
        return {}

    def save(self, parking):
        return None


def main():
    if config.TEST_MODE:
        camera = Camera()
        fingerprint = FingerprintAuth()

        if fingerprint.finger is not None:
            result = fingerprint.finger.read_templates()

            if result != fingerprint.api.OK:
                raise RuntimeError(
                    "Cannot read fingerprint templates"
                )

            used = set(fingerprint.finger.templates)
            reserved = set(range(1, config.NUM_BAYS + 1))

            if used.intersection(reserved):
                raise RuntimeError(
                    "Test fingerprint slots already occupied"
                )

        controller = Controller(
            camera=camera,
            face=FaceAuth(data_dir="face_data_test"),
            fingerprint=fingerprint,
            storage=TestStorage()
        )

        print("TEST MODE: Live parking camera")

    else:
        controller = Controller()

    root = tk.Tk()
    ParkingUI(root, controller)
    root.mainloop()


if __name__ == '__main__':
    main()
