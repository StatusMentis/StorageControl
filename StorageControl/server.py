from datetime import timedelta
import os
from pathlib import Path

from configManager import ConfigManager
from dbManager.DBManager import DBManager
from flask import Flask, Response, jsonify, render_template, request, redirect, send_from_directory

from exceptions import NoPoolsFoundError
from journalists.BackupWriter import BackupWriter
from journalists.Util import toTimeString, toSizeString
from reporters.backupReporter import BackupReporter
from reporters.contentsReporter import ContentsReporter
from reporters.structureReporter import StructureReporter
from reporters.statusReporter import StatusReporter
from rsaUtil import RSAUtil
from backupManager import BackupManager
from sysInterface import SysInterface
from themes import Theme
from zfsUtil import ZfsUtil

app = Flask(__name__, static_folder="static", template_folder="templates/..")
app.jinja_env.globals.update(zip=zip)
app.jinja_env.globals.update(toTimeString=toTimeString)
app.jinja_env.globals.update(toSizeString=toSizeString)
dbm: DBManager = ConfigManager.getDBManager()
structReporter: StructureReporter = StructureReporter(dbm, timedelta(seconds=10).total_seconds())
contReporter: ContentsReporter = ContentsReporter(dbm, timedelta(seconds=10).total_seconds())
statReporter: StatusReporter = StatusReporter(dbm, timedelta(seconds=10).total_seconds())
backupHandler: BackupManager = BackupManager(BackupReporter(dbm, timedelta(seconds=10).total_seconds()), structReporter, BackupWriter(dbm))
passwordHandler: RSAUtil = RSAUtil()

@app.before_request
def update_status_first():
    app.before_request_funcs[None].remove(update_status_first)
    updateAndRefresh(True)

def updateAndRefresh(updateDU: bool):
    ZfsUtil.updateLocalStorageStatus(updateDU)
    structReporter.invalidateCache()
    contReporter.invalidateCache()
    statReporter.invalidateCache()
    backupHandler.invalidateCache()
    ConfigManager.invalidateCache()

@app.route("/")
def home():
    return redirect("/Usage")

@app.route("/Usage")
def usage():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/UsageTemplate.html", page="Usage", poolId=poolId, theme=theme)

@app.route("/PoolUsage")
def poolUsage():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    selPool = structReporter.getPool(poolId)
    directories = contReporter.getPoolDirectories(poolId, ConfigManager.getUsageTreeDepth())
    directories.sort(key=lambda dir : dir.size, reverse=True)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/poolUsage.html", curPool=selPool, usageDataString=contReporter.getLatestPoolUsageStr(poolId),
                           allPools=structReporter.getPools(), mountPoint=selPool.mountpoint, directories=directories, theme=theme)

@app.route("/UpdatedPoolUsage")
def updatedUsage():
    updateAndRefresh(True)
    return poolUsage()




@app.route("/Status")
def status():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/StatusTemplate.html", page="Status", poolId=poolId, theme=theme)

@app.route("/PoolStatus")
def poolStatus(toast=None):
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)

    poolStatuses = statReporter.getRecentStatusTree(poolId)
    historyJsons, faultTotals = statReporter.getHistoryJson(poolId)
    statusAge = ConfigManager.getMaxStatusAge()

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/poolStatus.html",
                           curPool=pool, allPools=structReporter.getPools(),
                           historyJsons=historyJsons, faultTotals=faultTotals,
                           poolStatuses=poolStatuses, statusAge=statusAge, toast=toast, theme=theme)

@app.route("/UpdatedPoolStatus")
def updatedStatus():
    updateAndRefresh(False)
    return poolStatus()

@app.route("/ClearStatus", methods=['POST'])
def clearStatus():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Invalid or stale encrypted password")
    errStr = ZfsUtil.runClearStatus(pool.name, password)
    updateAndRefresh(False)
    return poolStatus(errStr)

