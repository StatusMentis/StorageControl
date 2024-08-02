from dataclasses import dataclass
import os
from pathlib import Path
from typing import Dict, List
from MonitorJob.sharedSummaryClasses import DATA_UNITS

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

class SysInterface:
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
        Path(os.path.join(parentDir, newDirName)).mkdir()