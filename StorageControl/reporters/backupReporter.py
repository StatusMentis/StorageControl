

import logging
from typing import Dict, List

from dbManager import schema
from dbManager.DBManager import DBManager
from reporters.cacher import AgeCacher


class BackupReporter:

    poolHosts: Dict[str, AgeCacher]

    def __init__(self, dbManager: DBManager, maxCacheAge: float):
        self.dbm = dbManager
        self.maxCacheAge = maxCacheAge

    def getPoolHosts(self, poolGuid: str) -> List[schema.BackupHost]:
        hosts: List[schema.BackupHost] = self.poolHosts.setdefault(poolGuid, AgeCacher(self.maxCacheAge, lambda : self.dbm.getPoolBackupHosts(poolGuid))).get()
        return hosts

    def getHostById(self, poolGuid: str, hostId) -> schema.BackupHost:
        hosts = self.getPoolHosts(poolGuid)
        for host in hosts:
            if host.uuid == hostId:
                return host
        return None
    
    def similarHostExists(self, poolGuid: str, type: str, location: str, destPool: str):
        for host in self.getPoolHosts(poolGuid):
            if host.type == type:
                if host.type == "Directory" and host.location == location:
                    return True
                elif host.type == "ZFS" and host.location == location and host.destPool == destPool:
                    return True
        return False
    
    def getBackupProcByHostId(self, hostUuid: str) -> schema.BackupProcess:
        # Do not cache for now. Status updates regularly
        processes = self.dbm.getProcessesByHostId(hostUuid)
        if len(processes) == 0:
            logging.warning("Backup process for host ID " + hostUuid + " not found")
            return None
        if len(processes) > 1:
            logging.warning("Multiple backup processes for host ID " + hostUuid + " found")
        return processes[0]
    
    def invalidateCache(self):
        for cache in self.poolHosts.values():
            cache.invalidate()
