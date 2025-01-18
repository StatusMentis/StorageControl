import os
from pathlib import Path
from typing import List
import uuid
from configManager import ConfigManager
from dbManager import schema
from dbManager.DBManager import DBManager
from journalists.foreignHostAdapters.hostAdapter import HostAdapter
from sysInterface import SysInterface


class BackupWriter:
    lockStatusWriting: bool = False

    def __init__(self, dbManager: DBManager):
        self.dbm = dbManager
    
    def addBackupHost(self, poolId: str, type: str, location: str,
                      destUser: str, destPool: str, fileFormat: str):
        hostUuid = str(uuid.uuid4())
        # Scan for availability and last snap
        host = schema.BackupHost(hostUuid, poolId, type, location, 0, "", destUser, destPool, fileFormat, 0, "")
        self.dbm.createBackupHost(host)
        self.updateHostAvailability([host.poolGuid])

    def updateHostAvailability(self, poolIds: List[str]):
        for pool in poolIds:
            for host in self.dbm.getPoolBackupHosts(pool):
                backupJobs = self.dbm.getProcessesByHostId(host.uuid)
                if len(backupJobs) > 0:
                    # If backup is running, don't update, but set available
                    self.dbm.updateHostAvailability(host.uuid, host.latestSnapId, 1, "Backup in progress")
                    return

                adapter: HostAdapter = HostAdapter.getAdapter(host, self.dbm.readPoolSnapshots(host.poolGuid))
                adapter.build()
                if not adapter.getIsAvailable():
                    self.dbm.updateHostAvailability(host.uuid, host.latestSnapId, 0, adapter.getStatusMsg())
                    return
                latestSnap = adapter.getLatestSnap()
                self.dbm.updateHostAvailability(host.uuid, "" if latestSnap == None else adapter.getLatestSnap().guid, 1, adapter.getStatusMsg())
        

    def removeHostById(self, hostId: str) -> bool:
        procs = self.dbm.getProcessesByHostId(hostId)
        if len(procs) > 0:
            return False
        self.dbm.removeBackupHostById(hostId)
        return True
    
    def updateHostLastAccess(self, hostId: str, timestamp: float):
        self.dbm.updateHostLastAccess(hostId, timestamp)





    def createBackupProcess(self, proc: schema.BackupProcess):
        self.dbm.writeNewBackupProcess(proc)

    def writeProcessPid(self, processId: str) -> bool:
        pidPath = Path(os.path.join(SysInterface.getBackupDaemonWorkspace(ConfigManager.getWorkspace()), processId + ".pid"))
        if not (pidPath.exists() and pidPath.is_file()):
            return False
        lines = []
        with open(pidPath) as f:
            lines = f.readlines()
        self.dbm.writeBackupProcessPid(processId, ''.join(lines).strip())
        return True

    def writeProcessStatus(self, processId: str, completionPerc: float, updateTime: float, status: int, statusMsg: str):
        if self.lockStatusWriting:
            return
        if status != 0:
            self.lockStatusWriting = True
        self.dbm.updateProcessStatus(processId, completionPerc, updateTime, status, statusMsg)

    def deleteBackupProcess(self, processId: str):
        self.dbm.deleteProcessById(processId)