import sys
import pickle
from typing import Dict
from ZfsListParser import ZfsListParser
from ZPoolStatusParser import ZPoolStatusParser
from DuParser import PoolDuParser
from ZfsSnapshotParser import SnapshotParser
from errorHistory import StatusHistory
from sharedSummaryClasses import PoolSummary
from sysInterface import SysInterface

def failurePresent(statuses: Dict[str, PoolSummary]) -> bool:
    for poolStatus in statuses.values():
        if poolStatus.state != "ONLINE":
            return True
    return False

def diskSpaceCritical(statuses: Dict[str, PoolSummary]) -> bool:
    for poolStatus in statuses.values():
        if (float(poolStatus.used) /
                float(poolStatus.used + poolStatus.avail) > .75):
            return True
    return False

def process(workspace: str, runDU: bool):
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

        duParser = PoolDuParser(usage.mount, 3, workspace, poolName)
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

    if failurePresent(poolSummaries):
        return 2
    elif diskSpaceCritical(poolSummaries):
        return 3
    else:
        return 0

if __name__ == "__main__":
    exit(process(sys.argv[1], sys.argv[2]))