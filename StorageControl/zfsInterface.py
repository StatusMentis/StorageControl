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
from processStatus import parseCurrentStatus
import sharedSummaryClasses
from ZfsSnapshotParser import SnapshotParser
from ZfsListParser import ZfsListParser
from sysInterface import SysInterface
import updateStatus


@dataclass
class BackupHost:
    pool: str
    type: str
    location: str
    lastAccess: str
    lastSnap: str
    isRemote: bool
    newerSnaps: List[sharedSummaryClasses.SnapshotInfo] = field(default_factory=list)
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
        res["pool"] = self.pool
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
    storageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = {}
    snapSizes: Dict[str, Dict[str, Dict[str, str]]] = {}
    nonSendableSnaps: Dict[str, List[str]] = {}
    backupHosts: List[BackupHost] = []

    workspace = ""

    def __init__(self, workspace):
        self.workspace = workspace

    def readStorageStatus(self):
        self.storageStatus = parseCurrentStatus(self.workspace, False)
        
    def updateStorageStatus(self, runDU: bool):
        updateStatus.run(self.workspace, runDU, True)
        self.readStorageStatus()
        self.parseBackupHosts()
        self.updateHostStatus()
        self.updateHostAvailableSnaps()

    def getUsageDataStr(self, pool: str):
        if pool not in self.storageStatus.keys():
            return ""
        summary = self.storageStatus[pool]
        return str(summary.avail / 1000000000) + ", " + str(summary.refer / 1000000000) + ", " + str((summary.used - summary.refer) / 1000000000)
    
    def runDestroySnap(self, name: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'destroy', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        self.updateStorageStatus(False)
        return None

    def runDestroyClone(self, name: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'unmount', '-f', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'destroy', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "cannot unmount" in stderr:
            return "Cannot unmount, dataset is busy"
        self.updateStorageStatus(False)
        return None

    def runCreateSnapshot(self, name: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'snapshot', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        self.updateStorageStatus(False)
        return None

    def runCloneSnapshot(self, snapName: str, cloneName: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'clone', snapName, cloneName],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        if "dataset already exists" in stderr:
            return "Clone named " + cloneName + " already exists"
        self.updateStorageStatus(False)
        return None
    
    def isValidSnapshotName(name: str) -> bool:
        if name == None or '@' not in name:
            return False
        poolName, snapshotName = name.split('@', maxsplit=1)
        if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
            return False
        return True
    
    def snapshotNameExists(self, name: str) -> bool:
        for poolSummary in self.storageStatus.values():
            for snap in poolSummary.snapshots:
                if name == poolSummary.name + (snap.origin if len(snap.origin) > 1 else '') + '@' + snap.name:
                    return True
        return False
    
    def isValidCloneName(name: str) -> str:
        if name == None or '/' not in name:
            return False
        poolName, cloneName = name.split('/', maxsplit=1)
        if cloneName == None or poolName == None or len(cloneName) == 0 or len(poolName) == 0:
            return False
        return True
    
    def cloneNameExists(self, name: str) -> bool:
        for poolSummary in self.storageStatus.values():
            for clone in poolSummary.clones:
                if name == poolSummary.name + '/' + clone.name:
                    return True
        return False
    
    def generateCloneNameForSnap(self, name: str) -> str:
        poolName, snapshotName = name.split('@', maxsplit=1)
        cloneName = poolName + '/' + snapshotName + 'Clone'
        nameSalt = ''
        # Could do this more intelligently. But if you have thousands of clones named this way,
        # consider this the price for your sins
        while self.cloneNameExists(cloneName + nameSalt):
            if len(nameSalt) > 0:
                nameSalt = str(int(nameSalt) + 1)
            else:
                nameSalt = '1'
        return cloneName + nameSalt

    def getNewerSnaps(self, pool: str, creationTime: datetime.datetime) -> List[sharedSummaryClasses.SnapshotInfo]:
        newerSnaps = []
        for snap in self.storageStatus[pool].snapshots:
            if snap.origin != "":
                continue
            if parser.parse(snap.creationTime) > creationTime:
                newerSnaps.append(snap)
        return newerSnaps
    
    def getReferencedSnapshot(self, pool, name):
        for snap in self.storageStatus[pool].snapshots:
            if snap.name == name:
                return snap
        return None
    
    def getDirInSnapshot(self, pool, snapName, dir):
        poolMnt = self.storageStatus[pool].mount
        leftSnapSplit = snapName.split('@')
        if len(leftSnapSplit) < 2:
            return poolMnt + dir
        else:
            leftSnapMntExt = "" if len(leftSnapSplit[0].split('/')) < 2 else '/'.join(leftSnapSplit[0].split('/')[1:])
            return os.path.join(poolMnt, leftSnapMntExt, ".zfs/snapshot", leftSnapSplit[1] + dir)
    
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

    def updatePoolSnapSizes(self):
        for pool in self.storageStatus.keys():
            self.snapSizes[pool] = {}
            self.snapSizes[pool][""] = {}
            for s in self.storageStatus[pool].snapshots:
                self.snapSizes[pool][s.name] = {}
            numSnaps = len(self.storageStatus[pool].snapshots)
            for i in range(numSnaps):
                fromName = self.storageStatus[pool].snapshots[i].name
                bareSize = ZfsInterface.getSendSize(pool, "", fromName)
                self.snapSizes[pool][""][fromName] = bareSize
                self.snapSizes[pool][fromName][""] = bareSize
                for j in range(i + 1, numSnaps):
                    toName = self.storageStatus[pool].snapshots[j].name
                    size = ZfsInterface.getSendSize(pool, fromName, toName)
                    logging.error("From: " + fromName + " to " + toName + ", size: " + size)
                    self.snapSizes[pool][fromName][toName] = size
                    self.snapSizes[pool][toName][fromName] = size
                
    def updateHostAvailableSnaps(self):
        self.updatePoolSnapSizes()
        for host in self.backupHosts:
            latestSnap = self.getReferencedSnapshot(host.pool, host.lastSnap[1:])
            if latestSnap == None:
                host.newerSnaps = [snap for snap in self.storageStatus[host.pool].snapshots if snap.origin == ""]
            else:
                host.newerSnaps = self.getNewerSnaps(host.pool, parser.parse(latestSnap.creationTime))
                host.incremSnapSizes = [ZfsInterface.getSendSize(host.pool, latestSnap.name, snap.name) for snap in host.newerSnaps]
            host.bareSnapSizes = [ZfsInterface.getSendSize(host.pool, "", snap.name) for snap in host.newerSnaps]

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
                for toSnap in self.storageStatus[host.pool].snapshots:
                    bareSnapPath = BackupDaemon.getLocalBackupPath(toSnap.name, "", host.location, host.fileFormat)
                    toSnapExists = Path(bareSnapPath).is_file()
                    for fromSnap in self.storageStatus[host.pool].snapshots:
                        if toSnapExists:
                            break
                        incremSnapPath = BackupDaemon.getLocalBackupPath(toSnap.name, "@" + fromSnap.name, host.location, host.fileFormat)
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

                datasetTest = subprocess.Popen([SysInterface.getCommandLoc('ssh'), host.destUser + '@' + host.location, "zfs", "list", "-o", "name,used,avail,refer,origin,mountpoint"],
                                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                zfsListOutput = datasetTest.communicate()[0].decode().split('\n')
                listParser = ZfsListParser("")
                listInfo = listParser.parsePoolList(zfsListOutput)
                targetPoolname = host.destPool.split('/')[0]
                if targetPoolname not in listInfo.keys():
                    host.available = False
                    host.unavailableMsg = "Pool " + targetPoolname + " does not exist on target host"
                    continue

                if host.available:
                    host.lastSnap = ""
                    sshProc = subprocess.Popen([SysInterface.getCommandLoc('ssh'), host.destUser + '@' + host.location, "zfs", "list", "-t", "snapshot", "-o", "name,used,refer,creation"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    snapshotOutput = sshProc.communicate()[0].decode().split('\n')
                    snapParser = SnapshotParser("")
                    snapshotInfo = snapParser.parseSnapshots(snapshotOutput)

                    latestSnap = ""
                    latestTime = None
                    for snapInfo in snapshotInfo.get(host.destPool.split('/')[0], []):
                        for localSnap in self.storageStatus[host.pool].snapshots:
                            if localSnap.name == snapInfo.name:
                                if latestTime == None or parser.parse(localSnap.creationTime) > latestTime:
                                    latestTime = parser.parse(localSnap.creationTime)
                                    latestSnap = snapInfo.name
                                break
                    host.lastSnap = '@' + latestSnap if len(latestSnap) > 0 else ""

                for clone in listInfo[targetPoolname][1]:
                    if clone.name == '/'.join(host.destPool.split('/')[1:]) and len(host.lastSnap) == 0:
                        host.available = False
                        host.unavailableMsg = "Target dataset " + '/'.join(host.destPool.split('/')[1:]) + " already exists in pool " + \
                            targetPoolname + ", but does not have snapshots in common"
                        continue
                
    def getSendSize(pool: str, lastSnap: str, newerSnap: str) -> str:
        cmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Rnvpi', pool + '@' + lastSnap, pool + '@' + newerSnap] if len(lastSnap) > 0 else \
            [SysInterface.getCommandLoc('zfs'), 'send', '-Rnv', pool + '@' + newerSnap]
        sendDryProc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        dryRunOut = sendDryProc.stdout.decode()
        return dryRunOut.split(' ')[-1].strip()

    def addBackupHost(self, pool: str, type: str, location: str, isRemote: bool,
                      destUser: str, destPool: str, fileFormat: str):
        self.parseBackupHosts()
        self.backupHosts.append(BackupHost(
            pool, type, location, "", "", isRemote, [], [],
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
            # Not really a great way to check validity of e.g. localhost without necessarily being able to ping it
            return True
        return False

    def sendSnapToHost(self, hostUuid: str, snapName: str, incremental: bool, password: str) -> str:
        self.parseBackupHosts()
        targetHost = self.getBackupHostById(hostUuid)
        if targetHost == None:
            return "Host does not exist"
        if len(targetHost.inProgressSnap) > 0:
            return "Backup already in progress"
        
        
        incrementalFromSnapName = "" if not incremental else (targetHost.pool + targetHost.lastSnap)
        jobUuid = str(uuid.uuid4())

        estimatedSize = 0
        for i in range(len(targetHost.newerSnaps)):
            if targetHost.newerSnaps[i].name == snapName:
                if incremental:
                    estimatedSize = int(targetHost.incremSnapSizes[i]) if targetHost.incremSnapSizes[i][-1].isdigit() else \
                        int(float(targetHost.incremSnapSizes[i][:-1]) * sharedSummaryClasses.DATA_UNITS[targetHost.incremSnapSizes[i][-1]])
                else:
                    estimatedSize = int(targetHost.bareSnapSizes[i]) if targetHost.bareSnapSizes[i][-1].isdigit() else \
                        int(float(targetHost.bareSnapSizes[i][:-1]) * sharedSummaryClasses.DATA_UNITS[targetHost.bareSnapSizes[i][-1]])
                    
        backupDir = Path(os.path.join(self.workspace, "BackupJobs"))
        if not (backupDir.exists() and backupDir.is_dir()):
            backupDir.mkdir()

        with open(os.path.join(backupDir, jobUuid + ".info"), "w") as f:
            f.write("PercentComplete: 0\n")
            f.write("Updated: " + datetime.datetime.now().isoformat() + "\n")
        if targetHost.type == "ZFS":
            subprocess.Popen(['StorageControlBackup', backupDir.as_posix(), jobUuid, targetHost.pool, snapName, incrementalFromSnapName, password, str(estimatedSize), targetHost.type, targetHost.location, targetHost.destUser, targetHost.destPool])
        elif targetHost.type == "Directory":
            subprocess.Popen(['StorageControlBackup', backupDir.as_posix(), jobUuid, targetHost.pool, snapName, incrementalFromSnapName, password, str(estimatedSize), targetHost.type, targetHost.location, targetHost.fileFormat])
            
        targetHost.inProgressSnap = snapName
        targetHost.inProgressUuid = jobUuid
        self.updateHostStatus()
        self.updateHostAvailableSnaps()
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
        infoPath = Path(os.path.join(self.workspace, "BackupJobs", jobUuid + ".info"))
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
        statusPath = Path(os.path.join(self.workspace, "BackupJobs", jobUuid + ".complete"))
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
        pidPath = Path(os.path.join(self.workspace, "BackupJobs", jobUuid + ".pid"))
        if not (pidPath.exists() and pidPath.is_file()):
            return False, None
        lines = []
        with open(pidPath) as f:
            lines = f.readlines()
        return True, ''.join(lines).strip()
    
    def cleanupDaemonComplete(self, jobUuid: str):
        infoPath = Path(os.path.join(self.workspace, "BackupJobs", jobUuid + ".info"))
        completePath = Path(os.path.join(self.workspace, "BackupJobs", jobUuid + ".complete"))
        pidPath = Path(os.path.join(self.workspace, "BackupJobs", jobUuid + ".pid"))
        infoPath.unlink(True)
        completePath.unlink(True)
        pidPath.unlink(True)

    def getBackupHosts(self):
        return self.backupHosts

    def getDefaultPool(self):
        return next(iter(self.storageStatus.keys()))
    
    def getStorageStatus(self):
        return self.storageStatus
