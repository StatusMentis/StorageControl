from pathlib import Path
import subprocess
import os
from typing import List
from sharedSummaryClasses import DirectoryTreeNode, DATA_UNITS
from sysInterface import SysInterface

class PoolDuParser:
    EXPECTED_COLUMNS = {
        "SIZE": 0,
        "DATE_MODIFIED": 1,
        "TIME_MODIFIED": 2,
        "NAME": 3,
    }

    def __init__(self, mountpoint: str, maxDepth: int, workspace: str, poolName: str):
        self.dir = mountpoint
        self.maxDepth = maxDepth
        self.duFile = os.path.join(workspace, "du-" + poolName + ".txt")

    def generate(self):
        with open(self.duFile, 'w') as f:
            f.writelines(subprocess.run([SysInterface.getCommandLoc('du'), "-hx", "--max-depth=" + str(self.maxDepth), "--time", self.dir],
                    stdout=subprocess.PIPE).stdout.decode('utf-8'))
            
    def duFileExists(self):
        return Path(self.duFile).is_file()

    def parse(self) -> DirectoryTreeNode:
        duLines: List[str] = []
        with open(self.duFile, 'r') as f:
            duLines = f.readlines()

        directories: List[DirectoryTreeNode] = []
        for line in duLines:
            entry = line.strip().split()
            if len(entry) == 0:
                continue
            # Must handle directory names with spaces unfortunately
            name = " ".join(entry[self.EXPECTED_COLUMNS["NAME"]:])
            depth = name.count('/') - self.dir.count('/')
            name = name[len(self.dir):]
            sizeStr = entry[self.EXPECTED_COLUMNS["SIZE"]]
            size = int(sizeStr) if sizeStr[-1].isdigit() else int(float(sizeStr[:-1]) * DATA_UNITS[sizeStr[-1]])
            timeMod = entry[self.EXPECTED_COLUMNS["DATE_MODIFIED"]] + ", " + entry[self.EXPECTED_COLUMNS["TIME_MODIFIED"]]
            directories.append(DirectoryTreeNode(name, timeMod, depth, size, sizeStr, []))
        directories.sort(key=lambda node : node.depth)

        rootNode = directories[0]
        for node in directories[1:]:
            rootNode.addNode(node)
        return rootNode
