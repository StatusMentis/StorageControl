from abc import ABC, abstractmethod
from typing import Dict, List, Tuple

import dbManager.schema as schema

class DBManager(ABC):

    @abstractmethod
    def checkSchemaVersion(self):
        pass

    @abstractmethod
    def initializePools(self):
        pass

    @abstractmethod
    def writePoolInfo(self, pools: List[schema.ZFSPool], hostid: str):
        pass

    @abstractmethod
    def readPoolInfo(self) -> List[schema.ZFSPool]:
        pass

    @abstractmethod
    def readHostPools(self, hostId: str) -> List[schema.ZFSPool]:
        pass

    @abstractmethod
    def readActivePools(self) -> List[schema.ZFSPool]:
        pass

    @abstractmethod
    def deleteHostPools(self, hostId):
        pass

    @abstractmethod
    def initializeZfsDevTables(self):
        pass

    @abstractmethod
    def writeDeviceTables(self, vdevs: List[schema.ZFSVirtualDevice], devs: List[schema.ZFSPhysicalDevice]):
        pass

    @abstractmethod
    def readDeviceTables(self, poolGuid: str) -> Tuple[List[schema.ZFSVirtualDevice], List[schema.ZFSPhysicalDevice]]:
        pass

    @abstractmethod
    def deletePoolDevices(self, poolGuid: str):
        pass

    @abstractmethod
    def initializeSnapshotTable(self):
        pass
    
    @abstractmethod
    def writeSnapshotTable(self, snaps: List[schema.ZpoolSnapshot], poolGuid: str):
        pass

    @abstractmethod
    def readPoolSnapshots(self, poolGuid: str) -> List[schema.ZpoolSnapshot]:
        pass

    @abstractmethod
    def getSnapshotById(self, snapId: str) -> schema.ZpoolSnapshot:
        pass

    @abstractmethod
    def deletePoolSnapshots(self, poolGuid: str):
        pass

    @abstractmethod
    def initializeCloneTable(self):
        pass

    @abstractmethod
    def writeCloneTable(self, clones: List[schema.ZpoolClone], poolGuid: str):
        pass

    @abstractmethod
    def readPoolClones(self, poolGuid: str) -> List[schema.ZpoolClone]:
        pass

    @abstractmethod
    def getCloneById(self, cloneId: str) -> schema.ZpoolClone:
        pass

    @abstractmethod
    def deletePoolClones(self, poolGuid: str):
        pass

    @abstractmethod
    def writeDirTable(self, paths: List[schema.DirectoryTreeNode], poolGuid: str):
        pass

    @abstractmethod
    def readDirTable(self, poolGuid: str, depth: int) -> List[schema.DirectoryTreeNode]:
        pass

    @abstractmethod
    def deletePoolDirectories(self, poolGuid):
        pass

    @abstractmethod
    def initializeUsageTable(self):
        pass

    @abstractmethod
    def writeUsageEvents(self, usages: List[schema.ZpoolUsageEvent]):
        pass

    @abstractmethod
    def readUsageEvents(self, poolGuid: str) -> List[schema.ZpoolUsageEvent]:
        pass

    @abstractmethod
    def cleanUsageTable(self, minTimestamp: float):
        pass

    @abstractmethod
    def deletePoolUsages(self, poolGuid: str):
        pass

    @abstractmethod
    def initializeStatusHistory(self):
        pass

    @abstractmethod
    def writeStatusEvents(self, history: List[schema.ZpoolStatusEvent]):
        pass

    @abstractmethod
    def readStatusEvents(self, poolGuid: str) -> List[schema.ZpoolStatusEvent]:
        pass

    @abstractmethod
    def cleanStaleStatusHistory(self, minTimestamp: float):
        pass

    @abstractmethod
    def deletePoolStatuses(self, poolGuid: str):
        pass

    @abstractmethod
    def initializeLifetimeErrorTable(self):
        pass

    @abstractmethod
    def incrementLifetimeErrors(self, devIncrements: Dict[str, int]):
        pass

    @abstractmethod
    def readLifetimeErrors(self, deviceId: str) -> schema.DeviceLifetimeErrors:
        pass

    @abstractmethod
    def deleteDeviceLifetimeErrors(self, deviceId: str):
        pass

    @abstractmethod
    def initializeBackupHostTable(self):
        pass

    @abstractmethod
    def removeBackupHostById(self, hostUuid: str):
        pass

    @abstractmethod
    def createBackupHost(self, host: schema.BackupHost):
        pass

    @abstractmethod
    def getPoolBackupHosts(self, poolGuid: str) -> List[schema.BackupHost]:
        pass

    @abstractmethod
    def updateHostLastAccess(self, hostUuid: str, timestamp: float):
        pass

    @abstractmethod
    def updateHostAvailability(self, hostUuid: str, lastSnap: str, available: int, statusMsg: str):
        pass

    @abstractmethod
    def deletePoolBackupHosts(self, poolGuid: str):
        pass

    @abstractmethod
    def initializeBackupProcessTable(self):
        pass

    @abstractmethod
    def writeNewBackupProcess(self, proc: schema.BackupProcess):
        pass

    @abstractmethod
    def writeBackupProcessPid(self, processId: str, localPid: str):
        pass

    @abstractmethod
    def updateProcessStatus(self, processId: str, completionPerc: float, updateTime: float, status: int, statusMsg: str):
        pass

    @abstractmethod
    def deleteProcessById(self, processUuid: str):
        pass

    @abstractmethod
    def getProcessesByHostId(self, hostUuid: str) -> List[schema.BackupProcess]:
        pass

    @abstractmethod
    def deletePoolBackupProcesses(self, poolGuid: str):
        pass

    @abstractmethod
    def writeGlobalConfig(self, config: schema.GlobalConfig):
        pass

    @abstractmethod
    def readGlobalConfig(self) -> schema.GlobalConfig:
        pass

    @abstractmethod
    def initializeSmartTable(self):
        pass

    @abstractmethod
    def writeSmartStatus(self, smartEntries: List[schema.SmartInfo]):
        pass

    @abstractmethod
    def readSmartStatus(self) -> List[schema.SmartInfo]:
        pass

    @abstractmethod
    def readPoolFullDevInfo(self, poolId: str) -> List[schema.FullDevInfo]:
        pass

    @abstractmethod
    def readFullDevInfo(self, deviceId: str) -> schema.FullDevInfo:
        pass

    @abstractmethod
    def deleteDeviceSmart(self, deviceId: str):
        pass

    @abstractmethod
    def initializeTempsTable(self):
        pass

    @abstractmethod
    def writeTempEvents(self, driveTemps: List[schema.DriveTempEvent]):
        pass

    @abstractmethod
    def readTempHistory(self, deviceId: str):
        pass

    @abstractmethod
    def cleanStaleTempHistory(self, minTimestamp: float):
        pass

    @abstractmethod
    def deleteDeviceTemps(self, deviceId: str):
        pass

    @abstractmethod
    def initializeHostEndpointTable(self):
        pass

    @abstractmethod
    def writeHostEndpoint(self, host: schema.Host):
        pass

    @abstractmethod
    def readEndpointHost(self, endpoint: str) -> schema.Host:
        pass

    @abstractmethod
    def readHost(self, hostId: str) -> schema.Host:
        pass

    @abstractmethod
    def readOtherHosts(self, hostId: str) -> List[schema.Host]:
        pass

    @abstractmethod
    def deleteHosts(self, hostIds: List[str]):
        pass

    @abstractmethod
    def initializeDatasetTable(self):
        pass

    @abstractmethod
    def getDatasetById(self, datasetGuid: str) -> schema.Dataset:
        pass

    @abstractmethod
    def getPoolDatasets(self, poolGuid: str) -> List[schema.Dataset]:
        pass

    @abstractmethod
    def writeDatasets(self, datasets: List[schema.Dataset]):
        pass

    @abstractmethod
    def deletePoolDatasets(self, poolGuid: str):
        pass

    @abstractmethod
    def initializeVolumesTable(self):
        pass

    @abstractmethod
    def getVolumeById(self, volumeGuid: str) -> schema.Volume:
        pass

    @abstractmethod
    def getPoolVolumes(self, poolGuid: str) -> List[schema.Volume]:
        pass

    @abstractmethod
    def writeVolumes(self, volumes: List[schema.Volume]):
        pass

    @abstractmethod
    def deletePoolVolumes(self, poolGuid: str):
        pass

    @abstractmethod
    def initializeUsersTable(self):
        pass

    @abstractmethod
    def writeUser(self, user: schema.User) -> bool:
        pass

    @abstractmethod
    def readUserByName(self, username: str) -> schema.User:
        pass

    @abstractmethod
    def readUserById(self, id: str) -> schema.User:
        pass
    
    @abstractmethod
    def readUserCount(self) -> int:
        pass