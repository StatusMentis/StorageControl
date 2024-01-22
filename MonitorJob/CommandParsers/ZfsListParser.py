

from dataclasses import dataclass
from typing import Dict, List, Optional
from sharedSummaryClasses import DATA_UNITS

@dataclass
class ZfsListInfo:
    name: str
    used: int
    avail: int
    refer: int
    mount: str

    def __init__(self, name: str, used: int, avail: int, refer: int, mount: str):
        self.name = name
        self.used = used
        self.avail = avail
        self.refer = refer
        self.mount = mount

class ZfsListParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "USED": 1,
        "AVAIL": 2,
        "REFER": 3,
        "MOUNTPOINT": 4,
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

    def parsePoolList(self) -> Optional[Dict[str, ZfsListInfo]]:
        lines = []
        with open(self.listFilepath) as f:
            lines = f.readlines()
        if not self.verifyListFormat(lines):
            return None
        
        poolListInfos = {}
        for entry in lines[1:]:
            values = entry.strip().split()
            name = values[self.EXPECTED_COLUMNS["NAME"]]
            sizeStr = values[self.EXPECTED_COLUMNS["USED"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])
            allocStr = values[self.EXPECTED_COLUMNS["AVAIL"]]
            alloc = int(allocStr) if allocStr[-1].isdigit() else int(float(allocStr[:-1]) * DATA_UNITS[allocStr[-1]])
            referStr = values[self.EXPECTED_COLUMNS["REFER"]]
            refer = int(referStr) if referStr[-1].isdigit() else int(float(referStr[:-1]) * DATA_UNITS[referStr[-1]])
            info = ZfsListInfo(name, size, alloc, refer, values[self.EXPECTED_COLUMNS["MOUNTPOINT"]])
            poolListInfos[name] = info
        return poolListInfos