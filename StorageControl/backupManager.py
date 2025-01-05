from datetime import datetime
import os
from pathlib import Path
import signal
import subprocess
from typing import List, Tuple
import uuid
from backupDaemon import BackupDaemon
from dbManager import schema
from journalists.BackupWriter import BackupWriter
from reporters.backupReporter import BackupReporter
from reporters.structureReporter import StructureReporter
from sysInterface import SysInterface


class BackupManager:

    def __init__(self, backupReporter: BackupReporter, structureReporter: StructureReporter, backupWriter: BackupWriter):
        self.backupReporter = backupReporter
        self.structReporter = structureReporter
        self.backupWriter = backupWriter

    def getBackupHosts(self, poolGuid: str) -> List[schema.BackupHost]:
        hosts = self.backupReporter.getPoolHosts(poolGuid)
        pool = self.structReporter.getPool(poolGuid)
        for host in hosts:
            activeJob = self.backupReporter.getBackupProcByHostId(host.uuid)
            host.inProgressUuid = "" if activeJob == None else activeJob.processUuid
            latestSnap = self.structReporter.getSnapshotById(host.latestSnapId)

            if latestSnap == None:
                host.newerSnaps = [snap for snap in self.structReporter.getSnapshots(host.poolGuid) if snap.origin == ""]
            else:
                host.newerSnaps = self.structReporter.getNewerGlobalSnapshots(host.poolGuid, latestSnap.creationTime)
                host.incremSnapSizes = [BackupDaemon.getSendSize(pool.name, latestSnap.name, snap.name) for snap in host.newerSnaps]
            host.bareSnapSizes = [BackupDaemon.getSendSize(pool.name, "", snap.name) for snap in host.newerSnaps]
        return hosts
    
    def getBackupHost(self, poolGuid: str, hostUuid: str) -> schema.BackupHost:
        return self.backupReporter.getHostById(poolGuid, hostUuid)
    
    def addBackupHost(self, poolGuid: str, type: str, location: str, destUser: str, destPool: str, fileFormat: str):
        self.backupWriter.addBackupHost(poolGuid, type, location, destUser, destPool, fileFormat)

    def similarHostExists(self, poolGuid: str, type: str, location: str, destPool: str) -> bool:
        return self.backupReporter.similarHostExists(poolGuid, type, location, destPool)

    def removeBackupHost(self, hostId: str):
        self.backupWriter.removeHostById(hostId)

    def cleanupDaemonComplete(self, procUuid: str):
        backupWorkspace = SysInterface.getBackupDaemonWorkspace()
        pidPath = Path(os.path.join(backupWorkspace, procUuid + ".pid"))
        pidPath.unlink(True)
        self.backupWriter.deleteBackupProcess(procUuid)

    def cancelBackupJob(self, hostUuid: str):
        job = self.backupReporter.getBackupProcByHostId(hostUuid)
        if job == None:
            return
        if job.localPID != None:
            os.kill(int(job.localPID), signal.SIGTERM)
        # TODO: UPDATE FULL DB ON ALL MODIFYING CALLS IN MANAGER
        self.cleanupDaemonComplete(job.processUuid)

    def getInProgressSnap(self, hostUuid: str) -> str:
        job: schema.BackupProcess = self.backupReporter.getBackupProcByHostId(hostUuid)
        return self.structReporter.getSnapshotById(job.toSnapId).name

    def pollBackupJob(self, hostUuid: str) -> Tuple[str, str]:
        job = self.backupReporter.getBackupProcByHostId(hostUuid)
        jobIsAlive = datetime.now().timestamp() - job.lastUpdated < 120
        if job.status != 0 or not jobIsAlive:
            status = "FAIL" if job.status > 1 or (not jobIsAlive and job.status == 0) else "DONE"
            self.cleanupDaemonComplete(job.processUuid)
            self.backupWriter.updateHostLastAccess(hostUuid, datetime.now().timestamp)
            return status, "Done"
        return "RUNNING", str(job.percentComplete)

    def sendSnapToHost(self, hostUuid: str, snapName: str, incremental: bool, password: str) -> str:
        targetHost: schema.BackupHost = self.backupReporter.getHostById(hostUuid)
        if targetHost == None:
            return "Host does not exist"
        existingProc = self.backupReporter.getBackupProcByHostId(hostUuid)
        if existingProc != None:
            return "Backup already in progress"
        
        toSnapId = self.structReporter.getSnapshotByName(targetHost.poolGuid, snapName)
        latestSnap = self.structReporter.getSnapshotById(targetHost.latestSnapId)
        incrementalFromSnapName = "" if not incremental else latestSnap.name
        incrementalFromSnapId = "" if not incremental else latestSnap.guid
        jobUuid = str(uuid.uuid4())
        poolName = self.structReporter.getPool(targetHost.poolGuid).name
        size = BackupDaemon.getSendSize(poolName, incrementalFromSnapName, snapName)

        self.backupWriter.createBackupProcess(schema.BackupProcess(jobUuid, hostUuid, targetHost.poolGuid, "", incrementalFromSnapId, toSnapId, size, 0, datetime.now().timestamp(), 0, 0))

        if targetHost.type == "ZFS":
            subprocess.Popen(['StorageControlBackup', jobUuid, poolName, snapName, incrementalFromSnapName,
                              password, targetHost.type, targetHost.location, targetHost.destUser, targetHost.destPool])
        elif targetHost.type == "Directory":
            subprocess.Popen(['StorageControlBackup', jobUuid, poolName, snapName, incrementalFromSnapName,
                              password, targetHost.type, targetHost.location, targetHost.fileFormat])
            
    def invalidateCache(self):
        self.structReporter.invalidateCache()
        self.backupReporter.invalidateCache()
            