@app.route("/StatusSudoModal", methods=['POST'])
def statusSudoModal():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)

    reqType = request.args.get("type", None)
    if reqType == None:
        return Response(status=204)
    completionUrl = ""
    commandStatement = ""
    if reqType == "clearStatus":
        completionUrl = "/ClearStatus?poolId=" + poolId
        commandStatement = "clear errors in " + pool.name
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/sudoModal.html",
                           user="\"" + SysInterface.getSubprocessUser() + "\"",
                           poolId=poolId,
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           warningMsg="",
                           sudoSwapTarget="#poolStatus",
                           pubKey=passwordHandler.getPublicKeyPEM(),
                           theme=theme)




@app.route("/Snapshots")
def snapshots():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/SnapshotsTemplate.html", page="Snapshots", poolId=poolId, theme=theme)

@app.route("/PoolSnapshots")
def poolSnapshots():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    deletableSnaps = structReporter.getSnapshotsDeletable(poolId)
    deletableClones = structReporter.getClonesDeletable(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=pool, allPools=structReporter.getPools(),
                           snapshots=structReporter.getSnapshots(poolId),
                           clones=structReporter.getClones(poolId),
                           snapsDeletable=deletableSnaps, clonesDeletable=deletableClones,
                           toast=None, theme=theme)

def poolSnapshotsWithToast(toastCause: str, toastMsg: str):
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    deletableSnaps = structReporter.getSnapshotsDeletable(poolId)
    deletableClones = structReporter.getClonesDeletable(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=pool, allPools=structReporter.getPools(),
                           snapshots=structReporter.getSnapshots(poolId),
                           clones=structReporter.getClones(poolId),
                           snapsDeletable=deletableSnaps, clonesDeletable=deletableClones,
                           toastCause=toastCause, toast=toastMsg, theme=theme)

@app.route("/UpdatedPoolSnapshots")
def updatedSnapshots():
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/CreateSnapshot", methods = ['POST'])
def createSnapshot():
    poolId = request.args.get("poolId", "")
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
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/CloneSnapshot", methods = ['POST'])
def cloneSnapshot():
    poolId = request.args.get("poolId", "")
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
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/DeleteSnapshot", methods = ['POST'])
def deleteSnapshot():
    poolId = request.args.get("poolId", "")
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
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/DeleteClone", methods = ['POST'])
def deleteClone():
    poolId = request.args.get("poolId", "")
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
    updateAndRefresh(False)
    return poolSnapshots()



@app.route("/SnapshotsSudoModal")
def snapshotsSudoModal():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    reqType = request.args.get("type", None)
    name = request.args.get("name", None)
    if reqType == None or name == None:
        return Response(status=204)
    completionUrl = ""
    commandStatement = ""
    if reqType == "deleteSnap":
        completionUrl = "/DeleteSnapshot?name=" + name + "&poolId=" + poolId
        commandStatement = "delete snapshot " + name
    elif reqType == "deleteClone":
        completionUrl = "/DeleteClone?name=" + name + "&poolId=" + poolId
        commandStatement = "delete clone " + name
    elif reqType == "createSnap":
        completionUrl = "/CreateSnapshot?name=" + name + "&poolId=" + poolId
        commandStatement = "create snapshot " + name
    elif reqType == "cloneSnap":
        completionUrl = "/CloneSnapshot?name=" + name + "&poolId=" + poolId
        commandStatement = "clone snapshot " + name
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/sudoModal.html",
                           user="\"" + SysInterface.getSubprocessUser() + "\"",
                           poolId=poolId,
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           warningMsg="",
                           sudoSwapTarget="#poolSnapshots",
                           pubKey=passwordHandler.getPublicKeyPEM(),
                           theme=theme)


