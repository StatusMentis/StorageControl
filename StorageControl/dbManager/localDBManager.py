from contextlib import closing
import sqlite3
from typing import List, Tuple

from dbManager.DBManager import DBManager
import dbManager.schema as schema


class LocalDBManager(DBManager):
    POOL_TABLE: str = "Pools"
    STATUS_TABLE: str = "StatusHistory"
    USAGE_TABLE: str = "UsageHistory"

    dbPath: str

    def __init__(self, dbPath):
        self.dbPath = dbPath
        self.initializeStatusHistory()
        self.initializePools()
        self.initializeUsageTable()


    
    # Pools Table

    def initializePools(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.POOL_TABLE + "(poolGuid TEXT, poolName TEXT, mountPoint TEXT, creationTime REAL, endpoint TEXT)")
            connection.commit()

    def writePoolInfo(self, pools: List[schema.ZFSPool]):
        # May want to delete old pools using the same endpoint that aren't present in current endpoint update

        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for pool in pools:
                    cursor.execute("INSERT INTO " + self.POOL_TABLE + " VALUES (?, ?, ?, ?, ?)", (pool.guid, pool.name, pool.mountpoint, pool.creationTime, pool.endpoint))
            connection.commit()

    def readPoolInfo(self) -> List[schema.ZFSPool]:
        pools: List[schema.ZFSPool] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM " + self.POOL_TABLE)
                for row in res.fetchall():
                    pools.append(schema.ZFSPool(*row))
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
    


    # Snapshot Table Per-Pool
    
    def writeSnapshotTable(self, snaps: List[schema.ZpoolSnapshot], poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DROP TABLE if EXISTS Snapshots" + poolGuid)
                cursor.execute("CREATE TABLE Snapshots" + poolGuid + "(guid TEXT, name TEXT, poolGuid TEXT, origin TEXT, creationTime REAL, refer REAL, used REAL)")
                for snap in snaps:
                    cursor.execute("INSERT INTO Snapshots" + poolGuid + " VALUES (?, ?, ?, ?, ?, ?, ?)", (snap.guid, snap.name, snap.poolGuid, snap.origin, snap.creationTime, snap.refer, snap.used))
            connection.commit()

    def readSnapshotTable(self, poolGuid: str) -> List[schema.ZpoolSnapshot]:
        snaps: List[schema.ZpoolSnapshot] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM Snapshots" + poolGuid)
                for row in res:
                    snaps.append(schema.ZpoolSnapshot(*row))
        return snaps
    


    # Clone Table Per-Pool

    def writeCloneTable(self, clones: List[schema.ZpoolClone], poolGuid: str):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("DROP TABLE if EXISTS Clones" + poolGuid)
                cursor.execute("CREATE TABLE Clones" + poolGuid + "(guid TEXT, name TEXT, poolGuid TEXT, origin TEXT, mount TEXT, creationTime REAL, refer REAL, used REAL)")
                for clone in clones:
                    cursor.execute("INSERT INTO Clones" + poolGuid + " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (clone.guid, clone.name, clone.poolGuid, clone.origin, clone.mount, clone.creationTime, clone.refer, clone.used))
            connection.commit()

    def readCloneTable(self, poolGuid: str) -> List[schema.ZpoolClone]:
        clones: List[schema.ZpoolClone] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                res = cursor.execute("SELECT * FROM Clones" + poolGuid)
                for row in res:
                    clones.append(schema.ZpoolClone(*row))
        return clones
    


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
                # Is this binding legal??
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

    def readUsageEvents(self, minTimestamp: float, poolGuid: str) -> List[schema.ZpoolUsageEvent]:
        # TODO: This should be scheduled as a separate task, rather than leeching response time
        self.cleanStaleStatusHistory(minTimestamp)

        history: List[schema.ZpoolUsageEvent] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                # Is this binding legal??
                res = cursor.execute("SELECT * FROM " + self.USAGE_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res.fetchall():
                    history.append(schema.ZpoolUsageEvent(*row))
        return history

    def cleanUsageTable(self, minTimestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                # Is this binding legal??
                cursor.execute("DELETE FROM " + self.USAGE_TABLE + " WHERE time < ?", (minTimestamp,))
            connection.commit()


    # Status Table

    def initializeStatusHistory(self):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                cursor.execute("CREATE TABLE if NOT EXISTS " + self.STATUS_TABLE + "(time REAL, poolGuid TEXT, device TEXT, " + 
                               "state TEXT, readErrors INTEGER, writeErrors INTEGER, checkErrors INTEGER)")
                connection.commit()

    def writeStatusEvents(self, history: List[schema.ZpoolStatusEvent]):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                for event in history:
                    cursor.execute("INSERT INTO " + self.STATUS_TABLE + " VALUES (?, ?, ?, ?, ?, ?, ?)", (event.timestamp,
                        event.poolGuid, event.device, event.state, event.readErrors, event.writeErrors, event.checksumErrors))
                connection.commit()

    def readStatusEvents(self, minTimestamp: float, poolGuid: str) -> List[schema.ZpoolStatusEvent]:
        # TODO: This should be scheduled as a separate task, rather than leeching response time
        self.cleanStaleStatusHistory(minTimestamp)

        history: List[schema.ZpoolStatusEvent] = []
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                # Is this binding legal??
                res = cursor.execute("SELECT * FROM " + self.STATUS_TABLE + " WHERE poolGuid = ?", (poolGuid,))
                for row in res.fetchall():
                    history.append(schema.ZpoolStatusEvent(*row))
        return history

    def cleanStaleStatusHistory(self, minTimestamp: float):
        with closing(sqlite3.connect(self.dbPath)) as connection:
            with closing(connection.cursor()) as cursor:
                # Is this binding legal??
                cursor.execute("DELETE FROM " + self.STATUS_TABLE + " WHERE time < ?", (minTimestamp,))
            connection.commit()