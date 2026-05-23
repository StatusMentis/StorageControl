from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

import uuid

from dbManager import schema
from dbManager.DBManager import DBManager

from reporters.userReporter import UserReporter
from journalists.UserWriter import UserWriter

class User(UserMixin):

    def __init__(self, uuid: str, name: str, passHash: str, permLevel: int):
        self.name = name
        self.password_hash = passHash
        self.id = uuid
        self.permission_level = permLevel

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    
class UserManager:

    def __init__(self, dbm: DBManager, maxCacheAge: float):
        self.dbm = dbm
        self.user_reporter = UserReporter(dbm, maxCacheAge)
        self.user_writer = UserWriter(dbm)

    def getUserByName(self, name: str) -> User:
        userEntry: schema.User = self.user_reporter.getUserByName(name)
        if userEntry is None:
            return None
        return User(userEntry.uuid, userEntry.name, userEntry.passHash, userEntry.permissionLevel)
    
    def getUserById(self, id: str) -> User:
        userEntry: schema.User = self.user_reporter.getUserById(id)
        if userEntry is None:
            return None
        return User(userEntry.uuid, userEntry.name, userEntry.passHash, userEntry.permissionLevel)

    def createUser(self, name: str, password: str, permLevel: int) -> User:
        user_uuid: str = str(uuid.uuid4())
        passHash: str = generate_password_hash(password)
        userEntry = schema.User(user_uuid, name, passHash, permLevel)
        success: bool = self.user_writer.writeNewUser(userEntry)
        if not success:
            return None
        return User(user_uuid, name, passHash, permLevel)
    
    def getUserCount(self) -> int:
        return self.user_reporter.getUserCount()
    
    def invalidateCache(self):
        self.user_reporter.invalidateCache()

    