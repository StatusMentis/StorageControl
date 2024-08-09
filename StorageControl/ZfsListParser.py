

from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional
from sharedSummaryClasses import DATA_UNITS, CloneInfo

@dataclass
class ZfsListInfo:
    name: str
    used: int
    avail: int
    refer: int
    referStr: str
    mount: str
    creation: str

class ZfsListParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "USED": 1,
        "AVAIL": 2,
        "REFER": 3,
        "ORIGIN": 4,
        "MOUNTPOINT": 5,
        "CREATION": 6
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
    
    def readAndParse(self) -> Optional[Dict[str, Tuple[ZfsListInfo, List[CloneInfo]]]]:
        lines = []
        with open(self.listFilepath) as f:
            lines = f.readlines()
        if not self.verifyListFormat(lines):
            return None
        return self.parsePoolList(lines)

    def parsePoolList(self, lines) -> Optional[Dict[str, Tuple[ZfsListInfo, List[CloneInfo]]]]:
        poolListInfos: Dict[str, Tuple[ZfsListInfo, List[CloneInfo]]] = {}
        for entry in lines[1:]:
            if len(entry) == 0:
                continue
            values = entry.strip().split()
            name = values[self.EXPECTED_COLUMNS["NAME"]]
            isClone = '/' in name
            poolName = name if not isClone else name.split('/')[0]

            sizeStr = values[self.EXPECTED_COLUMNS["USED"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])
            availStr = values[self.EXPECTED_COLUMNS["AVAIL"]]
            avail = int(availStr) if availStr[-1].isdigit() else int(float(availStr[:-1]) * DATA_UNITS[availStr[-1]])
            referStr = values[self.EXPECTED_COLUMNS["REFER"]]
            refer = int(referStr) if referStr[-1].isdigit() else int(float(referStr[:-1]) * DATA_UNITS[referStr[-1]])

            creationTime = ' '.join(values[self.EXPECTED_COLUMNS["CREATION"]:])
            
            existingInfo = poolListInfos.get(poolName, (None, []))
            if isClone:
                originCloneList = name.split('/')
                cloneName = '/'.join(originCloneList[1:])
                info = CloneInfo(poolName, cloneName, size, sizeStr, refer, referStr, values[self.EXPECTED_COLUMNS["ORIGIN"]], values[self.EXPECTED_COLUMNS["MOUNTPOINT"]], creationTime)
                existingInfo = (existingInfo[0], existingInfo[1] + [info])
            else:
                info = ZfsListInfo(name, size, avail, refer, referStr, values[self.EXPECTED_COLUMNS["MOUNTPOINT"]], creationTime)
                existingInfo = (info, existingInfo[1])
            poolListInfos[poolName] = existingInfo
        return poolListInfos