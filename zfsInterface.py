from dataclasses import dataclass
import datetime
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
    newerSnaps: List[str]
    isRemote: bool
    destUser: str = ""
    destDataset: str = ""
    fileFormat: str = ""
    uuid: str = ""


class ZfsInterface:
    storageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = []
    statusUpdated = time.time()
    backupHosts: List[BackupHost] = []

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
        for host in self.backupHosts:
            latestSnap = self.getReferencedSnapshot(host.pool, host.lastSnap[1:])
            if latestSnap == None:
                host.newerSnaps = [snap for snap in self.storageStatus[host.pool].snapshots if snap.origin == ""]
            else:
                host.newerSnaps = self.getNewerSnaps(host.pool, parser.parse(latestSnap.creationTime))
        # Check for latest snap on host

    def addBackupHost(self, pool: str, type: str, location: str, isRemote: bool,
                      destUser: str, destDataset: str, fileFormat: str):
        self.backupHosts.append(BackupHost(
            pool, type, location, "", "", [snap for snap in self.storageStatus[pool].snapshots if snap.origin == ""],
            isRemote, destUser, destDataset, fileFormat, str(uuid.uuid4())))
        self.saveBackupHosts()

    def removeBackupHostById(self, uuid: str):
        self.backupHosts = [host for host in self.backupHosts if not host.uuid == uuid]
        self.saveBackupHosts()
        
    def saveBackupHosts(self):
        with open(self.workspace + "/backupHosts.pkl", "wb") as f:
            pickle.dump(self.backupHosts, f)

    def sendSnapToHost(self, hostUuid: str, snapName: str, incremental: bool, password: str) -> str:
        targetHost = None
        for host in self.backupHosts:
            if host.uuid == hostUuid:
                targetHost = host
        if targetHost == None:
            return
        
        incrementalFromSnapName = "" if not incremental else (targetHost.pool + targetHost.lastSnap)
        if targetHost.type == "ZFS":
            errMsg = self.sendSnapToSSH(targetHost.pool, snapName, incrementalFromSnapName,
                               targetHost.location, targetHost.destUser, targetHost.destDataset, password)
            if errMsg != None:
                return errMsg
        elif targetHost.type == "Directory":
            errMsg = self.sendSnapToLocalDir(targetHost.pool, snapName, incrementalFromSnapName,
                                             targetHost.location, targetHost.fileFormat, password)
            if errMsg != None:
                return errMsg

        targetHost.lastSnap = '@' + snapName
        targetHost.lastAccess = datetime.datetime.now().isoformat()
        self.saveBackupHosts()

    def sendSnapToSSH(self, pool: str, snapName: str, incrementalFromSnapName: str, remoteHost: str, remoteUser: str, remoteDataset: str, password: str):
        pass

    def sendSnapToLocalDir(self, pool: str, snapName: str, incrementalFromSnapName: str,
                           directory: str, fileFormat: str, password: str) -> str:
        if not Path(directory).is_dir():
            Path(directory).mkdir(mode=0o777)
            if not Path(directory).is_dir():
                return "Directory does not exist and failed to create it"
        backupFilename = (directory + '/' + snapName) if len(incrementalFromSnapName) == 0 else \
            (directory + '/' + incrementalFromSnapName.split('@')[1] + '--' + snapName)
        if Path(backupFilename + ".backup").exists() or Path(backupFilename + ".gz").exists():
            return "Backup file already exists"

        sudoProc = subprocess.Popen(["sudo", "-kS", "zfs", "allow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"

        sendCmd = ['zfs', 'send', pool + '@' + snapName] if len(incrementalFromSnapName) == 0 else \
                ['zfs', 'send', '-i', incrementalFromSnapName, pool + '@' + snapName]
        if fileFormat == "Uncompressed":
            with open(backupFilename + ".backup", "w") as f:
                sendProc = subprocess.Popen(sendCmd, stdout=f)
        elif fileFormat == "Gzip":
            with open(backupFilename + ".gz", "wb") as f:
                sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                gzipProc = subprocess.run(['gzip'], stdin=sendProc.stdout, stdout=f, stderr=subprocess.PIPE)
        
        sudoProc = subprocess.Popen(["sudo", "-kS", "zfs", "unallow", ZfsInterface.getSubprocessUser(), "send,snapshot,hold", pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        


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