import time
import threading
import config


# Entry motor settings
ENTRY_OPEN_DUTY = 6.5
ENTRY_OPEN_TIME = 0.540

ENTRY_CLOSE_DUTY = 8.0
ENTRY_CLOSE_TIME = 0.300

# Exit motor settings
EXIT_OPEN_DUTY = 6.0
EXIT_OPEN_TIME = 0.300

EXIT_CLOSE_DUTY = 8.5
EXIT_CLOSE_TIME = 0.200

STOP_DUTY = 0


class Gate:
    _lock = threading.RLock()

    def __init__(self, name, pin=None,
                 open_angle=90, close_angle=0):

        if name not in ('입구', '출구'):
            raise ValueError('Invalid gate name')

        self.name = name

        self.simulation = getattr(
            config, 'GATE_SIMULATION', True
        )

        if name == '입구':
            self.pin = config.ENTRY_SERVO_GPIO
            self.open_duty = ENTRY_OPEN_DUTY
            self.open_time = ENTRY_OPEN_TIME
            self.close_duty = ENTRY_CLOSE_DUTY
            self.close_time = ENTRY_CLOSE_TIME
        else:
            self.pin = config.EXIT_SERVO_GPIO
            self.open_duty = EXIT_OPEN_DUTY
            self.open_time = EXIT_OPEN_TIME
            self.close_duty = EXIT_CLOSE_DUTY
            self.close_time = EXIT_CLOSE_TIME

        if pin is not None:
            self.pin = pin

        self.pwm = None
        self.GPIO = None

        # Both gates are manually positioned open.
        self.is_open = True

        if not self.simulation:
            import RPi.GPIO as GPIO

            self.GPIO = GPIO
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self.pin, GPIO.OUT)

            self.pwm = GPIO.PWM(self.pin, 50)
            self.pwm.start(STOP_DUTY)

            time.sleep(1)

        # Entry remains open at startup.
        if name == '입구':
            print('입구 차단기 초기 열림 상태', flush=True)

        # Exit closes at startup.
        else:
            self.close()

    def _move(self, duty, duration):
        if self.pwm is not None:
            try:
                self.pwm.ChangeDutyCycle(duty)
                time.sleep(duration)
            finally:
                self.pwm.ChangeDutyCycle(STOP_DUTY)

            time.sleep(0.1)

    def open(self):
        with self._lock:
            if self.is_open:
                return

            self._move(self.open_duty, self.open_time)
            self.is_open = True

            print(
                f'{self.name} 차단기 열림',
                flush=True
            )

    def close(self):
        with self._lock:
            if not self.is_open:
                return

            self._move(self.close_duty, self.close_time)
            self.is_open = False

            print(
                f'{self.name} 차단기 닫힘',
                flush=True
            )

    def release(self):
        with self._lock:
            if self.pwm is not None:
                self.pwm.ChangeDutyCycle(STOP_DUTY)
                self.pwm.stop()
                self.GPIO.cleanup(self.pin)
                self.pwm = None
