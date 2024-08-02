import logging
import os

from errorHistory import StatusHistory
from flask import Flask, Response, render_template, request, redirect, send_from_directory

from rsaUtil import RSAUtil
from zfsInterface import ZfsInterface
from sysInterface import CompDirInfo, CompFileInfo, SysInterface

app = Flask(__name__, static_folder="static", template_folder="templates/..")
app.jinja_env.globals.update(zip=zip)
eventHistory: StatusHistory = StatusHistory(os.path.join(app.root_path, 'MonitorJob/StatusFilesWorkspace'))
zfsHandler: ZfsInterface = ZfsInterface(os.path.join(app.root_path, 'MonitorJob/StatusFilesWorkspace'), eventHistory)
passwordHandler: RSAUtil = RSAUtil()



@app.route("/")
def home():
    return redirect("/Usage")

@app.route("/Usage")
def usage():
    selPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/UsageTemplate.html", page="Usage", pool=selPool)

@app.route("/StaticUsageGraph/<string:graphName>")
def usageGraph(graphName):
    return send_from_directory(zfsHandler.getUsageGraphDir(), graphName)

@app.route("/PoolUsage")
def poolUsage():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    directories = storageStatus[selectedPool].dirTree.getNodesAtDepth(3)
    directories.sort(key=lambda dir : dir.usage, reverse=True)
    return render_template("templates/statusComponents/poolUsage.html", curPool=selectedPool, usageDataString=zfsHandler.getUsageDataStr(selectedPool),
                           poolNames=storageStatus.keys(), mountPoint=storageStatus[selectedPool].mount,
                           directories=directories, statusSalt=str(zfsHandler.getUpdatedTime()))

@app.route("/UpdatedPoolUsage")
def updatedUsage():
    zfsHandler.updateStorageStatus(True)
    return poolUsage()




@app.route("/Status")
def status():
    selPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/StatusTemplate.html", page="Status", pool=selPool)

@app.route("/PoolStatus")
def poolStatus():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    historyJsons, _ = eventHistory.getHistoryJson(selectedPool)
    return render_template("templates/statusComponents/poolStatus.html",
                           curPool=selectedPool, poolNames=storageStatus.keys(),
                           historyJsons=historyJsons, poolStatuses=storageStatus)

@app.route("/UpdatedPoolStatus")
def updatedStatus():
    zfsHandler.updateStorageStatus(False)
    return poolStatus()




@app.route("/Snapshots")
def snapshots():
    selPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/SnapshotsTemplate.html", page="Snapshots", pool=selPool)

@app.route("/PoolSnapshots")
def poolSnapshots():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", "")
    if len(selectedPool) == 0:
        selectedPool = request.form.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=selectedPool, poolNames=storageStatus.keys(),
                           snapshots=storageStatus[selectedPool].snapshots,
                           clones=storageStatus[selectedPool].clones,
                           curRefer=storageStatus[selectedPool].referStr,
                           toast=None)

@app.route("/UpdatedPoolSnapshots")
def updatedSnapshots():
    zfsHandler.updateStorageStatus(False)
    return poolSnapshots()

