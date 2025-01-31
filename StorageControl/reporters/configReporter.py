

from dbManager import schema
from dbManager.DBManager import DBManager
from reporters.cacher import AgeCacher


class ConfigReporter:

    configCache: AgeCacher

    def __init__(self, dbManager: DBManager, maxCacheAge: float):
        self.dbm = dbManager
        self.maxCacheAge = maxCacheAge
        self.configCache = AgeCacher(maxCacheAge, lambda : self.dbm.readGlobalConfig())

    def getGlobalConfig(self) -> schema.GlobalConfig:
        config = self.configCache.get()
        if config == None:
            return self.getDefaultGlobalConfig()
        return config
    
    def getDefaultGlobalConfig(self) -> schema.GlobalConfig:
        return schema.GlobalConfig(3, 30, 90, 48, 80, 40, 1, "", "", "", "light", 14)
    
    def invalidate(self):
        self.configCache.invalidate()

    