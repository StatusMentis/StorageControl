from dataclasses import dataclass

@dataclass
class ZpoolStatusEvent:
    poolGuid: str
    device: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    timestamp: float

@dataclass
class ZFSDevice:
    id: str
    name: str
    type: str
    parent: str
