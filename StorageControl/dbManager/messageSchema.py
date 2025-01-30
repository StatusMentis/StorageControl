from typing import Dict


StorageStatusCodes: Dict[str, int] = {
    "OK": 0,
    "CORRECTABLE_ERRORS": 1001,
    "CRITICAL_DISK_USAGE": 1002,
    "DEVICE_FAILURE": 2001,
    "POOL_FAILURE": 2002,
    "SMART_FAILURE": 2003,
    "CRITICAL_TEMP": 2004,
    "UPDATE_FAILURE": 2005,
}
    

class StorageStatusMessage:
    code: int
    message: str
    poolId: str

    def __init__(self, pool: str, code: int, msg: str):
        self.poolName = pool
        self.code = code
        self.message = msg

