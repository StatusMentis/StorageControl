from typing import Dict, List
from dbManager import schema
from dbManager.DBManager import DBManager
from reporters.cacher import AgeCacher


class ContentsReporter:
    dbm: DBManager
    maxCacheAge: float

    usageCache: Dict[str, AgeCacher] = {}
    poolDirCaches: Dict[str, AgeCacher] = {}

    def __init__(self, dbManager: DBManager, maxCacheAge: float):
        self.dbm = dbManager
        self.maxCacheAge = maxCacheAge

    def getPoolUsages(self, poolGuid: str) -> List[schema.ZpoolUsageEvent]:
        usageHist: List[schema.ZpoolUsageEvent] = self.usageCache.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.readUsageEvents(poolGuid))).get()
        return usageHist

    def getLatestPoolUsageStr(self, poolGuid: str) -> str:
        usageHist = self.getPoolUsages(poolGuid)
        mostRecentUsage: schema.ZpoolUsageEvent = None
        latestTimestamp: float = 0
        for usage in usageHist:
            if usage.timestamp > latestTimestamp:
                latestTimestamp = usage.timestamp
                mostRecentUsage = usage
        available = str(mostRecentUsage.avail / 1_000_000_000.0)
        referenced = str(mostRecentUsage.refer / 1_000_000_000.0)
        volumes = str(mostRecentUsage.vols / 1_000_000_000.0)
        snapshots = str((mostRecentUsage.used - mostRecentUsage.refer - mostRecentUsage.vols) / 1_000_000_000.0)
        return ', '.join([available, referenced, snapshots, volumes])
    
    def getPoolDirectories(self, poolGuid: str, depth: int) -> List[schema.DirectoryTreeNode]:
        dirs: List[schema.DirectoryTreeNode] = self.poolDirCaches.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.readDirTable(poolGuid, depth))).get()
        return dirs
    
    def invalidateCache(self):
        for cache in self.usageCache.values():
            cache.invalidate()
        # Need to rebuild lambdas when depth setting is changed
        self.poolDirCaches = {}