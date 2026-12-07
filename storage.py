import json
import os
from pathlib import Path


class Storage:
    def __init__(self, path='parking_state.json'):
        self.path = Path(path)
        self.last_data = None

    def save(self, parking):
        data = {
            str(n): {
                'status': b.status.value,
                'occupied': b.occupied
            }
            for n, b in parking.bays.items()
        }

        if data == self.last_data:
            return

        temp = self.path.with_suffix('.tmp')

        with temp.open('w', encoding='utf-8') as f:
            json.dump(
                data, f,
                ensure_ascii=False,
                indent=2
            )
            f.flush()
            os.fsync(f.fileno())

        os.replace(temp, self.path)
        self.last_data = data

    def load(self):
        if not self.path.exists():
            return {}

        data = json.loads(
            self.path.read_text(encoding='utf-8')
        )

        if not isinstance(data, dict):
            raise ValueError('Invalid parking state')

        self.last_data = data
        return data
