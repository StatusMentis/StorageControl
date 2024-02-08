import os

from flask import Flask, Response, render_template, request, redirect, send_from_directory

from rsaUtil import RSAUtil
from zfsInterface import ZfsInterface

app = Flask(__name__, static_folder="static", template_folder="templates/..")
zfsHandler: ZfsInterface = ZfsInterface(os.path.join(app.root_path, 'MonitorJob/StatusFilesWorkspace'))
passwordHandler: RSAUtil = RSAUtil()



@app.route("/")
def home():
    return redirect("/Usage")

@app.route("/Usage")
def usage():
    return render_template("templates/UsageTemplate.html", page="Usage")

@app.route("/UsageGraph/<string:graphName>")
def usageGraph(graphName):
    return send_from_directory(zfsHandler.getUsageGraphDir(), graphName)

@app.route("/PoolUsage")
def poolUsage():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    directories = storageStatus[selectedPool].dirTree.getNodesAtDepth(3)
    directories.sort(key=lambda dir : dir.usage, reverse=True)
    return render_template("templates/statusComponents/poolUsage.html", curPool=selectedPool,
                           poolNames=storageStatus.keys(), mountPoint=storageStatus[selectedPool].mount,
                           directories=directories, statusSalt=str(zfsHandler.getUpdatedTime()))

@app.route("/UpdatedPoolUsage")
def updatedUsage():
    zfsHandler.updateStorageStatus()
    return poolUsage()




@app.route("/Status")
def status():
    return render_template("templates/StatusTemplate.html", page="Status")

@app.route("/PoolStatus")
def poolStatus():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/statusComponents/poolStatus.html",
                           curPool=selectedPool, poolNames=storageStatus.keys(),
                           poolStatuses=storageStatus)

@app.route("/UpdatedPoolStatus")
def updatedStatus():
    zfsHandler.updateStorageStatus()
    return poolStatus()




@app.route("/Snapshots")
def snapshots():
    return render_template("templates/SnapshotsTemplate.html", page="Snapshots")

@app.route("/PoolSnapshots")
def poolSnapshots():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=selectedPool, poolNames=storageStatus.keys(),
                           snapshots=storageStatus[selectedPool].snapshots,
                           clones=storageStatus[selectedPool].clones,
                           curRefer=storageStatus[selectedPool].referStr,
                           toast=None)

@app.route("/UpdatedPoolSnapshots")
def updatedSnapshots():
    zfsHandler.updateStorageStatus()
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

@app.route("/GetSudoModal")
def sudoModal():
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
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           pubKey=passwordHandler.getPublicKeyPEM())



@app.route("/Backups")
def backups():
    return render_template("/templates/BackupsTemplate.html", page="Backups")

@app.route("/PoolBackups")
def poolBackups():
    storageStatus = zfsHandler.getStorageStatus()
    selectedPool = request.args.get("pool", zfsHandler.getDefaultPool())
    return render_template("templates/statusComponents/poolBackups.html", curPool=selectedPool, poolNames=storageStatus.keys(), backupHosts=zfsHandler.getBackupHosts())

@app.route("/UpdatedBackups")
def updatedBackups():
    zfsHandler.updateStorageStatus()
    return poolBackups()



@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico')

@app.route('/spinner.svg')
def spinner():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'spinner.svg')