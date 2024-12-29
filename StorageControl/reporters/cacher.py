from datetime import datetime


class AgeCacher:
    data = {}
    maxAge: float
    timestamp: float = 0

    fetchFunc = lambda : {}
    
    def __init__(self, maxAge: float, fetchFunction):
        self.maxAge = maxAge
        self.fetchFunc = fetchFunction
    
    def get(self):
        curTimestamp = datetime.now().timestamp()
        if curTimestamp - self.timestamp > self.maxAge:
            data = self.fetchFunc()
            self.timestamp = curTimestamp
            return data
        return data
    
    def forceGet(self):
        data = self.fetchFunc()
        self.timestamp = datetime.now().timestamp()
        return data
    
    def invalidate(self):
        self.timestamp = 0