from abc import abstractmethod
from typing import List, Self

from dbManager import schema

class HostAdapter:
    def getAdapter(host: schema.BackupHost, localSnaps: List[schema.ZpoolSnapshot]) -> Self:
        import journalists.foreignHostAdapters.directoryHostAdapter as directoryHostAdapter
        import journalists.foreignHostAdapters.zfsHostAdapter as zfsHostAdapter
        if host.type == "Directory":
            return directoryHostAdapter.DirectoryHostAdapter(host, localSnaps)
        elif host.type == "ZFS":
            return zfsHostAdapter.ZFSHostAdapter(host, localSnaps)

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