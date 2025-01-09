from dataclasses import dataclass
import os, logging, shutil
from pathlib import Path
import subprocess
from typing import Dict, List, Tuple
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

class SysConfig:
    config_loaded = False
    command_binds = {}
    default_host = "0.0.0.0"
    default_port = 5001
    workspace = "/var/lib/storagecontrol"
    usage_tree_depth = 3
    error_history_max_age = 90
    critical_usage_percent = 80
    db_type = "Local"
    always_notify = False
    discord_webhook = ""
    slack_webhook = ""
config = SysConfig()

class SysInterface:
    def loadSystemConfig():
        conf_path = "/etc/storagecontrol/conf"
        if not Path(conf_path).exists():
            logging.warn("No conf file found at " + conf_path)
            return
        with open(conf_path, 'r') as f:
            lines = f.readlines()
            for line in lines:
                if len(line) == 0 or line[0] == '#':
                    continue
                splitLine = line.strip().split('=')
                if len(splitLine) != 2:
                    logging.warn("Encountered invalid line in configuration file: " + line.strip())
                    continue
                optName = splitLine[0]
                if optName.lower() == "workspace":
                    config.workspace = splitLine[1].strip()
                    continue
                elif optName.lower() == "default_port":
                    port = splitLine[1].strip()
                    if not port.isnumeric():
                        logging.error("Port specified in conf file of " + port +
                                      " is not valid. Using 5001 as default port")
                        continue
                    config.default_port = int(port)
                elif optName.lower() == "default_host":
                    config.default_host = splitLine[1].strip()
                elif optName.lower() == "crit_usage_percent":
                    perc = splitLine[1].strip()
                    if not perc.isnumeric() or int(perc) < 0 or int(perc) > 100:
                        logging.error("Critical disk usage specified in conf file of" + perc +
                                      " is not valid. Using 80%% as default threshold")
                        continue
                    config.critical_usage_percent = int(perc)
                elif optName.lower() == "usage_tree_depth":
                    depth = splitLine[1].strip()
                    if not depth.isnumeric() or int(depth) < 1 or int(depth) > 10:
                        logging.error("Usage tree depth specified in conf file of" + perc +
                                      " is not valid. Using 3 as default depth")
                        continue
                    config.usage_tree_depth = int(depth)
                elif optName.lower() == "days_to_keep_status":
                    days = splitLine[1].strip()
                    if not days.isnumeric() or int(days) < 1:
                        logging.error("Max status history age specified in conf file of" + perc +
                                      " is not valid. Using 90 days as default")
                        continue
                    config.error_history_max_age = int(days)
                elif optName.lower() == "db_type":
                    db_type = splitLine[1].strip()
                    if not db_type == "Local":
                        logging.error("Non-\'Local\' database types are not currently supported")
                        continue
                    config.db_type = db_type
                elif optName.lower() == "always_notify":
                    config.always_notify = splitLine[1].strip().lower() == "true"
                elif optName.lower() == "discord_webhook":
                    config.discord_webhook = splitLine[1].strip()
                elif optName.lower() == "slack_webhook":
                    config.slack_webhook = splitLine[1].strip()
        config_ok = SysInterface.checkServerVarPathAndPermissions(config.workspace)
        config_ok = config_ok and SysInterface.checkExpectedExecutables()
        config.config_loaded = True
        return config_ok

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
    
    def checkExpectedExecutables() -> bool:
        commands = ['zfs', 'zpool', 'zdb', 'ssh', 'gzip', 'sudo', 'id', 'du', 'diff', 'cp']
        for command in commands:
            loc = shutil.which(command)
            if loc is None:
                logging.error("Required command '" + command + "' not found")
                return False
            config.command_binds[command] = loc
        return True

    def getCommandLoc(command: str) -> str:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.command_binds.get(command, None)
    
    def getWorkspace() -> str:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.workspace
    
    def getDBManager() -> DBManager:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        if config.db_type == "Local":
            dbFile = Path(SysInterface.getWorkspace()) / "status.db"
            return LocalDBManager(str(dbFile))
        return None
    
    def getBackupDaemonWorkspace() -> str:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        dir = Path(os.path.join(SysInterface.getWorkspace(), "BackupJobs"))
        if not (dir.exists() and dir.is_dir()):
            dir.mkdir()
        return dir.as_posix()
    
    def getHost() -> str:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.default_host
    
    def getPort() -> int:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.default_port
    
    def getCriticalDiskUsage() -> int:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.critical_usage_percent
    
    def getUsageTreeDepth() -> int:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.usage_tree_depth
    
    def getMaxHistAge() -> int:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.error_history_max_age
    
    def getAlwaysNotify() -> bool:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.always_notify
    
    def getDiscordWebhook() -> str:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.discord_webhook
    
    def getSlackWebhook() -> str:
        if not config.config_loaded:
            SysInterface.loadSystemConfig()
        return config.slack_webhook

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
        Path(os.path.join(parentDir, newDirName)).mkdir()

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
        dirs = {}
        for file in leftSubDirs:
            dirs[file.name] = CompDirInfo(file.name, True, False, file.size, "", file.readable, file.writeable)
        for file in rightSubDirs:
            if file.name in dirs.keys():
                dirs[file.name].rightExists = True
                dirs[file.name].rightSize = file.size
                dirs[file.name].readble = dirs[file.name].readable or file.readable
                dirs[file.name].writeable = dirs[file.name].writeable or file.writeable
            else:
                dirs[file.name] = CompDirInfo(file.name, False, True, "", file.size, file.readable, file.writeable)

        files = {}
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
    
