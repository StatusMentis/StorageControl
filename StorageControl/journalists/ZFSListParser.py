from dataclasses import dataclass
from datetime import datetime
import logging
import subprocess
from typing import Dict, List
from journalists.Util import DATA_UNITS

from dbManager.DBManager import DBManager
import dbManager.schema as schema

class ZFSListParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "USED": 1,
        "AVAIL": 2,
        "REFER": 3,
        "ORIGIN": 4,
        "MOUNTPOINT": 5,
        "GUID": 6,
        "CREATION": 7,
    }

    pools: List[schema.ZFSPool] = []
    poolClones: Dict[str, List[schema.ZpoolClone]] = {}
    poolUsages: List[schema.ZpoolUsageEvent] = []
    poolMountMap: Dict[str, str] = {}

    def __init__(self, snapNameIdMap: Dict[str, str], poolNameIdMap: Dict[str, str], endpoint: str):
        self.snapNameIdMap = snapNameIdMap
        self.poolNameIdMap = poolNameIdMap
        self.endpoint = endpoint

    def verifyListFormat(self, lines: List[str]) -> bool:
        columnHeaders = lines[0].strip().split()
        if len(columnHeaders) != len(self.EXPECTED_COLUMNS):
            return False
        for header, index in zip(columnHeaders, range(len(self.EXPECTED_COLUMNS))):
            if (header.upper() not in self.EXPECTED_COLUMNS.keys() or
                    index != self.EXPECTED_COLUMNS[header.upper()]):
                return False
        return True
    
    def parse(self, lines: List[str], currentTimestamp: float):
        self.pools = []
        self.poolClones = {}
        self.poolUsages = []
        self.poolMountMap = {}

        for entry in lines[1:]:
            if len(entry) == 0:
                continue
            values = entry.strip().split()

            name = values[self.EXPECTED_COLUMNS["NAME"]]
            origin = values[self.EXPECTED_COLUMNS["ORIGIN"]]
            guid = values[self.EXPECTED_COLUMNS["GUID"]]
            mount = values[self.EXPECTED_COLUMNS["MOUNTPOINT"]]
            isClone = origin != '-'
            poolName = name if not isClone else name.split('/')[0]

            sizeStr = values[self.EXPECTED_COLUMNS["USED"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])
            availStr = values[self.EXPECTED_COLUMNS["AVAIL"]]
            avail = int(availStr) if availStr[-1].isdigit() else int(float(availStr[:-1]) * DATA_UNITS[availStr[-1]])
            referStr = values[self.EXPECTED_COLUMNS["REFER"]]
            refer = int(referStr) if referStr[-1].isdigit() else int(float(referStr[:-1]) * DATA_UNITS[referStr[-1]])

            creationTimeStr = ' '.join(values[self.EXPECTED_COLUMNS["CREATION"]:])
            creationTime: float = datetime.strptime(creationTimeStr, '%a %b %d %H:%M %Y').timestamp()
            
            if not isClone:
                poolGuid = self.poolNameIdMap[poolName]
                self.pools.append(schema.ZFSPool(poolGuid, poolName, mount, creationTime, self.endpoint))
                self.poolUsages.append(schema.ZpoolUsageEvent(poolGuid, float(size) + float(avail), float(size), float(avail), float(refer), currentTimestamp))
                self.poolMountMap[poolGuid] = mount
            else:
                poolGuid = self.poolNameIdMap[poolName]
                originGuid = self.snapNameIdMap.get(origin, "")
                if len(originGuid) == 0:
                    logging.warning("Unable to locate snapshot ID associate with origin " + origin)
                    continue
                self.poolClones[poolGuid] = self.poolClones.get(poolGuid, []) + [schema.ZpoolClone(guid, name, poolGuid, originGuid, mount, creationTime, float(refer), float(size))]

    def journal(self, zfsPath: str, dbManager: DBManager) -> Dict[str, str]:
        zpoolProc = subprocess.Popen([zfsPath, 'list', '-o', 'name,used,avail,refer,origin,mountpoint,guid,creation'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputLines = zpoolProc.communicate()[0].decode().split('\n')
        self.parse(outputLines, datetime.now().timestamp())
        dbManager.writePoolInfo(self.pools)
        dbManager.writeUsageEvents(self.poolUsages)
        for pool in self.pools:
            poolId = pool.guid
            dbManager.writeCloneTable(self.poolClones.get(poolId, []), poolId)
        return self.poolMountMap