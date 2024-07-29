import os
from pathlib import Path

class SysInterface:
    def getDirectoriesIn(parentDir: str):
        dirNames = [f for f in os.listdir(parentDir) if Path(os.path.join(parentDir, f)).is_dir()]
        return dirNames
    
    def getFilesIn(parentDir: str):
        dirNames = [f for f in os.listdir(parentDir) if not Path(os.path.join(parentDir, f)).is_dir()]
        return dirNames
    
    def getCreatePermission(parentDir: str):
        return os.access(parentDir, os.W_OK)
    
    def createDir(parentDir: str, newDirName: str):
        Path(os.path.join(parentDir, newDirName)).mkdir()