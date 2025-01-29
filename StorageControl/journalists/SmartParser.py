

from datetime import datetime
import json
import subprocess
from typing import Dict, List

from dbManager import messageSchema, schema
from dbManager.DBManager import DBManager
from sysInterface import SysInterface


class SmartParser:
    indexToPool = {}
    info: List[schema.SmartInfo] = []
    temps: List[schema.DriveTempEvent] = []

    def extractAtaInfo(self, ataInfo, devGuid: str):
        modelName = ataInfo["model_name"]
        serialNumber = ataInfo["serial_number"]
        capacity = ataInfo["user_capacity"]["bytes"]
        ssd = ataInfo["rotation_rate"] == 0
        smartSupport = 1 if ataInfo["smart_support"]["enabled"] else 0
        smartPassed = 1 if ataInfo["smart_status"]["passed"] else 0
        inSmartDb = 1 if ataInfo["in_smartctl_database"] else 0

        powerOnTime = ataInfo["power_on_time"]["hours"]
        powerCycles = ataInfo["power_cycle_count"]

        if "wwn" in ataInfo.keys():
            wwnNaa = ataInfo["wwn"]["naa"]
            wwnOui = ataInfo["wwn"]["oui"]
            wwnId = ataInfo["wwn"]["id"]
            wwn = "{:01X}".format(wwnNaa) + "{:06X}".format(wwnOui) + "{:09X}".format(wwnId)
        else:
            wwn = ""

        blockSize = ataInfo["logical_block_size"]
        dataRead, dataWritten = -1, -1
        if "ata_device_statistics" in ataInfo.keys():
            for page in ataInfo["ata_device_statistics"]["pages"]:
                for entry in page.get("table", []):
                    if entry["name"] == "Logical Sectors Written":
                        dataWritten = float(blockSize) * entry["value"]
                    if entry["name"] == "Logical Sectors Read":
                        dataRead = float(blockSize) * entry["value"]
        elif "ata_smart_attributes" in ataInfo.keys():
            for entry in ataInfo["ata_smart_attributes"].get("table", []):
                if entry["name"] == "Total_LBAs_Written":
                    written = entry["raw"]["value"]
                    # Some drives report in GB despite the LBA attribute name. Do our best to guess when drive isn't in smartctl DB
                    # May be innacurate if <64GB has been written with 4k sector size or >16PB has been written and reported as GB
                    dataWritten = written * 1_000_000_000.0 if written < 16_000_000 and inSmartDb == 0 else written * blockSize
                if entry["name"] == "Total_LBAs_Read":
                    read = entry["raw"]["value"]
                    dataRead = read * 1_000_000_000.0 if read < 16_000_000 and inSmartDb == 0 else read * blockSize
                if entry["name"] == "Host_Writes_GiB":
                    dataWritten = entry['raw']['value'] * 1024.0 * 1024.0 * 1024.0
                if entry["name"] == "Host_Reads_GiB":
                    dataRead = entry['raw']['value'] * 1024.0 * 1024.0 * 1024.0
                    
                        

        driveInfo = schema.SmartInfo(devGuid, modelName, serialNumber, capacity, 'SSD' if ssd else 'HDD', wwn, "", inSmartDb, smartSupport, smartPassed, powerOnTime, powerCycles, dataRead, dataWritten)
        self.info.append(driveInfo)
                

    def extractNvmeInfo(self, nvmeInfo, devGuid: str):
        modelName = nvmeInfo["model_name"]
        serialNumber = nvmeInfo["serial_number"]
        capacity = nvmeInfo["user_capacity"]["bytes"]

        powerOnTime = nvmeInfo["power_on_time"]["hours"]
        powerCycles = nvmeInfo["power_cycle_count"]

        smartSupport = 1 if nvmeInfo["smart_support"]["enabled"] else 0
        smartPassed = 1 if nvmeInfo["smart_status"]["passed"] else 0
        inSmartDb = 1 if nvmeInfo["in_smartctl_database"] else 0

        if "wwn" in nvmeInfo.keys():
            wwnNaa = nvmeInfo["wwn"]["naa"]
            wwnOui = nvmeInfo["wwn"]["oui"]
            wwnId = nvmeInfo["wwn"]["id"]
            wwn = "{:01X}".format(wwnNaa) + "{:06X}".format(wwnOui) + "{:09X}".format(wwnId)
        else:
            wwn = ""

        if "nvme_namespaces" in nvmeInfo.keys() and "eui64" in nvmeInfo["nvme_namespaces"][0].keys():
            eui = "{:06X}".format(nvmeInfo["nvme_namespaces"][0]["eui64"]["oui"]) + "{:010X}".format(nvmeInfo["nvme_namespaces"][0]["eui64"]["ext_id"])
        else:
            eui = ""

        blockSize = nvmeInfo["logical_block_size"]
        # Typically reported in 1000's. Should check manufacturer consistency
        if "nvme_smart_health_information_log" in nvmeInfo.keys() and "data_units_read" in nvmeInfo["nvme_smart_health_information_log"].keys():
            dataRead = nvmeInfo["nvme_smart_health_information_log"]["data_units_read"] * float(blockSize) * 1000.0
            dataWritten = nvmeInfo["nvme_smart_health_information_log"]["data_units_written"] * float(blockSize) * 1000.0
        else:
            dataRead = -1
            dataWritten = -1

        driveInfo = schema.SmartInfo(devGuid, modelName, serialNumber, capacity, 'NVME', wwn, eui, inSmartDb, smartSupport, smartPassed, powerOnTime, powerCycles, dataRead, dataWritten)
        self.info.append(driveInfo)

    def extractInfo(self, info, devGuid: str):
        if "temperature" in info.keys():
            temperature = info["temperature"]["current"]
            tempInfo = schema.DriveTempEvent(devGuid, temperature, datetime.now().timestamp())
            self.temps.append(tempInfo)

        if info["device"]["protocol"].upper() == "ATA":
            return self.extractAtaInfo(info, devGuid)
        else:
            return self.extractNvmeInfo(info, devGuid)
        
    def journal(self, poolDevPaths: Dict[str, Dict[str, str]], dbManager: DBManager):
        self.info = []
        self.temps = []
        self.indexToPool = {}
        for pool, devPathMap in poolDevPaths.items():
            for devGuid in devPathMap.keys():
                smrtCtl = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('smartctl'), '-x', '--json', devPathMap[devGuid]], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                procComm = smrtCtl.communicate()
                outputLines = procComm[0].decode().split('\n')
                self.extractInfo(json.loads('\n'.join(outputLines)), devGuid)
                self.indexToPool[len(self.info) - 1] = pool
        dbManager.writeSmartStatus(self.info)
        dbManager.writeTempEvents(self.temps)

    def smartCheck(self, poolNameToId: Dict[str, str]) -> List[messageSchema.StorageStatusMessage]:
        statusMessages = []
        poolIdToName = {v: k for k, v in poolNameToId.items()}
        for i in range(len(self.info)):
            drive = self.info[i]
            poolName = poolIdToName[self.indexToPool[i]]
            if drive.smartOK == 0:
                statusMessages.append(messageSchema.StorageStatusMessage(poolName, messageSchema.StorageStatusCodes["SMART_FAILURE"],
                                                                         "SMART check failed for drive " + drive.model + " in " + poolName))
        return statusMessages
    
    def tempCheck(self, criticalTemp: float, poolNameToId: Dict[str, str]) -> List[messageSchema.StorageStatusMessage]:
        statusMessages = []
        poolIdToName = {v: k for k, v in poolNameToId.items()}
        for i in range(len(self.temps)):
            tempEvent = self.temps[i]
            drive = self.info[i]
            poolName = poolIdToName[self.indexToPool[i]]
            if (tempEvent.temp > criticalTemp):
                statusMessages.append(messageSchema.StorageStatusMessage(poolName, messageSchema.StorageStatusCodes["CRITICAL_TEMP"],
                                                        "Critical disk temperature for drive " + drive.model + " in " + poolName + " [{:.1f}°C]".format(tempEvent.temp)))
        return statusMessages