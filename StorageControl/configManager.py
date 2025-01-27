from datetime import timedelta
import json
import logging
from pathlib import Path
from dbManager import schema
from dbManager.DBManager import DBManager
from dbManager.localDBManager import LocalDBManager
from journalists.ConfigWriter import ConfigWriter
from reporters.configReporter import ConfigReporter
from sysInterface import SysInterface


class LocalConfig:
    config_loaded = False
    default_host = "0.0.0.0"
    default_port = 5001
    workspace = "/var/lib/storagecontrol"
    db_type = "Local"

localConfig = LocalConfig()
globalConfig: ConfigReporter = None

class ConfigManager:
    def loadLocalConfig():
        conf_path = SysInterface.getConfPath()
        with open(conf_path, 'r') as f:
            lines = f.readlines()
            for line in lines:
                if len(line) == 0 or line[0] == '#':
                    continue
                splitLine = line.strip().split('=')
                if len(splitLine) != 2:
                    logging.warning("Encountered invalid line in configuration file: " + line.strip())
                    continue
                optName = splitLine[0]
                if optName.lower() == "workspace":
                    localConfig.workspace = splitLine[1].strip()
                    continue
                elif optName.lower() == "default_port":
                    port = splitLine[1].strip()
                    if not port.isnumeric():
                        logging.error("Port specified in conf file of " + port +
                                      " is not valid. Using 5001 as default port")
                        continue
                    localConfig.default_port = int(port)
                elif optName.lower() == "default_host":
                    localConfig.default_host = splitLine[1].strip()
                elif optName.lower() == "db_type":
                    db_type = splitLine[1].strip()
                    if not db_type == "Local":
                        logging.error("Non-\'Local\' database types are not currently supported")
                        continue
                    localConfig.db_type = db_type
        config_ok = SysInterface.checkServerVarPathAndPermissions(localConfig.workspace)
        localConfig.config_loaded = True
        return config_ok
    
    def getWorkspace() -> str:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        return localConfig.workspace

    def getDBManager() -> DBManager:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        if localConfig.db_type == "Local":
            dbFile = Path(ConfigManager.getWorkspace()) / "status.db"
            return LocalDBManager(str(dbFile))
        return None
    
    def loadGlobalConfig():
        global globalConfig
        globalConfig = ConfigReporter(ConfigManager.getDBManager(), timedelta(seconds=10).total_seconds())

    def getHost() -> str:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        return localConfig.default_host
    
    def getPort() -> int:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        return localConfig.default_port
    
    def getGlobalConfigState() -> schema.GlobalConfig:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig()

    def getCriticalDiskUsage() -> int:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().criticalUsagePercent
    
    def getCriticalDiskTemp() -> int:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().criticalTemp
    
    def getUsageTreeDepth() -> int:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().usageTreeDepth
    
    def getMaxStatusAge() -> int:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().statusMaxAgeDays
    
    def getMaxUsageAge() -> int:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().usageMaxAgeDays
    
    def getMaxTempAge() -> int:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().tempMaxAgeHours
    
    def getEnableNotify() -> bool:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().enableNotify == 1
    
    def getNtfyWebhook() -> str:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().ntfyWebhook
    
    def getDiscordWebhook() -> str:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().discordWebhook
    
    def getSlackWebhook() -> str:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().slackWebhook
    
    def getThemeName() -> str:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().themeName
    
    def getConfigFromJsonStr(jsonStr: str) -> schema.GlobalConfig:
        return json.loads(jsonStr, object_hook = lambda d: schema.GlobalConfig(**d))
    
    def writeGlobalConfig(configState: schema.GlobalConfig):
        cfgWriter = ConfigWriter(ConfigManager.getDBManager())
        cfgWriter.writeGlobalConfig(configState)

    def invalidateCache():
        if globalConfig == None:
            return
        globalConfig.invalidate()