@app.route("/ServerFileSelector", methods = ['POST'])
def fileSelector():
    curDir = request.form.get("currentDir", "/")
    subDirs = SysInterface.getDirectoryInfoIn(curDir)
    files = SysInterface.getFileInfoIn(curDir)
    writeable = SysInterface.getCreatePermission(curDir)
    browseTargetId = request.form.get("browseTargetId", "")
    filenameSelect = request.form.get("filenameSelect", "")
    enableFilenameSelect = request.form.get("enableFilenameSelect", "false") == "true"
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/fileNavModal.html",
                    currentDirectory=curDir,
                    dirList=subDirs,
                    fileList=files,
                    writeable=writeable,
                    browseTargetId=browseTargetId,
                    editableFilename=filenameSelect,
                    enableFilenameSelect=enableFilenameSelect,
                    theme=theme)

@app.route("/ServerCreateDir", methods = ["POST"])
def createServerDir():
    curDir = request.form.get("currentDir", "/")
    newDirName = request.form.get("addDirName", "")
    SysInterface.createDir(curDir, newDirName)
    return fileSelector()






@app.route("/Backups")
def backups():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/BackupsTemplate.html", page="Backups", poolId=poolId, theme=theme)

@app.route("/PoolBackups")
def poolBackups():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/poolBackups.html", curPool=pool,
                            allPools=structReporter.getPools(), backupHosts=backupHandler.getBackupHosts(poolId),
                            toast=None, theme=theme)

def poolBackupsWithToast(toastCause: str, toastMsg: str):
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/poolBackups.html", curPool=pool,
                           allPools=structReporter.getPools(), backupHosts=backupHandler.getBackupHosts(poolId),
                           toastCause=toastCause, toast=toastMsg, theme=theme)

@app.route("/UpdatedBackups")
def updatedBackups():
    updateAndRefresh(False)
    return poolBackups()

@app.route("/AddBackupHost", methods = ['POST'])
def addBackupHost():
    poolId = request.args.get("poolId", "")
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
    if hostType == "ZFS" and '/' not in hostDestPool:
        return poolBackupsWithToast("Failed Adding Host",
            "Target dataset is invalid. Must target a new dataset within an existing pool. E.g. ExistingPool/NewDataset")
    if backupHandler.similarHostExists(poolId, hostType, hostLoc, hostDestPool):
        return poolBackupsWithToast("Failed Adding Host",
            "Host with similar type, location, and (for remote ZFS hosts) destination pool already exists")
    
    backupHandler.addBackupHost(poolId, hostType, hostLoc, hostDestUser, hostDestPool, hostFileFormat)
    updateAndRefresh(False)
    return poolBackups()

@app.route("/RemoveHost", methods = ['POST'])
def removeBackup():
    hostUuid = request.form.get("uuid", "")
    if len(hostUuid) != 0:
        backupHandler.removeBackupHost(hostUuid)
    updateAndRefresh(False)
    return poolBackups()

@app.route("/SendHostSnapshot", methods = ['POST'])
def sendHostSnapshot():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    hostUuid = request.form.get("uuid", "")
    snapshot = request.form.get("snap", "")
    incremental = request.form.get("incremental", None) == 'true'
    cryptPass = request.form.get("cryptPass", b'')
    password = passwordHandler.decrypt(cryptPass)
    
    if password == None:
        return poolBackupsWithToast("Failed Sending Snapshot", "Invalid or stale encrypted password")
    if len(hostUuid) == 0 or len(snapshot) == 0 or incremental == None:
        return poolBackupsWithToast("Failed Sending Snapshot", "Failed to read host, snapshot, or incremental checkbox")
    
    errMsg = backupHandler.sendSnapToHost(poolId, hostUuid, snapshot, incremental, password)
    if errMsg != None:
        return poolBackupsWithToast("Failed Sending Snapshot", errMsg)
    updateAndRefresh(False)
    return poolBackups()

