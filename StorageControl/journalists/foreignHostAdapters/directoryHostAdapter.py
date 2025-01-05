from pathlib import Path
from typing import List
from backupDaemon import BackupDaemon
from dbManager import schema
from journalists.foreignHostAdapters.hostAdapter import HostAdapter


class DirectoryHostAdapter(HostAdapter):
    available: bool
    statusMsg: str = ""
    latestCommonSnap: schema.ZpoolSnapshot

    def __init__(self, host: schema.BackupHost, localSnaps: List[schema.ZpoolSnapshot]):
        self.host = host
        self.localSnaps = localSnaps

    def buildIsAvailable(self):
        destination = Path(self.host.location)
        if not destination.is_dir():
            self.available = False
            self.statusMsg = "File location " + self.host.location + " not found or is not a directory"
        else:
            self.available = True

    def buildLatestSnap(self):
        if not self.available:
            return
        
        self.latestCommonSnap = None
        for toSnap in self.localSnaps:
            if self.latestCommonSnap != None and toSnap.creationTime < self.latestCommonSnap.creationTime:
                continue
            bareSnapPath = BackupDaemon.getLocalBackupPath(toSnap.name, "", self.host.location, self.host.fileFormat)
            toSnapExists = Path(bareSnapPath).is_file()
            for fromSnap in self.localSnaps:
                if toSnapExists:
                    break
                incremSnapPath = BackupDaemon.getLocalBackupPath(toSnap.name, fromSnap.name, self.host.location, self.host.fileFormat)
                # TODO: May want to validate config for each candidate. Snapshot must be reachable incrementally from a standalone base snapshot
                toSnapExists = Path(incremSnapPath).is_file()
            if toSnapExists:
                self.latestCommonSnap = toSnap

    def build(self):
        self.buildIsAvailable()
        self.buildLatestSnap()

    def getIsAvailable(self) -> bool:
        return self.available
    
    def getStatusMsg(self) -> str:
        return self.statusMsg
    
    def getLatestSnap(self) -> schema.ZpoolSnapshot:
        return self.latestCommonSnap
