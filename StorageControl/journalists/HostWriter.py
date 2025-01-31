from datetime import datetime
from typing import List
import requests
from dbManager import schema
from dbManager.DBManager import DBManager


class HostWriter:

    def __init__(self, dbManager: DBManager):
        self.dbm = dbManager

    def getHeartbeat(endpoint: str, myPort: str) -> bool:
        url = "http://" + endpoint + ":" + myPort + "/Heartbeat"
        try:
            res = requests.request(method='GET', url=url, timeout=10)
            return res.status_code == 204
        except Exception:
            return False
    
    def journal(self, hostId: str, endpoint: str, port: int):
        heartbeat = HostWriter.getHeartbeat(endpoint, str(port))
        timestamp = datetime.now().timestamp()
        myHost = schema.Host(hostId, endpoint, str(port), timestamp, 1 if heartbeat else 0)
        self.dbm.writeHostEndpoint(myHost)

    def purgeHost(self, hostId: str):
        self.dbm.deleteHosts([hostId])
        self.dbm.deleteHostPools(hostId)

    def purgeHostPools(self, hostPoolIds: List[str]):
        for pool in hostPoolIds:
            self.dbm.deletePoolDatasets(pool)
            self.dbm.deletePoolVolumes(pool)
            self.dbm.deletePoolSnapshots(pool)
            self.dbm.deletePoolClones(pool)
            self.dbm.deletePoolDevices(pool)
            self.dbm.deletePoolDirectories(pool)
            self.dbm.deletePoolUsages(pool)
            self.dbm.deletePoolBackupHosts(pool)
            self.dbm.deletePoolBackupProcesses(pool)
            self.dbm.deletePoolStatuses(pool)

    def purgeHostDevices(self, hostDeviceIds: List[str]):
        for device in hostDeviceIds:
            self.dbm.deleteDeviceLifetimeErrors(device)
            self.dbm.deleteDeviceSmart(device)
            self.dbm.deleteDeviceTemps(device)