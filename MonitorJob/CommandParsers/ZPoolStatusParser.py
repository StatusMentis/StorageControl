

from dataclasses import dataclass
import logging
from typing import Dict, List, Optional

from sharedSummaryClasses import DeviceStatusInfo, VDevStatusInfo


@dataclass
class ZPoolStatusInfo:
    name: str
    state: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    vdevs: List[VDevStatusInfo]

    def __init__(self, name: str, state: str, readErrors: int, writeErrors: int, checksumErrors: int, vdevs: List[VDevStatusInfo]):
        self.name = name
        self.state = state
        self.readErrors = readErrors
        self.writeErrors = writeErrors
        self.checksumErrors = checksumErrors
        self.vdevs = vdevs


class ZPoolStatusParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "STATE": 1,
        "READ": 2,
        "WRITE" : 3,
        "CKSUM": 4
    }

    def __init__(self, statusFilepath: str):
        self.statusFilepath = statusFilepath

    def verifyStatusFormat(self, lines: List[str]) -> bool:
        columnHeaders = lines[0].strip().split()
        if len(columnHeaders) != len(self.EXPECTED_COLUMNS):
            return False
        for header, index in zip(columnHeaders, range(len(self.EXPECTED_COLUMNS))):
            if (header.upper() not in self.EXPECTED_COLUMNS.keys() or
                    index != self.EXPECTED_COLUMNS[header.upper()]):
                return False
        return True

    def parsePoolStatus(self, lines: List[str]) -> Optional[ZPoolStatusInfo]:
        if not self.verifyStatusFormat(lines):
            logging.warn("Inner status table does not match expected format")
            return None
        
        poolEntries = lines[1].strip().split()
        poolInfo = ZPoolStatusInfo(poolEntries[self.EXPECTED_COLUMNS["NAME"]],
                                  poolEntries[self.EXPECTED_COLUMNS["STATE"]], 
                                  poolEntries[self.EXPECTED_COLUMNS["READ"]],
                                  poolEntries[self.EXPECTED_COLUMNS["WRITE"]],
                                  poolEntries[self.EXPECTED_COLUMNS["CKSUM"]], [])

        vdevIndent = len(lines[2]) - len(lines[2].lstrip())
        i = 2
        while i < len(lines):
            vdevEntries = lines[i].strip().split()
            vdevInfo = VDevStatusInfo(vdevEntries[self.EXPECTED_COLUMNS["NAME"]],
                                      vdevEntries[self.EXPECTED_COLUMNS["STATE"]],
                                      poolEntries[self.EXPECTED_COLUMNS["READ"]],
                                      poolEntries[self.EXPECTED_COLUMNS["WRITE"]],
                                      poolEntries[self.EXPECTED_COLUMNS["CKSUM"]], [])

            i += 1
            while i < len(lines) and len(lines[i]) - len(lines[i].lstrip()) != vdevIndent:
                devEntries = lines[i].strip().split()
                name = devEntries[self.EXPECTED_COLUMNS["NAME"]]
                if name.startswith('wwn-'):
                    name = name[4:]
                devInfo = DeviceStatusInfo(name,
                                           devEntries[self.EXPECTED_COLUMNS["STATE"]],
                                           poolEntries[self.EXPECTED_COLUMNS["READ"]],
                                           poolEntries[self.EXPECTED_COLUMNS["WRITE"]],
                                           poolEntries[self.EXPECTED_COLUMNS["CKSUM"]])
                vdevInfo.devs.append(devInfo)
                i += 1
            poolInfo.vdevs.append(vdevInfo)
        return poolInfo
    
    def parseStatusFile(self) -> Optional[Dict[str, ZPoolStatusInfo]]:
        lines = []
        with open(self.statusFilepath) as f:
            lines = f.readlines()

        poolStatuses = {}
        poolName = ""
        innerTable = []
        for i in range(len(lines)):
            splitLine = lines[i].strip().split()
            if len(splitLine) < 2:
                if len(innerTable) > 0:
                    poolStatuses[poolName] = self.parsePoolStatus(innerTable)
                innerTable = []
                continue
            if splitLine[0][-1] == ':':
                # TODO: Add scrub collection. Need modification to collect errors
                if splitLine[0] == "pool:":
                    poolName = splitLine[1]
                if len(innerTable) > 0:
                    poolStatuses[poolName] = self.parsePoolStatus(innerTable)
                innerTable = []
                continue
            innerTable.append(lines[i])
        return poolStatuses