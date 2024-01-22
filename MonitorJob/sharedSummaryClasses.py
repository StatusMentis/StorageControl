from dataclasses import dataclass
from typing import List

DATA_UNITS = {
    "B": 1,
    "K": 1000,
    "M": 1000000,
    "G": 1000000000,
    "T": 1000000000000
}

@dataclass
class SnapshotInfo(object):
    pool: str
    name: str
    creationTime: str
    used: int
    usedStr: str
    refer: int
    referStr: str

@dataclass 
class DeviceStatusInfo(object):
    name: str
    state: str
    readErrors: int
    writeErrors: int
    checksumErrors: int

    def __init__(self, name: str, state: str, readErrors: int, writeErrors: int, checksumErrors: int):
        self.name = name
        self.state = state
        self.readErrors = readErrors
        self.writeErrors = writeErrors
        self.checksumErrors = checksumErrors

@dataclass
class VDevStatusInfo(object):
    name: str
    state: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    devs: List[DeviceStatusInfo]

    def __init__(self, name: str, state: str, readErrors: int, writeErrors: int, checksumErrors: int, devs: List[DeviceStatusInfo]):
        self.name = name
        self.state = state
        self.readErrors = readErrors
        self.writeErrors = writeErrors
        self.checksumErrors = checksumErrors
        self.devs = devs

@dataclass
class DirectoryTreeNode(object):
    name: str
    timeMod: str
    depth: int
    usage: int
    sizeStr: str
    children: List['DirectoryTreeNode']

    def addNode(self, node: 'DirectoryTreeNode'):
        if not node.name.startswith(self.name):
            print("Failed to add node " + node.name + " to node " + self.name + " due to not being the correct parent")

        if node.name[len(self.name):].count('/') > 1:
            addedToChild = False
            for child in self.children:
                if node.name.startswith(child.name):
                    child.addNode(node)
                    addedToChild = True
            if not addedToChild:
                print("Failed to add node " + node.name + " to node " + self.name + " due to no appropriate children")
        else:
            self.children.append(node)

    def getNodesAtDepth(self, targetDepth: int) -> List['DirectoryTreeNode']:
        if self.depth == targetDepth or len(self.children) == 0:
            return [self]
        nodesAtDepth = []
        for child in self.children:
            nodesAtDepth += child.getNodesAtDepth(targetDepth)
        return nodesAtDepth

@dataclass
class PoolSummary(object):
    name: str
    state: str
    used: int
    avail: int
    refer: int
    mount: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    vdevsStatus: List[VDevStatusInfo]
    snapshots: List[SnapshotInfo]
    dirTree: DirectoryTreeNode

    def __init__(self, name: str, state: str, used: int, avail: int, refer: int, mount: str, readErrors: int,
                 writeErrors: int, checksumErrors: int, vdevs: List[DeviceStatusInfo],
                 snapshots: List[SnapshotInfo], dirTree: DirectoryTreeNode):
        self.name = name
        self.state = state
        self.vdevsStatus = vdevs
        self.used = used
        self.avail = avail
        self.refer = refer
        self.mount = mount
        self.readErrors = readErrors
        self.writeErrors = writeErrors
        self.checksumErrors = checksumErrors
        self.snapshots = snapshots
        self.dirTree = dirTree