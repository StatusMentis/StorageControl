import os
import subprocess

from sysInterface import SysInterface
import updateStatus


# Adapter for local ZFS operations
class ZfsUtil:

    def updateLocalStorageStatus(runDU: bool):
        updateStatus.run(runDU)

    def runClearStatus(pool: str) -> str:
        proc = subprocess.Popen([SysInterface.getCommandLoc('zpool'), 'clear', pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = proc.communicate()
        stderr = stderr.decode()
        if len(stderr) > 0:
            return stderr
        return None
    
    def runDestroySnap(name: str) -> str:
        proc = subprocess.Popen([SysInterface.getCommandLoc('zfs'), 'destroy', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = proc.communicate()
        stderr = stderr.decode()
        if len(stderr) > 0:
            return stderr
        return None

    def runDestroyClone(name: str) -> str:
        unmountProc = subprocess.Popen([SysInterface.getCommandLoc('zfs'), 'unmount', '-f', name],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = unmountProc.communicate()
        stderr = stderr.decode()
        if len(stderr) > 0:
            return stderr
        destroyProc = subprocess.Popen([SysInterface.getCommandLoc('zfs'), 'destroy', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = destroyProc.communicate()
        stderr = stderr.decode()
        if "cannot unmount" in stderr:
            return "Cannot unmount, dataset is busy"
        return None

    def runCreateSnapshot(name: str, recurse: bool) -> str:
        proc = None
        if recurse:
            proc = subprocess.Popen([SysInterface.getCommandLoc('zfs'), 'snapshot', '-r', name], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        else:
            proc = subprocess.Popen([SysInterface.getCommandLoc('zfs'), 'snapshot', name], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = proc.communicate()
        stderr = stderr.decode()
        if len(stderr) > 0:
            return stderr
        return None

    def runCloneSnapshot(snapName: str, cloneName: str) -> str:
        proc = subprocess.Popen([SysInterface.getCommandLoc('zfs'), 'clone', snapName, cloneName],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = proc.communicate()
        stderr = stderr.decode()
        if "dataset already exists" in stderr:
            return "Clone named " + cloneName + " already exists"
        if len(stderr) > 0:
            return stderr
        return None
    
    def isValidSnapshotName(name: str) -> bool:
        if name == None or '@' not in name:
            return False
        poolName, snapshotName = name.split('@', maxsplit=1)
        if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
            return False
        return True
    
    def isValidCloneName(name: str) -> bool:
        if name == None or '/' not in name:
            return False
        poolName, cloneName = name.split('/', maxsplit=1)
        if cloneName == None or poolName == None or len(cloneName) == 0 or len(poolName) == 0:
            return False
        return True
    
    def getDirInSnapshot(poolMount, snapName: str, dir: str) -> str:
        snapSplit = snapName.split('@')
        if len(snapSplit) < 2:
            return poolMount + dir
        else:
            snapMntExt = "" if len(snapSplit[0].split('/')) < 2 else '/'.join(snapSplit[0].split('/')[1:])
            return os.path.join(poolMount, snapMntExt, ".zfs/snapshot", snapSplit[1] + dir)
        
    