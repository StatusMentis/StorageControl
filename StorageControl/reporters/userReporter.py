
import logging
from typing import Dict, List

from dbManager import schema
from dbManager.DBManager import DBManager
from reporters.cacher import AgeCacher

class UserReporter:

    userNameCache: Dict[str, AgeCacher] = {}
    userIdCache: Dict[str, AgeCacher] = {}

    def __init__(self, dbManager: DBManager, maxCacheAge: float):
        self.dbm = dbManager
        self.maxCacheAge = maxCacheAge
        
    def getUserByName(self, name: str) -> schema.User:
        user: schema.User = self.userNameCache.setdefault(name, AgeCacher(self.maxCacheAge, lambda : self.dbm.readUserByName(name))).get()
        return user
    
    def getUserById(self, id: str) -> schema.User:
        user: schema.User = self.userIdCache.setdefault(id, AgeCacher(self.maxCacheAge, lambda : self.dbm.readUserById(id))).get()
        return user
    
    def getUserCount(self) -> int:
        return self.dbm.readUserCount()
    
    def invalidateCache(self):
        for cache in self.userIdCache.values():
            cache.invalidate()
        for cache in self.userNameCache.values():
            cache.invalidate()