from typing import Dict, List
from configManager import ConfigManager
from dbManager import schema
from dbManager.DBManager import DBManager
from reporters.cacher import AgeCacher


class EndpointReporter:
    dbm: DBManager
    maxCacheAge: float

    ownHostId: str = None
    hostCache: Dict[str, AgeCacher] = {}

    def __init__(self, dbManager: DBManager, maxCacheAge: float):
        self.dbm = dbManager
        self.maxCacheAge = maxCacheAge


    def getMyHostId(self) -> str:
        # Refactor into permanent cacher
        if self.ownHostId != None:
            return self.ownHostId
        endpoint = ConfigManager.getExternalIP()
        host = self.dbm.readEndpointHost(endpoint)
        if host != None:
            self.ownHostId = host.hostId
        return host.hostId
    
    def getHostUrl(self, hostId: str) -> str:
        host: schema.Host = self.hostCache.setdefault(hostId, AgeCacher(self.maxCacheAge, lambda : self.dbm.readHost(hostId))).get()
        if host == None:
            return None
        return 'http://' + host.endpoint + ":" + host.port
    
    def getOtherHosts(self, hostId: str) -> List[schema.Host]:
        # TODO: Cache here and interact with the more specific form of getHost(hostId)
        return self.dbm.readOtherHosts(hostId)
    
    def getHostPools(self, hostId: str) -> List[schema.ZFSPool]:
        return self.dbm.readHostPools(hostId)