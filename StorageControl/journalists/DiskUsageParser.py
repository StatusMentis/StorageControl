from datetime import datetime
import os
from pathlib import Path
import subprocess
from typing import List
from journalists.Util import DATA_UNITS

from dbManager.DBManager import DBManager
import dbManager.schema as schema
from sysInterface import SysInterface

class PoolDuParser:
    EXPECTED_COLUMNS = {
        "SIZE": 0,
        "DATE_MODIFIED": 1,
        "TIME_MODIFIED": 2,
        "NAME": 3,
    }

    directoryEntries: List[schema.DirectoryTreeNode] = []

    def __init__(self, mountpoint: str, maxDepth: int, poolId: str):
        self.dir = mountpoint
        self.maxDepth = maxDepth
        self.poolId = poolId

    def parse(self, lines: List[str]):
        self.directoryEntries = []

        for line in lines:
            entry = line.strip().split()
            if len(entry) == 0:
                continue

            # Must handle directory names with spaces unfortunately
            absolutePath = " ".join(entry[self.EXPECTED_COLUMNS["NAME"]:])
            depth = absolutePath.count('/') - self.dir.count('/')
            name = absolutePath[len(self.dir):]
            sizeStr = entry[self.EXPECTED_COLUMNS["SIZE"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])

            timeModStr = entry[self.EXPECTED_COLUMNS["DATE_MODIFIED"]] + " " + entry[self.EXPECTED_COLUMNS["TIME_MODIFIED"]]
            timeMod = datetime.strptime(timeModStr, "%Y-%m-%d %H:%M").timestamp()

            path = Path(absolutePath)
            children = 0
            if path.is_dir():
                children = len(os.listdir(absolutePath))

            self.directoryEntries.append(schema.DirectoryTreeNode(self.poolId, name, timeMod, depth, size, children, 1 if path.is_file() else 0))

    def journal(self, dbManager: DBManager):
        zpoolProc = subprocess.Popen([SysInterface.getCommandLoc("du"), "-ahx", "--max-depth=" + str(self.maxDepth), "--time", self.dir], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        outputLines = zpoolProc.communicate()[0].decode().split('\n')
        self.parse(outputLines)
        dbManager.writeDirTable(self.directoryEntries, self.poolId)
