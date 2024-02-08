from dataclasses import dataclass
import pickle, subprocess, time, json
from typing import Dict, List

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


class ZfsInterface:
    storageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = []
    statusUpdated = time.time()
    backupHosts: List[BackupHost] = []

    workspace = ""

    def __init__(self, workspace):
        self.workspace = workspace
        self.readStorageStatus()
        self.parseBackupHosts()

    def readStorageStatus(self):
        with open(self.workspace + "/summary.json", "rb") as f:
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
    
    def getSnapCreationTime(self, pool, snapName) -> str:
        pass

    def getNewerSnaps(self, pool, creationTime) -> List[str]:
        pass
    
    def parseBackupHosts(self):
        hosts: List[BackupHost] = []
        backupHostDict = {}
        with open(self.workspace + "/backupHosts.json") as f:
            backupHostDict: Dict[str, Dict] = json.load(f)
        for host in backupHostDict.get("backupHosts", []):
            #newerSnaps = self.getNewerSnaps(host["pool"], self.getSnapCreationTime(host["pool"], host["lastSnap"]))
            hosts.append(BackupHost(host["pool"], host["type"], host["location"], host["lastAccess"],
                                    host["lastSnap"], [], host["isRemote"], host.get("destUser", ""),
                                    host.get("destDataset", ""), host.get("fileFormat", "")))
        self.backupHosts = hosts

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