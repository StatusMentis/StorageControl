from dataclasses import dataclass
import os, logging, shutil
from pathlib import Path
import socket
import subprocess
from typing import Dict, List, Tuple

import requests
from dbManager.DBManager import DBManager
from dbManager.localDBManager import LocalDBManager
from journalists.Util import DATA_UNITS

@dataclass
class DirectoryInfo:
    name: str
    writeable: bool
    readable: bool
    size: str

@dataclass
class FileInfo:
    name: str
    size: str

@dataclass
class CompDirInfo:
    name: str
    leftExists: bool
    rightExists: bool
    leftSize: str
    rightSize: str
    readable: bool
    writeable: bool

@dataclass
class CompFileInfo:
    name: str
    leftExists: bool
    rightExists: bool
    leftSize: str
    rightSize: str

class SysBinds:
    bindsLoaded = False
    commandBinds = {}
localBinds = SysBinds()

class SysInterface:

    def getConfPath() -> str:
        confPath = "/etc/storagecontrol/conf"
        if not Path(confPath).exists():
            logging.warning("No conf file found at " + confPath)
            return None
        return confPath

    def checkServerVarPathAndPermissions(varPath: str) -> bool:
        vp = Path(varPath)
        if not vp.exists():
            try:
                vp.mkdir()
            except:
                logging.error("Workspace " + varPath + " does not exist and failed to create it")
                return False
        if not Path(varPath).is_dir():
            logging.error("Workspace " + varPath + " is not a directory")
            return False
        if not (SysInterface.getCreatePermission(varPath) and SysInterface.getReadPermission(varPath)):
            logging.error("Workspace " + varPath + " does not have read and write permissions")
            return False
        return True
    
    def loadSystemBinds() -> bool:
        commands = ['zfs', 'zpool', 'zdb', 'ssh', 'gzip', 'sudo', 'id', 'du', 'diff', 'cp', 'smartctl']
        for command in commands:
            loc = shutil.which(command)
            if loc is None:
                logging.error("Required command '" + command + "' not found")
                return False
            localBinds.commandBinds[command] = loc
        return True

    def getCommandLoc(command: str) -> str:
        if not localBinds.bindsLoaded:
            SysInterface.loadSystemBinds()
        return localBinds.commandBinds.get(command, None)
    
    def getBackupDaemonWorkspace(localWorkspace: str) -> str:
        dir = Path(os.path.join(localWorkspace, "BackupJobs"))
        if not (dir.exists() and dir.is_dir()):
            dir.mkdir()
        return dir.as_posix()
    

    def getDefaultLocalIP() -> str:
        # Kinda hacky, but seems to work well
        # https://stackoverflow.com/questions/166506/finding-local-ip-addresses-using-pythons-stdlib
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        return s.getsockname()[0]
    
    def getDefaultGlobalIP() -> str:
        res = requests.get('https://checkip.amazonaws.com')
        if res.status_code != 200:
            return None
        return res.text.strip()
    

    def getDirectoriesIn(parentDir: str) -> List[str]:
        dirNames = [f for f in os.listdir(parentDir) if Path(os.path.join(parentDir, f)).is_dir()]
        return dirNames
    
    def getSubItemCount(dir: str) -> int:
        return len(os.listdir(dir))
    
    def getDirectoryInfoIn(parentDir: str) -> List[DirectoryInfo]:
        dirs = []
        for dir in SysInterface.getDirectoriesIn(parentDir):
            fullPath = os.path.join(parentDir, dir)
            readable = SysInterface.getReadPermission(fullPath)
            writeable = SysInterface.getCreatePermission(fullPath)
            sizeStr = "?"
            if readable:
                size = SysInterface.getSubItemCount(fullPath)
                sizeStr = str(size) + " items" if size != 1 else str(size) + " item"
            dirs.append(DirectoryInfo(dir, writeable, readable, sizeStr))
        return dirs
        
    def getFileInfoIn(parentDir: str) -> List[FileInfo]:
        files = []
        for file in SysInterface.getFilesIn(parentDir):
            fullPath = os.path.join(parentDir, file)
            size = SysInterface.getFileSizeStr(fullPath)
            files.append(FileInfo(file, size))
        return files
    
    def getFilesIn(parentDir: str) -> List[str]:
        dirNames = [f for f in os.listdir(parentDir) if not Path(os.path.join(parentDir, f)).is_dir()]
        return dirNames
    
    def getFileSizeBytes(filePath: str) -> int:
        return os.path.getsize(filePath)
    
    def getFileSizeStr(filePath: str) -> str:
        byteSize: int = os.path.getsize(filePath)
        for unit, power in DATA_UNITS.items():
            if byteSize > power * 1000 or byteSize < power:
                continue
            return "{:.1f}".format(byteSize / power) + unit
        return str(byteSize) + "B"
    
    def getCreatePermission(dir: str) -> bool:
        return os.access(dir, os.W_OK)
    
    def getReadPermission(dir: str) -> bool:
        return os.access(dir, os.R_OK)
    
    def createDir(parentDir: str, newDirName: str):
        Path(os.path.join(parentDir, newDirName)).mkdir(mode=0o777)

    def getDirContents(path: str) -> Tuple[List[DirectoryInfo], List[FileInfo]]:
        contentDirs = []
        contentFiles = []
        try:
            contentDirs = SysInterface.getDirectoryInfoIn(path)
            contentFiles = SysInterface.getFileInfoIn(path)
        except:
            pass
        return contentDirs, contentFiles

    def compareDirAndFiles(leftSubDirs: List[DirectoryInfo], rightSubDirs: List[DirectoryInfo],
                           leftFiles: List[FileInfo], rightFiles: List[FileInfo]) \
                            -> Tuple[Dict[str, CompDirInfo], Dict[str, CompFileInfo]]:
        dirs: Dict[str, CompDirInfo] = {}
        for file in leftSubDirs:
            dirs[file.name] = CompDirInfo(file.name, True, False, file.size, "", file.readable, file.writeable)
        for file in rightSubDirs:
            if file.name in dirs.keys():
                dirs[file.name].rightExists = True
                dirs[file.name].rightSize = file.size
                dirs[file.name].readable = dirs[file.name].readable or file.readable
                dirs[file.name].writeable = dirs[file.name].writeable or file.writeable
            else:
                dirs[file.name] = CompDirInfo(file.name, False, True, "", file.size, file.readable, file.writeable)

        files: Dict[str, CompFileInfo] = {}
        for file in leftFiles:
            files[file.name] = CompFileInfo(file.name, True, False, file.size, "")
        for file in rightFiles:
            if file.name in files.keys():
                files[file.name].rightExists = True
                files[file.name].rightSize = file.size
            else:
                files[file.name] = CompFileInfo(file.name, False, True, "", file.size)

        return dirs, files
    
    def buildDiffGenerator(leftLoc: str, rightLoc: str):
        def genDiff():
            if Path(leftLoc).is_dir():
                diffProc = subprocess.Popen([SysInterface.getCommandLoc('diff'), "-uqr", leftLoc, rightLoc], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            else:
                diffProc = subprocess.Popen([SysInterface.getCommandLoc('diff'), "-ur", leftLoc, rightLoc], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            while True:
                chunk = diffProc.stdout.read(4 * 1024)
                if len(chunk) == 0:
                    break
                yield chunk
        return genDiff
    
    def buildFileGenerator(loc: str):
        if not Path(loc).is_file():
            return None
        def genFileChunks():
            with open(loc, 'rb') as f:
                while True:
                    chunk = f.read(100 * 1024)
                    if len(chunk) == 0:
                        break
                    yield chunk
        return genFileChunks
    
    def copyTo(targetFile: str, destDir: str) -> bool:
        cpProc = subprocess.Popen([SysInterface.getCommandLoc('cp'), '-r', targetFile, destDir])
        cpProc.communicate()
        return cpProc.poll() == 0
    
    def getSubprocessUser() -> str:
        return subprocess.run([SysInterface.getCommandLoc('id'), '-u', '-n'], stdout=subprocess.PIPE).stdout.decode('utf-8').strip()
    
