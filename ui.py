import threading
import queue
import tkinter as tk

from PIL import Image, ImageTk
from parking import Status
import config


class ParkingUI:
    def __init__(self, root, controller):
        self.root = root
        self.ctrl = controller
        self.busy = False
        self.active_slot = None

        self.results = queue.Queue()
        self.progress_messages = queue.Queue()
        self.preview_frames = queue.Queue(maxsize=1)

        self.ctrl.face.progress = self.progress_messages.put
        self.ctrl.fingerprint.progress = self.progress_messages.put
        self.ctrl.face.preview = self.receive_frame

        self.message = tk.StringVar(
            value='주차칸을 선택하세요.'
        )

        self.preview_active = False
        self.photo = None

        root.title('ParkLocker')
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()

        scale = min(screen_w / 1024, screen_h / 600)

        root.geometry(f'{screen_w}x{screen_h}')
        root.attributes('-fullscreen', True)

        root.bind('<Escape>',
                  lambda event: root.attributes('-fullscreen', False))
        root.bind('<F11>',
                  lambda event: root.attributes(
                      '-fullscreen',
                      not root.attributes('-fullscreen')
                  ))

        self.scale = scale
        root.configure(bg='#f5f7fa')
        root.protocol('WM_DELETE_WINDOW', self.close)

        self.header = tk.Label(
            root,
            text='주차현황',
            font=('Arial', max(10, int(32 * self.scale)), 'bold'),
            bg='#f5f7fa'
        )
        self.header.pack(pady=(16, 6))

        if config.TEST_MODE:
            tk.Label(
                root,
                text='TEST MODE',
                font=('Arial', max(10, int(12 * self.scale))),
                fg='#64748b',
                bg='#f5f7fa'
            ).pack()

        self.grid_frame = tk.Frame(
            root, bg='#f5f7fa'
        )
        self.grid_frame.pack(
            fill='both', expand=True, padx=20
        )

        self.buttons = {}

        for number in range(1, config.NUM_BAYS + 1):
            button = tk.Button(
                self.grid_frame,
                font=('Arial', max(10, int(28 * self.scale)), 'bold'),
                relief='flat',
                command=lambda n=number: self.select(n)
            )
            self.buttons[number] = button

        self.show_bays()

        self.preview_label = tk.Label(
            self.grid_frame, bg='#111827'
        )

        self.fingerprint_canvas = tk.Canvas(
            self.grid_frame,
            bg='#f5f7fa',
            highlightthickness=0
        )

        self.fingerprint_active = False
        self.fingerprint_color = '#89939f'

        self.fingerprint_canvas.bind(
            '<Configure>',
            lambda event: self.draw_fingerprint()
        )

        self.footer = tk.Frame(
            root, bg='#f5f7fa'
        )
        self.footer.pack(
            fill='x', padx=20, pady=5
        )

        tk.Label(
            self.footer,
            textvariable=self.message,
            bg='#f5f7fa',
            font=('Arial', max(10, int(20 * self.scale))),
            wraplength=int(960 * self.scale)
        ).pack()

        self.action = tk.Frame(
            root, bg='#f5f7fa'
        )
        self.action.pack(
            fill='x', padx=20, pady=(0, 10)
        )

        self.refresh()
        self.poll_camera()
        self.check_results()
        self.update_preview()

    def show_bays(self):
        for button in self.buttons.values():
            button.pack(
                side='left',
                fill='both',
                expand=True,
                padx=12,
                pady=14
            )

    def receive_frame(self, frame):
        try:
            self.preview_frames.get_nowait()
        except queue.Empty:
            pass

        try:
            self.preview_frames.put_nowait(frame)
        except queue.Full:
            pass

    def update_preview(self):
        try:
            frame = self.preview_frames.get_nowait()

            if frame is None or not self.busy or self.fingerprint_active:
                self.hide_preview()

            else:
                if not self.preview_active:
                    for button in self.buttons.values():
                        button.pack_forget()

                    self.preview_label.pack(
                        fill='both', expand=True
                    )
                    self.preview_active = True

                image = Image.fromarray(frame)

                max_w = max(1, self.grid_frame.winfo_width() - 12)
                max_h = max(1, self.grid_frame.winfo_height() - 12)

                ratio = min(
                    max_w / image.width,
                    max_h / image.height
                )

                image = image.resize(
                    (
                        max(1, int(image.width * ratio)),
                        max(1, int(image.height * ratio))
                    ),
                    Image.Resampling.NEAREST
                )

                self.photo = ImageTk.PhotoImage(image)
                self.preview_label.config(
                    image=self.photo
                )

        except queue.Empty:
            pass

        self.root.after(100, self.update_preview)

    def hide_preview(self):
        if self.preview_active:
            self.preview_label.pack_forget()
            self.preview_label.config(image='')
            self.photo = None
            self.preview_active = False
            self.show_bays()

    def show_fingerprint(self, color='#89939f'):
        if self.fingerprint_active:
            if self.fingerprint_color != color:
                self.fingerprint_color = color
                self.draw_fingerprint()
            return

        self.hide_preview()

        for button in self.buttons.values():
            button.pack_forget()

        self.fingerprint_color = color
        self.fingerprint_active = True

        self.fingerprint_canvas.pack(
            fill='both', expand=True
        )

        self.draw_fingerprint()

    def draw_fingerprint(self):
        c = self.fingerprint_canvas
        c.delete('all')

        w = c.winfo_width()
        h = c.winfo_height()

        size = min(w, h) * 0.85

        if size < 10:
            return

        scale = size / 240
        ox = (w - size) / 2
        oy = (h - size) / 2

        color = self.fingerprint_color

        bg = {
            '#16a34a': '#dcfce7',
            '#dc2626': '#fee2e2'
        }.get(color, '#e9edf2')

        def coords(points):
            return [
                v
                for x, y in points
                for v in (ox + x * scale, oy + y * scale)
            ]

        c.create_oval(
            ox + 10 * scale,
            oy + 10 * scale,
            ox + 230 * scale,
            oy + 230 * scale,
            fill=bg,
            outline=''
        )

        ridges = [
            [(42,130),(35,90),(50,50),(80,25),
             (120,18),(160,25),(190,50),(205,90),
             (205,125),(215,155)],

            [(52,165),(62,135),(49,100),(57,65),
             (85,40),(120,32),(155,40),(183,65),
             (191,100),(192,145),(203,177)],

            [(66,183),(78,145),(65,105),(72,75),
             (93,55),(120,47),(147,55),(168,75),
             (176,105),(177,155),(190,191)],

            [(81,197),(94,160),(80,110),(87,83),
             (102,68),(120,63),(138,68),(153,83),
             (160,110),(161,165),(176,204)],

            [(97,207),(110,168),(96,115),(101,92),
             (120,78),(139,92),(145,115),
             (145,175),(161,212)],

            [(112,216),(125,180),(111,125),
             (111,103),(120,95),(129,103),
             (130,145),(132,185),(145,218)],

            [(120,112),(120,140),(126,165)],

            [(45,145),(39,159),(34,173)]
        ]

        for ridge in ridges:
            c.create_line(
                *coords(ridge),
                fill=color,
                width=max(2, int(5 * scale)),
                smooth=True,
                splinesteps=12,
                capstyle='round'
            )

        if color == '#16a34a':
            c.create_oval(
                *coords([(166,166),(222,222)]),
                fill=color,
                outline='white',
                width=max(2, int(4 * scale))
            )

            c.create_line(
                *coords([(179,194),(190,205),(209,182)]),
                fill='white',
                width=max(2, int(5 * scale)),
                capstyle='round',
                joinstyle='round'
            )

    def hide_fingerprint(self):
        if self.fingerprint_active:
            self.fingerprint_canvas.pack_forget()
            self.fingerprint_active = False
            self.show_bays()

    def refresh(self):
        self.paint_bays()
        self.root.after(300, self.refresh)

    def paint_bays(self):
        labels = {
            Status.EMPTY: '빈 칸',
            Status.WAITING: '등록 대기',
            Status.REGISTERED: '주차중',
            Status.EXITING: '출차중'
        }

        colors = {
            Status.EMPTY: '#d9f0d6',
            Status.WAITING: '#ffe3aa',
            Status.REGISTERED: '#f6cece',
            Status.EXITING: '#dce5fc'
        }

        for n, button in self.buttons.items():
            status = self.ctrl.parking.bays[n].status

            wrong = n in self.ctrl.wrong_parking

            label = '잘못된 주차' if wrong else labels[status]
            color = '#ffbd80' if wrong else colors[status]

            button.config(
                text=f'{n}번\n{label}',
                bg=color,
                activebackground=color,
                state='disabled' if self.busy else 'normal',
                relief='solid' if n == self.active_slot else 'flat',
                bd=2 if n == self.active_slot else 0
            )

    def poll_camera(self):
        if not self.busy:
            before = {
                n: bay.status
                for n, bay in self.ctrl.parking.bays.items()
            }

            before_wrong = self.ctrl.wrong_parking.copy()
            ok = self.ctrl.update_camera()

            if ok:
                self.paint_bays()

                if self.active_slot is not None:
                    n = self.active_slot
                    bay = self.ctrl.parking.get_bay(n)

                    if (
                        before[n] != bay.status
                        or (n in before_wrong) !=
                           (n in self.ctrl.wrong_parking)
                    ):
                        self.select(n)

                        if (
                            before[n] == Status.EXITING
                            and bay.status == Status.EMPTY
                        ):
                            self.message.set(
                                '출차 완료! 얼굴 및 지문 정보가 삭제되었습니다.'
                            )

            if self.ctrl.wrong_parking:
                numbers = ', '.join(
                    map(str, sorted(self.ctrl.wrong_parking))
                )

                self.message.set(
                    f'{numbers}번: 잘못된 주차입니다. '
                    '차량 위치를 조정하세요.'
                )

            elif before_wrong and not self.ctrl.wrong_parking:
                if self.active_slot is not None:
                    self.select(self.active_slot)
                else:
                    self.message.set('주차칸을 선택하세요.')

            if self.ctrl.last_error:
                self.message.set(self.ctrl.last_error)

        self.root.after(
            config.CAMERA_POLL_MS,
            self.poll_camera
        )

    def clear_actions(self):
        for widget in self.action.winfo_children():
            widget.destroy()

    def action_button(self, title, callback):
        tk.Button(
            self.action,
            text=title,
            font=('Arial', max(10, int(20 * self.scale)), 'bold'),
            height=2,
            command=callback
        ).pack(
            side='left',
            expand=True,
            fill='x',
            padx=6
        )

    def select(self, number):
        if self.busy:
            return

        self.active_slot = number
        self.clear_actions()
        self.paint_bays()

        bay = self.ctrl.parking.get_bay(number)

        if number in self.ctrl.wrong_parking:
            self.message.set(
                f'{number}번: 잘못된 주차입니다. '
                '차량 위치를 조정하세요.'
            )

            if bay.status == Status.REGISTERED:
                self.action_button(
                    '출차 인증',
                    lambda: self.run('authenticate', number)
                )

            return

        if bay.status == Status.EMPTY:
            self.message.set(
                f'{number}번 칸은 비어 있습니다.'
            )

            if config.TEST_MODE and config.CAMERA_SIMULATION:
                self.action_button(
                    '가상 차량 진입',
                    lambda: self.simulate_vehicle(number, True)
                )

        elif bay.status == Status.WAITING:
            self.message.set(
                f'{number}번: 얼굴과 지문을 등록하세요.'
            )

            self.action_button(
                '등록 시작',
                lambda: self.run('register', number)
            )

        elif bay.status == Status.REGISTERED:
            self.message.set(
                f'{number}번: 출차 인증을 진행하세요.'
            )

            self.action_button(
                '출차 인증',
                lambda: self.run('authenticate', number)
            )

        elif bay.status == Status.EXITING:
            self.message.set(
                f'{number}번: 출차가 승인되었습니다.'
            )

            if config.TEST_MODE and config.CAMERA_SIMULATION:
                self.action_button(
                    '가상 차량 출차',
                    lambda: self.simulate_vehicle(number, False)
                )

    def simulate_vehicle(self, number, occupied):
        if self.busy:
            return

        if not config.TEST_MODE or not config.CAMERA_SIMULATION:
            return

        bay = self.ctrl.parking.get_bay(number)

        if occupied and bay.status != Status.EMPTY:
            return

        if not occupied and bay.status != Status.EXITING:
            return

        self.ctrl.camera.simulate(number, occupied)

        for _ in range(config.STABLE_FRAMES):
            if not self.ctrl.update_camera():
                self.message.set(
                    self.ctrl.last_error or '처리 실패'
                )
                return

        self.paint_bays()
        self.select(number)

        if not occupied:
            bay = self.ctrl.parking.get_bay(number)

            if bay.status == Status.EMPTY:
                self.message.set(
                    '출차 완료! 얼굴 및 지문 정보가 삭제되었습니다.'
                )
            else:
                self.message.set(
                    '출차 정보 삭제 실패. 다시 시도하세요.'
                )

    def run(self, operation, number):
        if self.busy:
            return

        self.busy = True
        self.clear_actions()
        self.paint_bays()

        title = (
            '얼굴 등록' if operation == 'register'
            else '얼굴 인증'
        )

        self.header.config(
            text=f'ParkLocker | {title}'
        )

        self.message.set(
            '카메라를 정면으로 바라봐 주세요.'
        )

        def work():
            try:
                result = getattr(
                    self.ctrl, operation
                )(number)

                error = self.ctrl.last_error

            except Exception as exc:
                result, error = False, str(exc)

            self.results.put(
                (operation, number, result, error)
            )

        threading.Thread(
            target=work, daemon=True
        ).start()

    def check_results(self):
        try:
            while True:
                message = self.progress_messages.get_nowait()
                self.message.set(message)

                if '지문' in message or '손가락' in message:
                    self.show_fingerprint()
                    self.header.config(
                        text='ParkLocker | 지문 인식'
                    )

        except queue.Empty:
            pass

        try:
            while True:
                self.finished(
                    *self.results.get_nowait()
                )

        except queue.Empty:
            pass

        self.root.after(100, self.check_results)

    def finished(self, operation, number, result, error):
        if self.fingerprint_active:
            color = '#16a34a' if result else '#dc2626'
            self.show_fingerprint(color)

            if result:
                self.message.set('지문 인식 완료!')
            else:
                self.message.set(error or '지문 인식 실패')

            self.root.after(
                1500,
                lambda: self.finish_display(
                    operation, number, result, error
                )
            )
        else:
            self.finish_display(
                operation, number, result, error
            )

    def finish_display(self, operation, number, result, error):
        self.busy = False
        self.hide_preview()
        self.hide_fingerprint()

        self.header.config(
            text='주차현황'
        )

        self.paint_bays()
        self.select(number)

        if result:
            if operation == 'register':
                self.message.set(
                    '등록 완료! 얼굴과 지문이 저장되었습니다.'
                )
            else:
                self.message.set(
                    '인증 성공! 출구 차단기가 열렸습니다.'
                )

        else:
            self.message.set(
                error or '처리에 실패했습니다.'
            )

    def close(self):
        if self.busy:
            self.message.set(
                '작업이 끝난 후 종료하세요.'
            )
            return

        self.root.destroy()