@app.route("/PollBackupJob")
def pollBackupJob():
    poolId = request.args.get("poolId", "")
    hostUuid = request.args.get("uuid", "")

    inProgressSnap = backupHandler.getInProgressSnap(hostUuid)
    status, completionPercent = backupHandler.pollBackupJob(hostUuid)
    pool = structReporter.getPool(poolId)
    if completionPercent == "Done":
        updateAndRefresh(False)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    # TODO: Send toast on failure status
    return render_template("/templates/statusComponents/jobProgressBar.html",
                           percentComplete=completionPercent, inProgressSnap=inProgressSnap,
                           hostUuid=hostUuid, curPool=pool, theme=theme)

@app.route("/CancelBackupJob")
def cancelBackupJob():
    hostUuid = request.args.get("uuid", "")
    backupHandler.cancelBackupJob(hostUuid)
    return pollBackupJob()

@app.route("/BackupCancelConfirmationModal")
def cancelModal():
    hostUuid = request.args.get("uuid", "")
    poolId = request.args.get("poolId", "")
    swapTarget = "#backupProgressIndicator-" + hostUuid
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/statusComponents/confirmationModal.html",
                           confirmAction="cancel backup job in progress", confirmSwapTarget=swapTarget,
                           confirmURL="/CancelBackupJob?uuid=" + hostUuid + "&poolId=" + poolId, theme=theme)

@app.route("/BackupsSudoModal", methods = ['POST'])
def backupsSudoModal():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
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
        completionUrl = "/SendHostSnapshot?poolId=" + poolId
        commandStatement = "send snapshot " + snapshot
        warningMsg = "For the duration of backup, the sudo user will receive ZFS-delegated permissions for send, snapshot, and hold"
        swapTarget="#poolBackups"
        redType = "htmx"
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/sudoModal.html",
                           user="\"" + SysInterface.getSubprocessUser() + "\"",
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           uuid=hostUuid,
                           snap=snapshot,
                           incremental=incremental,
                           poolId=poolId,
                           fromSnap=fromSnap,
                           warningMsg=warningMsg,
                           sudoSwapTarget=swapTarget,
                           type=redType,
                           pubKey=passwordHandler.getPublicKeyPEM(),
                           theme=theme)





@app.route("/ChronoBrowser")
def chronoBrowser():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/chronoBrowserTemplate.html", page="ChronoBrowser", poolId=poolId, theme=theme)

@app.route("/PoolChronoBrowser")
def poolChronoBrowser():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/chronoBrowserComponents/chronoBrowser.html", curPool=pool,
                           allPools=structReporter.getPools(), toast=None, theme=theme)

@app.route("/UpdatedChronoBrowser")
def updatedChronoBrowser():
    updateAndRefresh(True)
    return poolChronoBrowser()

@app.route("/SnapshotBrowser", methods = ["POST"])
def snapshotBrowser():
    poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    snapshots = structReporter.getSnapshots(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/chronoBrowserComponents/tableSnapshotBrowser.html", curPool=pool,
                           snapshots=snapshots, theme=theme)

@app.route('/ChronoFileBrowser', methods=['POST'])
def chronoFileBrowser():
    poolId = request.form.get("poolId", "")
    pool = structReporter.getPool(poolId)
    leftSnap = request.form.get("leftSnap", "")
    rightSnap = request.form.get("rightSnap", "")
    currentDir = request.form.get("currentDir")

    lSnapName = leftSnap.split('@')[1] if '@' in leftSnap else "Current"
    leftSnapDir = ZfsUtil.getDirInSnapshot(pool.mountpoint, leftSnap, currentDir)
    rSnapName = rightSnap.split('@')[1] if '@' in rightSnap else "Current"
    rightSnapDir = ZfsUtil.getDirInSnapshot(pool.mountpoint, rightSnap, currentDir)
    
    leftDirInfo, leftFileInfo = SysInterface.getDirContents(leftSnapDir)
    rightDirInfo, rightFileInfo = SysInterface.getDirContents(rightSnapDir)
    dirs, files = SysInterface.compareDirAndFiles(leftDirInfo, rightDirInfo, leftFileInfo, rightFileInfo)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/chronoBrowserComponents/chronoFileBrowser.html",
                           currentDirectory=currentDir, curPool=pool, leftSnap=leftSnap, lSnapName=lSnapName,
                           rightSnap=rightSnap, rSnapName=rSnapName, dirList=dirs.values(), fileList=files.values(), theme=theme)

