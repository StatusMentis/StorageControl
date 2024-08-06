
from dataclasses import dataclass
import datetime
import logging
from pathlib import Path
import pickle, json
from typing import Dict, List, Tuple

from sysInterface import SysInterface

@dataclass
class StatusEvent:
    pool: str
    device: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    timestamp: datetime.datetime

class EventLog:
    history: List[StatusEvent]

    def __init__(self):
        self.history = []

    def append(self, event: StatusEvent):
        self.history.append(event)

def datetimeSerializer(obj) -> str:
    if isinstance(obj, datetime.datetime):
        return obj.isoformat()
    return ""

class StatusHistory:
    # Days after which to throw away old status reports
    HISTORY_FILE = "statusEventHistory.pkl"

    workspace: str
    max_age: int
    log: EventLog

    def __init__(self, workspace: str):
        self.workspace = workspace
        self.max_age = SysInterface.getMaxHistAge()

    def readHistory(self):
        historyPath = Path(self.workspace + "/" + self.HISTORY_FILE)
        if not historyPath.is_file():
            logging.warn("Status event history file not found at " + self.workspace + "/" + self.HISTORY_FILE + ". Starting new log")
            self.log = EventLog()
            return
        with open(self.workspace + "/" + self.HISTORY_FILE, 'rb') as f:
            self.log = pickle.load(f)
            trimIndex = 0
            for i in range(len(self.log.history)):
                # History is chronological. Just find the first entry new enough to keep
                if (datetime.datetime.now() - self.log.history[i].timestamp).days < self.max_age:
                    trimIndex = i
                    break
            self.log.history = self.log.history[trimIndex:]

    def writeHistory(self):
        with open(self.workspace + "/" + self.HISTORY_FILE, 'wb') as f:
            pickle.dump(self.log, f)

    def reportStatus(self, pool: str, dev: str, readErr: int, writeErr: int, chkErr: int):
        self.readHistory()
        self.log.append(StatusEvent(pool, dev, readErr, writeErr, chkErr, datetime.datetime.now()))
        self.writeHistory()

    def getHistoryJson(self, pool: str) -> Tuple[Dict[str, str], Dict[str, Dict[str, bool]]]:
        self.readHistory()
        history: Dict[str, Dict[str, List[Tuple[int, int, int, datetime.datetime]]]] = {}
        hasAFault: Dict[str, Dict[str, bool]] = {}
        for event in self.log.history:
            if event.pool not in history.keys():
                history[event.pool] = {event.device: [(event.readErrors, event.writeErrors, event.checksumErrors, event.timestamp)]}
                hasAFault[event.pool] = {event.device: event.readErrors > 0 or event.writeErrors > 0 or event.checksumErrors > 0}
            elif event.device not in history[event.pool]:
                history[event.pool][event.device] = [(event.readErrors, event.writeErrors, event.checksumErrors, event.timestamp)]
                hasAFault[event.pool][event.device] = event.readErrors > 0 or event.writeErrors > 0 or event.checksumErrors > 0
            else:
                read = max(0, event.readErrors - history[event.pool][event.device][-1][0])
                write = max(0, event.writeErrors - history[event.pool][event.device][-1][0])
                check = max(0, event.checksumErrors - history[event.pool][event.device][-1][0])
                history[event.pool][event.device].append((read, write, check, event.timestamp))
                if event.readErrors > 0 or event.writeErrors > 0 or event.checksumErrors > 0:
                    hasAFault[event.pool][event.device] = True
        historyJsons = {}
        for dev in history[pool].keys():
            dev_hist = [history[pool][dev][0]]
            for i in range(1, len(history[pool][dev])):
                dev_hist.append((max(0, history[pool][dev][i][0] - history[pool][dev][i - 1][0]),
                                max(0, history[pool][dev][i][1] - history[pool][dev][i - 1][1]),
                                max(0, history[pool][dev][i][2] - history[pool][dev][i - 1][2]),
                                history[pool][dev][i][3]))
            historyJsons[dev] = json.dumps(dev_hist, default=datetimeSerializer)
        return historyJsons, hasAFault.get(pool, {})
        
    