from abc import abstractmethod
from typing import List, Self

from dbManager import schema
from journalists.foreignHostAdapters.directoryHostAdapter import DirectoryHostAdapter
from journalists.foreignHostAdapters.zfsHostAdapter import ZFSHostAdapter


class HostAdapter:
    def getAdapter(host: schema.BackupHost, localSnaps: List[schema.ZpoolSnapshot]) -> Self:
        if host.type == "Directory":
            return DirectoryHostAdapter(host, localSnaps)
        elif host.type == "ZFS":
            return ZFSHostAdapter(host, localSnaps)

    @abstractmethod
    def build(self):
        pass

    @abstractmethod
    def getIsAvailable(self) -> bool:
        pass

    @abstractmethod
    def getStatusMsg(self) -> str:
        pass

    @abstractmethod
    def getLatestSnap(self) -> schema.ZpoolSnapshot:
        pass