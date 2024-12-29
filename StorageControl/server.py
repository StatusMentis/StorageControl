from datetime import timedelta
import logging
import os

from dbManager.DBManager import DBManager
from flask import Flask, Response, render_template, request, redirect, send_from_directory

from reporters.contentsReporter import ContentsReporter
from reporters.structureReporter import StructureReporter
from reporters.statusReporter import StatusReporter
from rsaUtil import RSAUtil
from zfsInterface import ZfsInterface
from sysInterface import SysInterface
from zfsUtil import ZfsUtil

app = Flask(__name__, static_folder="static", template_folder="templates/..")
app.jinja_env.globals.update(zip=zip)
dbm: DBManager = SysInterface.getDBManager()
structReporter: StructureReporter = StructureReporter(dbm, timedelta(seconds=10).total_seconds())
contReporter: ContentsReporter = ContentsReporter(dbm, timedelta(seconds=10).total_seconds())
statReporter: StatusReporter = StatusReporter(dbm, timedelta(seconds=10).total_seconds())
zfsHandler: ZfsInterface = ZfsInterface(SysInterface.getWorkspace())
passwordHandler: RSAUtil = RSAUtil()

@app.before_request
def update_status_first():
    app.before_request_funcs[None].remove(update_status_first)
    zfsHandler.updateStorageStatus(True)

@app.route("/")
def home():
    return redirect("/Usage")

# TEMPLATES SHOULD RENDER WITH KNOWLEDGE OF POOL GUID
@app.route("/Usage")
def usage():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    return render_template("templates/UsageTemplate.html", page="Usage", pool=pool.name)

# LINKS MUST BE UPDATED TO USE POOL GUID
@app.route("/PoolUsage")
def poolUsage():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    selPool = structReporter.getPool(poolId)
    directories = contReporter.getPoolDirectories(poolId, 3)
    directories.sort(key=lambda dir : dir.size, reverse=True)
    poolNames = [pool.name for pool in structReporter.getPools()]
    return render_template("templates/statusComponents/poolUsage.html", curPool=selPool.name, usageDataString=contReporter.getLatestPoolUsageStr(poolId),
                           poolNames=poolNames, mountPoint=selPool.mountpoint, directories=directories)

@app.route("/UpdatedPoolUsage")
def updatedUsage():
    zfsHandler.updateStorageStatus(True)
    return poolUsage()




@app.route("/Status")
def status():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    return render_template("templates/StatusTemplate.html", page="Status", pool=pool.name)

@app.route("/PoolStatus")
def poolStatus(toast=None):
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    poolNames = [pool.name for pool in structReporter.getPools()]

    poolStatuses = statReporter.getRecentStatusTree(poolId)
    historyJsons, faultTotals = statReporter.getHistoryJson(poolId)
    statusAge = SysInterface.getMaxHistAge()

    return render_template("templates/statusComponents/poolStatus.html",
                           curPool=pool.name, poolNames=poolNames,
                           historyJsons=historyJsons, faultTotals=faultTotals,
                           poolStatuses=poolStatuses, statusAge=statusAge, toast=toast)

@app.route("/UpdatedPoolStatus")
def updatedStatus():
    zfsHandler.updateStorageStatus(False)
    return poolStatus()

@app.route("/ClearStatus", methods=['POST'])
def clearStatus():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Invalid or stale encrypted password")
    errStr = zfsHandler.runClearStatus(pool.name, password)
    return poolStatus(errStr)

@app.route("/StatusSudoModal", methods=['POST'])
def statusSudoModal():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)

    reqType = request.args.get("type", None)
    if reqType == None:
        return Response(status=204)
    completionUrl = ""
    commandStatement = ""
    if reqType == "clearStatus":
        completionUrl = "/ClearStatus?pool=" + poolId
        commandStatement = "clear errors in " + pool.name
    return render_template("templates/statusComponents/sudoModal.html",
                           user="\"" + SysInterface.getSubprocessUser() + "\"",
                           pool=pool.name,
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           warningMsg="",
                           sudoSwapTarget="#poolStatus",
                           pubKey=passwordHandler.getPublicKeyPEM())



