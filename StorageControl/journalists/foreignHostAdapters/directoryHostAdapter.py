from pathlib import Path
from typing import List
from dbManager import schema
import journalists.foreignHostAdapters.hostAdapter as hostAdapter


class DirectoryHostAdapter(hostAdapter.HostAdapter):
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
            bareSnapPath = DirectoryHostAdapter.getLocalBackupPath(toSnap.name, "", self.host.location, self.host.fileFormat)
            toSnapExists = Path(bareSnapPath).is_file()
            for fromSnap in self.localSnaps:
                if toSnapExists:
                    break
                incremSnapPath = DirectoryHostAdapter.getLocalBackupPath(toSnap.name, fromSnap.name, self.host.location, self.host.fileFormat)
                # TODO: May want to validate config for each candidate. Snapshot must be reachable incrementally from a standalone base snapshot
                toSnapExists = Path(incremSnapPath).is_file()
            if toSnapExists:
                self.latestCommonSnap = toSnap

    def getLocalBackupPath(snapName, incrementalFromSnapName, directory: str, fileFormat: str) -> str:
        filename = (directory + '/' + snapName) if len(incrementalFromSnapName) == 0 else \
            (directory + '/' + incrementalFromSnapName + '--' + snapName)
        if fileFormat == "Uncompressed":
            return filename + ".backup"
        elif fileFormat == "Gzip":
            return filename + ".gz"
        else:
            return filename + ".backup"

    def build(self):
        self.buildIsAvailable()
        self.buildLatestSnap()

    def getIsAvailable(self) -> bool:
        return self.available
    
    def getStatusMsg(self) -> str:
        return self.statusMsg
    
    def getLatestSnap(self) -> schema.ZpoolSnapshot:
        return self.latestCommonSnap
