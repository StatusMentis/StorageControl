import dataclasses
from typing import Dict, List, Optional
from sharedSummaryClasses import DATA_UNITS


@dataclasses
class ZPoolListInfo:
    name: str
    size: int
    alloc: int
    free: int
    health: str

    def __init__(self, name: str, size: int, alloc: int, free: int, health: str):
        self.name = name
        self.size = size
        self.alloc = alloc
        self.free = free
        self.health = health

class ZPoolListParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "SIZE": 1,
        "ALLOC": 2,
        "FREE": 3,
        "CKPOINT": 4,
        "EXPANDSZ": 5,
        "FRAG": 6,
        "CAP": 7,
        "DEDUP": 8,
        "HEALTH": 9,
        "ALTROOT": 10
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

    def parsePoolList(self) -> Optional[Dict[str, ZPoolListInfo]]:
        lines = []
        with open(self.listFilepath) as f:
            lines = f.readlines()
        if not self.verifyListFormat(lines):
            return None
        
        poolListInfos = {}
        for entry in lines[1:]:
            values = entry.strip().split()
            name = values[self.EXPECTED_COLUMNS["NAME"]]
            size_str = values[self.EXPECTED_COLUMNS["SIZE"]]
            size = int(float(size_str[:-1]) * DATA_UNITS[size_str[-1]])
            alloc_str = values[self.EXPECTED_COLUMNS["ALLOC"]]
            alloc = int(float(alloc_str[:-1]) * DATA_UNITS[alloc_str[-1]])
            free_str = values[self.EXPECTED_COLUMNS["FREE"]]
            free = int(float(free_str[:-1]) * DATA_UNITS[free_str[-1]])
            info = ZPoolListInfo(name, size, alloc, free, values[self.EXPECTED_COLUMNS["HEALTH"]])
            poolListInfos[name] = info
        return poolListInfos