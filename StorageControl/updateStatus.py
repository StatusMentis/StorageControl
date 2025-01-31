from datetime import datetime, timedelta
import logging
from argparse import ArgumentParser
from typing import List
from configManager import ConfigManager
from dbManager import schema
from hostManager import HostManager
from journalists.HostWriter import HostWriter
from journalists.SmartParser import SmartParser
from journalists.BackupWriter import BackupWriter
from notifier import notifyStatus
from reporters.endpointReporter import EndpointReporter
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
    arg_parser.add_argument("-b", "--heartbeat", action="store_true", help="Ignore all other arguments and perform only a heartbeat update")
    options = arg_parser.parse_args()

    config_ok = SysInterface.loadSystemBinds()
    config_ok = config_ok and ConfigManager.loadLocalConfig()
    if not config_ok:
        logging.error("Could not locate required system dependencies or load configuration. Check that dependencies are installed and /etc/conf/storagecontrol contains a valid workspace with read and write permissions")
        exit(1)

    if options.heartbeat:
        runHeartbeat()
    else:
        run(options.du)

def runHeartbeat():
    try:
        dbm: DBManager = ConfigManager.getDBManager()
        devParser = ZDBDeviceParser()
        devParser.journal(dbm)
        hostWriter = HostWriter(dbm)
        hostWriter.journal(devParser.hostid, ConfigManager.getExternalIP(), ConfigManager.getPort())
    except Exception as e:
        logging.exception("Failed to perform heartbeat update")

def run(runDU: bool):
    try:
        logging.info("Acquiring database manager...")
        dbm: DBManager = ConfigManager.getDBManager()

        logging.info("Journaling status update...")
        devParser = ZDBDeviceParser()
        devParser.journal(dbm)

        smartParser = SmartParser()
        smartParser.journal(devParser.poolDevPathMap, dbm)

        statReporter = StatusReporter(dbm, 0)
        latestStatusTrees = [tree for tree in (statReporter.getRecentStatusTree(poolId) for poolId in devParser.poolNameIdMap.values()) if tree is not None]

        statParser = ZPoolStatusParser(devParser.poolNameIdMap, devParser.poolDeviceNameIdMap, latestStatusTrees)
        statParser.journal(dbm)
        snapshotParser = SnapshotParser(devParser.poolNameIdMap)
        snapNameIdMap = snapshotParser.journal(dbm)
        listParser = ZFSListParser(snapNameIdMap, devParser.poolNameIdMap, devParser.hostid)
        poolMounts = listParser.journal(dbm)
        if runDU:
            for poolName in devParser.poolNameIdMap.keys():
                id = devParser.poolNameIdMap[poolName]
                mount = poolMounts[id]
                duParser = PoolDuParser(mount, 3, id)
                duParser.journal(dbm)
        backupChecker = BackupWriter(dbm)
        backupChecker.updateHostAvailability(devParser.poolNameIdMap.values())

        hostManager = HostManager(EndpointReporter(dbm, 0), HostWriter(dbm), statReporter)
        hostManager.writeOwnHost(devParser.hostid)
        hostManager.purgeStaleHosts()

        dbm.cleanStaleStatusHistory((datetime.now() - timedelta(days=ConfigManager.getMaxStatusAge())).timestamp())
        dbm.cleanUsageTable((datetime.now() - timedelta(days=ConfigManager.getMaxUsageAge())).timestamp())
        dbm.cleanStaleTempHistory((datetime.now() - timedelta(hours=ConfigManager.getMaxTempAge())).timestamp())

        logging.info("Post-processing status update...")
        statusMessages: List[messageSchema.StorageStatusMessage] = listParser.diskSpaceCheck(ConfigManager.getCriticalDiskUsage(), devParser.poolNameIdMap)
        statusMessages += statParser.healthCheck()
        statusMessages += smartParser.smartCheck(devParser.poolNameIdMap)
        statusMessages += smartParser.tempCheck(ConfigManager.getCriticalDiskTemp(), devParser.poolNameIdMap)
    except Exception as e:
        logging.exception("Update failed")
        statusMessages: List[messageSchema.StorageStatusMessage] = [messageSchema.StorageStatusMessage("All", messageSchema.StorageStatusCodes["UPDATE_FAILURE"], "StorageControlUpdate failed")]

    try:
        allOk = False
        if len(statusMessages) == 0:
            allOk = True
            statusMessages.append(messageSchema.StorageStatusMessage("All", messageSchema.StorageStatusCodes["OK"], "All pools healthy!"))

        logging.info("Status update finished")
        if not allOk:
            notifyStatus(statusMessages)
    except Exception as e:
        logging.exception("Failed to notify on update. Hopefully nothing important happened...")

if __name__ == '__main__':
    main()