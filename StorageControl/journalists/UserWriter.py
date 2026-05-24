from dbManager import schema
from dbManager.DBManager import DBManager


class UserWriter:

    def __init__(self, dbManager: DBManager):
        self.dbm = dbManager

    def writeNewUser(self, user: schema.User) -> bool:
        return self.dbm.writeUser(user)