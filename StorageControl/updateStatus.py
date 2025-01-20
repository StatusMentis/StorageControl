from datetime import datetime, timedelta
import logging
from argparse import ArgumentParser
from typing import List
from configManager import ConfigManager
from journalists.BackupWriter import BackupWriter
from notifier import notifyStatus
from reporters.statusReporter import StatusReporter
from sysInterface import SysInterface

from journalists.ZDBDeviceParser import ZDBDeviceParser
from journalists.ZPoolStatusParser import ZPoolStatusParser
from journalists.ZFSListParser import ZFSListParser
from journalists.ZFSSnapshotParser import SnapshotParser
from journalists.DiskUsageParser import PoolDuParser
from dbManager.DBManager import DBManager
import dbManager.messageSchema as messageSchema

def main():
    arg_parser = ArgumentParser()
    arg_parser.add_argument("-d", "--du", action="store_true", help="Enable directory tree crawling to create disk usage breakdown")
    options = arg_parser.parse_args()

    config_ok = SysInterface.loadSystemBinds()
    config_ok = config_ok and ConfigManager.loadLocalConfig()
    if not config_ok:
        logging.error("Could not locate required system dependencies or load configuration. Check that dependencies are installed and /etc/conf/storagecontrol contains a valid workspace with read and write permissions")
        exit(1)

    run(options.du)

def run(runDU: bool):
    logging.info("Acquiring database manager...")
    dbm: DBManager = ConfigManager.getDBManager()

    logging.info("Journaling status update...")
    devParser = ZDBDeviceParser()
    poolIdMap, devIdMap, hostid = devParser.journal("zdb", dbm)

    statReporter = StatusReporter(dbm, 0)
    latestStatusTrees = [tree for tree in (statReporter.getRecentStatusTree(poolId) for poolId in poolIdMap.values()) if tree is not None]

    statParser = ZPoolStatusParser(poolIdMap, devIdMap, latestStatusTrees)
    statParser.journal("zpool", dbm)
    snapshotParser = SnapshotParser(poolIdMap)
    snapNameIdMap = snapshotParser.journal("zfs", dbm)
    listParser = ZFSListParser(snapNameIdMap, poolIdMap, hostid)
    poolMounts = listParser.journal("zfs", dbm)
    if runDU:
        for poolName in poolIdMap.keys():
            id = poolIdMap[poolName]
            mount = poolMounts[id]
            duParser = PoolDuParser(mount, 3, id)
            duParser.journal("du", dbm)
    backupChecker = BackupWriter(dbm)
    backupChecker.updateHostAvailability(poolIdMap.values())

    dbm.cleanStaleStatusHistory((datetime.now() - timedelta(days=ConfigManager.getMaxStatusAge())).timestamp())
    dbm.cleanUsageTable((datetime.now() - timedelta(days=ConfigManager.getMaxUsageAge())).timestamp())

    logging.info("Post-processing status update...")
    statusMessages: List[messageSchema.StorageStatusMessage] = listParser.diskSpaceCheck(ConfigManager.getCriticalDiskUsage(), poolIdMap)
    statusMessages += statParser.healthCheck()

    allOk = False
    if len(statusMessages) == 0:
        allOk = True
        statusMessages.append(messageSchema.StorageStatusMessage("All", messageSchema.StorageStatusCodes["OK"], "All pools healthy!"))

    logging.info("Status update finished")
    if not allOk:
        notifyStatus(statusMessages)

if __name__ == '__main__':
    main()