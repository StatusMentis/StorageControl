
import subprocess
from typing import List
from sharedSummaryClasses import DirectoryTreeNode, DATA_UNITS

class PoolDuParser:
    EXPECTED_COLUMNS = {
        "SIZE": 0,
        "DATE_MODIFIED": 1,
        "TIME_MODIFIED": 2,
        "NAME": 3,
    }

    def __init__(self, mountpoint: str, max_depth):
        self.dir = mountpoint
        self.max_depth = max_depth

    def genAndParse(self) -> DirectoryTreeNode:
        duOutput = subprocess.run(["du", "-hx", "--max-depth=" + str(self.max_depth), "--time", self.dir],
                                  stdout=subprocess.PIPE).stdout.decode('utf-8').split('\n')

        directories: List[DirectoryTreeNode] = []
        for line in duOutput:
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
