

from typing import Dict, List, Optional
from sharedSummaryClasses import SnapshotInfo, DATA_UNITS

class SnapshotParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "USED": 1,
        "REFER": 2,
        "CREATION": 3,
    }

    def __init__(self, listFilepath: str):
        self.listFilepath = listFilepath

    def verifyListFormat(self, lines: List[str]) -> bool:
        columnHeaders = lines[0].strip().split()
        if len(columnHeaders) != len(self.EXPECTED_COLUMNS):
            return False
        for header, index in zip(columnHeaders, range(len(self.EXPECTED_COLUMNS))):
            if (header.upper() not in self.EXPECTED_COLUMNS.keys() or
                    index != self.EXPECTED_COLUMNS[header.upper()]):
                return False
        return True
    
    def readAndParse(self) -> Optional[Dict[str, List[SnapshotInfo]]]:
        lines = []
        with open(self.listFilepath) as f:
            lines = f.readlines()
        if not self.verifyListFormat(lines):
            return None
        return self.parseSnapshots(lines)

    def parseSnapshots(self, lines) -> Optional[Dict[str, List[SnapshotInfo]]]:
        poolSnapshots = {}
        for entry in lines[1:]:
            if len(entry) == 0:
                continue
            values = entry.strip().split()

            name = values[self.EXPECTED_COLUMNS["NAME"]]
            filesystemName, snapshotName = name.split('@', maxsplit=1)
            originCloneList = filesystemName.split('/', maxsplit=1)
            poolName = originCloneList[0]
            origin = ('/' + '/'.join(originCloneList[1:])) if len(originCloneList) > 1 else ''

            creationTime = ' '.join(values[self.EXPECTED_COLUMNS["CREATION"]:])

            sizeStr = values[self.EXPECTED_COLUMNS["USED"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])

            referStr = values[self.EXPECTED_COLUMNS["REFER"]]
            refer = int(referStr) if referStr[-1].isdigit() else int(float(referStr[:-1]) * DATA_UNITS[referStr[-1]])
            
            snapInfo = SnapshotInfo(poolName, origin, snapshotName, creationTime, size, sizeStr, refer, referStr)
            poolSnapshots[poolName] = poolSnapshots.get(poolName, []) + [snapInfo]
        return poolSnapshots