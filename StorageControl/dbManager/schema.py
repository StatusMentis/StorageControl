from dataclasses import dataclass

SCHEMA_VERSION: int = 0

@dataclass
class ZpoolStatusEvent:
    poolGuid: str
    device: str
    state: str
    readErrors: int
    writeErrors: int
    checksumErrors: int
    timestamp: float

@dataclass
class DeviceLifetimeErrors:
    deviceGuid: str
    lifetimeErrors: int

@dataclass
class ZFSPool:
    guid: str
    name: str
    mountpoint: str
    creationTime: float
    hostid: str

@dataclass
class ZFSVirtualDevice:
    guid: str
    name: str
    type: str
    ashift: int
    isLog: int
    poolGuid: str
    isDummy: int

@dataclass
class ZFSPhysicalDevice:
    guid: str
    name: str
    path: str
    devName: str
    vdevGuid: str
    poolGuid: str

@dataclass
class ZpoolUsageEvent:
    poolGuid: str
    size: float
    used: float
    avail: float
    refer: float
    vols: float
    timestamp: float

@dataclass
class ZpoolSnapshot:
    guid: str
    name: str
    poolGuid: str
    origin: str
    userRefs: int
    creationTime: float
    creationTransaction: str
    refer: float
    used: float

@dataclass
class ZpoolClone:
    guid: str
    name: str
    poolGuid: str
    origin: str
    mount: str
    creationTime: float
    refer: float
    used: float

@dataclass
class DirectoryTreeNode:
    poolGuid: str
    name: str
    timeMod: float
    depth: int
    size: float
    children: int
    isFile: int

@dataclass
class BackupHost:
    uuid: str
    poolGuid: str
    type: str
    location: str
    lastAccess: float
    latestSnapId: str
    destUser: str
    destPool: str
    fileFormat: str
    available: int
    statusMsg: str

@dataclass
class BackupProcess:
    processUuid: str
    hostUuid: str
    poolGuid: str
    localPID: str
    fromSnapId: str
    toSnapId: str
    size: float
    percentComplete: float
    startTime: float
    lastUpdated: float
    status: int
    statusMsg: str

@dataclass
class GlobalConfig:
    usageTreeDepth: int
    statusMaxAgeDays: int
    usageMaxAgeDays: int
    tempMaxAgeHours: int
    criticalUsagePercent: int
    criticalTemp: int
    enableNotify: int
    ntfyWebhook: str
    discordWebhook: str
    slackWebhook: str
    themeName: str
    purgeAfterDays: int

@dataclass
class SmartInfo:
    devGuid: str
    model: str
    serial: str
    capacity: float
    type: str
    wwn: str
    eui: str
    inSmartDb: int
    smartSupport: int
    smartOK: int
    powerOnHours: int
    powerCycles: int
    dataRead: float
    dataWritten: float


@dataclass
class DriveTempEvent:
    devGuid: str
    temp: float
    timestamp: float


@dataclass
class FullDevInfo:
    devGuid: str
    devPath: str
    vdevGuid: str
    vdevName: str
    model: str
    serial: str
    capacity: float
    type: str
    wwn: str
    eui: str
    inSmartDb: int
    smartSupport: int
    smartOK: int
    powerOnHours: int
    powerCycles: int
    dataRead: float
    dataWritten: float

@dataclass
class Host:
    hostId: str
    endpoint: str
    port: str
    lastUpdate: float
    serverHeartbeat: int

@dataclass
class Dataset:
    guid: str
    name: str
    poolId: str
    parentId: str
    mount: str
    creationTime: float

@dataclass
class Volume:
    guid: str
    name: str
    poolId: str
    parentId: str
    size: float
    creationTime: float

@dataclass
class User:
    uuid: str
    name: str
    passHash: str
    permissionLevel: int