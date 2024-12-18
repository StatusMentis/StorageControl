import logging
import subprocess
from typing import Dict, List, Tuple


class ZPoolStatusParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "STATE": 1,
        "READ": 2,
        "WRITE": 3,
        "CKSUM": 4
    }

    rows: List[Tuple[str, int, int, int]]
    rowPools: Dict[int, str]
    rowDevs: Dict[int, Tuple[str, str, str]]

    def __init__(self, poolIds: Dict[str, str]):
        self.poolIds = poolIds

    def verifyStatusFormat(self, lines: List[str]) -> bool:
        if len(lines) < 3:
            logging.warn("ZFS output ended unexpectedly early")
        columnHeaders = lines[0].strip().split()
        if len(columnHeaders) != len(self.EXPECTED_COLUMNS):
            logging.warn("Wrong number of column headers in ZFS status output")
            return False
        for header, index in zip(columnHeaders, range(len(self.EXPECTED_COLUMNS))):
            if (header.upper() not in self.EXPECTED_COLUMNS.keys() or
                    index != self.EXPECTED_COLUMNS[header.upper()]):
                logging.warn("Header " + header + " not in expected columns or does not correspond to expected index")
                return False
        return True

    def parsePoolStatus(self, lines: List[str], poolId: str):
        if not self.verifyStatusFormat(lines):
            logging.warn("Inner status table does not match expected format")
            return []
        
        vdevIndent = len(lines[2]) - len(lines[2].lstrip())
        lastVdev = None
        for line in lines[1:]:
            poolEntries = line.strip().split()
            indentSize = len(line) - len(line.lstrip())
            self.rowPools[len(self.rows)] = poolId

            devName = self.EXPECTED_COLUMNS["NAME"]
            devType = "pool" if indentSize < vdevIndent else "vdev" if indentSize == vdevIndent else "dev"
            if devType == "vdev":
                lastVdev = devName
            # Really also want unique ID in addition to name, for self and parent
            self.rowDevs[len(self.rows)] = (devName, devType, lastVdev if devType == "dev" else "" if devType == "pool" else poolId)

            self.rows.append(poolEntries[self.EXPECTED_COLUMNS["STATE"]], \
                int(poolEntries[self.EXPECTED_COLUMNS["READ"]]), \
                int(poolEntries[self.EXPECTED_COLUMNS["WRITE"]]), \
                int(poolEntries[self.EXPECTED_COLUMNS["CKSUM"]]))
    
    def parseStatus(self, zpoolStdOut: List[str]):
        poolStatuses = {}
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
                self.parsePoolStatus(innerTable, guid)
                poolName = ""
                innerTable = []
                inTable = False
                continue
            if inTable:
                innerTable.append(zpoolStdOut[i])
        return poolStatuses
    
    def build(self, zpoolPath: str):
        zpoolProc = subprocess.Popen([zpoolPath, 'status'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputLines = zpoolProc.communicate()[0].decode().split('\n')
        self.parseStatus(outputLines)
