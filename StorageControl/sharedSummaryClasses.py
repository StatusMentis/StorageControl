from dataclasses import dataclass
from typing import List
import logging

DATA_UNITS = {
    "B": 1,
    "K": 1000,
    "M": 1000000,
    "G": 1000000000,
    "T": 1000000000000,
    "P": 1000000000000000
}

@dataclass
class SnapshotInfo(object):
    pool: str
    origin: str
    name: str
    creationTime: str
    used: int
    usedStr: str
    refer: int
    referStr: str
    deletable: bool = True

@dataclass
class CloneInfo(object):
    pool: str
    name: str
    used: int
    usedStr: str
    refer: int
    referStr: str
    origin: str
    mount: str
    creation: str
    deletable: bool = True

@dataclass 
class DeviceStatusInfo(object):
    name: str
    state: str
    readErrors: int
    writeErrors: int
    checksumErrors: int

@dataclass
class VDevStatusInfo(object):
    name: str
    state: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    devs: List[DeviceStatusInfo]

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
            logging.error("Failed to add node " + node.name + " to node " + self.name + " due to not being the correct parent")

        if node.depth - self.depth > 1:
            addedToChild = False
            for child in self.children:
                if node.name.startswith(child.name):
                    child.addNode(node)
                    addedToChild = True
            if not addedToChild:
                logging.error("Failed to add node " + node.name + " to node " + self.name + " due to no appropriate children")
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
    referStr: str
    mount: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    vdevsStatus: List[VDevStatusInfo]
    snapshots: List[SnapshotInfo]
    clones: List[CloneInfo]
    dirTree: DirectoryTreeNode