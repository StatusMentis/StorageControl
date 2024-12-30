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
            self.data = self.fetchFunc()
            self.timestamp = curTimestamp
            return self.data
        return self.data
    
    def forceGet(self):
        self.data = self.fetchFunc()
        self.timestamp = datetime.now().timestamp()
        return self.data
    
    def invalidate(self):
        self.timestamp = 0