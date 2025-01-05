import subprocess
from typing import List, Tuple

from dbManager import schema
from journalists.ZFSListParser import ZFSListParser
from journalists.ZFSSnapshotParser import SnapshotParser
import journalists.foreignHostAdapters.hostAdapter as hostAdapter
from sysInterface import SysInterface


class ZFSHostAdapter(hostAdapter.HostAdapter):
    available: bool
    statusMsg: str = ""
    latestCommonSnap: schema.ZpoolSnapshot

    reachable: bool
    foreignPools: List[str]
    foreignClones: List[str]
    snapsAndPools: List[Tuple[str, str]]
    
    def __init__(self, host: schema.BackupHost, localSnaps: List[schema.ZpoolSnapshot]):
        self.host = host
        self.localSnaps = localSnaps
        self.reachable = False

    def buildForeignModel(self):
        connectionTest = subprocess.run([SysInterface.getCommandLoc('ssh'), '-n', '-o', 'PasswordAuthentication=no', self.host.destUser + '@' + self.host.location],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.reachable =  connectionTest.returncode == 0
        if not self.reachable:
            return

        datasetTest = subprocess.Popen([SysInterface.getCommandLoc('ssh'), self.host.destUser + '@' + self.host.location, "zfs", "list", "-o", 'name,used,avail,refer,origin,mountpoint,guid,creation'],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        zfsListOutput = datasetTest.communicate()[0].decode().split('\n')
        self.foreignPools, self.foreignClones = ZFSListParser.parseNamesOnly(zfsListOutput)

        snapshotTest = subprocess.Popen([SysInterface.getCommandLoc('ssh'), self.host.destUser + '@' + self.host.location, "zfs", "list", "-t", "snapshot", "-o", 'name,used,refer,guid,creation'],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        snapshotOutput = snapshotTest.communicate()[0].decode().split('\n')
        self.snapsAndPools = SnapshotParser.parseNamesAndPools(snapshotOutput)

    def buildLatestSnap(self) -> schema.ZpoolSnapshot:
        if not self.reachable:
            return None
        latestSnap = None
        for snapInfo in self.snapsAndPools:
            for localSnap in self.localSnaps:
                # TODO: Dataset/pool checking might be broken. Must  test
                if localSnap.name == snapInfo[0] and snapInfo[1] == self.host.destPool:
                    if latestSnap == None or localSnap.creationTime > latestSnap.creationTime:
                        latestSnap = localSnap
                    break
        return latestSnap
    
    def getTargetDatasetExists(self) -> bool:
        if not self.reachable:
            False
        for clone in self.foreignClones:
            if clone == '/'.join(self.host.destPool.split('/')[1:]):
                return True
        return False
    
    def buildIsAvailable(self):
        if not self.reachable:
            self.available = False
            self.statusMsg = "SSH connection could not be established"
            return
        
        # TODO: Is this strictly required? Maybe we can at least create the foreign pool automatically?
        targetPoolname = self.host.destPool.split('/')[0]
        if targetPoolname not in self.foreignPools:
            self.statusMsg = "Pool " + targetPoolname + " does not exist on target host"
            self.available = False
            return
        
        if self.getTargetDatasetExists() and self.latestCommonSnap == None:
            self.statusMsg = "Target dataset " + '/'.join(self.host.destPool.split('/')[1:]) + " already exists in pool " + \
                        self.host.destPool.split('/')[0] + ", but does not have snapshots in common"
            self.available = False
            return
        
    def build(self):
        self.buildForeignModel()
        self.buildLatestSnap()
        self.buildIsAvailable()

    def getIsAvailable(self) -> bool:
        return self.available
    
    def getStatusMsg(self) -> str:
        return self.statusMsg
    
    def getLatestSnap(self) -> schema.ZpoolSnapshot:
        return self.latestCommonSnap