import logging
import subprocess
from typing import Dict, List

from dbManager.DBManager import DBManager
import dbManager.schema as schema
from sysInterface import SysInterface


class ZDBDeviceParser:

    poolToVirtualDevices: Dict[str, List[schema.ZFSVirtualDevice]] = {}
    poolToPhysicalDevices: Dict[str, List[schema.ZFSPhysicalDevice]] = {}

    poolNameIdMap: Dict[str, str] = {}
    poolDeviceNameIdMap: Dict[str, Dict[str, str]] = {}
    poolDevPathMap: Dict[str, Dict[str, str]] = {}

    def __init__(self):
        pass

    def parsePhysicalDevice(self, devEntries: List[str], poolId: str, vdevId: str):
        guid, name, dev, path = "", "", "", ""
        for line in devEntries:
            entry = line.strip()
            if entry.startswith("guid:"):
                guid = entry.split()[1].strip()
            elif entry.startswith("path:"):
                path = entry.split(maxsplit=1)[1].strip("\'\"")
                name = path.split('/')[-1]
            elif entry.startswith("devid:"):
                dev = entry.split(maxsplit=1)[1].strip("\'\"")
        if len(guid) == 0 or len(name) == 0 or len(dev) == 0:
            logging.warning("Failed to extract GUID, Name, or Device ID for ZDB disk entry")
            return
        self.poolToPhysicalDevices[poolId] = self.poolToPhysicalDevices.get(poolId, []) + [schema.ZFSPhysicalDevice(guid, name, path, dev, vdevId, poolId)]
        devNameIdMap = self.poolDeviceNameIdMap.get(poolId, {})
        devNameIdMap[name] = guid
        self.poolDeviceNameIdMap[poolId] = devNameIdMap

        poolDevPaths = self.poolDevPathMap.get(poolId, {})
        poolDevPaths[guid] = path
        self.poolDevPathMap[poolId] = poolDevPaths

    def parseVirtualDevice(self, vdevEntries: List[str], poolId: str):
        guid, commonId, vdevType, nparity, ashift, isLog = "", "", "", -1, -1, -1
        directDevName, directDevPath, directDevId = "", "", "" # Only used when the vdev is actually a physical device
        currentChild: List[str] = []
        i = 0
        while i < len(vdevEntries):
            entry = vdevEntries[i].strip()
            if entry.startswith("guid:"):
                guid = entry.split()[1].strip()
            elif entry.startswith("type:"):
                vdevType = entry.split(maxsplit=1)[1].strip().strip("\'\"")
            elif entry.startswith("id:"):
                commonId = entry.split(maxsplit=1)[1].strip()
            elif entry.startswith("nparity:"):
                nparity = int(entry.split()[1].strip())
            elif entry.startswith("ashift:"):
                ashift = int(entry.split()[1].strip())
            elif entry.startswith("is_log"):
                isLog = int(entry.split()[1].strip())
            elif entry.startswith("path:"):
                directDevPath = entry.split(maxsplit=1)[1].strip("\'\"")
                directDevName = directDevPath.split('/')[-1]
            elif entry.startswith("devid:"):
                directDevId = entry.split(maxsplit=1)[1].strip("\'\"")
            elif entry.startswith("children["):
                vdevIndent = len(vdevEntries[i]) - len(vdevEntries[i].lstrip())
                i += 1
                while i < len(vdevEntries) and len(vdevEntries[i]) - len(vdevEntries[i].lstrip()) > vdevIndent:
                    currentChild.append(vdevEntries[i])
                    i += 1
                self.parsePhysicalDevice(currentChild, poolId, guid)
                currentChild = []
                continue
            i += 1
        if len(guid) == 0 or len(commonId) == 0 or len(vdevType) == 0 or ashift == -1 or isLog == -1:
            logging.warning("Failed to extract GUID, Common ID, or VDev Type for ZDB virtual device entry")
            return
        
        if vdevType == 'raidz' and nparity == -1:
            logging.warning("Failed to extract parity number for RAID-Z virtual device entry")
            return
        elif vdevType == 'raidz':
            name = vdevType + str(nparity) + "-" + commonId
        elif vdevType == 'disk':
            dummyVdevId = 'stripe' + guid
            dummyVdevName = 'stripe' + commonId
            self.poolToVirtualDevices[poolId] = self.poolToVirtualDevices.get(poolId, []) + [schema.ZFSVirtualDevice(dummyVdevId, dummyVdevName, 'stripe', ashift, isLog, poolId, 1)]
            self.poolToPhysicalDevices[poolId] = self.poolToPhysicalDevices.get(poolId, []) + [schema.ZFSPhysicalDevice(guid, directDevName, directDevPath, directDevId, dummyVdevId, poolId)]
            devNameIdMap = self.poolDeviceNameIdMap.get(poolId, {})
            devNameIdMap[directDevName] = guid
            devNameIdMap[dummyVdevName] = dummyVdevId
            self.poolDeviceNameIdMap[poolId] = devNameIdMap

            poolDevPaths = self.poolDevPathMap.get(poolId, {})
            poolDevPaths[guid] = directDevPath
            self.poolDevPathMap[poolId] = poolDevPaths
            return
        else:
            name = vdevType + "-" + commonId
        self.poolToVirtualDevices[poolId] = self.poolToVirtualDevices.get(poolId, []) + [schema.ZFSVirtualDevice(guid, name, vdevType, ashift, isLog, poolId, 0)]
        devNameIdMap = self.poolDeviceNameIdMap.get(poolId, {})
        devNameIdMap[name] = guid
        self.poolDeviceNameIdMap[poolId] = devNameIdMap
            
    def parsePool(self, poolEntries: List[str]):
        guid, name = "", ""
        currentChild: List[str] = []
        i = 0
        while i < len(poolEntries):
            entry = poolEntries[i].strip()
            if entry.startswith('guid:'):
                guid = entry.split()[1].strip()
            if entry.startswith('name:'):
                name = entry.split(maxsplit=1)[1].strip().strip("\'\"")
            if entry.startswith('hostid:'):
                self.hostid = entry.split(maxsplit=1)[1].strip()
            elif entry.startswith('children['):
                vdevTreeIndent = len(poolEntries[i]) - len(poolEntries[i].lstrip())
                i += 1
                while i < len(poolEntries) and len(poolEntries[i]) - len(poolEntries[i].lstrip()) > vdevTreeIndent:
                    currentChild.append(poolEntries[i])
                    i += 1
                self.parseVirtualDevice(currentChild, guid)
                currentChild = []
                continue
            i += 1
        if len(guid) == 0 or len(name) == 0 or len(self.hostid) == 0:
            logging.warning('Failed to extract pool name, guid, or hostid in ZDB pool entry')
        self.poolNameIdMap[name] = guid
        devNameIdMap = self.poolDeviceNameIdMap.get(guid, {})
        devNameIdMap[name] = guid
        self.poolDeviceNameIdMap[guid] = devNameIdMap


    def parse(self, zdbStdOut: List[str]):
        self.poolToPhysicalDevices = {}
        self.poolToVirtualDevices = {}
        self.poolNameIdMap = {}
        self.poolDeviceNameIdMap = {}
        currentPool: List[str] = []
        i = 0
        while i < len(zdbStdOut):
            entry = zdbStdOut[i].strip()
            if len(entry) == 0:
                i += 1
                continue
            rootIndent = len(zdbStdOut[i]) - len(zdbStdOut[i].lstrip())
            i += 1
            while i < len(zdbStdOut) and len(zdbStdOut[i]) - len(zdbStdOut[i].lstrip()) > rootIndent:
                currentPool.append(zdbStdOut[i])
                i += 1
            self.parsePool(currentPool)
            currentPool = []

    def journal(self, dbManager: DBManager):
        zdbProc = subprocess.Popen(SysInterface.getCommandLoc("zdb"), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputLines = zdbProc.communicate()[0].decode().split('\n')
        self.parse(outputLines)
        for poolId in self.poolToVirtualDevices.keys():
            dbManager.writeDeviceTables(self.poolToVirtualDevices[poolId], self.poolToPhysicalDevices[poolId])
        
