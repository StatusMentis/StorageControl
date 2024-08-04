from dataclasses import dataclass, field
import datetime
import logging
import math
import os
import pickle, subprocess, time
from dateutil import parser
from pathlib import Path
from typing import Dict, List
import uuid
from os import path

import sharedSummaryClasses
from errorHistory import StatusHistory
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
    inProgress: str = ""
    available = True
    unavailableMsg = ""

class BackupJob:
    hostUuid: str
    expectedSize: int
    completionLastSnap: str
    completionLastAccess: str
    sendProcess: subprocess.Popen
    recvProcess: subprocess.Popen
    recvDirPath: str
    killed = False

    def __init__(self, hostUuid, expectedSize, newLastSnap, newLastAccess, sendProcess, recvProcess = None, recvDirPath = None):
        self.hostUuid = hostUuid
        self.expectedSize = expectedSize
        self.completionLastSnap = newLastSnap
        self.completionLastAccess = newLastAccess
        self.sendProcess = sendProcess
        self.recvProcess = recvProcess
        self.recvDirPath = recvDirPath

    def getCompletionPercent(self) -> str:
        self.sendProcess.stderr.flush()
        lastReport = self.sendProcess.stderr.readline().decode().split('\t')
        if len(lastReport) < 2 or not lastReport[1].isnumeric():
            return "0"
        return str(math.floor(min(100.0, 100.0 * float(lastReport[1]) / float(self.expectedSize))))
    
    def cancel(self):
        self.recvProcess.kill()
        self.sendProcess.kill()
        self.killed = True
        if self.recvDirPath != None:
            artifact = Path(self.recvDirPath)
            if artifact.is_file():
                try:
                    artifact.unlink()
                except OSError as e:
                    logging.error("Failed to cleanup canceled backup file at " + self.recvDirPath)
            else:
                logging.warn("Local backup could not be cleaned up because destination was not a file")
    
    def pollReturnCode(self) -> int | None:
        if self.killed:
            return 1
        sendRetCode = self.sendProcess.poll()
        if self.recvProcess is not None:
            recvRetCode = self.recvProcess.poll()
            if recvRetCode is not None:
                if sendRetCode is not None:
                    # Receiving process terminated, but sender will hang until killed
                    self.sendProcess.kill()
                return recvRetCode
        return sendRetCode

