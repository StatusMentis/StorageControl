from datetime import datetime
import logging
import os
from pathlib import Path
import signal
import subprocess
from typing import List, Tuple
import uuid
from backupDaemon import BackupDaemon
from configManager import ConfigManager
from dbManager import schema
from journalists.BackupWriter import BackupWriter
from journalists.Util import DATA_UNITS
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
            host.latestSnapName = "" if latestSnap is None else latestSnap.name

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
        backupWorkspace = SysInterface.getBackupDaemonWorkspace(ConfigManager.getWorkspace())
        pidPath = Path(os.path.join(backupWorkspace, procUuid + ".pid"))
        pidPath.unlink(True)

    def cancelBackupJob(self, hostUuid: str):
        job = self.backupReporter.getBackupProcByHostId(hostUuid)
        if job == None:
            return
        if job.localPID != None:
            os.kill(int(job.localPID), signal.SIGTERM)
        self.cleanupDaemonComplete(job.processUuid)

    def getInProgressSnap(self, hostUuid: str) -> str:
        job: schema.BackupProcess = self.backupReporter.getBackupProcByHostId(hostUuid)
        if job == None:
            return None
        return self.structReporter.getSnapshotById(job.toSnapId).name

    def pollBackupJob(self, hostUuid: str) -> Tuple[str, str, str]:
        job = self.backupReporter.getBackupProcByHostId(hostUuid)
        if job == None:
            logging.error("Backup job not found for host ID " + hostUuid + ". Polling failed")
            return "LOST", "Done", ""
        jobIsAlive = datetime.now().timestamp() - job.lastUpdated < 120
        if job.status == -1:
            self.backupWriter.deleteBackupProcess(job.processUuid)
            return "CANCEL", "Done", ""
        elif job.status == 1:
            self.cleanupDaemonComplete(job.processUuid)
            self.backupWriter.deleteBackupProcess(job.processUuid)
            self.backupWriter.updateHostLastAccess(hostUuid, datetime.now().timestamp())
            return "FIN", "Done", ""
        elif job.status > 1 or not jobIsAlive:
            if job.status > 1:
                logging.error("Backup job failed with message: " + job.statusMsg)
            self.cleanupDaemonComplete(job.processUuid)
            self.backupWriter.deleteBackupProcess(job.processUuid)
            msg = job.statusMsg if jobIsAlive else "Process is unresponsive"
            return "FAIL", "Done", msg
        return "RUNNING", str(job.percentComplete), ""

    def sendSnapToHost(self, poolGuid: str, hostUuid: str, snapName: str, incremental: bool) -> str:
        targetHost: schema.BackupHost = self.backupReporter.getHostById(poolGuid, hostUuid)
        if targetHost == None:
            return "Host does not exist"
        existingProc = self.backupReporter.getBackupProcByHostId(hostUuid)
        if existingProc != None:
            return "Backup already in progress"
        
        toSnapId = self.structReporter.getSnapshotByName(targetHost.poolGuid, snapName).guid
        latestSnap = self.structReporter.getSnapshotById(targetHost.latestSnapId)
        incrementalFromSnapName = "" if not incremental else latestSnap.name
        incrementalFromSnapId = "" if not incremental else latestSnap.guid
        jobUuid = str(uuid.uuid4())
        poolName = self.structReporter.getPool(targetHost.poolGuid).name
        sizeStr = BackupDaemon.getSendSize(poolName, incrementalFromSnapName, snapName)
        size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])
        curTimestamp = datetime.now().timestamp()

        self.backupWriter.createBackupProcess(schema.BackupProcess(jobUuid, hostUuid, targetHost.poolGuid, "", incrementalFromSnapId, toSnapId, size, 0, curTimestamp, curTimestamp, 0, ""))

        if targetHost.type == "ZFS":
            subprocess.Popen(['StorageControlBackup', jobUuid, poolName, snapName, incrementalFromSnapName,
                              targetHost.type, targetHost.location, targetHost.destUser, targetHost.destPool])
        elif targetHost.type == "Directory":
            subprocess.Popen(['StorageControlBackup', jobUuid, poolName, snapName, incrementalFromSnapName,
                              targetHost.type, targetHost.location, targetHost.fileFormat])
            
    def invalidateCache(self):
        self.structReporter.invalidateCache()
        self.backupReporter.invalidateCache()
            