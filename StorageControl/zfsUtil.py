

from datetime import datetime
import os
import subprocess
from typing import List

from dbManager import schema
from sysInterface import SysInterface
import updateStatus


# Adapter for local ZFS operations
class ZfsUtil:

    def updateLocalStorageStatus(runDU: bool):
        updateStatus.run(runDU, True)

    def runClearStatus(pool: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zpool'), 'clear', pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        ZfsUtil.updateLocalStorageStatus(False)
        return None
    
    def runDestroySnap(name: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'destroy', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        ZfsUtil.updateLocalStorageStatus(False)
        return None

    def runDestroyClone(name: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'unmount', '-f', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'destroy', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "cannot unmount" in stderr:
            return "Cannot unmount, dataset is busy"
        ZfsUtil.updateLocalStorageStatus(False)
        return None

    def runCreateSnapshot(name: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'snapshot', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        ZfsUtil.updateLocalStorageStatus(False)
        return None

    def runCloneSnapshot(snapName: str, cloneName: str, password: str) -> str:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), '-kS', SysInterface.getCommandLoc('zfs'), 'clone', snapName, cloneName],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password"
        if "dataset already exists" in stderr:
            return "Clone named " + cloneName + " already exists"
        ZfsUtil.updateLocalStorageStatus(False)
        return None
    
    def isValidSnapshotName(name: str) -> bool:
        if name == None or '@' not in name:
            return False
        poolName, snapshotName = name.split('@', maxsplit=1)
        if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
            return False
        return True
    
    def isValidCloneName(name: str) -> str:
        if name == None or '/' not in name:
            return False
        poolName, cloneName = name.split('/', maxsplit=1)
        if cloneName == None or poolName == None or len(cloneName) == 0 or len(poolName) == 0:
            return False
        return True
    
    def getDirInSnapshot(poolMount, snapName, dir):
        leftSnapSplit = snapName.split('@')
        if len(leftSnapSplit) < 2:
            return poolMount + dir
        else:
            leftSnapMntExt = "" if len(leftSnapSplit[0].split('/')) < 2 else '/'.join(leftSnapSplit[0].split('/')[1:])
            return os.path.join(poolMount, leftSnapMntExt, ".zfs/snapshot", leftSnapSplit[1] + dir)
        
    