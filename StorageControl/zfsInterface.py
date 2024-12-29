from dataclasses import dataclass, field
import datetime
import json
import logging
import os
import signal
import subprocess
from dateutil import parser
from pathlib import Path
from typing import Dict, List, Tuple
import uuid

from backupDaemon import BackupDaemon
from dbManager import schema
from journalists.ZFSListParser import ZFSListParser
from journalists.ZFSSnapshotParser import SnapshotParser
from reporters.structureReporter import StructureReporter
from sysInterface import SysInterface
import updateStatus


@dataclass
class BackupHost:
    poolId: str
    type: str
    location: str
    lastAccess: str
    lastSnap: str
    isRemote: bool
    newerSnaps: List[schema.ZpoolSnapshot] = field(default_factory=list)
    bareSnapSizes: List[str] = field(default_factory=list)
    incremSnapSizes: List[str] = field(default_factory=list)
    destUser: str = ""
    destPool: str = ""
    fileFormat: str = ""
    uuid: str = ""
    inProgressSnap: str = ""
    inProgressUuid: str = ""
    available = True
    unavailableMsg = ""

    def to_dict(self):
        res = {}
        res["pool"] = self.poolId
        res["type"] = self.type
        res["location"] = self.location
        res["lastAccess"] = self.lastAccess
        res["lastSnap"] = self.lastSnap
        res["isRemote"] = self.isRemote
        res["destUser"] = self.destUser
        res["destPool"] = self.destPool
        res["fileFormat"] = self.fileFormat
        res["uuid"] = self.uuid
        res["inProgressSnap"] = self.inProgressSnap
        res["inProgressUuid"] = self.inProgressUuid
        return res
    
    def from_dict(hostDict):
        return BackupHost(hostDict["pool"], hostDict["type"], hostDict["location"], hostDict["lastAccess"],
                          hostDict["lastSnap"], hostDict["isRemote"], destUser=hostDict["destUser"], destPool=hostDict["destPool"],
                          fileFormat=hostDict["fileFormat"], uuid=hostDict["uuid"], inProgressSnap=hostDict["inProgressSnap"],
                          inProgressUuid=hostDict["inProgressUuid"])


