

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
            logging.warn("Wrong number of column headers")
            return False
        for header, index in zip(columnHeaders, range(len(self.EXPECTED_COLUMNS))):
            if (header.upper() not in self.EXPECTED_COLUMNS.keys() or
                    index != self.EXPECTED_COLUMNS[header.upper()]):
                logging.warn("Header " + header + " not in expected columns or does not correspond to expected index")
                return False
        return True

    def parsePoolStatus(self, lines: List[str]) -> Optional[ZPoolStatusInfo]:
        if not self.verifyStatusFormat(lines):
            logging.warn("Inner status table does not match expected format")
            return None
        
        poolEntries = lines[1].strip().split()
        poolInfo = ZPoolStatusInfo(poolEntries[self.EXPECTED_COLUMNS["NAME"]],
                                  poolEntries[self.EXPECTED_COLUMNS["STATE"]], 
                                  int(poolEntries[self.EXPECTED_COLUMNS["READ"]]),
                                  int(poolEntries[self.EXPECTED_COLUMNS["WRITE"]]),
                                  int(poolEntries[self.EXPECTED_COLUMNS["CKSUM"]]), [])

        vdevIndent = len(lines[2]) - len(lines[2].lstrip())
        i = 2
        while i < len(lines):
            vdevEntries = lines[i].strip().split()
            vdevInfo = VDevStatusInfo(vdevEntries[self.EXPECTED_COLUMNS["NAME"]],
                                      vdevEntries[self.EXPECTED_COLUMNS["STATE"]],
                                      int(vdevEntries[self.EXPECTED_COLUMNS["READ"]]),
                                      int(vdevEntries[self.EXPECTED_COLUMNS["WRITE"]]),
                                      int(vdevEntries[self.EXPECTED_COLUMNS["CKSUM"]]), [])

            i += 1
            while i < len(lines) and len(lines[i]) - len(lines[i].lstrip()) != vdevIndent:
                devEntries = lines[i].strip().split()
                name = devEntries[self.EXPECTED_COLUMNS["NAME"]]
                if name.startswith('wwn-'):
                    name = name[4:]
                devInfo = DeviceStatusInfo(name,
                                           devEntries[self.EXPECTED_COLUMNS["STATE"]],
                                           int(devEntries[self.EXPECTED_COLUMNS["READ"]]),
                                           int(devEntries[self.EXPECTED_COLUMNS["WRITE"]]),
                                           int(devEntries[self.EXPECTED_COLUMNS["CKSUM"]]))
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
        inTable = False
        for i in range(len(lines)):
            splitLine = lines[i].strip().split()
            if len(splitLine) == 0:
                continue
            if splitLine[0] == "config:":
                inTable = True
                continue
            if splitLine[0] == "pool:":
                poolName = splitLine[1]
                continue
            if splitLine[0] == "errors:":
                poolStatuses[poolName] = self.parsePoolStatus(innerTable)
                poolName = ""
                innerTable = []
                inTable = False
                continue
            if inTable:
                innerTable.append(lines[i])
        return poolStatuses