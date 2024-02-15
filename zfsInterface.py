from dataclasses import dataclass, field
import datetime
import math
import pickle, subprocess, time
from dateutil import parser
from pathlib import Path
from typing import Dict, List
import uuid

from MonitorJob import sharedSummaryClasses


@dataclass
class BackupHost:
    pool: str
    type: str
    location: str
    lastAccess: str
    lastSnap: str
    isRemote: bool
    newerSnaps: List[sharedSummaryClasses.SnapshotInfo] = field(default_factory=list)
    incremSnapSizes: List[str] = field(default_factory=list)
    destUser: str = ""
    destPool: str = ""
    fileFormat: str = ""
    uuid: str = ""
    inProgress: str = ""

class BackupJob:
    hostUuid: str
    expectedSize: int
    sendProcess: subprocess.Popen

    def __init__(self, hostUuid, expectedSize, sendProcess):
        self.hostUuid = hostUuid
        self.expectedSize = expectedSize
        self.sendProcess = sendProcess

    def getCompletionPercent(self) -> str:
        self.sendProcess.stderr.flush()
        lastReport = self.sendProcess.stderr.readline().decode().split('\t')
        if len(lastReport) < 2 or not lastReport[1].isnumeric():
            return "0"
        return str(math.floor(100.0 * float(lastReport[1]) / float(self.expectedSize)))
    
    def pollReturnCode(self) -> int | None:
        return self.sendProcess.poll()

