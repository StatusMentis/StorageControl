from contextlib import closing
import logging
import sqlite3
from typing import Dict, List, Tuple

from dbManager.DBManager import DBManager
import dbManager.schema as schema


class LocalDBManager(DBManager):
    VERSION_TABLE: str = "SchemaVersion"
    POOL_TABLE: str = "Pools"
    SNAP_TABLE: str = "Snapshots"
    CLONE_TABLE: str = "Clones"
    STATUS_TABLE: str = "StatusHistory"
    USAGE_TABLE: str = "UsageHistory"
    BACKUP_HOST_TABLE: str = "BackupHosts"
    BACKUP_PROC_TABLE: str = "BackupProcesses"
    GLOBAL_CONFIG_TABLE: str = "GlobalConfig"
    LIFETIME_ERROR_TABLE: str = "LifetimeErrors"
    SMART_TABLE: str = "SmartInfo"
    DRIVE_TEMP_TABLE: str = "DriveTemps"
    PHYSICAL_DEV_TABLE: str = "ZfsPhysicalDevs"
    VIRTUAL_DEV_TABLE: str = "ZfsVirtualDevs"
    HOST_ENDPOINT_TABLE: str = "HostEndpoints"
    DATASETS_TABLE: str = "Datasets"
    VOLUMES_TABLE: str = "Volumes"
    USERS_TABLE: str = "Users"

    dbPath: str

    def __init__(self, dbPath):
        self.dbPath = dbPath

        if not self.checkSchemaVersion():
            raise Exception("Mismatched database schema")

        self.initializeStatusHistory()
        self.initializePools()
        self.initializeUsageTable()
        self.initializeSnapshotTable()
        self.initializeCloneTable()
        self.initializeBackupHostTable()
        self.initializeBackupProcessTable()
        self.initializeLifetimeErrorTable()
        self.initializeSmartTable()
        self.initializeTempsTable()
        self.initializeZfsDevTables()
        self.initializeHostEndpointTable()
        self.initializeDatasetTable()
        self.initializeVolumesTable()
        self.initializeUsersTable()


    def checkSchemaVersion(self) -> bool:
        version = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.VERSION_TABLE + "(version INTEGER)")
                row = cursor.execute("SELECT * FROM " + self.VERSION_TABLE).fetchone()
                if row:
                    version = row[0]
                if version == schema.SCHEMA_VERSION:
                    return True
                if version != None and version != schema.SCHEMA_VERSION:
                    return False
                cursor.execute("INSERT INTO " + self.VERSION_TABLE + " Values (?)", (schema.SCHEMA_VERSION,))
            connection.commit()
        return True

    
    # Pools Table

    def initializePools(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.POOL_TABLE + "(poolGuid TEXT PRIMARY KEY, poolName TEXT, mountPoint TEXT, creationTime REAL, hostId TEXT)")
            connection.commit()

    def writePoolInfo(self, pools: List[schema.ZFSPool], hostid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.POOL_TABLE + " WHERE hostId = ?", (hostid,))
                for pool in pools:
                    cursor.execute("INSERT INTO " + self.POOL_TABLE + " VALUES (?, ?, ?, ?, ?)", (pool.guid, pool.name, pool.mountpoint, pool.creationTime, pool.hostid))
            connection.commit()

    def readPoolInfo(self) -> List[schema.ZFSPool]:
        pools: List[schema.ZFSPool] = []
        try:
            with closing(sqlite3.connect(self.dbPath)) as connection:
                with closing(connection.cursor()) as cursor:
                    res = cursor.execute("SELECT * FROM " + self.POOL_TABLE)
                    for row in res.fetchall():
                        pools.append(schema.ZFSPool(*row))
        except Exception as e:
            logging.error("Failed to read pool info")
            logging.error(e)
            return []
        return pools
    
    def readHostPools(self, hostId: str) -> List[schema.ZFSPool]:
        pools: List[schema.ZFSPool] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.POOL_TABLE + " WHERE hostId = ?", (hostId,))
                for row in res.fetchall():
                    pools.append(schema.ZFSPool(*row))
        return pools
    
    def readActivePools(self):
        pools: List[schema.ZFSPool] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT pool.poolGuid, pool.poolName, pool.mountPoint, pool.creationTime, pool.hostId " + \
                                     "FROM " + self.POOL_TABLE + " pool " + \
                                     "JOIN " + self.HOST_ENDPOINT_TABLE + " host ON pool.hostId = host.hostId " + \
                                     "WHERE host.heartbeat = 1")
                for row in res.fetchall():
                    pools.append(schema.ZFSPool(*row))
        return pools

    
    def deleteHostPools(self, hostId: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.POOL_TABLE + " WHERE hostId = ?", (hostId,))
            connection.commit()
    


    # Virtual and Physical Device Tables Per-Pool

    def initializeZfsDevTables(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.VIRTUAL_DEV_TABLE + "(guid TEXT PRIMARY KEY, name TEXT, type TEXT, ashift INTEGER, isLog INTEGER, poolGuid TEXT, isDummy INTEGER)")
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.PHYSICAL_DEV_TABLE + "(guid TEXT PRIMARY KEY, name TEXT, path TEXT, devName TEXT, vdevGuid TEXT, poolGuid TEXT)")
            connection.commit()
    
    def writeDeviceTables(self, vdevs: List[schema.ZFSVirtualDevice], devs: List[schema.ZFSPhysicalDevice]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for vdev in vdevs:
                    cursor.execute("DELETE FROM " + self.VIRTUAL_DEV_TABLE + " WHERE guid = ?", (vdev.guid,))
                    cursor.execute("INSERT INTO " + self.VIRTUAL_DEV_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?)", (vdev.guid, vdev.name, vdev.type, vdev.ashift, vdev.isLog, vdev.poolGuid, vdev.isDummy))
                for dev in devs:
                    cursor.execute("DELETE FROM " + self.PHYSICAL_DEV_TABLE + " WHERE guid = ?", (dev.guid,))
                    cursor.execute("INSERT INTO " + self.PHYSICAL_DEV_TABLE + " VALUES (?, ?, ?, ?, ?, ?)", (dev.guid, dev.name, dev.path, dev.devName, dev.vdevGuid, dev.poolGuid))
            connection.commit()

    def readDeviceTables(self, poolGuid: str) -> Tuple[List[schema.ZFSVirtualDevice], List[schema.ZFSPhysicalDevice]]:
        vdevs: List[schema.ZFSVirtualDevice] = []
        devs: List[schema.ZFSPhysicalDevice] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.VIRTUAL_DEV_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res:
                    vdevs.append(schema.ZFSVirtualDevice(*row))
                res = cursor.execute("SELECT * FROM " + self.PHYSICAL_DEV_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res:
                    devs.append(schema.ZFSPhysicalDevice(*row))
        return vdevs, devs
    
    def deletePoolDevices(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.VIRTUAL_DEV_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                cursor.execute("DELETE FROM " + self.PHYSICAL_DEV_TABLE + " WHERE poolGuid = ?", (poolGuid,))
            connection.commit()
    


    # Snapshot Table

    def initializeSnapshotTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.SNAP_TABLE + "(guid TEXT PRIMARY KEY, name TEXT, poolGuid TEXT, origin TEXT, userRefs INTEGER, creationTime REAL, creationTransaction TEXT, refer REAL, used REAL)")
            connection.commit()
    
    def writeSnapshotTable(self, snaps: List[schema.ZpoolSnapshot], poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.SNAP_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for snap in snaps:
                    cursor.execute("INSERT INTO " + self.SNAP_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (snap.guid, snap.name, snap.poolGuid, snap.origin, snap.userRefs, snap.creationTime, snap.creationTransaction, snap.refer, snap.used))
            connection.commit()

    def readPoolSnapshots(self, poolGuid: str) -> List[schema.ZpoolSnapshot]:
        snaps: List[schema.ZpoolSnapshot] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.SNAP_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res:
                    snaps.append(schema.ZpoolSnapshot(*row))
        return snaps
    
    def getSnapshotById(self, snapId: str) -> schema.ZpoolSnapshot:
        snap = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                row = cursor.execute("SELECT * FROM " + self.SNAP_TABLE + " WHERE guid = ?", (snapId,)).fetchone()
                if row:
                    snap = schema.ZpoolSnapshot(*row)
        return snap
    
    def deletePoolSnapshots(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.SNAP_TABLE + " WHERE poolGuid = ?", (poolGuid,))
            connection.commit()




    # Clone Table

    def initializeCloneTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.CLONE_TABLE + "(guid TEXT PRIMARY KEY, name TEXT, poolGuid TEXT, origin TEXT, mount TEXT, creationTime REAL, refer REAL, used REAL)")
            connection.commit()

    def writeCloneTable(self, clones: List[schema.ZpoolClone], poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.CLONE_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for clone in clones:
                    cursor.execute("INSERT INTO " + self.CLONE_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (clone.guid, clone.name, clone.poolGuid, clone.origin, clone.mount, clone.creationTime, clone.refer, clone.used))
            connection.commit()

    def readPoolClones(self, poolGuid: str) -> List[schema.ZpoolClone]:
        clones: List[schema.ZpoolClone] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.CLONE_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res:
                    clones.append(schema.ZpoolClone(*row))
        return clones
    
    def getCloneById(self, cloneId: str) -> schema.ZpoolClone:
        clone = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                row = cursor.execute("SELECT * FROM " + self.CLONE_TABLE + " WHERE guid = ?", (cloneId,)).fetchone()
                if row:
                    clone = schema.ZpoolClone(*row)
        return clone
    
    def deletePoolClones(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.CLONE_TABLE + " WHERE poolGuid = ?", (poolGuid,))
            connection.commit()




    # Directory Table Per-Pool

    def writeDirTable(self, files: List[schema.DirectoryTreeNode], poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DROP TABLE if EXISTS DirTree" + poolGuid)
                cursor.execute("CREATE TABLE DirTree" + poolGuid + "(poolGuid TEXT, name TEXT, timeModified REAL, depth INTEGER, size REAL, children INTEGER, isFile INTEGER)")
                for file in files:
                    cursor.execute("INSERT INTO DirTree" + poolGuid + " VALUES (?, ?, ?, ?, ?, ?, ?)", (file.poolGuid, file.name, file.timeMod, file.depth, file.size, file.children, file.isFile))
            connection.commit()

    def readDirTable(self, poolGuid: str, depth: int) -> List[schema.DirectoryTreeNode]:
        files: List[schema.DirectoryTreeNode] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM DirTree" + poolGuid + " WHERE depth = ? OR (depth < ? AND isFile = 1)", (depth, depth))
                for row in res:
                    files.append(schema.DirectoryTreeNode(*row))
        return files
    
    def deletePoolDirectories(self, poolGuid):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DROP TABLE if EXISTS DirTree" + poolGuid)
            connection.commit()
    


    # Usage Table

    def initializeUsageTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.USAGE_TABLE + "(poolGuid TEXT, size REAL, used REAL, avail REAL, refer REAL, vols REAL, timestamp REAL)")
            connection.commit()

    def writeUsageEvents(self, usages: List[schema.ZpoolUsageEvent]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for usage in usages:
                    cursor.execute("INSERT INTO " + self.USAGE_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?)", (usage.poolGuid, usage.size, usage.used, usage.avail, usage.refer, usage.vols, usage.timestamp))
            connection.commit()

    def readUsageEvents(self, poolGuid: str) -> List[schema.ZpoolUsageEvent]:
        history: List[schema.ZpoolUsageEvent] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.USAGE_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res.fetchall():
                    history.append(schema.ZpoolUsageEvent(*row))
        history.sort(key = lambda event : event.timestamp)
        return history

    def cleanUsageTable(self, minTimestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.USAGE_TABLE + " WHERE timestamp < ?", (minTimestamp,))
            connection.commit()

    def deletePoolUsages(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.USAGE_TABLE + " WHERE poolGuid = ?", (poolGuid,))
            connection.commit()


    # Status Table

    def initializeStatusHistory(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.STATUS_TABLE + "(poolGuid TEXT, device TEXT, " + 
                               "state TEXT, readErrors INTEGER, writeErrors INTEGER, checkErrors INTEGER, time REAL)")
            connection.commit()

    def writeStatusEvents(self, history: List[schema.ZpoolStatusEvent]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for event in history:
                    cursor.execute("INSERT INTO " + self.STATUS_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?)", (
                        event.poolGuid, event.device, event.state, event.readErrors, event.writeErrors, event.checksumErrors, event.timestamp))
            connection.commit()

    def readStatusEvents(self, poolGuid: str) -> List[schema.ZpoolStatusEvent]:
        history: List[schema.ZpoolStatusEvent] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.STATUS_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res.fetchall():
                    history.append(schema.ZpoolStatusEvent(*row))
        history.sort(key = lambda event : event.timestamp)
        return history

    def cleanStaleStatusHistory(self, minTimestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.STATUS_TABLE + " WHERE time < ?", (minTimestamp,))
            connection.commit()

    def deletePoolStatuses(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.STATUS_TABLE + " WHERE poolGuid = ?", (poolGuid,))
            connection.commit()



    # Lifetime Error Table

    def initializeLifetimeErrorTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.LIFETIME_ERROR_TABLE + "(deviceGuid TEXT PRIMARY KEY, lifetimeErrors INTEGER)")
            connection.commit()

    def incrementLifetimeErrors(self, devIncrements: Dict[str, int]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for deviceId in devIncrements.keys():
                    cursor.execute("INSERT INTO " + self.LIFETIME_ERROR_TABLE + "(deviceGuid, lifetimeErrors) VALUES (?, ?) ON CONFLICT(deviceGuid) DO UPDATE SET lifetimeErrors = lifetimeErrors + ?", (deviceId, devIncrements[deviceId], devIncrements[deviceId]))
            connection.commit()

    def readLifetimeErrors(self, deviceId: str) -> schema.DeviceLifetimeErrors:
        errors = schema.DeviceLifetimeErrors(deviceId, 0)
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                row = cursor.execute("SELECT * FROM " + self.LIFETIME_ERROR_TABLE + " WHERE deviceGuid = ?", (deviceId,)).fetchone()
                if row:
                    errors = schema.DeviceLifetimeErrors(*row)
        return errors
    
    def deleteDeviceLifetimeErrors(self, deviceId: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.LIFETIME_ERROR_TABLE + " WHERE deviceGuid = ?", (deviceId,))
            connection.commit()



    # Backup Host Table

    def initializeBackupHostTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.BACKUP_HOST_TABLE + "(hostUuid TEXT PRIMARY KEY, poolGuid TEXT, hostType TEXT, location TEXT, lastAccess REAL, lastSnapGuid TEXT, destUser TEXT, destPool TEXT, fileFormat TEXT, available INTEGER, statusMsg TEXT)")
            connection.commit()

    def createBackupHost(self, host: schema.BackupHost):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.BACKUP_HOST_TABLE + " WHERE hostUuid = ?", (host.uuid,))
                cursor.execute("INSERT INTO " + self.BACKUP_HOST_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (host.uuid, host.poolGuid, host.type, host.location, host.lastAccess, host.latestSnapId, host.destUser, host.destPool, host.fileFormat, host.available, host.statusMsg))
            connection.commit()

    def removeBackupHostById(self, hostUuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.BACKUP_HOST_TABLE + " WHERE hostUuid = ?", (hostUuid,))
            connection.commit()

    def getPoolBackupHosts(self, poolGuid: str) -> List[schema.BackupHost]:
        hosts = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.BACKUP_HOST_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res:
                    hosts.append(schema.BackupHost(*row))
        return hosts
    
    def updateHostLastAccess(self, hostUuid: str, timestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("UPDATE " + self.BACKUP_HOST_TABLE + " SET lastAccess = ? WHERE hostUuid = ?", (timestamp, hostUuid))
            connection.commit()

    def updateHostAvailability(self, hostUuid: str, lastSnap: str, available: int, statusMsg: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("UPDATE " + self.BACKUP_HOST_TABLE + " SET lastSnapGuid = ?, available = ?, statusMsg = ? WHERE hostUuid = ?", (lastSnap, available, statusMsg, hostUuid))
            connection.commit()

    def deletePoolBackupHosts(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.BACKUP_HOST_TABLE + " WHERE poolGuid = ?", (poolGuid,))
            connection.commit()


    # Backup Process Table

    def initializeBackupProcessTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.BACKUP_PROC_TABLE + "(processUuid TEXT PRIMARY KEY, hostUuid TEXT, poolGuid TEXT, localPID TEXT, fromSnapId TEXT, toSnapId TEXT, size REAL, percentComplete REAL, startTime REAL, lastUpdated REAL, status INTEGER, statusMsg TEXT)")
            connection.commit()

    def writeNewBackupProcess(self, proc: schema.BackupProcess):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("INSERT INTO " + self.BACKUP_PROC_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (proc.processUuid, proc.hostUuid, proc.poolGuid, proc.localPID, proc.fromSnapId, proc.toSnapId, proc.size, proc.percentComplete, proc.startTime, proc.lastUpdated, proc.status, proc.statusMsg))
            connection.commit()

    def writeBackupProcessPid(self, processId: str, localPid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("UPDATE " + self.BACKUP_PROC_TABLE + " SET localPID = ? WHERE processUuid = ?", (localPid, processId))
            connection.commit()

    def updateProcessStatus(self, processId: str, completionPerc: float, updateTime: float, status: int, statusMsg: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("UPDATE " + self.BACKUP_PROC_TABLE + " SET percentComplete = ?, lastUpdated = ?, status = ?, statusMsg = ? WHERE processUuid = ?", (completionPerc, updateTime, status, statusMsg, processId))
            connection.commit()

    def deleteProcessById(self, processUuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.BACKUP_PROC_TABLE + " WHERE processUuid = ?", (processUuid,))
            connection.commit()
    
    def getProcessesByHostId(self, hostUuid: str) -> List[schema.BackupProcess]:
        processes = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.BACKUP_PROC_TABLE + " WHERE hostUuid = ?", (hostUuid,))
                for row in res:
                    processes.append(schema.BackupProcess(*row))
        return processes
    
    def deletePoolBackupProcesses(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.BACKUP_PROC_TABLE + " WHERE poolGuid = ?", (poolGuid,))
            connection.commit()
    


    # Global Config


    def writeGlobalConfig(self, config: schema.GlobalConfig):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DROP TABLE if EXISTS " + self.GLOBAL_CONFIG_TABLE)
                cursor.execute("CREATE TABLE " + self.GLOBAL_CONFIG_TABLE + "(usageTreeDepth INTEGER, statusMaxAgeDays INTEGER, usageMaxAgeDays INTEGER, tempMaxAgeHours INTEGER, criticalUsagePercent INTEGER, criticalTemp INTEGER, enableNotify INTEGER, ntfyWebhook TEXT, discordWebhook TEXT, slackWebhook TEXT, themeName TEXT, purgeAfterDays INTEGER)")
                cursor.execute("INSERT INTO " + self.GLOBAL_CONFIG_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (config.usageTreeDepth, config.statusMaxAgeDays, config.usageMaxAgeDays, config.tempMaxAgeHours, config.criticalUsagePercent, config.criticalTemp, config.enableNotify, config.ntfyWebhook, config.discordWebhook, config.slackWebhook, config.themeName, config.purgeAfterDays))
            connection.commit()

    def readGlobalConfig(self) -> schema.GlobalConfig:
        config = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.GLOBAL_CONFIG_TABLE + "(usageTreeDepth INTEGER, statusMaxAgeDays INTEGER, usageMaxAgeDays INTEGER, tempMaxAgeHours INTEGER, criticalUsagePercent INTEGER, criticalTemp INTEGER, enableNotify INTEGER, ntfyWebhook TEXT, discordWebhook TEXT, slackWebhook TEXT, themeName TEXT, purgeAfterDays INTEGER)")
                res = cursor.execute("SELECT * FROM " + self.GLOBAL_CONFIG_TABLE)
                for row in res:
                    config = schema.GlobalConfig(*row)
        return config
    



    # SMART Info



    def initializeSmartTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.SMART_TABLE + "(devGuid TEXT PRIMARY KEY, modelName TEXT, serialNumber TEXT, type TEXT, capacity REAL, wwn TEXT, eui TEXT, inSmartDb INTEGER, smartSupport INTEGER, smartOK INTEGER, powerOnHours INTEGER, powerCycles INTEGER, dataRead REAL, dataWritten REAL)")
            connection.commit()

    def writeSmartStatus(self, smartEntries: List[schema.SmartInfo]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for dev in smartEntries:
                    cursor.execute("DELETE FROM " + self.SMART_TABLE + " WHERE devGuid = ?", (dev.devGuid,))
                    cursor.execute("INSERT INTO " + self.SMART_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (dev.devGuid, dev.model, dev.serial, dev.type, dev.capacity, dev.wwn, dev.eui, dev.inSmartDb, dev.smartSupport, dev.smartOK, dev.powerOnHours, dev.powerCycles, dev.dataRead, dev.dataWritten))
            connection.commit()

    def readSmartStatus(self) -> List[schema.SmartInfo]:
        info = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.SMART_TABLE)
                for row in res.fetchall():
                    info.append(schema.SmartInfo(*row))
        return info
    
    def readPoolFullDevInfo(self, poolId: str) -> List[schema.FullDevInfo]:
        info = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT zDev.guid, zDev.path, zVDev.guid, zVDev.name, sDev.modelName, sDev.serialNumber, sDev.capacity, sDev.type, sDev.wwn, sDev.eui, sDev.inSmartDb, sDev.smartSupport, sDev.smartOK, sDev.powerOnHours, sDev.powerCycles, sDev.dataRead, sDev.dataWritten " + \
                                     "FROM " + self.PHYSICAL_DEV_TABLE + " zDev " + \
                                     "JOIN " + self.VIRTUAL_DEV_TABLE + " zVDev ON zDev.vdevGuid = zVDev.guid " + \
                                     "JOIN " + self.SMART_TABLE + " sDev ON zDev.guid = sDev.devGuid " + \
                                     "WHERE zDev.poolGuid = ?", (poolId,))
                for row in res.fetchall():
                    info.append(schema.FullDevInfo(*row))
        return info
    
    def readFullDevInfo(self, deviceId: str) -> schema.FullDevInfo:
        info = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                row = cursor.execute("SELECT zDev.guid, zDev.path, zVDev.guid, zVDev.name, sDev.modelName, sDev.serialNumber, sDev.capacity, sDev.type, sDev.wwn, sDev.eui, sDev.inSmartDb, sDev.smartSupport, sDev.smartOK, sDev.powerOnHours, sDev.powerCycles, sDev.dataRead, sDev.dataWritten " + \
                                     "FROM " + self.PHYSICAL_DEV_TABLE + " zDev " + \
                                     "JOIN " + self.VIRTUAL_DEV_TABLE + " zVDev ON zDev.vdevGuid = zVDev.guid " + \
                                     "JOIN " + self.SMART_TABLE + " sDev ON zDev.guid = sDev.devGuid " + \
                                     "WHERE zDev.guid = ?", (deviceId,)).fetchone()
                if row:
                    info = schema.FullDevInfo(*row)
        return info
    
    def deleteDeviceSmart(self, deviceId: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.SMART_TABLE + " WHERE devGuid = ?", (deviceId,))
            connection.commit()





    # Drive Temps

    def initializeTempsTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.DRIVE_TEMP_TABLE + "(devGuid TEXT, temp REAL, timestamp REAL)")
            connection.commit()

    def writeTempEvents(self, driveTemps: List[schema.DriveTempEvent]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for temp in driveTemps:
                    cursor.execute("INSERT INTO " + self.DRIVE_TEMP_TABLE + " VALUES (?, ?, ?)", (temp.devGuid, temp.temp, temp.timestamp))
            connection.commit()

    def readTempHistory(self, deviceId: str):
        temps: List[schema.DriveTempEvent] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.DRIVE_TEMP_TABLE + " WHERE devGuid = ?", (deviceId,))
                for row in res:
                    temps.append(schema.DriveTempEvent(*row))
        temps.sort(key = lambda event : event.timestamp)
        return temps

    def cleanStaleTempHistory(self, minTimestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.DRIVE_TEMP_TABLE + " WHERE timestamp < ?", (minTimestamp,))
            connection.commit()

    def deleteDeviceTemps(self, deviceId: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.DRIVE_TEMP_TABLE + " WHERE devGuid = ?", (deviceId,))
            connection.commit()

    


    # Host Endpoints

    def initializeHostEndpointTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.HOST_ENDPOINT_TABLE + "(hostId TEXT PRIMARY KEY, endpoint TEXT, port TEXT, lastUpdate REAL, heartbeat INTEGER)")
            connection.commit()

    def writeHostEndpoint(self, host: schema.Host):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.HOST_ENDPOINT_TABLE + " WHERE hostId = ?", (host.hostId,))
                cursor.execute("INSERT INTO " + self.HOST_ENDPOINT_TABLE + " VALUES (?, ?, ?, ?, ?)", (host.hostId, host.endpoint, host.port, host.lastUpdate, host.serverHeartbeat))
            connection.commit()

    def readEndpointHost(self, endpoint: str) -> schema.Host:
        host = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.HOST_ENDPOINT_TABLE + " WHERE endpoint = ?", (endpoint,)).fetchone()
                if res:
                    host = schema.Host(*res)
        return host
    
    def readHost(self, hostId: str) -> str:
        host = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.HOST_ENDPOINT_TABLE + " WHERE hostId = ?", (hostId,)).fetchone()
                if res:
                    host = schema.Host(*res)
        return host
    
    def readOtherHosts(self, hostId: str) -> List[schema.Host]:
        hosts = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.HOST_ENDPOINT_TABLE + " WHERE hostId != ?", (hostId,)).fetchall()
                for row in res:
                    hosts.append(schema.Host(*row))
        return hosts
    
    def deleteHosts(self, hostIds: List[str]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for hostId in hostIds:
                    cursor.execute("DELETE FROM " + self.HOST_ENDPOINT_TABLE + " WHERE hostId = ?", (hostId,))
            connection.commit()
    




    # Datasets

    def initializeDatasetTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.DATASETS_TABLE + "(guid TEXT PRIMARY KEY, name TEXT, poolId TEXT, parentId TEXT, mount TEXT, creationTime REAL)")
            connection.commit()

    def writeDatasets(self, datasets: List[schema.Dataset]):
        poolIds = set([dset.poolId for dset in datasets])
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for id in poolIds:
                    cursor.execute("DELETE FROM " + self.DATASETS_TABLE + " WHERE poolId = ?", (id,))
                for dset in datasets:
                    cursor.execute("INSERT INTO " + self.DATASETS_TABLE + " VALUES (?, ?, ?, ?, ?, ?)", (dset.guid, dset.name, dset.poolId, dset.parentId, dset.mount, dset.creationTime))
            connection.commit()

    def getDatasetById(self, datasetGuid: str) -> schema.Dataset:
        dset = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.DATASETS_TABLE + " WHERE guid = ?", (datasetGuid,))
                if res:
                    dset = schema.Dataset(*res)
        return dset
    
    def getPoolDatasets(self, poolGuid: str) -> List[schema.Dataset]:
        dsets = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.DATASETS_TABLE + " WHERE poolId = ?", (poolGuid,))
                for row in res:
                    dsets.append(schema.Dataset(*row))
        return dsets

    def deletePoolDatasets(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.DATASETS_TABLE + " WHERE poolId = ?", (poolGuid,))
            connection.commit()




    # Volumes

    def initializeVolumesTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.VOLUMES_TABLE + "(guid TEXT PRIMARY KEY, name TEXT, poolId TEXT, parentId TEXT, size REAL, creationTime REAL)")
            connection.commit()

    def writeVolumes(self, volumes: List[schema.Volume]):
        poolIds = set([vol.poolId for vol in volumes])
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for id in poolIds:
                    cursor.execute("DELETE FROM " + self.VOLUMES_TABLE + " WHERE poolId = ?", (id,))
                for vol in volumes:
                    cursor.execute("INSERT INTO " + self.VOLUMES_TABLE + " VALUES (?, ?, ?, ?, ?, ?)", (vol.guid, vol.name, vol.poolId, vol.parentId, vol.size, vol.creationTime))
            connection.commit()

    def getVolumeById(self, volumeGuid: str) -> schema.Volume:
        vol = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.VOLUMES_TABLE + " WHERE guid = ?", (volumeGuid,))
                if res:
                    vol = schema.Volume(*res)
        return vol
    
    def getPoolVolumes(self, poolGuid: str) -> List[schema.Volume]:
        vols = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.VOLUMES_TABLE + " WHERE poolId = ?", (poolGuid,))
                for row in res:
                    vols.append(schema.Volume(*row))
        return vols

    def deletePoolVolumes(self, poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.VOLUMES_TABLE + " WHERE poolId = ?", (poolGuid,))
            connection.commit()


    # Users
    
    def initializeUsersTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.USERS_TABLE + "(uuid TEXT PRIMARY KEY, name TEXT UNIQUE, passHash TEXT, permLevel INT)")
            connection.commit()

    def writeUser(self, user: schema.User) -> bool:
        try:
            with closing(sqlite3.connect(self.dbPath)) as connection:
                with closing(connection.cursor()) as cursor:
                    cursor = connection.cursor()
                    cursor.execute("INSERT INTO " + self.USERS_TABLE + " VALUES (%s, %s, %s, %s)", (user.uuid, user.name, user.passHash, user.permissionLevel))
                connection.commit()
        except sqlite3.IntegrityError as e:
            # Likely duplicate user. May need more checking?
            return False
        return True

    def readUserByName(self, username: str) -> schema.User:
        user = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.USERS_TABLE + " WHERE name = ?", (username,)).fetchone()
                if res:
                    user = schema.User(*res)
        return user

    def readUserById(self, id: str) -> schema.User:
        user = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.USERS_TABLE + " WHERE uuid = ?", (id,)).fetchone()
                if res:
                    user = schema.User(*res)
        return user
    
    def readUserCount(self) -> int:
        count = 0
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                count = cursor.execute("SELECT COUNT(*) FROM table_name").fetchone()[0]
        return count