@app.route('/ChronoDiff', methods=['GET'])
def chronoDiff():
    poolId = request.args.get("poolId", "")
    pool = structReporter.getPool(poolId)
    leftSnap = request.args.get("leftSnap", "")
    rightSnap = request.args.get("rightSnap", "")
    targetFile = request.args.get("targetFile", "")

    lSnapName = leftSnap.split('@')[1] if '@' in leftSnap else "Current"
    leftSnapDir = ZfsUtil.getDirInSnapshot(pool.mountpoint, leftSnap, targetFile)
    rSnapName = rightSnap.split('@')[1] if '@' in rightSnap else "Current"
    rightSnapDir = ZfsUtil.getDirInSnapshot(pool.mountpoint, rightSnap, targetFile)

    diffGen = SysInterface.buildDiffGenerator(leftSnapDir, rightSnapDir)
    
    res = Response(diffGen(), mimetype='application/octet-stream')
    res.headers['Content-Disposition'] = 'attachment;filename=' + lSnapName + "--" + rSnapName + "_" + targetFile.split('/')[-1]
    return res

@app.route('/ChronoCherryPick', methods=['POST'])
def chronoCopy():
    poolId = request.form.get("poolId", "")
    pool = structReporter.getPool(poolId)
    originSnap = request.form.get("snap", "")
    targetFile = request.form.get("targetFile", "")
    destinationDir = request.form.get("destDir", "")
    snapFileLoc = ZfsUtil.getDirInSnapshot(pool.mountpoint, originSnap, targetFile)

    if Path(destinationDir).is_file():
        success = False
        toast = "Failed to copy to " + destinationDir + ". Target already exists"
    else:
        success = SysInterface.copyTo(snapFileLoc, destinationDir)
        toast = "Successfully copied" + targetFile + " to " + destinationDir if success else "Failed to copy " + targetFile + " to " + destinationDir
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/statusComponents/toast.html", toastCause="Cherry Pick Succeeded" if success else "Cherry Pick Failed",
                           toast=toast, theme=theme)

@app.route('/ChronoDownload', methods=['GET'])
def chronoDownload():
    poolId = request.args.get("poolId", "")
    pool = structReporter.getPool(poolId)
    selSnap = request.args.get("selSnap", "")
    targetFile = request.args.get("targetFile", "")

    snapName = selSnap.split('@')[1] if '@' in selSnap else "Current"
    selSnapDir = ZfsUtil.getDirInSnapshot(pool.mountpoint, selSnap, targetFile)

    fileGen = SysInterface.buildFileGenerator(selSnapDir)
    
    res = Response(fileGen(), mimetype='application/octet-stream')
    res.headers['Content-Disposition'] = 'attachment;filename=' + snapName + "_" + targetFile.split('/')[-1]
    res.headers['Content-Length'] = str(SysInterface.getFileSizeBytes(selSnapDir))
    return res





@app.route('/Settings', methods=['GET'])
def settingsMenu():
    globalConfig = ConfigManager.getGlobalConfigState()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/SettingsTemplate.html", configState=globalConfig, theme=theme)

@app.route('/SaveSettings', methods=['PUT'])
def saveSettings():
    config = ConfigManager.getConfigFromJsonStr(request.data)
    ConfigManager.writeGlobalConfig(config)
    ConfigManager.invalidateCache()
    return jsonify({'message': 'Global config updated successfully'}), 200





@app.errorhandler(NoPoolsFoundError)
def handleNoPools(e: NoPoolsFoundError):
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template('templates/NoPools.html', theme=theme), 500





@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico')
