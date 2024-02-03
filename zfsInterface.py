import pickle, subprocess, time
from typing import Dict

from MonitorJob import sharedSummaryClasses


class ZfsInterface:
    storageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = []
    statusUpdated = time.time()
    workspace = ""

    def __init__(self, workspace):
        self.workspace = workspace
        self.readStorageStatus()

    def readStorageStatus(self):
        with open(self.workspace + "/summary.json", "rb") as f:
            self.storageStatus = SummaryUnpickler.renamed_load(f)
        self.statusUpdated = time.time()
        
    def updateStorageStatus(self):
        _ = subprocess.run("./MonitorJob/updateStatus.sh")
        self.readStorageStatus()

    def getSubprocessUser() -> str:
        return subprocess.run(['id', '-u', '-n'], stdout=subprocess.PIPE).stdout.decode('utf-8').strip()
    
    def runDestroySnap(self, name: str, password: str):
        sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'destroy', name], stdin=subprocess.PIPE)
        sudoProc.communicate(password.encode())
        self.updateStorageStatus()

    def runDestroyClone(self, name: str, password: str):
        sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'unmount', '-f', name], stdin=subprocess.PIPE)
        sudoProc.communicate(password.encode())
        sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'destroy', name], stdin=subprocess.PIPE)
        sudoProc.communicate(password.encode())
        self.updateStorageStatus()

    def runCreateSnapshot(self, name: str, password: str):
        sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'snapshot', name], stdin=subprocess.PIPE)
        sudoProc.communicate(password.encode())
        self.updateStorageStatus()

    def runCloneSnapshot(self, snapName: str, cloneName: str, password: str):
        sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'clone', snapName, cloneName], stdin=subprocess.PIPE)
        sudoProc.communicate(password.encode())
        self.updateStorageStatus()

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