class ZfsInterface:
    nonSendableSnaps: Dict[str, List[str]] = {}
    backupHosts: List[BackupHost] = []

    workspace = ""

    def __init__(self, workspace, structReporter: StructureReporter):
        self.workspace = workspace
        self.structReporter = structReporter
        
    def updateStorageStatus(self, runDU: bool):
        updateStatus.run(runDU, True)
        self.parseBackupHosts()
        self.updateHostStatus()
        self.updateHostAvailableSnaps()
    
    
    def parseBackupHosts(self):
        hostsFile = Path(self.workspace + "/backupHosts.json")
        if not hostsFile.is_file():
            self.backupHosts = []
            self.updateHostStatus()
            self.updateHostAvailableSnaps()
            return
        
        with open(hostsFile, "r") as f:
            hostsJson = json.load(f)
            self.backupHosts = []
            for host in hostsJson:
                self.backupHosts.append(BackupHost.from_dict(host))
                
    def updateHostAvailableSnaps(self):
        for host in self.backupHosts:
            hostPool = self.structReporter.getPool(host.poolId)
            latestSnap = self.structReporter.getSnapshotByName(host.poolId, host.lastSnap[1:])
            if latestSnap == None:
                host.newerSnaps = [snap for snap in self.structReporter.getSnapshots(host.poolId) if snap.origin == ""]
            else:
                host.newerSnaps = self.structReporter.getNewerGlobalSnapshots(host.poolId, latestSnap.creationTime)
                host.incremSnapSizes = [BackupDaemon.getSendSize(hostPool.name, latestSnap.name, snap.name) for snap in host.newerSnaps]
            host.bareSnapSizes = [BackupDaemon.getSendSize(hostPool.name, "", snap.name) for snap in host.newerSnaps]

    # TODO: Some of this is likely broken and should be refactored / reimagined anyway
    def updateHostStatus(self):
        for host in self.backupHosts:
            if len(host.inProgressUuid) > 0:
                host.available = True
                continue


            if host.type == "Directory":
                destination = Path(host.location)
                host.available = destination.is_dir()
                host.lastSnap = ""
                if not host.available:
                    host.unavailableMsg = "Directory is not mounted or does not exist"
                    continue
                for toSnap in self.structReporter.getSnapshots(host.poolId):
                    bareSnapPath = BackupDaemon.getLocalBackupPath(toSnap.name, "", host.location, host.fileFormat)
                    toSnapExists = Path(bareSnapPath).is_file()
                    for fromSnap in self.structReporter.getSnapshots(host.poolId):
                        if toSnapExists:
                            break
                        incremSnapPath = BackupDaemon.getLocalBackupPath(toSnap.name, fromSnap.name, host.location, host.fileFormat)
                        toSnapExists = Path(incremSnapPath).is_file()
                    if toSnapExists:
                        host.lastSnap = "@" + toSnap.name
            elif host.type == "ZFS":
                host.available = True
                host.lastSnap = ""
                sshTest = subprocess.run([SysInterface.getCommandLoc('ssh'), '-n', '-o', 'PasswordAuthentication=no', host.destUser + '@' + host.location],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if sshTest.returncode != 0:
                    host.available = False
                    host.unavailableMsg = "SSH connection could not be established"
                    continue

                datasetTest = subprocess.Popen([SysInterface.getCommandLoc('ssh'), host.destUser + '@' + host.location, "zfs", "list", "-o", 'name,used,avail,refer,origin,mountpoint,guid,creation'],
                                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                zfsListOutput = datasetTest.communicate()[0].decode().split('\n')
                foreignPools, foreignClones = ZFSListParser.parseNamesOnly(zfsListOutput)
                targetPoolname = host.destPool.split('/')[0]
                if targetPoolname not in foreignPools:
                    host.available = False
                    host.unavailableMsg = "Pool " + targetPoolname + " does not exist on target host"
                    continue

                if host.available:
                    host.lastSnap = ""
                    sshProc = subprocess.Popen([SysInterface.getCommandLoc('ssh'), host.destUser + '@' + host.location, "zfs", "list", "-t", "snapshot", "-o", 'name,used,refer,guid,creation'],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    snapshotOutput = sshProc.communicate()[0].decode().split('\n')
                    snapshotInfo = SnapshotParser.parseNamesAndPools(snapshotOutput)

                    latestSnap = ""
                    latestTime = None
                    for snapInfo in snapshotInfo:
                        for localSnap in self.structReporter.getSnapshots(host.poolId):
                            # Dataset/pool checking might be broken
                            if localSnap.name == snapInfo[0] and snapInfo[1] == host.destPool:
                                if latestTime == None or parser.parse(localSnap.creationTime) > latestTime:
                                    latestTime = parser.parse(localSnap.creationTime)
                                    latestSnap = snapInfo[0]
                                break
                    host.lastSnap = '@' + latestSnap if len(latestSnap) > 0 else ""

                for clone in foreignClones:
                    if clone == '/'.join(host.destPool.split('/')[1:]) and len(host.lastSnap) == 0:
                        host.available = False
                        host.unavailableMsg = "Target dataset " + '/'.join(host.destPool.split('/')[1:]) + " already exists in pool " + \
                            targetPoolname + ", but does not have snapshots in common"
                        continue

    def addBackupHost(self, poolId: str, type: str, location: str, isRemote: bool,
                      destUser: str, destPool: str, fileFormat: str):
        self.parseBackupHosts()
        self.backupHosts.append(BackupHost(
            poolId, type, location, "", "", isRemote, [], [],
            [], destUser, destPool, fileFormat, str(uuid.uuid4()), "", ""))
        self.saveBackupHosts()
        self.updateHostStatus()
        self.updateHostAvailableSnaps()

    def removeBackupHostById(self, uuid: str):
        self.backupHosts = [host for host in self.backupHosts if not host.uuid == uuid]
        self.saveBackupHosts()

    def getBackupHostById(self, uuid: str) -> BackupHost:
        for host in self.backupHosts:
            if host.uuid == uuid:
                return host
        return None
        
    def saveBackupHosts(self):
        with open(self.workspace + "/backupHosts.json", "w") as f:
            json.dump([host.to_dict() for host in self.backupHosts], f)

    def similarHostExists(self, type: str, location: str, destPool: str) -> bool:
        for host in self.backupHosts:
            if host.type == type:
                if host.type == "Directory" and host.location == location:
                    return True
                elif host.type == "ZFS" and host.location == location and host.destPool == destPool:
                    return True
        return False
    
    def isValidBackupLocation(type: str, location: str):
        if type == "Directory":
            return location[0] == '/' and (Path(location).parent.is_dir() or Path(location).is_dir())
        elif type == "ZFS":
            # Not really a great way to check validity of e.g. a domain without necessarily being able to ping it
            return True
        return False

    def sendSnapToHost(self, hostUuid: str, snapName: str, incremental: bool, password: str) -> str:
        self.parseBackupHosts()
        self.updateHostStatus()
        targetHost = self.getBackupHostById(hostUuid)
        if targetHost == None:
            return "Host does not exist"
        if len(targetHost.inProgressSnap) > 0:
            return "Backup already in progress"
        
        
        incrementalFromSnapName = "" if not incremental else targetHost.lastSnap.lstrip('@')
        jobUuid = str(uuid.uuid4())

        with open(os.path.join(SysInterface.getBackupDaemonWorkspace(), jobUuid + ".info"), "w") as f:
            f.write("PercentComplete: 0\n")
            f.write("Updated: " + datetime.datetime.now().isoformat() + "\n")
        poolName = self.structReporter.getPool(targetHost.poolId).name
        if targetHost.type == "ZFS":
            subprocess.Popen(['StorageControlBackup', jobUuid, poolName, snapName, incrementalFromSnapName,
                              password, targetHost.type, targetHost.location, targetHost.destUser, targetHost.destPool])
        elif targetHost.type == "Directory":
            subprocess.Popen(['StorageControlBackup', jobUuid, poolName, snapName, incrementalFromSnapName,
                              password, targetHost.type, targetHost.location, targetHost.fileFormat])
            
        targetHost.inProgressSnap = snapName
        targetHost.inProgressUuid = jobUuid
        self.updateHostStatus()
        self.saveBackupHosts()
    
        
    def pollBackupJob(self, hostUuid: str) -> str:
        host = self.getBackupHostById(hostUuid)
        jobUuid = host.inProgressUuid
        completionExists, isComplete, status, msg = self.readBackupDaemonCompletion(jobUuid)
        if completionExists and isComplete:
            self.parseBackupHosts()
            pollResult = ""
            if status == "Success":
                host.lastSnap = host.inProgressSnap
                host.lastAccess = datetime.datetime.now().isoformat()
                pollResult = "Done"
            elif status == "Failure":
                logging.error("Backup job failed with message: " + msg)
                pollResult = "Fail"
            host.inProgressSnap = ""
            host.inProgressUuid = ""
            self.saveBackupHosts()
            self.updateHostStatus()
            self.updateHostAvailableSnaps()
            self.cleanupDaemonComplete(jobUuid)
            return pollResult
        infoExists, percentComplete, age = self.readBackupDaemonInfo(jobUuid)
        if not infoExists or age.seconds > 120:
            # Make sure it was cleaned up
            self.cancelBackupJob(hostUuid)
            return "Lost"
        return percentComplete
    
    def cancelBackupJob(self, hostUuid: str):
        self.parseBackupHosts()
        host = self.getBackupHostById(hostUuid)
        jobUuid = host.inProgressUuid
        host.inProgressSnap = ""
        host.inProgressUuid = ""
        pidExists, pid = self.readBackupDaemonPid(jobUuid)
        if pidExists:
            os.kill(int(pid), signal.SIGTERM)
        self.saveBackupHosts()
        self.updateHostStatus()
        self.updateHostAvailableSnaps()
        self.cleanupDaemonComplete(jobUuid)

    # Return file exists, completion percent, updated timestamp
    def readBackupDaemonInfo(self, jobUuid: str) -> Tuple[bool, str, datetime.timedelta]:
        infoPath = Path(os.path.join(SysInterface.getBackupDaemonWorkspace(), jobUuid + ".info"))
        if not (infoPath.exists() and infoPath.is_file()):
            return False, 0, None
        lines = []
        with open(infoPath) as f:
            lines = f.readlines()
        completion, age = "0", None
        for line in lines:
            if "PercentComplete" in line:
                completion = line.split(":")[1].strip()
            elif "Updated" in line:
                age = datetime.datetime.now() - datetime.datetime.fromisoformat(':'.join(line.split(":")[1:]).strip())
        return True, completion, age
    
    # Return file exists, is complete, status, and message
    def readBackupDaemonCompletion(self, jobUuid: str) -> Tuple[bool, bool, str, str]:
        statusPath = Path(os.path.join(SysInterface.getBackupDaemonWorkspace(), jobUuid + ".complete"))
        if not (statusPath.exists() and statusPath.is_file()):
            return False, False, None, None
        lines = []
        with open(statusPath) as f:
            lines = f.readlines()
        if len(lines) == 0 or lines[0].strip() != "Complete":
            return True, False, "", ""
        
        status, msg = None, None
        for line in lines[1:]:
            if "Status" in line:
                status = line.split(":")[1].strip()
            elif "Msg" in line:
                msg = ':'.join(line.split(":")[1:]).strip()
        return True, True, status, msg
        
    def readBackupDaemonPid(self, jobUuid: str) -> Tuple[bool, str]:
        pidPath = Path(os.path.join(SysInterface.getBackupDaemonWorkspace(), jobUuid + ".pid"))
        if not (pidPath.exists() and pidPath.is_file()):
            return False, None
        lines = []
        with open(pidPath) as f:
            lines = f.readlines()
        return True, ''.join(lines).strip()
    
    def cleanupDaemonComplete(self, jobUuid: str):
        backupWorkspace = SysInterface.getBackupDaemonWorkspace()
        infoPath = Path(os.path.join(backupWorkspace, jobUuid + ".info"))
        completePath = Path(os.path.join(backupWorkspace, jobUuid + ".complete"))
        pidPath = Path(os.path.join(backupWorkspace, jobUuid + ".pid"))
        infoPath.unlink(True)
        completePath.unlink(True)
        pidPath.unlink(True)

    def getBackupHosts(self):
        return self.backupHosts
    
