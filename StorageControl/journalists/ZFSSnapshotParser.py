
from datetime import datetime
import subprocess
from typing import Dict, List, Tuple
from journalists.Util import DATA_UNITS

from dbManager.DBManager import DBManager
import dbManager.schema as schema
from sysInterface import SysInterface

class SnapshotParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "USED": 1,
        "REFER": 2,
        "GUID": 3,
        "USERREFS": 4,
        "CREATETXG": 5,
        "CREATION": 6,
    }

    poolSnapshots: Dict[str, List[schema.ZpoolSnapshot]] = {}
    snapNameIdMap: Dict[str, str] = {}

    def __init__(self, poolNameIdMap: Dict[str, str]):
        self.poolNameIdMap = poolNameIdMap

    def verifyListFormat(self, lines: List[str]) -> bool:
        columnHeaders = lines[0].strip().split()
        if len(columnHeaders) != len(self.EXPECTED_COLUMNS):
            return False
        for header, index in zip(columnHeaders, range(len(self.EXPECTED_COLUMNS))):
            if (header.upper() not in self.EXPECTED_COLUMNS.keys() or
                    index != self.EXPECTED_COLUMNS[header.upper()]):
                return False
        return True

    def parse(self, lines: List[str]):
        self.poolSnapshots = {}
        self.snapNameIdMap = {}

        for entry in lines[1:]:
            if len(entry) == 0:
                continue
            values = entry.strip().split()

            name: str = values[self.EXPECTED_COLUMNS["NAME"]]
            filesystemName, snapshotName = name.split('@', maxsplit=1)
            originCloneList = filesystemName.split('/', maxsplit=1)
            poolName = originCloneList[0]
            origin = ('/' + '/'.join(originCloneList[1:])) if len(originCloneList) > 1 else ''

            creationTimeStr: str = ' '.join(values[self.EXPECTED_COLUMNS["CREATION"]:])
            creationTime: float = datetime.strptime(creationTimeStr, '%a %b %d %H:%M %Y').timestamp()

            creationTransaction: str = values[self.EXPECTED_COLUMNS["CREATETXG"]]

            userRefs: int = int(values[self.EXPECTED_COLUMNS["USERREFS"]])

            sizeStr: str = values[self.EXPECTED_COLUMNS["USED"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])

            referStr: str = values[self.EXPECTED_COLUMNS["REFER"]]
            refer = int(referStr) if referStr[-1].isdigit() else int(float(referStr[:-1]) * DATA_UNITS[referStr[-1]])

            guid: str = values[self.EXPECTED_COLUMNS["GUID"]]
            poolGuid = self.poolNameIdMap[poolName]

            snap = schema.ZpoolSnapshot(guid, snapshotName, poolGuid, origin, userRefs, creationTime, creationTransaction, float(refer), float(size))
            self.poolSnapshots[poolGuid] = self.poolSnapshots.get(poolGuid, []) + [snap]
            self.snapNameIdMap[name] = guid
            
    def parseNamesAndPools(lines: List[str]) -> List[Tuple[str, str]]:
        snaps = []
        for entry in lines[1:]:
            if len(entry) == 0:
                continue
            values = entry.strip().split()

            name = values[SnapshotParser.EXPECTED_COLUMNS["NAME"]]
            filesystemName, snapshotName = name.split('@', maxsplit=1)
            snaps.append((snapshotName, filesystemName))
        return snaps
    
    def journal(self, dbManager: DBManager) -> Dict[str, str]:
        zpoolProc = subprocess.Popen([SysInterface.getCommandLoc("zfs"), 'list', '-t', 'snapshot', '-o', 'name,used,refer,guid,userrefs,createtxg,creation'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputLines = zpoolProc.communicate()[0].decode().split('\n')
        self.parse(outputLines)
        for poolId in self.poolNameIdMap.values():
            dbManager.writeSnapshotTable(self.poolSnapshots.get(poolId, []), poolId)
        return self.snapNameIdMap