@app.route("/Snapshots")
def snapshots():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    return render_template("templates/SnapshotsTemplate.html", page="Snapshots", pool=pool.name)

@app.route("/PoolSnapshots")
def poolSnapshots():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = request.form.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    poolNames = [pool.name for pool in structReporter.getPools()]

    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=pool.name, poolNames=poolNames,
                           snapshots=structReporter.getSnapshots(poolId),
                           clones=structReporter.getClones(poolId),
                           toast=None)

@app.route("/UpdatedPoolSnapshots")
def updatedSnapshots():
    zfsHandler.updateStorageStatus(False)
    return poolSnapshots()

@app.route("/CreateSnapshot", methods = ['POST'])
def createSnapshot():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        return poolSnapshotsWithToast("Snapshot Creation Failed", "Pool ID was not found or did not match pool on record")
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Creation", "Invalid or stale encrypted password")
    if not ZfsUtil.isValidSnapshotName(name):
        return poolSnapshotsWithToast("Failed Snapshot Creation", "Snapshot name " + name + " is invalid")  
    if structReporter.snapshotNameExists(name, poolId):
        return poolSnapshotsWithToast("Failed Snapshot Creation", "Snapshot with name " + name + " already exists")
    
    # TODO: Run all ZfsUtils commands on host associated with pool
    errMsg = ZfsUtil.runCreateSnapshot(name, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Snapshot Creation", errMsg)
    return poolSnapshots()

@app.route("/CloneSnapshot", methods = ['POST'])
def cloneSnapshot():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        return poolSnapshotsWithToast("Snapshot Cloning Failed", "Pool ID was not found or did not match pool on record")
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Invalid or stale encrypted password")
    if not ZfsUtil.isValidSnapshotName(name):
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Snapshot name " + name + " is invalid")  
    if not structReporter.snapshotNameExists(name, poolId):
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Snapshot with name " + name + " does not exist")
    
    cloneName = structReporter.generateCloneNameForSnap(name, poolId)
    errMsg = ZfsUtil.runCloneSnapshot(name, cloneName, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Snapshot Cloning", errMsg)
    return poolSnapshots()

@app.route("/DeleteSnapshot", methods = ['POST'])
def deleteSnapshot():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        return poolSnapshotsWithToast("Snapshot Deletion Failed", "Pool ID was not found or did not match pool on record")
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Deletion", "Invalid or stale encrypted password")
    if not ZfsUtil.isValidSnapshotName(name):
        return poolSnapshotsWithToast("Failed Snapshot Deletion", "Snapshot name " + name + " is invalid")  
    if not structReporter.snapshotNameExists(name, poolId):
        return poolSnapshotsWithToast("Failed Snapshot Deletion", "Snapshot with name " + name + " does not exist")
    
    errMsg = ZfsUtil.runDestroySnap(name, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Snapshot Deletion", errMsg)
    return poolSnapshots()

@app.route("/DeleteClone", methods = ['POST'])
def deleteClone():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        return poolSnapshotsWithToast("Clone Deletion Failed", "Pool ID was not found or did not match pool on record")
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))
    
    if password == None:
        return poolSnapshotsWithToast("Failed Clone Deletion", "Invalid or stale encrypted password")
    if not ZfsUtil.isValidCloneName(name):
        return poolSnapshotsWithToast("Failed Clone Deletion", "Clone name " + name + " is invalid")  
    if not structReporter.cloneNameExists(name, poolId):
        return poolSnapshotsWithToast("Failed Clone Deletion", "Clone with name " + name + " does not exist")
    
    errMsg = ZfsUtil.runDestroyClone(name, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Clone Deletion", errMsg)
    return poolSnapshots()

def poolSnapshotsWithToast(toastCause: str, toastMsg: str):
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = request.form.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    poolNames = [pool.name for pool in structReporter.getPools()]

    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=pool.name, poolNames=poolNames,
                           snapshots=structReporter.getSnapshots(poolId),
                           clones=structReporter.getClones(poolId),
                           toastCause=toastCause, toast=toastMsg)



@app.route("/SnapshotsSudoModal")
def snapshotsSudoModal():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    reqType = request.args.get("type", None)
    name = request.args.get("name", None)
    if reqType == None or name == None:
        return Response(status=204)
    completionUrl = ""
    commandStatement = ""
    if reqType == "deleteSnap":
        completionUrl = "/DeleteSnapshot?name=" + name + "&pool=" + poolId
        commandStatement = "delete snapshot " + name
    elif reqType == "deleteClone":
        completionUrl = "/DeleteClone?name=" + name + "&pool=" + poolId
        commandStatement = "delete clone " + name
    elif reqType == "createSnap":
        completionUrl = "/CreateSnapshot?name=" + name + "&pool=" + poolId
        commandStatement = "create snapshot " + name
    elif reqType == "cloneSnap":
        completionUrl = "/CloneSnapshot?name=" + name + "&pool=" + poolId
        commandStatement = "clone snapshot " + name
    return render_template("templates/statusComponents/sudoModal.html",
                           user="\"" + SysInterface.getSubprocessUser() + "\"",
                           pool=pool.name,
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           warningMsg="",
                           sudoSwapTarget="#poolSnapshots",
                           pubKey=passwordHandler.getPublicKeyPEM())

@app.route("/ServerFileSelector", methods = ['POST'])
def fileSelector():
    curDir = request.form.get("currentDir", "/")
    subDirs = SysInterface.getDirectoryInfoIn(curDir)
    files = SysInterface.getFileInfoIn(curDir)
    writeable = SysInterface.getCreatePermission(curDir)
    browseTargetId = request.form.get("browseTargetId", "")
    return render_template("templates/statusComponents/fileNavModal.html",
                    currentDirectory=curDir,
                    dirList=subDirs,
                    fileList=files,
                    writeable=writeable,
                    browseTargetId=browseTargetId)

@app.route("/ServerCreateDir", methods = ["POST"])
def createServerDir():
    curDir = request.form.get("currentDir", "/")
    newDirName = request.form.get("addDirName", "")
    SysInterface.createDir(curDir, newDirName)
    return fileSelector()





@app.route("/Backups")
def backups():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    return render_template("/templates/BackupsTemplate.html", page="Backups", pool=pool.name)

@app.route("/PoolBackups")
def poolBackups():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    poolNames = [pool.name for pool in structReporter.getPools()]
    return render_template("templates/statusComponents/poolBackups.html", curPool=pool.name,
                            poolNames=poolNames, backupHosts=zfsHandler.getBackupHosts(),
                            toast=None)

def poolBackupsWithToast(toastCause: str, toastMsg: str):
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    poolNames = [pool.name for pool in structReporter.getPools()]
    return render_template("templates/statusComponents/poolBackups.html", curPool=pool.name,
                           poolNames=poolNames, backupHosts=zfsHandler.getBackupHosts(),
                           toastCause=toastCause, toast=toastMsg)

@app.route("/UpdatedBackups")
def updatedBackups():
    zfsHandler.updateStorageStatus(False)
    return poolBackups()

@app.route("/AddBackupHost", methods = ['POST'])
def addBackupHost():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()

    hostType = request.form.get("type", "")
    hostLoc = request.form.get("location", "")
    if hostType == "Directory":
        hostLoc = request.form.get("fileLocation", "")
    hostDestUser = request.form.get("destUser", "")
    hostDestPool = request.form.get("destPool", "")
    hostFileFormat = request.form.get("fileFormat", "")

    basicDetailsIncomplete = len(hostType) == 0 or len(hostLoc) == 0
    remoteDetailsIncomplete = hostType == "ZFS" and (len(hostDestUser) == 0 or len(hostDestPool) == 0)
    localDetailsIncomplete = hostType == "Directory" and len(hostFileFormat) == 0

    if hostType == basicDetailsIncomplete or remoteDetailsIncomplete or localDetailsIncomplete:
        return poolBackupsWithToast("Failed Adding Host", "Backup host form incomplete. All input fields are required")
    if not ZfsInterface.isValidBackupLocation(hostType, hostLoc):
        return poolBackupsWithToast("Failed Adding Host",
            "Host location invalid. Must be either an absolute path (starting with \'/\') with existing parent directory or (for remote ZFS) a valid IPv4/6 address")
    if hostType == "ZFS" and '/' not in hostDestPool:
        return poolBackupsWithToast("Failed Adding Host",
            "Target dataset is invalid. Must target a new dataset within an existing pool. E.g. ExistingPool/NewDataset")
    if zfsHandler.similarHostExists(hostType, hostLoc, hostDestPool):
        return poolBackupsWithToast("Failed Adding Host",
            "Host with similar type, location, and (for remote ZFS hosts) destination pool already exists")
    
    zfsHandler.addBackupHost(poolId, hostType, hostLoc, hostType == "ZFS",
                             hostDestUser, hostDestPool, hostFileFormat)
    zfsHandler.updateHostStatus()
    return poolBackups()

@app.route("/RemoveHost", methods = ['POST'])
def removeBackup():
    hostUuid = request.form.get("uuid", "")
    if len(hostUuid) != 0:
        zfsHandler.removeBackupHostById(hostUuid)
    return poolBackups()

@app.route("/SendHostSnapshot", methods = ['POST'])
def sendHostSnapshot():
    hostUuid = request.form.get("uuid", "")
    snapshot = request.form.get("snap", "")
    incremental = request.form.get("incremental", None) == 'true'
    cryptPass = request.form.get("cryptPass", b'')
    password = passwordHandler.decrypt(cryptPass)
    
    if password == None:
        return poolBackupsWithToast("Failed Sending Snapshot", "Invalid or stale encrypted password")
    if len(hostUuid) == 0 or len(snapshot) == 0 or incremental == None:
        return poolBackupsWithToast("Failed Sending Snapshot", "Failed to read host, snapshot, or incremental checkbox")
    
    errMsg = zfsHandler.sendSnapToHost(hostUuid, snapshot, incremental, password)
    if errMsg != None:
        return poolBackupsWithToast("Failed Sending Snapshot", errMsg)
    return poolBackups()

@app.route("/PollBackupJob")
def pollBackupJob():
    hostUuid = request.args.get("uuid", "")
    completionPercent = zfsHandler.pollBackupJob(hostUuid)
    host = zfsHandler.getBackupHostById(hostUuid)
    if completionPercent == "Fail" or completionPercent == "Lost":
        # Send failure toast
        logging.error("Backup job failed")
        return render_template("/templates/statusComponents/jobProgressBar.html",
                           backupHost=host,
                           percentComplete="Done",
                           hostUuid=hostUuid, curPool=host.pool)
    return render_template("/templates/statusComponents/jobProgressBar.html",
                           backupHost=host,
                           percentComplete=completionPercent,
                           hostUuid=hostUuid, curPool=host.pool)

@app.route("/CancelBackupJob")
def cancelBackupJob():
    hostUuid = request.args.get("uuid", "")
    zfsHandler.cancelBackupJob(hostUuid)
    return pollBackupJob()

@app.route("/BackupsSudoModal", methods = ['POST'])
def backupsSudoModal():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    reqType = request.args.get("type", "")
    hostUuid = request.args.get("uuid", "")
    fromSnap = request.form.get("fromSnap", "")
    snapshot = request.form.get("snap", "")
    incremental = request.form.get("incremental", None)

    if len(reqType) == 0 or len(snapshot) == 0 or (reqType == "sendSnap" and (len(hostUuid) == 0 or incremental == None)) \
        or (reqType == "downloadSnap" and len(fromSnap) == 0):
        return Response(status=204)
    
    completionUrl = ""
    commandStatement = ""
    warningMsg = ""
    swapTarget = ""
    redType = ""
    if reqType == "sendSnap":
        completionUrl = "/SendHostSnapshot?pool=" + pool.guid #?uuid=" + hostUuid + "&snap=" + snapshot + "&incremental=" + incremental + "&pool=" + selectedPool
        commandStatement = "send snapshot " + snapshot
        warningMsg = "For the duration of backup, the sudo user will receive ZFS-delegated permissions for send, snapshot, and hold"
        swapTarget="#poolBackups"
        redType = "htmx"
    elif reqType == "downloadSnap":
        completionUrl = "/downloadBackupFile"#?pool=" + selectedPool + "&fromSnap=" + fromSnap + "&snap=" + snapshot
        commandStatement = "download snapshot " + snapshot
        warningMsg = "For the duration of backup, the sudo user will receive ZFS-delegated permissions for send, snapshot, and hold"
        redType = "download"
    return render_template("templates/statusComponents/sudoModal.html",
                           user="\"" + SysInterface.getSubprocessUser() + "\"",
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           uuid=hostUuid,
                           snap=snapshot,
                           incremental=incremental,
                           pool=pool.name,
                           fromSnap=fromSnap,
                           warningMsg=warningMsg,
                           sudoSwapTarget=swapTarget,
                           type=redType,
                           pubKey=passwordHandler.getPublicKeyPEM())


@app.route("/ChronoBrowser")
def chronoBrowser():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    return render_template("templates/chronoBrowserTemplate.html", page="ChronoBrowser", pool=pool.name)

@app.route("/PoolChronoBrowser")
def poolChronoBrowser():
    poolId = request.args.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    poolNames = [pool.name for pool in structReporter.getPools()]
    return render_template("templates/chronoBrowserComponents/chronoBrowser.html", curPool=pool.name,
                           poolNames=poolNames, toast=None)

@app.route("/UpdatedChronoBrowser")
def updatedChronoBrowser():
    zfsHandler.updateStorageStatus(False)
    return poolChronoBrowser()

@app.route("/SnapshotBrowser", methods = ["POST"])
def snapshotBrowser():
    poolId = request.form.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    snapshots = structReporter.getSnapshots(poolId)
    return render_template("templates/chronoBrowserComponents/tableSnapshotBrowser.html", curPool=pool.name,
                           snapshots=snapshots)

@app.route('/ChronoFileBrowser', methods=['POST'])
def chronoFileBrowser():
    poolId = request.form.get("pool", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    leftSnap = request.form.get("leftSnap", "")
    rightSnap = request.form.get("rightSnap", "")
    currentDir = request.form.get("currentDir")

    lSnapName = leftSnap.split('@')[1] if '@' in leftSnap else "Current"
    leftSnapDir = zfsHandler.getDirInSnapshot(pool.mountpoint, leftSnap, currentDir)
    rSnapName = rightSnap.split('@')[1] if '@' in rightSnap else "Current"
    rightSnapDir = zfsHandler.getDirInSnapshot(pool.mountpoint, rightSnap, currentDir)
    
    leftDirInfo, leftFileInfo = SysInterface.getDirContents(leftSnapDir)
    rightDirInfo, rightFileInfo = SysInterface.getDirContents(rightSnapDir)
    dirs, files = SysInterface.compareDirAndFiles(leftDirInfo, rightDirInfo, leftFileInfo, rightFileInfo)

    return render_template("/templates/chronoBrowserComponents/chronoFileBrowser.html",
                           currentDirectory=currentDir, pool=pool.name, leftSnap=leftSnap, lSnapName=lSnapName,
                           rightSnap=rightSnap, rSnapName=rSnapName, dirList=dirs.values(), fileList=files.values())


@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico')

@app.route('/spinner.svg')
def spinner():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'spinner.svg')