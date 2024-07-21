import sys
import pickle
from typing import Dict
from generateStatusGraphics import genUsageDonutCharts
from CommandParsers.ZfsListParser import ZfsListParser
from CommandParsers.ZPoolStatusParser import ZPoolStatusParser
from CommandParsers.DuParser import PoolDuParser
from CommandParsers.ZfsSnapshotParser import SnapshotParser
from sharedSummaryClasses import PoolSummary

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

if __name__ == "__main__":
    workspace = sys.argv[1]
    runDU = sys.argv[2]

    statusParser = ZPoolStatusParser(workspace + "/status.txt")
    usageParser = ZfsListParser(workspace + "/zfsList.txt")
    snapshotParser = SnapshotParser(workspace + "/snapshots.txt")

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
        if not duParser.duFileExists() or runDU == "1":
            duParser.generate()
        dirTree = duParser.parse()
        poolSummaries[poolName] = PoolSummary(poolName, status.state, usage.used, usage.avail,
                                         usage.refer, usage.referStr, usage.mount, status.readErrors, status.writeErrors,
                                         status.checksumErrors, status.vdevs, snapshotList, clones, dirTree)
        
        
    with open(workspace + "/summary.pkl", "wb") as f:
        pickle.dump(poolSummaries, f)

    if failurePresent(poolSummaries):
        exit(2)
    elif diskSpaceCritical(poolSummaries):
        exit(3)
    else:
        exit(0)