class ZfsInterface:
    storageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = {}
    statusHistory: StatusHistory
    snapSizes: Dict[str, Dict[str, Dict[str, str]]] = {}
    statusUpdated = time.time()
    backupHosts: List[BackupHost] = []
    backupJobs: List[BackupJob] = []

    workspace = ""

    def __init__(self, workspace, statusHistory):
        self.workspace = workspace
        self.statusHistory = statusHistory
        #self.updateStorageStatus(True)

    def readStorageStatus(self):
        with open(self.workspace + "/summary.pkl", "rb") as f:
            self.storageStatus = pickle.load(f)
        self.statusUpdated = time.time()
        
    def updateStorageStatus(self, runDU: bool):
        duArg = "1" if runDU else "0"
        updateStatus.run(self.workspace, duArg)
        self.readStorageStatus()
        for pool in self.storageStatus.keys():
            self.statusHistory.reportStatus(pool, pool, self.storageStatus[pool].readErrors, self.storageStatus[pool].writeErrors, self.storageStatus[pool].checksumErrors)
            for vdev in self.storageStatus[pool].vdevsStatus:
                self.statusHistory.reportStatus(pool, vdev.name, vdev.readErrors, vdev.writeErrors, vdev.checksumErrors)
                for dev in vdev.devs:
                    self.statusHistory.reportStatus(pool, dev.name, dev.readErrors, dev.writeErrors, dev.checksumErrors)

        self.parseBackupHosts()

    def getUsageDataStr(self, pool: str):
        if pool not in self.storageStatus.keys():
            return ""
        summary = self.storageStatus[pool]
        return str(summary.avail / 1000000000) + ", " + str(summary.refer / 1000000000) + ", " + str((summary.used - summary.refer) / 1000000000)

    def getSubprocessUser() -> str:
        return subprocess.run([SysInterface.getCommandLoc('id'), '-u', '-n'], stdout=subprocess.PIPE).stdout.decode('utf-8').strip()
    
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
        hostsFile = Path(self.workspace + "/backupHosts.pkl")
        if not hostsFile.is_file():
            self.backupHosts = []
            self.updateHostStatus()
            self.updateHostAvailableSnaps()
            return
        with open(hostsFile, "rb") as f:
            self.backupHosts = pickle.load(f)
        self.updateHostStatus()
        self.updateHostAvailableSnaps()
        # Check for latest snap on host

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
            jobRunning = False
            for job in self.backupJobs:
                if job.hostUuid == host.uuid:
                    host.available = True
                    host.lastSnap = job.completionLastSnap
                    jobRunning = True
                    break
            if jobRunning:
                continue


            if host.type == "Directory":
                destination = Path(host.location)
                host.available = destination.is_dir()
                host.lastSnap = ""
                if not host.available:
                    host.unavailableMsg = "Directory is not mounted or does not exist"
                    continue
                for toSnap in self.storageStatus[host.pool].snapshots:
                    bareSnapPath = ZfsInterface.getLocalBackupPath(toSnap.name, "", host.location, host.fileFormat)
                    toSnapExists = Path(bareSnapPath).is_file()
                    for fromSnap in self.storageStatus[host.pool].snapshots:
                        if toSnapExists:
                            break
                        incremSnapPath = ZfsInterface.getLocalBackupPath(toSnap.name, "@" + fromSnap.name, host.location, host.fileFormat)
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
        cmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Rnvi', pool + '@' + lastSnap, pool + '@' + newerSnap] if len(lastSnap) > 0 else \
            [SysInterface.getCommandLoc('zfs'), 'send', '-Rnv', pool + '@' + newerSnap]
        sendDryProc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        dryRunOut = sendDryProc.stdout.decode()
        return dryRunOut.split(' ')[-1].strip()

    def addBackupHost(self, pool: str, type: str, location: str, isRemote: bool,
                      destUser: str, destPool: str, fileFormat: str):
        allSnaps = [snap for snap in self.storageStatus[pool].snapshots if snap.origin == ""]
        self.backupHosts.append(BackupHost(
            pool, type, location, "", "", isRemote, allSnaps, [ZfsInterface.getSendSize(pool, "", snap.name) for snap in allSnaps],
            [], destUser, destPool, fileFormat, str(uuid.uuid4()), ""))
        self.saveBackupHosts()

    def removeBackupHostById(self, uuid: str):
        self.backupHosts = [host for host in self.backupHosts if not host.uuid == uuid]
        self.saveBackupHosts()

    def getBackupHostById(self, uuid: str) -> BackupHost:
        for host in self.backupHosts:
            if host.uuid == uuid:
                return host
        return None
        
    def saveBackupHosts(self):
        with open(self.workspace + "/backupHosts.pkl", "wb") as f:
            pickle.dump(self.backupHosts, f)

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
            if '.' in location:
                return True
                # IPV4
                splitLocation = location.split('.')
                if len(splitLocation) != 4:
                    return False
                for net in splitLocation:
                    if not net.isnumeric():
                        return False
                return True
            elif ':' in location:
                return True
                # IPV6
                splitLocation = location.split(':')
                if len(splitLocation) != 8 and '::' not in location:
                    return False
                for net in splitLocation:
                    for chr in net:
                        if chr not in '1234567890abcdefABCDEF':
                            return False
                return True
        return False

    def sendSnapToHost(self, hostUuid: str, snapName: str, incremental: bool, password: str) -> str:
        targetHost = None
        for host in self.backupHosts:
            if host.uuid == hostUuid:
                targetHost = host
        if targetHost == None:
            return
        
        sendProcess, recvProcess, recvDirPath = None, None, None
        incrementalFromSnapName = "" if not incremental else (targetHost.pool + targetHost.lastSnap)
        if targetHost.type == "ZFS":
            errMsg, sendProcess, recvProcess = self.sendSnapToSSH(targetHost.pool, snapName, incrementalFromSnapName,
                               targetHost.location, targetHost.destUser, targetHost.destPool, password)
            if errMsg != None:
                return errMsg
        elif targetHost.type == "Directory":
            recvDirPath = ZfsInterface.getLocalBackupPath(snapName, incrementalFromSnapName, targetHost.location, targetHost.fileFormat)
            errMsg, sendProcess, recvProcess = self.sendSnapToLocalDir(targetHost.pool, snapName, incrementalFromSnapName,
                                             targetHost.location, targetHost.fileFormat, password)
            if errMsg != None:
                return errMsg
            
        estimatedSize = 0
        for i in range(len(host.newerSnaps)):
            if host.newerSnaps[i].name == snapName:
                if incremental:
                    estimatedSize = int(host.incremSnapSizes[i]) if host.incremSnapSizes[i][-1].isdigit() else \
                        int(float(host.incremSnapSizes[i][:-1]) * sharedSummaryClasses.DATA_UNITS[host.incremSnapSizes[i][-1]])
                else:
                    estimatedSize = int(host.bareSnapSizes[i]) if host.bareSnapSizes[i][-1].isdigit() else \
                        int(float(host.bareSnapSizes[i][:-1]) * sharedSummaryClasses.DATA_UNITS[host.bareSnapSizes[i][-1]])

        targetHost.inProgress = snapName
        self.backupJobs.append(BackupJob(targetHost.uuid, estimatedSize, '@' + snapName,
                                         datetime.datetime.now().isoformat(), sendProcess, recvProcess, recvDirPath))
        self.saveBackupHosts()
        self.updateHostAvailableSnaps()

    def sendSnapToSSH(self, pool: str, snapName: str, incrementalFromSnapName: str, remoteHost: str, remoteUser: str, remotePool: str, password: str) \
            -> tuple[str, subprocess.Popen, subprocess.Popen]:
        sshTest = subprocess.run([SysInterface.getCommandLoc('ssh'), '-n', '-o', 'PasswordAuthentication=no', remoteUser + '@' + remoteHost])
        if sshTest.returncode != 0:
            return "SSH not configured on server, or password-less authentication has not been enabled", None, None

        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "allow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password", None, None
        
        sendCmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', pool + '@' + snapName] if len(incrementalFromSnapName) == 0 else \
                [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', '-i', incrementalFromSnapName, pool + '@' + snapName]
        sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        sshProc = subprocess.Popen([SysInterface.getCommandLoc('ssh'), remoteUser + '@' + remoteHost, 'zfs', 'recv', '-F', remotePool],
                                 stdin=sendProc.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # Disallowing seems fine after the send process is started. Keep an eye on this though
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "unallow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        return None, sendProc, sshProc

    def getLocalBackupPath(snapName: str, incrementalFromSnapName: str, directory: str, fileFormat: str) -> str:
        filename = (directory + '/' + snapName) if len(incrementalFromSnapName) == 0 else \
            (directory + '/' + incrementalFromSnapName.split('@')[1] + '--' + snapName)
        if fileFormat == "Uncompressed":
            return filename + ".backup"
        elif fileFormat == "Gzip":
            return filename + ".gz"
        else:
            logging.warn("Unrecognized file format. Backup will default to uncompressed .backup file")
            return filename + ".backup"

    def sendSnapToLocalDir(self, pool: str, snapName: str, incrementalFromSnapName: str,
                           directory: str, fileFormat: str, password: str) -> tuple[str, subprocess.Popen, subprocess.Popen]:
        if not Path(directory).is_dir():
            Path(directory).mkdir(mode=0o777)
            if not Path(directory).is_dir():
                return "Directory does not exist and failed to create it", None, None
        backupFilename = ZfsInterface.getLocalBackupPath(snapName, incrementalFromSnapName, directory, fileFormat)
        if Path(backupFilename).exists():
            return "Backup file already exists", None, None

        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "allow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password", None, None

        sendCmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', pool + '@' + snapName] if len(incrementalFromSnapName) == 0 else \
                [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', '-i', incrementalFromSnapName, pool + '@' + snapName]
        sendProc, recvProc = None, None
        with open(backupFilename, "w") as f:
            if fileFormat != "Gzip":
                sendProc = subprocess.Popen(sendCmd, stdout=f)
            else:
                sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                recvProc = subprocess.Popen(SysInterface.getCommandLoc('gzip'), stdin=sendProc.stdout, stdout=f, stderr=subprocess.PIPE)

        # Disallowing seems fine after the send process is started. Keep an eye on this though
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "unallow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        return None, sendProc, recvProc
    
    def sendSnapToStream(self, pool: str, snapName: str, incrementalFromSnapName: str, password: str) -> subprocess.Popen:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "allow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password", None, None
        
        sendCmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', pool + '@' + snapName] if len(incrementalFromSnapName) == 0 else \
                [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', '-i', incrementalFromSnapName, pool + '@' + snapName]
        sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        compressProc = subprocess.Popen([SysInterface.getCommandLoc('gzip')], stdin=sendProc.stdout, stdout=subprocess.PIPE)
        
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "unallow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        return compressProc
        
    def pollBackupJob(self, hostUuid: str) -> str:
        for job in self.backupJobs:
            if job.hostUuid == hostUuid:
                retCode = job.pollReturnCode()
                if retCode == None:
                    return job.getCompletionPercent()
                elif retCode == 0:
                    self.backupJobs = [j for j in self.backupJobs if j.hostUuid != hostUuid]
                    host = self.getBackupHostById(hostUuid)
                    host.inProgress = ""
                    host.lastAccess = job.completionLastAccess
                    host.lastSnap = job.completionLastSnap
                    self.saveBackupHosts()
                    self.updateHostAvailableSnaps()
                    return "Done"
                else:
                    # Revert host state change
                    self.backupJobs = [j for j in self.backupJobs if j.hostUuid != hostUuid]
                    host = self.getBackupHostById(hostUuid)
                    host.inProgress = ""
                    self.saveBackupHosts()
                    self.updateHostAvailableSnaps()
                    return "Fail"
        host = self.getBackupHostById(hostUuid)
        host.inProgress = ""
        self.saveBackupHosts()
        self.updateHostAvailableSnaps()
        return "Lost"
    
    def cancelBackupJob(self, hostUuid: str):
        for job in self.backupJobs:
            if job.hostUuid == hostUuid:
                job.cancel()

    def getBackupHosts(self):
        return self.backupHosts

    def getUsageGraphDir(self):
        return self.workspace
    
    def getDefaultPool(self):
        return next(iter(self.storageStatus.keys()))
    
    def getUpdatedTime(self):
        return self.statusUpdated
    
    def getStorageStatus(self):
        return self.storageStatus
