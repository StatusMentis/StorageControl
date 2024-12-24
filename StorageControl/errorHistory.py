import datetime
import math
import os
import json
from typing import Dict, List, Tuple
from contextlib import closing
import sqlite3

from sharedSummaryClasses import PoolSummary
from sysInterface import SysInterface

from dbManager.iDBManager import DBManager
from dbManager.schema import ZpoolStatusEvent


class StatusHistory:
    maxAgeDays: int
    dbManager: DBManager

    def __init__(self, workspace: str, dbManager: DBManager):
        self.workspace = workspace
        self.maxAgeDays = int(SysInterface.getMaxHistAge())
        self.dbFile = dbManager

    def initializeDb(self):
        with closing(sqlite3.connect(os.path.join(self.workspace, self.dbFile))) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS ?(time INTEGER, poolGuid TEXT, device TEXT, readErrors INTEGER, writeErrors INTEGER, checkErrors INTEGER)", (self.HISTORY_TABLE,))
                connection.commit()

    def reportAllStatus(self, summary: PoolSummary):
        events = []
        timestamp = datetime.datetime.now().timestamp()

        events.append(ZpoolStatusEvent(summary.guid, summary.name, summary.readErrors, summary.writeErrors, summary.checksumErrors, timestamp))
        for vdev in summary.vdevsStatus:
            events.append(ZpoolStatusEvent(summary.guid, vdev.name, vdev.readErrors, vdev.writeErrors, vdev.checksumErrors, timestamp))
            for dev in vdev.devs:
                events.append(ZpoolStatusEvent(summary.guid, dev.name, dev.readErrors, dev.writeErrors, dev.checksumErrors, timestamp))
        self.dbManager.writeStatusHistoryCommit(events)

    def getHistoryJson(self, poolGuid: str) -> Tuple[Dict[str, str], Dict[str, Dict[str, int]]]:
        minTimestamp = (datetime.datetime.now() - datetime.timedelta(days=self.maxAgeDays)).timestamp()
        log = self.dbManager.readStatusHistory(minTimestamp)

        history: Dict[str, Dict[str, List[Tuple[int, int, int, datetime.datetime]]]] = {}
        faultTotal: Dict[str, Dict[str, bool]] = {}
        oldestAge = datetime.timedelta()
        curTime = datetime.datetime.now()

        for event in log:
            if event.poolGuid not in history.keys():
                history[event.poolGuid] = {event.device: [(event.readErrors, event.writeErrors, event.checksumErrors, event.timestamp)]}
                faultTotal[event.poolGuid] = {event.device: event.readErrors + event.writeErrors + event.checksumErrors }
            elif event.device not in history[event.poolGuid]:
                history[event.poolGuid][event.device] = [(event.readErrors, event.writeErrors, event.checksumErrors, event.timestamp)]
                faultTotal[event.poolGuid][event.device] = event.readErrors + event.writeErrors + event.checksumErrors
            else:
                read = max(0, event.readErrors - history[event.poolGuid][event.device][-1][0])
                write = max(0, event.writeErrors - history[event.poolGuid][event.device][-1][0])
                check = max(0, event.checksumErrors - history[event.poolGuid][event.device][-1][0])
                history[event.poolGuid][event.device].append((read, write, check, event.timestamp))
                faultTotal[event.poolGuid][event.device] = event.readErrors + event.writeErrors + event.checksumErrors
            if curTime - event.timestamp > oldestAge:
                oldestAge = curTime - event.timestamp
        historyJsons = {}
        for dev in history[poolGuid].keys():
            dev_hist = [history[poolGuid][dev][0]]
            for i in range(1, len(history[poolGuid][dev])):
                dev_hist.append((max(0, history[poolGuid][dev][i][0] - history[poolGuid][dev][i - 1][0]),
                                max(0, history[poolGuid][dev][i][1] - history[poolGuid][dev][i - 1][1]),
                                max(0, history[poolGuid][dev][i][2] - history[poolGuid][dev][i - 1][2]),
                                history[poolGuid][dev][i][3]))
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
        return historyJsons, faultTotal.get(poolGuid, {})
        
def datetimeSerializer(obj) -> str:
    if isinstance(obj, datetime.datetime):
        return obj.isoformat()
    return ""