@app.route("/CreateSnapshot", methods = ['POST'])
def createSnapshot():
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Creation", "Invalid or stale encrypted password")
    if not ZfsInterface.isValidSnapshotName(name):
        return poolSnapshotsWithToast("Failed Snapshot Creation", "Snapshot name " + name + " is invalid")  
    if zfsHandler.snapshotNameExists(name):
        return poolSnapshotsWithToast("Failed Snapshot Creation", "Snapshot with name " + name + " already exists")
    
    errMsg = zfsHandler.runCreateSnapshot(name, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Snapshot Creation", errMsg)
    return poolSnapshots()

@app.route("/CloneSnapshot", methods = ['POST'])
def cloneSnapshot():
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Invalid or stale encrypted password")
    if not ZfsInterface.isValidSnapshotName(name):
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Snapshot name " + name + " is invalid")  
    if not zfsHandler.snapshotNameExists(name):
        return poolSnapshotsWithToast("Failed Snapshot Cloning", "Snapshot with name " + name + " does not exist")
    
    cloneName = zfsHandler.generateCloneNameForSnap(name)
    errMsg = zfsHandler.runCloneSnapshot(name, cloneName, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Snapshot Cloning", errMsg)
    return poolSnapshots()

@app.route("/DeleteSnapshot", methods = ['POST'])
def deleteSnapshot():
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None:
        return poolSnapshotsWithToast("Failed Snapshot Deletion", "Invalid or stale encrypted password")
    if not ZfsInterface.isValidSnapshotName(name):
        return poolSnapshotsWithToast("Failed Snapshot Deletion", "Snapshot name " + name + " is invalid")  
    if not zfsHandler.snapshotNameExists(name):
        return poolSnapshotsWithToast("Failed Snapshot Deletion", "Snapshot with name " + name + " does not exist")
    
    errMsg = zfsHandler.runDestroySnap(name, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Snapshot Deletion", errMsg)
    return poolSnapshots()

@app.route("/DeleteClone", methods = ['POST'])
def deleteClone():
    name = request.args.get("name", None)
    password = passwordHandler.decrypt(request.form.get("cryptPass", b''))
    
    if password == None:
        return poolSnapshotsWithToast("Failed Clone Deletion", "Invalid or stale encrypted password")
    if not ZfsInterface.isValidCloneName(name):
        return poolSnapshotsWithToast("Failed Clone Deletion", "Clone name " + name + " is invalid")  
    if not zfsHandler.cloneNameExists(name):
        return poolSnapshotsWithToast("Failed Clone Deletion", "Clone with name " + name + " does not exist")
    
    errMsg = zfsHandler.runDestroyClone(name, password)
    if errMsg != None:
        return poolSnapshotsWithToast("Failed Clone Deletion", errMsg)
    return poolSnapshots()

def poolSnapshotsWithToast(toastCause: str, toastMsg: str):
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=selectedPool, poolNames=storageStatus.keys(),
                           snapshots=storageStatus[selectedPool].snapshots,
                           clones=storageStatus[selectedPool].clones,
                           curRefer=storageStatus[selectedPool].referStr,
                           toastCause=toastCause, toast=toastMsg)



@app.route("/SnapshotsSudoModal")
def snapshotsSudoModal():
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    reqType = request.args.get("type", None)
    name = request.args.get("name", None)
    if reqType == None or name == None:
        return Response(status=204)
    completionUrl = ""
    commandStatement = ""
    if reqType == "deleteSnap":
        completionUrl = "/DeleteSnapshot?name=" + name
        commandStatement = "delete snapshot " + name
    elif reqType == "deleteClone":
        completionUrl = "/DeleteClone?name=" + name
        commandStatement = "delete clone " + name
    elif reqType == "createSnap":
        completionUrl = "/CreateSnapshot?name=" + name
        commandStatement = "create snapshot " + name
    elif reqType == "cloneSnap":
        completionUrl = "/CloneSnapshot?name=" + name
        commandStatement = "clone snapshot " + name
    return render_template("templates/statusComponents/sudoModal.html",
                           user="\"" + ZfsInterface.getSubprocessUser() + "\"",
                           pool=selectedPool,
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
    selPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("/templates/BackupsTemplate.html", page="Backups", pool=selPool)

@app.route("/PoolBackups")
def poolBackups():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/statusComponents/poolBackups.html", curPool=selectedPool,
                            poolNames=storageStatus.keys(), backupHosts=zfsHandler.getBackupHosts(),
                            snapSizes=zfsHandler.snapSizes[selectedPool], toast=None)

def poolBackupsWithToast(toastCause: str, toastMsg: str):
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/statusComponents/poolBackups.html", curPool=selectedPool,
                           poolNames=storageStatus.keys(), backupHosts=zfsHandler.getBackupHosts(),
                           snapSizes=zfsHandler.snapSizes[selectedPool], toastCause=toastCause, toast=toastMsg)

@app.route("/UpdatedBackups")
def updatedBackups():
    zfsHandler.updateStorageStatus(False)
    return poolBackups()

@app.route("/AddBackupHost", methods = ['POST'])
def addBackupHost():
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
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
    
    zfsHandler.addBackupHost(selectedPool, hostType, hostLoc, hostType == "ZFS",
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
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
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
        completionUrl = "/SendHostSnapshot" #?uuid=" + hostUuid + "&snap=" + snapshot + "&incremental=" + incremental + "&pool=" + selectedPool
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
                           user="\"" + ZfsInterface.getSubprocessUser() + "\"",
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           uuid=hostUuid,
                           snap=snapshot,
                           incremental=incremental,
                           pool=selectedPool,
                           fromSnap=fromSnap,
                           warningMsg=warningMsg,
                           sudoSwapTarget=swapTarget,
                           type=redType,
                           pubKey=passwordHandler.getPublicKeyPEM())
    
@app.route("/downloadBackupFile", methods = ['POST'])
def downloadBackupFile():
    selectedPool = request.json["pool"]
    snapshot = request.json["snap"]
    fromSnap = request.json["fromSnap"]
    cryptPass = request.json["cryptPass"]
    password = passwordHandler.decrypt(cryptPass)
    backupProc = zfsHandler.sendSnapToStream(selectedPool, snapshot, fromSnap, password)
    def generateBackupStream():
        for line in backupProc.stdout:
            yield line
    return app.response_class(generateBackupStream(), mimetype='application/gzip')



@app.route("/ChronoBrowser")
def chronoBrowser():
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/chronoBrowserTemplate.html", page="ChronoBrowser", pool=selectedPool)

@app.route("/PoolChronoBrowser")
def poolChronoBrowser():
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/chronoBrowserComponents/chronoBrowser.html", curPool=selectedPool, poolNames=zfsHandler.getStorageStatus().keys(), toast=None)

@app.route("/UpdatedChronoBrowser")
def updatedChronoBrowser():
    zfsHandler.updateStorageStatus(False)
    return poolChronoBrowser()

@app.route("/SnapshotBrowser", methods = ["POST"])
def snapshotBrowser():
    selectedPool = request.form.get("pool", zfsHandler.getDefaultPool())
    storageStatus = zfsHandler.getStorageStatus()
    snapshots = storageStatus[selectedPool].snapshots
    return render_template("templates/chronoBrowserComponents/tableSnapshotBrowser.html", curPool=selectedPool,
                           snapshots=snapshots)

@app.route('/ChronoFileBrowser', methods=['POST'])
def chronoFileBrowser():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.form.get("pool", zfsHandler.getDefaultPool())
    leftSnap = request.form.get("leftSnap", "")
    rightSnap = request.form.get("rightSnap", "")
    currentDir = request.form.get("currentDir")

    poolMnt = storageStatus[selectedPool].mount
    leftSnapSplit = leftSnap.split('@')
    if len(leftSnapSplit) < 2:
        leftSnapDir = poolMnt + currentDir
        lSnapName = "Current"
    else:
        leftSnapMntExt = "" if len(leftSnapSplit[0].split('/')) < 2 else '/'.join(leftSnapSplit[0].split('/')[1:])
        leftSnapDir = os.path.join(poolMnt, leftSnapMntExt, ".zfs/snapshot", leftSnapSplit[1] + currentDir)
        lSnapName = leftSnapSplit[1]
    rightSnapSplit = rightSnap.split('@')
    if len(rightSnapSplit) < 2:
        rightSnapDir = poolMnt + currentDir
        rSnapName = "Current"
    else:
        rightSnapMntExt = "" if len(rightSnapSplit[0].split('/')) < 2 else '/'.join(rightSnapSplit[0].split('/')[1:])
        rightSnapDir = os.path.join(poolMnt, rightSnapMntExt, ".zfs/snapshot", rightSnapSplit[1] + currentDir)
        rSnapName = rightSnapSplit[1]
    
    leftSubDirs = []
    leftFiles = []
    try:
        leftSubDirs = SysInterface.getDirectoryInfoIn(leftSnapDir)
        leftFiles = SysInterface.getFileInfoIn(leftSnapDir)
    except:
        pass

    rightSubDirs = []
    rightFiles = []
    try:
        rightSubDirs = SysInterface.getDirectoryInfoIn(rightSnapDir)
        rightFiles = SysInterface.getFileInfoIn(rightSnapDir)
    except:
        pass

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

    return render_template("/templates/chronoBrowserComponents/chronoFileBrowser.html",
                           currentDirectory=currentDir, pool=selectedPool, leftSnap=leftSnap, lSnapName=lSnapName, rightSnap=rightSnap, rSnapName=rSnapName, dirList=dirs.values(), fileList=files.values())


@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico')

@app.route('/spinner.svg')
def spinner():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'spinner.svg')