class ZfsInterface:
    storageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = []
    statusUpdated = time.time()
    backupHosts: List[BackupHost] = []
    backupJobs: List[BackupJob] = []

    workspace = ""

    def __init__(self, workspace):
        self.workspace = workspace
        self.updateStorageStatus()

    def readStorageStatus(self):
        with open(self.workspace + "/summary.pkl", "rb") as f:
            self.storageStatus = SummaryUnpickler.renamed_load(f)
        self.statusUpdated = time.time()
        
    def updateStorageStatus(self):
        _ = subprocess.run("./MonitorJob/updateStatus.sh")
        self.readStorageStatus()
        self.parseBackupHosts()

    def getSubprocessUser() -> str:
        return subprocess.run(['id', '-u', '-n'], stdout=subprocess.PIPE).stdout.decode('utf-8').strip()
    
    def runDestroySnap(self, name: str, password: str) -> str:
        sudoProc = subprocess.Popen(['sudo', '-kS', 'zfs', 'destroy', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        self.updateStorageStatus()
        return None

    def runDestroyClone(self, name: str, password: str) -> str:
        sudoProc = subprocess.Popen(['sudo', '-kS', 'zfs', 'unmount', '-f', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        sudoProc = subprocess.Popen(['sudo', '-kS', 'zfs', 'destroy', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "cannot unmount" in stderr:
            return "Cannot unmount, dataset is busy"
        self.updateStorageStatus()
        return None

    def runCreateSnapshot(self, name: str, password: str) -> str:
        sudoProc = subprocess.Popen(['sudo', '-kS', 'zfs', 'snapshot', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        self.updateStorageStatus()
        return None

    def runCloneSnapshot(self, snapName: str, cloneName: str, password: str) -> str:
        sudoProc = subprocess.Popen(['sudo', '-kS', 'zfs', 'clone', snapName, cloneName],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        if "dataset already exists" in stderr:
            return "Clone named " + cloneName + " already exists"
        self.updateStorageStatus()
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
    
    def parseBackupHosts(self):
        hostsFile = Path(self.workspace + "/backupHosts.pkl")
        if not hostsFile.is_file():
            self.backupHosts = []
            return
        with open(hostsFile, "rb") as f:
            self.backupHosts = pickle.load(f)
        self.updateHostAvailableSnaps()
        # Check for latest snap on host
                
    def updateHostAvailableSnaps(self):
        for host in self.backupHosts:
            latestSnap = self.getReferencedSnapshot(host.pool, host.lastSnap[1:])
            if latestSnap == None:
                host.newerSnaps = [snap for snap in self.storageStatus[host.pool].snapshots if snap.origin == ""]
            else:
                host.newerSnaps = self.getNewerSnaps(host.pool, parser.parse(latestSnap.creationTime))
                host.incremSnapSizes = [ZfsInterface.getIncrementalSnapSize(host.pool, latestSnap.name, snap.name) for snap in host.newerSnaps]

                
    def getIncrementalSnapSize(pool: str, lastSnap: str, newerSnap: str) -> str:
        sendDryProc = subprocess.run(['zfs', 'send', '-Rnvi', pool + '@' + lastSnap, pool + '@' + newerSnap], stdout=subprocess.PIPE)
        dryRunOut = sendDryProc.stdout.decode()
        return dryRunOut.split(' ')[-1].strip()

    def addBackupHost(self, pool: str, type: str, location: str, isRemote: bool,
                      destUser: str, destPool: str, fileFormat: str):
        allSnaps = [snap for snap in self.storageStatus[pool].snapshots if snap.origin == ""]
        self.backupHosts.append(BackupHost(
            pool, type, location, "", "", isRemote, allSnaps, [snap.referStr for snap in allSnaps],
            destUser, destPool, fileFormat, str(uuid.uuid4()), ""))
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
                # IPV4
                splitLocation = location.split('.')
                if len(splitLocation) != 4:
                    return False
                for net in splitLocation:
                    if not net.isnumeric():
                        return False
                return True
            elif ':' in location:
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
        
        targetHost.inProgress = snapName
        
        sendProcess = None
        incrementalFromSnapName = "" if not incremental else (targetHost.pool + targetHost.lastSnap)
        if targetHost.type == "ZFS":
            errMsg, sendProcess = self.sendSnapToSSH(targetHost.pool, snapName, incrementalFromSnapName,
                               targetHost.location, targetHost.destUser, targetHost.destPool, password)
            if errMsg != None:
                return errMsg
        elif targetHost.type == "Directory":
            errMsg, sendProcess = self.sendSnapToLocalDir(targetHost.pool, snapName, incrementalFromSnapName,
                                             targetHost.location, targetHost.fileFormat, password)
            if errMsg != None:
                return errMsg
            
        estimatedSize = 0
        if not incremental:
            for snap in host.newerSnaps:
                if snap.name == snapName:
                    estimatedSize = snap.refer
                    break
        else:
            for i in range(len(host.newerSnaps)):
                if host.newerSnaps[i].name == snapName:
                    estimatedSize = int(host.incremSnapSizes[i]) if host.incremSnapSizes[i][-1].isdigit() else \
                        int(float(host.incremSnapSizes[i][:-1]) * sharedSummaryClasses.DATA_UNITS[host.incremSnapSizes[i][-1]])

        targetHost.lastSnap = '@' + snapName
        targetHost.lastAccess = datetime.datetime.now().isoformat()
        self.backupJobs.append(BackupJob(targetHost.uuid, estimatedSize, sendProcess))
        self.saveBackupHosts()
        self.updateHostAvailableSnaps()

    def sendSnapToSSH(self, pool: str, snapName: str, incrementalFromSnapName: str, remoteHost: str, remoteUser: str, remotePool: str, password: str) -> (str, subprocess.Popen):
        sshTest = subprocess.run(['ssh', '-n', '-o', 'PasswordAuthentication=no', remoteUser + '@' + remoteHost])
        if sshTest.returncode != 0:
            return "SSH not configured on server, or password-less authentication has not been enabled"

        sudoProc = subprocess.Popen(["sudo", "-kS", "zfs", "allow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        
        sendCmd = ['zfs', 'send', '-V', pool + '@' + snapName] if len(incrementalFromSnapName) == 0 else \
                ['zfs', 'send', '-V', '-i', incrementalFromSnapName, pool + '@' + snapName]
        sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        sshProc = subprocess.Popen(['ssh', remoteUser + '@' + remoteHost, 'zfs', 'recv', '-F', remotePool],
                                 stdin=sendProc.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return None, sendProc
        '''sudoProc = subprocess.Popen(["sudo", "-kS", "zfs", "unallow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())'''

    def sendSnapToLocalDir(self, pool: str, snapName: str, incrementalFromSnapName: str,
                           directory: str, fileFormat: str, password: str) -> (str, subprocess.Popen):
        if not Path(directory).is_dir():
            Path(directory).mkdir(mode=0o777)
            if not Path(directory).is_dir():
                return "Directory does not exist and failed to create it", None
        backupFilename = (directory + '/' + snapName) if len(incrementalFromSnapName) == 0 else \
            (directory + '/' + incrementalFromSnapName.split('@')[1] + '--' + snapName)
        if Path(backupFilename + ".backup").exists() or Path(backupFilename + ".gz").exists():
            return "Backup file already exists", None

        sudoProc = subprocess.Popen(["sudo", "-kS", "zfs", "allow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password", None

        sendCmd = ['zfs', 'send', '-Pv', pool + '@' + snapName] if len(incrementalFromSnapName) == 0 else \
                ['zfs', 'send', '-Pv', '-i', incrementalFromSnapName, pool + '@' + snapName]
        sendProc = None
        if fileFormat == "Uncompressed":
            with open(backupFilename + ".backup", "w") as f:
                sendProc = subprocess.Popen(sendCmd, stdout=f)
        elif fileFormat == "Gzip":
            with open(backupFilename + ".gz", "wb") as f:
                sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                gzipProc = subprocess.Popen(['gzip'], stdin=sendProc.stdout, stdout=f, stderr=subprocess.PIPE)
        return None, sendProc
        '''sudoProc = subprocess.Popen(["sudo", "-kS", "zfs", "unallow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())'''
        
    def pollBackupJob(self, hostUuid: str) -> str:
        for job in self.backupJobs:
            if job.hostUuid == hostUuid:
                retCode = job.pollReturnCode()
                print("Job return code: " + str(retCode))
                if retCode == None:
                    return job.getCompletionPercent()
                elif retCode == 0:
                    self.backupJobs = [j for j in self.backupJobs if j.hostUuid != hostUuid]
                    for host in self.backupHosts:
                        if host.uuid == hostUuid:
                            host.inProgress = ""
                    self.saveBackupHosts()
                    self.updateHostAvailableSnaps()
                    return "Done"
                else:
                    # Revert host state change
                    self.backupJobs = [j for j in self.backupJobs if j.hostUuid != hostUuid]
                    for host in self.backupHosts:
                        if host.uuid == hostUuid:
                            host.inProgress = ""
                    self.saveBackupHosts()
                    self.updateHostAvailableSnaps()
                    return "Done"
                
        return None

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



class SummaryUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        renamed_module = module
        if module == "sharedSummaryClasses":
            renamed_module = "MonitorJob.sharedSummaryClasses"
        return super(SummaryUnpickler, self).find_class(renamed_module, name)


    def renamed_load(file_obj):
        return SummaryUnpickler(file_obj).load()