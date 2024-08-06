from enum import Enum
import sys
import pickle
from typing import Dict, List, Tuple
from ZfsListParser import ZfsListParser
from ZPoolStatusParser import ZPoolStatusParser
from DuParser import PoolDuParser
from ZfsSnapshotParser import SnapshotParser
from errorHistory import StatusHistory
from sharedSummaryClasses import PoolSummary
from sysInterface import SysInterface

class StorageStatusCode(Enum):
    OK = 0
    CORRECTABLE_ERRORS = 1001
    CRITICAL_DISK_USAGE = 1002
    DEVICE_FAILURE = 2001
    POOL_FAILURE = 2002
    

class StorageStatusMessage:
    code: StorageStatusCode
    message: str
    poolName: str

    def __init__(self, pool: str, code: StorageStatusCode, msg: str):
        self.poolName = pool
        self.code = code
        self.message = msg
    

def healthCheck(statuses: Dict[str, PoolSummary]) -> List[StorageStatusMessage]:
    statusMessages = []
    for pool in statuses.values():
        if pool.state != "ONLINE":
            statusMessages.append(StorageStatusMessage(pool.name, StorageStatusCode.POOL_FAILURE,
                                                       "Critical pool failure of " + pool.name))
        elif pool.readErrors > 0 or pool.writeErrors > 0 or pool.checksumErrors > 0:
            statusMessages.append(StorageStatusMessage(pool.name, StorageStatusCode.CORRECTABLE_ERRORS,
                                                       "Correctable errors present in " + pool.name))
        for vdev in pool.vdevsStatus:
            if vdev.state != "ONLINE":
                return StorageStatusMessage(pool.name, StorageStatusCode.POOL_FAILURE, 
                                            "Critical failure in pool " + pool.name + " of virtual device " + vdev.name)
            elif vdev.readErrors > 0 or vdev.writeErrors > 0 or vdev.checksumErrors > 0:
                statusMessages.append(StorageStatusMessage(pool.name, StorageStatusCode.CORRECTABLE_ERRORS,
                                                           "Correctable errors present in " + pool.name))
            for dev in vdev.devs:
                if dev.state != "ONLINE":
                    return StorageStatusMessage(pool.name, StorageStatusCode.DEVICE_FAILURE,
                                                "Failure in pool " + pool.name + " of physical device " + dev.name)
                elif dev.readErrors > 0 or dev.writeErrors > 0 or dev.checksumErrors > 0:
                   statusMessages.append(StorageStatusMessage(pool.name, StorageStatusCode.CORRECTABLE_ERRORS,
                                                              "Correctable errors present in " + pool.name))
    return statusMessages

def diskSpaceCheck(statuses: Dict[str, PoolSummary]) -> List[StorageStatusMessage]:
    statusMessages = []
    for pool in statuses.values():
        usage = (float(pool.used) / float(pool.used + pool.avail)) * 100.0
        if (usage > SysInterface.getCriticalDiskUsage()):
            statusMessages.append(StorageStatusMessage(pool.name, StorageStatusCode.CRITICAL_DISK_USAGE,
                                                       "Critical disk usage exceeded in pool " + pool.name + " [{:.1f}%]".format(usage)))
    return statusMessages

def process(workspace: str, runDU: bool) -> Tuple[bool, List[StorageStatusMessage]]:
    statusParser = ZPoolStatusParser(workspace + "/status.txt")
    usageParser = ZfsListParser(workspace + "/zfsList.txt")
    snapshotParser = SnapshotParser(workspace + "/snapshots.txt")

    eventHistory: StatusHistory = StatusHistory(SysInterface.getWorkspace())

    statuses = statusParser.parseStatusFile()
    usages = usageParser.readAndParse()
    snapshots = snapshotParser.readAndParse()

    poolSummaries = {}
    for poolName in statuses.keys():
        status = statuses[poolName]
        usage, clones = usages[poolName]
        snapshotList = snapshots.get(poolName, [])

        cloneOrigins = [clone.origin for clone in clones]
        snapOrigins = [snap.origin for snap in snapshotList]
        for snap in snapshotList:
            if poolName + '@' + snap.name in cloneOrigins:
                snap.deletable = False
        for clone in clones:
            if '/' + clone.name in snapOrigins:
                clone.deletable = False

        duParser = PoolDuParser(usage.mount, SysInterface.getUsageTreeDepth(), workspace, poolName)
        if not duParser.duFileExists() or runDU:
            duParser.generate()
        dirTree = duParser.parse()
        poolSummaries[poolName] = PoolSummary(poolName, status.state, usage.used, usage.avail,
                                         usage.refer, usage.referStr, usage.mount, status.readErrors, status.writeErrors,
                                         status.checksumErrors, status.vdevs, snapshotList, clones, dirTree)
    
        eventHistory.reportStatus(poolName, poolName, status.readErrors, status.writeErrors, status.checksumErrors)
        for vdev in status.vdevs:
            eventHistory.reportStatus(poolName, vdev.name, vdev.readErrors, vdev.writeErrors, vdev.checksumErrors)
            for dev in vdev.devs:
                eventHistory.reportStatus(poolName, dev.name, dev.readErrors, dev.writeErrors, dev.checksumErrors)
        
    with open(workspace + "/summary.pkl", "wb") as f:
        pickle.dump(poolSummaries, f)

    statusMessages = healthCheck(poolSummaries)
    statusMessages += diskSpaceCheck(poolSummaries)
    if len(statusMessages) == 0:
        statusMessages.append(StorageStatusMessage("All", StorageStatusCode.OK, "All pools healthy!"))
        return True, statusMessages
    return False, statusMessages

if __name__ == "__main__":
    allOk, messages = process(sys.argv[1], sys.argv[2])
    if not allOk:
        exit(1)
    exit(0)