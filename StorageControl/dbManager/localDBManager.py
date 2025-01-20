from contextlib import closing
import logging
import sqlite3
from typing import Dict, List, Tuple

from dbManager.DBManager import DBManager
import dbManager.schema as schema


class LocalDBManager(DBManager):
    POOL_TABLE: str = "Pools"
    SNAP_TABLE: str = "Snapshots"
    CLONE_TABLE: str = "Clones"
    STATUS_TABLE: str = "StatusHistory"
    USAGE_TABLE: str = "UsageHistory"
    BACKUP_HOST_TABLE: str = "BackupHosts"
    BACKUP_PROC_TABLE: str = "BackupProcesses"
    GLOBAL_CONFIG_TABLE: str = "GlobalConfig"
    LIFETIME_ERROR_TABLE: str = "LifetimeErrors"

    dbPath: str

    def __init__(self, dbPath):
        self.dbPath = dbPath
        self.initializeStatusHistory()
        self.initializePools()
        self.initializeUsageTable()
        self.initializeSnapshotTable()
        self.initializeCloneTable()
        self.initializeBackupHostTable()
        self.initializeBackupProcessTable()
        self.initializeLifetimeErrorTable()


    
    # Pools Table

    def initializePools(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.POOL_TABLE + "(poolGuid TEXT, poolName TEXT, mountPoint TEXT, creationTime REAL, hostid TEXT)")
            connection.commit()

    def writePoolInfo(self, pools: List[schema.ZFSPool], hostid: str):
        # Probably migrate other pool-separated tables into similar DELETE FROM / INSERT INTO method keyed on pool guid instead of hostid
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.POOL_TABLE + " WHERE hostid = ?", (hostid,))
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
    


    # Virtual and Physical Device Tables Per-Pool
    
    def writeDeviceTables(self, vdevs: List[schema.ZFSVirtualDevice], devs: List[schema.ZFSPhysicalDevice], poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DROP TABLE if EXISTS VirtualDevices" + poolGuid)
                cursor.execute("DROP TABLE if EXISTS PhysicalDevices" + poolGuid)
                cursor.execute("CREATE TABLE VirtualDevices" + poolGuid + "(guid TEXT, name TEXT, type TEXT, ashift INTEGER, isLog INTERGER, poolGuid TEXT)")
                cursor.execute("CREATE TABLE PhysicalDevices" + poolGuid + "(guid TEXT, name TEXT, devName TEXT, vdevGuid TEXT, poolGuid TEXT)")
                for vdev in vdevs:
                    cursor.execute("INSERT INTO VirtualDevices" + poolGuid + " VALUES (?, ?, ?, ?, ?, ?)", (vdev.guid, vdev.name, vdev.type, vdev.ashift, vdev.isLog, vdev.poolGuid))
                for dev in devs:
                    cursor.execute("INSERT INTO PhysicalDevices" + poolGuid + " VALUES (?, ?, ?, ?, ?)", (dev.guid, dev.name, dev.devName, dev.vdevGuid, dev.poolGuid))
            connection.commit()

    def readDeviceTables(self, poolGuid: str) -> Tuple[List[schema.ZFSVirtualDevice], List[schema.ZFSPhysicalDevice]]:
        vdevs: List[schema.ZFSVirtualDevice] = []
        devs: List[schema.ZFSPhysicalDevice] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM VirtualDevices" + poolGuid)
                for row in res:
                    vdevs.append(schema.ZFSVirtualDevice(*row))
                res = cursor.execute("SELECT * FROM PhysicalDevices" + poolGuid)
                for row in res:
                    devs.append(schema.ZFSPhysicalDevice(*row))
        return vdevs, devs
    


    # Snapshot Table

    def initializeSnapshotTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.SNAP_TABLE + "(guid TEXT, name TEXT, poolGuid TEXT, origin TEXT, creationTime REAL, refer REAL, used REAL)")
            connection.commit()
    
    def writeSnapshotTable(self, snaps: List[schema.ZpoolSnapshot], poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.SNAP_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for snap in snaps:
                    cursor.execute("INSERT INTO " + self.SNAP_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?)", (snap.guid, snap.name, snap.poolGuid, snap.origin, snap.creationTime, snap.refer, snap.used))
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

    # Clone Table

    def initializeCloneTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.CLONE_TABLE + "(guid TEXT, name TEXT, poolGuid TEXT, origin TEXT, mount TEXT, creationTime REAL, refer REAL, used REAL)")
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
    


    # Usage Table

    def initializeUsageTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.USAGE_TABLE + "(poolGuid TEXT, size REAL, used REAL, avail REAL, refer REAL, timestamp REAL)")
            connection.commit()

    def writeUsageEvents(self, usages: List[schema.ZpoolUsageEvent]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for usage in usages:
                    cursor.execute("INSERT INTO " + self.USAGE_TABLE + " VALUES (?, ?, ?, ?, ?, ?)", (usage.poolGuid, usage.size, usage.used, usage.avail, usage.refer, usage.timestamp))
            connection.commit()

    def readUsageEvents(self, poolGuid: str) -> List[schema.ZpoolUsageEvent]:
        history: List[schema.ZpoolUsageEvent] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.USAGE_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res.fetchall():
                    history.append(schema.ZpoolUsageEvent(*row))
        return history

    def cleanUsageTable(self, minTimestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.USAGE_TABLE + " WHERE timestamp < ?", (minTimestamp,))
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
        return history

    def cleanStaleStatusHistory(self, minTimestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DELETE FROM " + self.STATUS_TABLE + " WHERE time < ?", (minTimestamp,))
            connection.commit()



    # Lifetime Error Table

    def initializeLifetimeErrorTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.LIFETIME_ERROR_TABLE + "(deviceGuid TEXT primary key, lifetimeErrors INTEGER)")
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



    # Backup Host Table

    def initializeBackupHostTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.BACKUP_HOST_TABLE + "(hostUuid TEXT, poolGuid TEXT, hostType TEXT, location TEXT, lastAccess REAL, lastSnapGuid TEXT, destUser TEXT, destPool TEXT, fileFormat TEXT, available INTEGER, statusMsg TEXT)")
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


    # Backup Process Table

    def initializeBackupProcessTable(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.BACKUP_PROC_TABLE + "(processUuid TEXT, hostUuid TEXT, poolGuid TEXT, localPID TEXT, fromSnapId TEXT, toSnapId TEXT, size REAL, percentComplete REAL, startTime REAL, lastUpdated REAL, status INTEGER, statusMsg TEXT)")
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
    


    # Global Config


    def writeGlobalConfig(self, config: schema.GlobalConfig):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DROP TABLE if EXISTS " + self.GLOBAL_CONFIG_TABLE)
                cursor.execute("CREATE TABLE " + self.GLOBAL_CONFIG_TABLE + "(usageTreeDepth INTEGER, statusMaxAgeDays INTEGER, usageMaxAgeDays INTEGER, criticalUsagePercent INTEGER, enableNotify INTEGER, ntfyWebhook TEXT, discordWebhook TEXT, slackWebhook TEXT, themeName TEXT)")
                cursor.execute("INSERT INTO " + self.GLOBAL_CONFIG_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (config.usageTreeDepth, config.statusMaxAgeDays, config.usageMaxAgeDays, config.criticalUsagePercent, config.enableNotify, config.ntfyWebhook, config.discordWebhook, config.slackWebhook, config.themeName))
            connection.commit()

    def readGlobalConfig(self) -> schema.GlobalConfig:
        config = None
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.GLOBAL_CONFIG_TABLE + "(usageTreeDepth INTEGER, statusMaxAgeDays INTEGER, usageMaxAgeDays INTEGER, criticalUsagePercent INTEGER, enableNotify INTEGER, ntfyWebhook TEXT, discordWebhook TEXT, slackWebhook TEXT, themeName TEXT)")
                res = cursor.execute("SELECT * FROM " + self.GLOBAL_CONFIG_TABLE)
                for row in res:
                    config = schema.GlobalConfig(*row)
        return config