from datetime import timedelta
import json
import logging
import secrets
from pathlib import Path
from dbManager import schema
from dbManager.DBManager import DBManager
from dbManager.localDBManager import LocalDBManager
from dbManager.postgresDBManager import PostgresDBManager
from journalists.ConfigWriter import ConfigWriter
from reporters.configReporter import ConfigReporter
from sysInterface import SysInterface


class LocalConfig:
    config_loaded = False
    default_host = "0.0.0.0"
    default_port = 5001
    workspace = "/var/lib/storagecontrol"
    dbType = "local"
    pgUser = None
    pgPass = None
    pgHost = None
    pgPort = None
    pgName = None
    accountCreationKey = secrets.token_hex(20)
    adminCreationKey = secrets.token_hex(20)
    externalIP = None

localConfig = LocalConfig()
globalConfig: ConfigReporter = None

class ConfigManager:
    def loadLocalConfig():
        conf_path = SysInterface.getConfPath()
        if conf_path == None:
            logging.warning("No configuration file found in /etc/storagecontrol/conf. Loading default config")
            configOK = SysInterface.checkServerVarPathAndPermissions(localConfig.workspace)
            localConfig.config_loaded = True
            return configOK
        with open(conf_path, 'r') as f:
            lines = f.readlines()
            for line in lines:
                if len(line.strip()) == 0 or line[0] == '#':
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
                    db_type = splitLine[1].strip().lower()
                    if db_type not in ["local", "postgres"]:
                        logging.error("Setting db_type value " + db_type + " not recognized. Please choose either 'local' or 'postgres'")
                        continue
                    logging.info("Setting dbType")
                    localConfig.dbType = db_type
                elif optName.lower() == "pg_user":
                    localConfig.pgUser = splitLine[1].strip()
                elif optName.lower() == "pg_pass":
                    localConfig.pgPass = splitLine[1].strip()
                elif optName.lower() == "pg_host":
                    localConfig.pgHost = splitLine[1].strip()
                elif optName.lower() == "pg_port":
                    port = splitLine[1].strip()
                    if not port.isnumeric():
                        logging.error("Setting pg_port value " + port + " not valid. Port must be numeric")
                        continue
                    localConfig.pgPort = int(port)
                elif optName.lower() == "pg_name":
                    localConfig.pgName = splitLine[1].strip()
                elif optName.lower() == "external_ip":
                    ipSetting = splitLine[1].strip()
                    if ipSetting == "local-auto":
                        localConfig.externalIP = SysInterface.getDefaultLocalIP()
                    elif ipSetting == "global-auto":
                        localConfig.externalIP = SysInterface.getDefaultGlobalIP()
                    else:
                        localConfig.externalIP = ipSetting
                elif optName.lower() == "admin_creation_key":
                    acctKey = splitLine[1].strip()
                    if len(acctKey) > 0:
                        localConfig.adminCreationKey = acctKey
        if localConfig.dbType == None:
            logging.error("No value for 'db_type' found in configuration")
            return False
        if localConfig.dbType == "local":
            configOK = SysInterface.checkServerVarPathAndPermissions(localConfig.workspace)
            localConfig.config_loaded = True
            return configOK
        if localConfig.dbType == "postgres":
            configOK = ConfigManager.checkPostgresConfig(localConfig)
            localConfig.config_loaded = True
            return configOK
        
    def checkPostgresConfig(config: LocalConfig):
        if config.pgHost == None or config.pgName == None or config.pgPort == None or config.pgUser == None or config.pgUser == None:
            logging.error("Host, port, name, user, and password must be supplied when db_type=postgres is used.")
            return False
        if config.externalIP == None:
            logging.warning("No external IP supplied, or failed to resolve automatically. This host will be unreachable to other StorageControl nodes")
        return True
    
    def getWorkspace() -> str:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        return localConfig.workspace

    def getDBManager() -> DBManager:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        if localConfig.dbType == "local":
            dbFile = Path(ConfigManager.getWorkspace()) / "status.db"
            return LocalDBManager(str(dbFile))
        elif localConfig.dbType == "postgres":
            connStr = "host=" + localConfig.pgHost + " port=" + str(localConfig.pgPort) + " dbname=" + localConfig.pgName + \
                " user=" + localConfig.pgUser + " password=" + localConfig.pgPass
            return PostgresDBManager(connStr)
        return None
    
    def getAcctCreationKey() -> str:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        return localConfig.accountCreationKey
    

    def getAdminCreationKey() -> str:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        return localConfig.adminCreationKey
    
    def rotateCreationKeys() -> str:
        global localConfig
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        localConfig.adminCreationKey = secrets.token_hex(20)
        localConfig.accountCreationKey = secrets.token_hex(20)
    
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
    
    def getExternalIP() -> str:
        if not localConfig.config_loaded:
            ConfigManager.loadLocalConfig()
        return localConfig.externalIP
    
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
    
    def getPurgeAfterDays() -> int:
        if globalConfig == None:
            ConfigManager.loadGlobalConfig()
        return globalConfig.getGlobalConfig().purgeAfterDays
    
    def getConfigFromJsonStr(jsonStr: str) -> schema.GlobalConfig:
        return json.loads(jsonStr, object_hook = lambda d: schema.GlobalConfig(**d))
    
    def writeGlobalConfig(configState: schema.GlobalConfig):
        cfgWriter = ConfigWriter(ConfigManager.getDBManager())
        cfgWriter.writeGlobalConfig(configState)

    def invalidateCache():
        if globalConfig == None:
            return
        globalConfig.invalidate()