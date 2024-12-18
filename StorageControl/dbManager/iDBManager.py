from abc import ABC, abstractmethod
from typing import List

from schema import ZpoolStatusEvent

class DBManager(ABC):

    @abstractmethod
    def initializeStatusHistory(self):
        pass

    @abstractmethod
    def writeStatusHistoryCommit(self, history: List[ZpoolStatusEvent]):
        pass

    @abstractmethod
    def readStatusHistory(self, minTimestamp: float) -> List[ZpoolStatusEvent]:
        pass

    @abstractmethod
    def cleanStaleStatusHistory(self, minTimestamp: float):
        pass