
from dataclasses import dataclass
import datetime
import logging
import math
from pathlib import Path
import json
from typing import Dict, List, Tuple

from sharedSummaryClasses import PoolSummary
from sysInterface import SysInterface

@dataclass
class StatusEvent:
    pool: str
    device: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    timestamp: datetime.datetime

    def from_dict(dict):
        return StatusEvent(dict["pool"], dict["device"], dict["readErrors"], dict["writeErrors"],
                           dict["checksumErrors"], datetime.datetime.fromisoformat(dict["timestamp"]))

class EventLog:
    history: List[StatusEvent]

    def __init__(self):
        self.history = []

    def from_dict(dict):
        log = EventLog()
        for event_dict in dict["history"]:
            log.history.append(StatusEvent.from_dict(event_dict))
        return log

    def append(self, event: StatusEvent):
        self.history.append(event)

def dictSerializer(obj) -> str:
    if isinstance(obj, datetime.datetime):
        return obj.isoformat()
    return obj.__dict__

def datetimeSerializer(obj) -> str:
    if isinstance(obj, datetime.datetime):
        return obj.isoformat()
    return ""

class StatusHistory:
    HISTORY_FILE = "statusEventHistory.json"

    workspace: str
    max_age: int
    log: EventLog

    def __init__(self, workspace: str):
        self.workspace = workspace
        self.max_age = int(SysInterface.getMaxHistAge())

    def readHistory(self):
        historyPath = Path(self.workspace + "/" + self.HISTORY_FILE)
        if not historyPath.is_file():
            logging.warn("Status event history file not found at " + self.workspace + "/" + self.HISTORY_FILE + ". Starting new log")
            self.log = EventLog()
            return
        
        with open(self.workspace + "/" + self.HISTORY_FILE, 'r') as f:
            log_dict = json.load(f)
            self.log = EventLog.from_dict(log_dict)

        trimIndex = 0
        for i in range(len(self.log.history)):
            # History is chronological. Just find the first entry new enough to keep
            if (datetime.datetime.now() - self.log.history[i].timestamp).days < self.max_age:
                trimIndex = i
                break
        self.log.history = self.log.history[trimIndex:]

    def writeHistory(self):
        with open(self.workspace + "/" + self.HISTORY_FILE, 'w') as f:
            json.dump(self.log, f, default=dictSerializer)

    def reportAllStatus(self, summary: PoolSummary):
        self.readHistory()
        self.log.append(StatusEvent(summary.name, summary.name, summary.readErrors,
                                    summary.writeErrors, summary.checksumErrors, datetime.datetime.now()))
        for vdev in summary.vdevsStatus:
            self.log.append(StatusEvent(summary.name, vdev.name, vdev.readErrors,
                                        vdev.writeErrors, vdev.checksumErrors, datetime.datetime.now()))
            for dev in vdev.devs:
                self.log.append(StatusEvent(summary.name, dev.name, dev.readErrors,
                                            dev.writeErrors, dev.checksumErrors, datetime.datetime.now()))
        self.writeHistory()

    def reportStatusEvent(self, pool: str, dev: str, readErr: int, writeErr: int, chkErr: int):
        self.readHistory()
        self.log.append(StatusEvent(pool, dev, readErr, writeErr, chkErr, datetime.datetime.now()))
        self.writeHistory()

    def getHistoryJson(self, pool: str) -> Tuple[Dict[str, str], Dict[str, Dict[str, int]]]:
        self.readHistory()
        history: Dict[str, Dict[str, List[Tuple[int, int, int, datetime.datetime]]]] = {}
        faultTotal: Dict[str, Dict[str, bool]] = {}
        oldestAge = datetime.timedelta()
        curTime = datetime.datetime.now()

        for event in self.log.history:
            if event.pool not in history.keys():
                history[event.pool] = {event.device: [(event.readErrors, event.writeErrors, event.checksumErrors, event.timestamp)]}
                faultTotal[event.pool] = {event.device: event.readErrors + event.writeErrors + event.checksumErrors }
            elif event.device not in history[event.pool]:
                history[event.pool][event.device] = [(event.readErrors, event.writeErrors, event.checksumErrors, event.timestamp)]
                faultTotal[event.pool][event.device] = event.readErrors + event.writeErrors + event.checksumErrors
            else:
                read = max(0, event.readErrors - history[event.pool][event.device][-1][0])
                write = max(0, event.writeErrors - history[event.pool][event.device][-1][0])
                check = max(0, event.checksumErrors - history[event.pool][event.device][-1][0])
                history[event.pool][event.device].append((read, write, check, event.timestamp))
                faultTotal[event.pool][event.device] = event.readErrors + event.writeErrors + event.checksumErrors
            if curTime - event.timestamp > oldestAge:
                oldestAge = curTime - event.timestamp
        historyJsons = {}
        for dev in history[pool].keys():
            dev_hist = [history[pool][dev][0]]
            for i in range(1, len(history[pool][dev])):
                dev_hist.append((max(0, history[pool][dev][i][0] - history[pool][dev][i - 1][0]),
                                max(0, history[pool][dev][i][1] - history[pool][dev][i - 1][1]),
                                max(0, history[pool][dev][i][2] - history[pool][dev][i - 1][2]),
                                history[pool][dev][i][3]))
            if oldestAge.days > 10:
                # Bin by day
                binned_dev_hist = [[0, 0, 0, curTime - datetime.timedelta(days=oldestAge.days - i)] for i in range(oldestAge.days + 1)]
                for hist in dev_hist:
                    ageDays = (curTime - hist[3]).days
                    r, w, c, t = binned_dev_hist[-ageDays]
                    r += hist[0]
                    w += hist[1]
                    c += hist[2]
                    binned_dev_hist[-ageDays] = [r, w, c, t]
                dev_hist = binned_dev_hist
            else:
                # Bin by hour
                hours = math.ceil(float(oldestAge.total_seconds()) / 3600.0)
                binned_dev_hist = [[0, 0, 0, curTime - datetime.timedelta(hours=(hours - i))] for i in range(hours + 1)]
                for hist in dev_hist:
                    ageHours = math.floor(float((curTime - hist[3]).total_seconds()) / 3600.0)
                    r, w, c, t = binned_dev_hist[-ageHours]
                    r += hist[0]
                    w += hist[1]
                    c += hist[2]
                    binned_dev_hist[-ageHours] = [r, w, c, t]
                dev_hist = binned_dev_hist
            historyJsons[dev] = json.dumps(dev_hist, default=datetimeSerializer)
        return historyJsons, faultTotal.get(pool, {})
        
    