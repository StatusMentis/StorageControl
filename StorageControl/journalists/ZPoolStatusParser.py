import datetime
import logging
import subprocess
from typing import Dict, List

from dbManager.DBManager import DBManager
import dbManager.schema as schema
import dbManager.messageSchema as messageSchema
from reporters.statusReporter import StatusTree
from sysInterface import SysInterface

class ZPoolStatusParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "STATE": 1,
        "READ": 2,
        "WRITE": 3,
        "CKSUM": 4
    }

    statuses: List[schema.ZpoolStatusEvent] = []

    def __init__(self, poolIds: Dict[str, str], poolDevIds: Dict[str, Dict[str, str]], latestStatuses: List[StatusTree]):
        self.poolIds = poolIds
        self.poolDevIds = poolDevIds
        self.priorStatus = latestStatuses

    def verifyStatusFormat(self, lines: List[str]) -> bool:
        if len(lines) < 3:
            logging.warning("ZFS output ended unexpectedly early")
        columnHeaders = lines[0].strip().split()
        if len(columnHeaders) != len(self.EXPECTED_COLUMNS):
            logging.warning("Wrong number of column headers in ZFS status output")
            return False
        for header, index in zip(columnHeaders, range(len(self.EXPECTED_COLUMNS))):
            if (header.upper() not in self.EXPECTED_COLUMNS.keys() or
                    index != self.EXPECTED_COLUMNS[header.upper()]):
                logging.warning("Header " + header + " not in expected columns or does not correspond to expected index")
                return False
        return True

    def parsePoolStatus(self, lines: List[str], poolId: str, timestamp: float):
        if not self.verifyStatusFormat(lines):
            logging.warning("Inner status table does not match expected format")
            return []
        
        for line in lines[1:]:
            poolEntries = line.strip().split()

            devName = poolEntries[self.EXPECTED_COLUMNS["NAME"]]
            devId = ""
            for (name, id) in self.poolDevIds[poolId].items():
                if devName in name:
                    devId = id
            if len(devId) == 0:
                logging.warning("Failed to find GUID associated with device name " + devName + " in status update")
                return

            status = schema.ZpoolStatusEvent(poolId, devId, \
                poolEntries[self.EXPECTED_COLUMNS["STATE"]], \
                int(poolEntries[self.EXPECTED_COLUMNS["READ"]]), \
                int(poolEntries[self.EXPECTED_COLUMNS["WRITE"]]), \
                int(poolEntries[self.EXPECTED_COLUMNS["CKSUM"]]), timestamp)
            self.statuses.append(status)
    
    def parseStatus(self, zpoolStdOut: List[str], timestamp: float):
        self.statuses: List[schema.ZpoolStatusEvent] = []
        poolName = ""
        innerTable = []
        inTable = False
        for i in range(len(zpoolStdOut)):
            splitLine = zpoolStdOut[i].strip().split()
            if len(splitLine) == 0:
                continue
            if splitLine[0] == "config:":
                inTable = True
                continue
            if splitLine[0] == "pool:":
                poolName = splitLine[1]
                continue
            if splitLine[0] == "errors:":
                guid = self.poolIds[poolName]
                self.parsePoolStatus(innerTable, guid, timestamp)
                poolName = ""
                innerTable = []
                inTable = False
                continue
            if inTable:
                innerTable.append(zpoolStdOut[i])

    def getLifetimeIncrements(self):
        devIncrements: Dict[str, int] = {}
        def matchStatusTree(event: schema.ZpoolStatusEvent) -> StatusTree:
            for pool in self.priorStatus:
                if pool.guid != event.poolGuid:
                    continue
                if pool.guid == event.device:
                    return pool
                for vdev in pool.vdevs:
                    if vdev.guid == event.device:
                        return vdev
                    for dev in vdev.devs:
                        if dev.guid == event.device:
                            return dev
            return None
        
        for event in self.statuses:
            matchingTree = matchStatusTree(event)
            if matchingTree == None:
                devIncrements[event.device] = event.readErrors + event.writeErrors + event.checksumErrors
            else:
                hasBeenCleared = event.readErrors < matchingTree.readErrors or event.writeErrors < matchingTree.writeErrors or event.checksumErrors < matchingTree.checksumErrors
                newReadErrors = event.readErrors if hasBeenCleared else event.readErrors - matchingTree.readErrors
                newWriteErrors = event.writeErrors if hasBeenCleared else event.writeErrors - matchingTree.writeErrors
                newChecksumErrors = event.checksumErrors if hasBeenCleared else event.checksumErrors - matchingTree.checksumErrors
                devIncrements[event.device] = newReadErrors + newWriteErrors + newChecksumErrors
        return devIncrements


    def journal(self, dbManager: DBManager):
        zpoolProc = subprocess.Popen([SysInterface.getCommandLoc("zpool"), 'status'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputLines = zpoolProc.communicate()[0].decode().split('\n')
        timestamp = datetime.datetime.now().timestamp()
        self.parseStatus(outputLines, timestamp)
        dbManager.writeStatusEvents(self.statuses)
        dbManager.incrementLifetimeErrors(self.getLifetimeIncrements())

    def healthCheck(self) -> List[messageSchema.StorageStatusMessage]:
        messages: List[messageSchema.StorageStatusMessage] = []
        poolIdToName = {v: k for k, v in self.poolIds.items()}
        poolDevIdToName = {poolId: {v: k for k, v in self.poolDevIds[poolId].items()} for poolId in self.poolDevIds.keys()}
        for statusEvent in self.statuses:
            poolName = poolIdToName[statusEvent.poolGuid]
            deviceName = poolDevIdToName[statusEvent.poolGuid][statusEvent.device]
            if statusEvent.state != "ONLINE":
                if statusEvent.device in poolIdToName.keys():
                    msgCode = messageSchema.StorageStatusCodes["POOL_FAILURE"]
                    msg = "Critical pool failure of " + poolName
                else:
                    msgCode - messageSchema.StorageStatusCodes["DEVICE_FAILURE"]
                    msg = "Critical failure in pool " + poolName + " of device " + deviceName
                messages.append(messageSchema.StorageStatusMessage(poolName, msgCode, msg))
            elif statusEvent.readErrors > 0 or statusEvent.writeErrors > 0 or statusEvent.checksumErrors > 0:
                msgCode = messageSchema.StorageStatusCodes["CORRECTABLE_ERRORS"]
                msg = "Correctable errors present in pool " + poolName + " on device " + deviceName
                messages.append(messageSchema.StorageStatusMessage(poolName, msgCode, msg))
        return messages
