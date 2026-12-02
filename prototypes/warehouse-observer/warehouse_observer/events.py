"""One collector owns ordering; simulation time and event order are distinct."""
import json
from pathlib import Path


class EventLog:
    def __init__(self, path, run_id="demo", warehouse="warehouse-A"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("w", encoding="utf-8", newline="\n")
        self.run_id, self.warehouse = run_id, warehouse
        self.seq = 0
        self.rows = []

    def emit(self, when, event, **payload):
        self.seq += 1
        row = dict(schema=1, warehouse=self.warehouse, run=self.run_id,
                   seq=self.seq, simTime=round(when, 6), event=event, **payload)
        self.file.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        self.file.flush()
        self.rows.append(row)
        return row

    def close(self):
        self.file.close()


def write_fixture(path, rows, run="fixture"):
    log = EventLog(path, run_id=run)
    try:
        for i, row in enumerate(rows):
            data = dict(row)
            when = data.pop("simTime", float(i))
            event = data.pop("event")
            log.emit(when, event, **data)
    finally:
        log.close()
