from dataclasses import dataclass
from datetime import datetime
import logging
import subprocess
from typing import Dict, List, Tuple
from journalists.Util import DATA_UNITS

from dbManager.DBManager import DBManager
import dbManager.schema as schema
import dbManager.messageSchema as messageSchema
from sysInterface import SysInterface

class ZFSListParser:
    EXPECTED_COLUMNS = {
        "NAME": 0,
        "USED": 1,
        "AVAIL": 2,
        "REFER": 3,
        "ORIGIN": 4,
        "MOUNTPOINT": 5,
        "TYPE": 6,
        "GUID": 7,
        "CREATION": 8,
    }

    pools: List[schema.ZFSPool] = []
    poolClones: Dict[str, List[schema.ZpoolClone]] = {}
    poolUsages: List[schema.ZpoolUsageEvent] = []
    poolMountMap: Dict[str, str] = {}
    datasets: Dict[str, schema.Dataset] = {}
    volumes: Dict[str, schema.Volume] = {}

    def __init__(self, snapNameIdMap: Dict[str, str], poolNameIdMap: Dict[str, str], hostid: str):
        self.snapNameIdMap = snapNameIdMap
        self.poolNameIdMap = poolNameIdMap
        self.hostid = hostid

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
        self.datasets = {}
        self.volumes = {}

        for entry in lines[1:]:
            if len(entry) == 0:
                continue
            values = entry.strip().split()

            name = values[self.EXPECTED_COLUMNS["NAME"]]
            origin = values[self.EXPECTED_COLUMNS["ORIGIN"]]
            guid = values[self.EXPECTED_COLUMNS["GUID"]]
            mount = values[self.EXPECTED_COLUMNS["MOUNTPOINT"]]
            dsType = values[self.EXPECTED_COLUMNS["TYPE"]]
            isClone = origin != '-'
            isVolume = dsType.lower() == "volume"
            isDataset = (not isClone) and (not isVolume) and '/' in name
            poolName = name if (not isClone) and (not isDataset) and (not isVolume) else name.split('/')[0]

            sizeStr = values[self.EXPECTED_COLUMNS["USED"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])
            availStr = values[self.EXPECTED_COLUMNS["AVAIL"]]
            avail = int(availStr) if availStr[-1].isdigit() else int(float(availStr[:-1]) * DATA_UNITS[availStr[-1]])
            referStr = values[self.EXPECTED_COLUMNS["REFER"]]
            refer = int(referStr) if referStr[-1].isdigit() else int(float(referStr[:-1]) * DATA_UNITS[referStr[-1]])

            creationTimeStr = ' '.join(values[self.EXPECTED_COLUMNS["CREATION"]:])
            creationTime: float = datetime.strptime(creationTimeStr, '%a %b %d %H:%M %Y').timestamp()
            
            poolGuid = self.poolNameIdMap[poolName]
            if (not isClone) and (not isDataset) and (not isVolume):
                self.pools.append(schema.ZFSPool(poolGuid, poolName, mount, creationTime, self.hostid))
                self.poolUsages.append(schema.ZpoolUsageEvent(poolGuid, float(size) + float(avail), float(size), float(avail), float(refer), 0, currentTimestamp))
                self.poolMountMap[poolGuid] = mount
            elif isDataset:
                # Must determine parent IDs after all datasets parsed, unless parent is pool
                parent = None if len(name.split('/')) > 2 else poolGuid
                self.datasets[name] = schema.Dataset(guid, name, poolGuid, parent, mount, creationTime)
            elif isVolume:
                parent = None if len(name.split('/')) > 2 else poolGuid
                self.volumes[name] = schema.Volume(guid, name, poolGuid, parent, float(size), creationTime)
            else:
                originGuid = self.snapNameIdMap.get(origin, "")
                if len(originGuid) == 0:
                    logging.warning("Unable to locate snapshot ID associated with origin " + origin)
                    continue
                self.poolClones[poolGuid] = self.poolClones.get(poolGuid, []) + [schema.ZpoolClone(guid, name, poolGuid, originGuid, mount, creationTime, float(refer), float(size))]
        
        for dataset in self.datasets.values():
            if dataset.parentId == None:
                parentName = '/'.join(dataset.name.split('/')[:-1])
                dataset.parentId = self.datasets[parentName].guid
        for volume in self.volumes.values():
            if volume.parentId == None:
                parentName = '/'.join(volume.name.split('/')[:-1])
                volume.parentId = self.datasets[parentName].guid
            for usage in self.poolUsages:
                if usage.poolGuid == volume.poolId:
                    usage.vols += volume.size

    def parseNamesOnly(lines: List[str]) -> Tuple[List[str], List[str]]:
        pools = []
        clones = []
        for entry in lines[1:]:
            if len(entry) == 0:
                continue
            values = entry.strip().split()

            name = values[ZFSListParser.EXPECTED_COLUMNS["NAME"]]
            origin = values[ZFSListParser.EXPECTED_COLUMNS["ORIGIN"]]
            isClone = origin != '-'
            if not isClone:
                pools.append(name)
            else:
                clones.append(name)
        return pools, clones

    def journal(self, dbManager: DBManager) -> Dict[str, str]:
        zpoolProc = subprocess.Popen([SysInterface.getCommandLoc("zfs"), 'list', '-o', 'name,used,avail,refer,origin,mountpoint,type,guid,creation'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputLines = zpoolProc.communicate()[0].decode().split('\n')
        self.parse(outputLines, datetime.now().timestamp())
        dbManager.writePoolInfo(self.pools, self.hostid)
        dbManager.writeUsageEvents(self.poolUsages)
        for pool in self.pools:
            poolId = pool.guid
            dbManager.writeCloneTable(self.poolClones.get(poolId, []), poolId)
        dbManager.writeDatasets(self.datasets.values())
        dbManager.writeVolumes(self.volumes.values())
        return self.poolMountMap
    
    def diskSpaceCheck(self, criticalUsage: float, poolNameToId: Dict[str, str]) -> List[messageSchema.StorageStatusMessage]:
        statusMessages = []
        poolIdToName = {v: k for k, v in poolNameToId.items()}
        for poolUsage in self.poolUsages:
            usage = poolUsage.used / (poolUsage.used + poolUsage.avail) * 100.0
            if (usage > criticalUsage):
                poolName = poolIdToName[poolUsage.poolGuid]
                statusMessages.append(messageSchema.StorageStatusMessage(poolName, messageSchema.StorageStatusCodes["CRITICAL_DISK_USAGE"],
                                                        "Critical disk usage exceeded in pool " + poolName + " [{:.1f}%]".format(usage)))
        return statusMessages