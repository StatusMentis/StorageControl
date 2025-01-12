from dbManager import schema
from dbManager.DBManager import DBManager


class ConfigWriter:

    def __init__(self, dbManager: DBManager):
        self.dbm = dbManager

    def writeGlobalConfig(self, config: schema.GlobalConfig):
        self.dbm.writeGlobalConfig(config)