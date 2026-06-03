from dataclasses import dataclass
import logging
from typing import Dict, List
from dbManager import schema
from dbManager.DBManager import DBManager
from reporters.cacher import AgeCacher

@dataclass
class SnapshotGroup:
    name: str
    creationTime: float
    used: float
    refer: float
    txGroup: str
    snaps: List[schema.ZpoolSnapshot]

class StructureReporter:
    
    poolsCache: AgeCacher
    poolSnapshotCache: Dict[str, AgeCacher] = {}
    poolCloneCache: Dict[str, AgeCacher] = {}
    idSnapshotCache: Dict[str, AgeCacher] = {}
    idCloneCache: Dict[str, AgeCacher] = {}

    def __init__(self, dbManager: DBManager, maxCacheAge: float):
        self.dbm = dbManager
        self.maxCacheAge = maxCacheAge
        self.poolsCache = AgeCacher(maxCacheAge, lambda : self.dbm.readPoolInfo())

    def getActivePools(self) -> List[schema.ZFSPool]:
        # Heartbeats are frequent. Don't bother with cache
        return self.dbm.readActivePools()

    def getPools(self) -> List[schema.ZFSPool]:
        pools: List[schema.ZFSPool] = self.poolsCache.get()
        return pools
    
    def getDefaultPoolId(self) -> str:
        pools = self.getActivePools()
        if len(pools) == 0:
            logging.error("No active pools found")
            return None
        return pools[0].guid
    
    def getPool(self, poolGuid: str) -> schema.ZFSPool:
        pools = self.getPools()
        selPool = None
        for pool in pools:
            if pool.guid == poolGuid:
                selPool = pool
        if selPool == None:
            logging.error("Pool with GUID " + poolGuid + " not found")
            return None
        return selPool
    
    def getSnapshots(self, poolGuid: str) -> List[schema.ZpoolSnapshot]:
        snaps = self.poolSnapshotCache.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.readPoolSnapshots(poolGuid))).get()
        return snaps
    
    def getSnapshotsInTXGroups(self, poolGuid: str) -> List[List[schema.ZpoolSnapshot]]:
        snaps: List[schema.ZpoolSnapshot] = self.poolSnapshotCache.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.readPoolSnapshots(poolGuid))).get()
        snapsInGroups: List[SnapshotGroup] = []
        for i in range(len(snaps)):
            addedToGroup = False
            for j in range(len(snapsInGroups)):
                if snapsInGroups[j].txGroup == snaps[i].creationTransaction:
                    snapsInGroups[j].snaps.append(snaps[i])
                    snapsInGroups[j].used += snaps[i].used
                    snapsInGroups[j].refer += snaps[i].refer
                    addedToGroup = True
                    break
            if not addedToGroup:
                group = SnapshotGroup(snaps[i].name, snaps[i].creationTime, snaps[i].used, snaps[i].refer, snaps[i].creationTransaction, [snaps[i]])
                snapsInGroups.append(group)
        return snapsInGroups
    
    def getClones(self, poolGuid: str) -> List[schema.ZpoolClone]:
        clones: List[schema.ZpoolClone] = self.poolCloneCache.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.readPoolClones(poolGuid))).get()
        for clone in clones:
            originSnap = self.getSnapshotById(clone.origin)
            clone.originName = originSnap.name if originSnap is not None else clone.origin
        return clones
    
    def getSnapshotsDeletable(self, poolGuid: str) -> Dict[str, bool]:
        snaps = self.getSnapshots(poolGuid)
        clones = self.getClones(poolGuid)
        deletable = {snap.guid : True for snap in snaps}
        for clone in clones:
            if clone.origin in deletable.keys():
                deletable[clone.origin] = False
        return deletable
    
    def getClonesDeletable(self, poolGuid: str) -> Dict[str, bool]:
        snaps = self.getSnapshots(poolGuid)
        clones = self.getClones(poolGuid)
        poolName = self.getPool(poolGuid).name
        deletableClones = {}
        for clone in clones:
            deletable = True
            for snap in snaps:
                if poolName + snap.origin == clone.name:
                    deletable = False
            deletableClones[clone.guid] = deletable
        return deletableClones
    
    def snapshotNameExists(self, snapName: str, poolGuid: str) -> bool:
        snaps = self.getSnapshots(poolGuid)
        pool = self.getPool(poolGuid)
        for snap in snaps:
            if snapName == pool.name + (snap.origin if len(snap.origin) > 1 else '') + '@' + snap.name:
                return True
        return False
    
    def getNewerGlobalSnapshots(self, poolGuid: str, minTimestamp: float) -> List[schema.ZpoolSnapshot]:
        snaps = self.getSnapshots(poolGuid)
        return [snap for snap in snaps if snap.creationTime > minTimestamp and snap.origin == ""]
    
    def getSnapshotByName(self, poolGuid: str, snapName: str) -> schema.ZpoolSnapshot:
        snaps = self.getSnapshots(poolGuid)
        for snap in snaps:
            if snap.name == snapName:
                return snap
        return None
    
    def getSnapshotById(self, snapId: str) -> schema.ZpoolSnapshot:
        snap = self.idSnapshotCache.setdefault(snapId, AgeCacher(self.maxCacheAge, lambda : self.dbm.getSnapshotById(snapId))).get()
        return snap
    
    def getCloneById(self, cloneId: str) -> schema.ZpoolClone:
        clone = self.idCloneCache.setdefault(cloneId, AgeCacher(self.maxCacheAge, lambda : self.dbm.getCloneById(cloneId))).get()
        return clone
    
    def cloneNameExists(self, cloneName: str, poolGuid: str) -> bool:
        clones = self.getClones(poolGuid)
        pool = self.getPool(poolGuid)
        for clone in clones:
            if cloneName == pool.name + '/' + clone.name:
                return True
        return False
    
    def generateCloneNameForSnap(self, name: str, poolGuid: str) -> str:
        poolName, snapshotName = name.split('@', maxsplit=1)
        cloneName = poolName + '/' + snapshotName + 'Clone'
        nameSalt = ''

        while self.cloneNameExists(cloneName + nameSalt, poolGuid):
            if len(nameSalt) > 0:
                nameSalt = str(int(nameSalt) + 1)
            else:
                nameSalt = '1'
        return cloneName + nameSalt

    def invalidateCache(self):
        self.poolsCache.invalidate()
        for snapCache in self.poolSnapshotCache.values():
            snapCache.invalidate()
        for cloneCache in self.poolCloneCache.values():
            cloneCache.invalidate()
        for snapCache in self.idSnapshotCache.values():
            snapCache.invalidate()
        for cloneCache in self.idCloneCache.values():
            cloneCache.invalidate()