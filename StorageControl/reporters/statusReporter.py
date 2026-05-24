import json
import logging, datetime
import math
from typing import Dict, List, Self, Tuple
from dbManager import schema
from dbManager.DBManager import DBManager
from reporters.cacher import AgeCacher
from reporters.structureReporter import StructureReporter

class StatusTree:
    guid: str
    name: str
    state: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    vdevs: List[Self]
    devs: List[Self]
    isDummy: bool

class StatusReporter:
    dbm: DBManager
    maxCacheAge: float

    statusCache: Dict[str, AgeCacher] = {}
    deviceCache: Dict[str, AgeCacher] = {}
    lifetimeErrorCache: Dict[str, AgeCacher] = {}
    poolFullDevInfoCache: Dict[str, AgeCacher] = {}
    deviceTempCache: Dict[str, AgeCacher] = {}

    def __init__(self, dbManager: DBManager, maxCacheAge: float):
        self.dbm = dbManager
        self.maxCacheAge = maxCacheAge

    def getStatusHistory(self, poolGuid: str) -> List[schema.ZpoolStatusEvent]:
        statusHist: List[schema.ZpoolUsageEvent] = self.statusCache.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.readStatusEvents(poolGuid))).get()
        return statusHist
    
    def getLifetimeErrors(self, deviceId: str) -> schema.DeviceLifetimeErrors:
        lifetimeErrors = self.lifetimeErrorCache.setdefault(deviceId, AgeCacher(self.maxCacheAge, lambda : self.dbm.readLifetimeErrors(deviceId))).get()
        return lifetimeErrors
    
    def getPoolDevices(self, poolGuid) -> Tuple[List[schema.ZFSVirtualDevice], List[schema.ZFSPhysicalDevice]]:
        virtualDevs, physicalDevs = self.deviceCache.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.readDeviceTables(poolGuid))).get()
        return virtualDevs, physicalDevs
    
    def getPoolFullDevInfo(self, poolId: str) -> List[schema.FullDevInfo]:
        poolDevInfo: List[schema.FullDevInfo] = self.poolFullDevInfoCache.setdefault(poolId, AgeCacher(self.maxCacheAge, lambda : self.dbm.readPoolFullDevInfo(poolId))).get()
        return poolDevInfo
    
    def getFullDevInfo(self, poolId: str) -> List[schema.FullDevInfo]:
        devInfo: schema.FullDevInfo = self.dbm.readFullDevInfo(poolId)
        return devInfo
    
    def getDeviceTempHist(self, deviceId: str) -> List[schema.DriveTempEvent]:
        tempHist: List[schema.DriveTempEvent] = self.deviceTempCache.setdefault(deviceId, AgeCacher(self.maxCacheAge, lambda : self.dbm.readTempHistory(deviceId))).get()
        return tempHist
    
    def getDeviceLatestTemp(self, deviceId: str) -> float:
        latestEvent = None
        for event in self.getDeviceTempHist(deviceId):
            if latestEvent == None or event.timestamp > latestEvent.timestamp:
                latestEvent = event
        return None if latestEvent == None else latestEvent.temp
    
    def getDeviceTempHistJson(self, deviceId: str) -> str:
        tempHist = []
        for event in self.getDeviceTempHist(deviceId):
            tempHist.append([event.temp, datetime.datetime.fromtimestamp(event.timestamp)])
        if len(tempHist) == 0:
            return None
        tempHist = sorted(tempHist, key = lambda t : t[1].timestamp())
        return json.dumps(tempHist, default=datetimeSerializer)
    
    def getRecentStatusTree(self, poolGuid) -> StatusTree:
        statusHist = self.getStatusHistory(poolGuid)

        if len(statusHist) == 0:
            return None

        vdevs, devs = self.getPoolDevices(poolGuid)
        devIds = {vdev.guid: vdev.name for vdev in vdevs} 
        for dev in devs:
            devIds[dev.guid] = dev.name

        devIds[poolGuid] = StructureReporter(self.dbm, 0).getPool(poolGuid).name
        devIdToLatest: Dict[str, schema.ZpoolStatusEvent] = {}
        for event in statusHist:
            if event.device not in devIds:
                continue
            if event.device not in devIdToLatest.keys() or event.timestamp > devIdToLatest[event.device].timestamp:
                devIdToLatest[event.device] = event

        statTree = StatusTree()
        statTree.guid = poolGuid
        statTree.name = devIds[poolGuid]
        statTree.state = devIdToLatest[poolGuid].state
        statTree.readErrors = devIdToLatest[poolGuid].readErrors
        statTree.writeErrors = devIdToLatest[poolGuid].readErrors
        statTree.checksumErrors = devIdToLatest[poolGuid].checksumErrors
        statTree.vdevs = []
        for vdev in vdevs:
            vdevTree = StatusTree()
            vdevTree.guid = vdev.guid
            vdevTree.name = devIds[vdev.guid]
            vdevTree.devs = []
            if 'stripe' in vdev.guid:
                vdevTree.state = devIdToLatest[vdev.guid[6:]].state
                vdevTree.readErrors = 0
                vdevTree.writeErrors = 0
                vdevTree.checksumErrors = 0
                vdevTree.isDummy = True
            else:
                vdevTree.state = devIdToLatest[vdev.guid].state
                vdevTree.readErrors = devIdToLatest[vdev.guid].readErrors
                vdevTree.writeErrors = devIdToLatest[vdev.guid].writeErrors
                vdevTree.checksumErrors = devIdToLatest[vdev.guid].checksumErrors
                vdevTree.isDummy = False
            
            for dev in devs:
                if dev.vdevGuid != vdev.guid:
                    continue
                devTree = StatusTree()
                devTree.guid = dev.guid
                devTree.name = devIds[dev.guid]
                devTree.state = devIdToLatest[dev.guid].state
                devTree.readErrors = devIdToLatest[dev.guid].readErrors
                devTree.writeErrors = devIdToLatest[dev.guid].writeErrors
                devTree.checksumErrors = devIdToLatest[dev.guid].checksumErrors
                vdevTree.devs.append(devTree)
            statTree.vdevs.append(vdevTree)
        return statTree
    
    def getLifetimeErrorMap(self, poolGuid: str) -> Dict[str, int]:
        lifetimeErrors = {}
        vdevs, devs = self.getPoolDevices(poolGuid)
        lifetimeErrors[poolGuid] = self.getLifetimeErrors(poolGuid).lifetimeErrors
        for vdev in vdevs:
            if vdev.isDummy == 0:
                lifetimeErrors[vdev.guid] = self.getLifetimeErrors(vdev.guid).lifetimeErrors
            else:
                lifetimeErrors[vdev.guid] = 0
        for dev in devs:
            lifetimeErrors[dev.guid] = self.getLifetimeErrors(dev.guid).lifetimeErrors
        return lifetimeErrors

    def getHistoryJson(self, poolGuid: str) -> str:
        statusHist = self.getStatusHistory(poolGuid)

        vdevs, devs = self.getPoolDevices(poolGuid)
        devIds = {vdev.guid: vdev.name for vdev in vdevs if vdev.isDummy == 0} 
        for dev in devs:
            devIds[dev.guid] = dev.name
        
        devIds[poolGuid] = StructureReporter(self.dbm, 0).getPool(poolGuid).name

        history: Dict[str, Dict[str, List[Tuple[int, int, int, datetime.datetime]]]] = {}
        oldestAge = datetime.timedelta()
        curTime = datetime.datetime.now()

        for event in statusHist:
            eventTime = datetime.datetime.fromtimestamp(event.timestamp)
            if event.poolGuid not in history.keys():
                history[event.poolGuid] = {event.device: [(event.readErrors, event.writeErrors, event.checksumErrors, eventTime)]}
            elif event.device not in history[event.poolGuid]:
                history[event.poolGuid][event.device] = [(event.readErrors, event.writeErrors, event.checksumErrors, eventTime)]
            else:
                read = max(0, event.readErrors - history[event.poolGuid][event.device][-1][0])
                write = max(0, event.writeErrors - history[event.poolGuid][event.device][-1][0])
                check = max(0, event.checksumErrors - history[event.poolGuid][event.device][-1][0])
                history[event.poolGuid][event.device].append((read, write, check, eventTime))
            if curTime - eventTime > oldestAge:
                oldestAge = curTime - eventTime

        historyJsons = {}
        for dev in history[poolGuid].keys():
            dev_hist = [history[poolGuid][dev][0]]
            for i in range(1, len(history[poolGuid][dev])):
                dev_hist.append((max(0, history[poolGuid][dev][i][0] - history[poolGuid][dev][i - 1][0]),
                                max(0, history[poolGuid][dev][i][1] - history[poolGuid][dev][i - 1][1]),
                                max(0, history[poolGuid][dev][i][2] - history[poolGuid][dev][i - 1][2]),
                                history[poolGuid][dev][i][3]))
            if oldestAge.days > 5:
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
                binned_dev_hist = [[0, 0, 0, curTime - datetime.timedelta(hours=(hours - i)) - datetime.timedelta(minutes=curTime.minute)] for i in range(hours + 1)]
                for hist in dev_hist:
                    ageHours = math.floor(float((curTime - hist[3]).total_seconds()) / 3600.0)
                    r, w, c, t = binned_dev_hist[-ageHours]
                    r += hist[0]
                    w += hist[1]
                    c += hist[2]
                    binned_dev_hist[-ageHours] = [r, w, c, t]
                dev_hist = binned_dev_hist
            historyJsons[devIds[dev]] = json.dumps(dev_hist, default=datetimeSerializer)
        return historyJsons
    
    def invalidateCache(self):
        for cache in self.statusCache.values():
            cache.invalidate()
        for cache in self.deviceCache.values():
            cache.invalidate()
        for cache in self.lifetimeErrorCache.values():
            cache.invalidate()
        for cache in self.poolFullDevInfoCache.values():
            cache.invalidate()
        for cache in self.deviceTempCache.values():
            cache.invalidate()

def datetimeSerializer(obj) -> str:
    if isinstance(obj, datetime.datetime):
        return obj.isoformat()
    return ""
