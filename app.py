import os, subprocess, time, pickle, base64, datetime
from typing import Dict, Set

from flask import Flask, Response, render_template, request, redirect, send_from_directory

from MonitorJob import sharedSummaryClasses
from rsaUtil import RSAUtil

app = Flask(__name__, static_folder="static", template_folder="templates/..")
STATUS_FILE_WORKSPACE = os.path.join(app.root_path, 'MonitorJob/StatusFilesWorkspace')

StorageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = []
StatusUpdated = time.time()
PasswordHandler: RSAUtil = RSAUtil()


def updateStorageStatus():
    _ = subprocess.run("./MonitorJob/updateStatus.sh")
    readStorageStatus()

def getSubprocessUser() -> str:
    return subprocess.run(['id', '-u', '-n'], stdout=subprocess.PIPE).stdout.decode('utf-8').strip()

class SummaryUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        renamed_module = module
        if module == "sharedSummaryClasses":
            renamed_module = "MonitorJob.sharedSummaryClasses"
        return super(SummaryUnpickler, self).find_class(renamed_module, name)


    def renamed_load(file_obj):
        return SummaryUnpickler(file_obj).load()

def readStorageStatus():
    global StorageStatus
    global StatusUpdated

    with open(STATUS_FILE_WORKSPACE + "/summary.json", "rb") as f:
        StorageStatus = SummaryUnpickler.renamed_load(f)
    StatusUpdated = time.time()

def runDestroySnap(name: str, password: str):
    sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'destroy', name], stdin=subprocess.PIPE)
    sudoProc.communicate(password.encode())

def runDestroyClone(name: str, password: str):
    sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'unmount', '-f', name], stdin=subprocess.PIPE)
    sudoProc.communicate(password.encode())
    sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'destroy', name], stdin=subprocess.PIPE)
    sudoProc.communicate(password.encode())

def runCreateSnapshot(name: str, password: str):
    sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'snapshot', name], stdin=subprocess.PIPE)
    sudoProc.communicate(password.encode())

def runCloneSnapshot(snapName: str, cloneName: str, password: str):
    sudoProc = subprocess.Popen(['sudo', '-S', 'zfs', 'clone', snapName, cloneName], stdin=subprocess.PIPE)
    sudoProc.communicate(password.encode())

@app.before_first_request
def initialize():
    readStorageStatus()

@app.route("/")
def home():
    return redirect("/Usage")



@app.route("/Usage")
def usage():
    return render_template("templates/UsageTemplate.html", page="Usage")

@app.route("/UsageGraph/<string:graphName>")
def usageGraph(graphName):
    return send_from_directory(STATUS_FILE_WORKSPACE, graphName)

@app.route("/PoolUsage")
def poolUsage():
    selectedPool = request.args.get("pool", next(iter(StorageStatus.keys())))
    directories = StorageStatus[selectedPool].dirTree.getNodesAtDepth(3)
    directories.sort(key=lambda dir : dir.usage, reverse=True)
    return render_template("templates/statusComponents/poolUsage.html", curPool=selectedPool,
                           poolNames=StorageStatus.keys(), mountPoint=StorageStatus[selectedPool].mount,
                           directories=directories, statusSalt=str(StatusUpdated))

@app.route("/UpdatedPoolUsage")
def updatedUsage():
    updateStorageStatus()
    return poolUsage()




@app.route("/Status")
def status():
    return render_template("templates/StatusTemplate.html", page="Status")

@app.route("/PoolStatus")
def poolStatus():
    selectedPool = request.args.get("pool", next(iter(StorageStatus.keys())))
    return render_template("templates/statusComponents/poolStatus.html",
                           curPool=selectedPool, poolNames=StorageStatus.keys(),
                           poolStatuses=StorageStatus)

@app.route("/UpdatedPoolStatus")
def updatedStatus():
    updateStorageStatus()
    return poolStatus()




@app.route("/Snapshots")
def snapshots():
    return render_template("templates/SnapshotsTemplate.html", page="Snapshots")

@app.route("/PoolSnapshots")
def poolSnapshots():
    selectedPool = request.args.get("pool", next(iter(StorageStatus.keys())))
    return render_template("templates/statusComponents/poolSnapshots.html",
                           curPool=selectedPool, poolNames=StorageStatus.keys(),
                           snapshots=StorageStatus[selectedPool].snapshots,
                           clones=StorageStatus[selectedPool].clones,
                           curRefer=StorageStatus[selectedPool].referStr)

@app.route("/UpdatedPoolSnapshots")
def updatedSnapshots():
    updateStorageStatus()
    return poolSnapshots()

@app.route("/CreateSnapshot", methods = ['POST'])
def createSnapshot():
    name = request.args.get("name", None)
    password = PasswordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None or name == None or '@' not in name:
        return poolSnapshots()
    poolName, snapshotName = name.split('@', maxsplit=1)
    if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
        return poolSnapshots()
    runCreateSnapshot(name, password)
    updateStorageStatus()
    return poolSnapshots()

@app.route("/CloneSnapshot", methods = ['POST'])
def cloneSnapshot():
    name = request.args.get("name", None)
    password = PasswordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None or name == None or '@' not in name:
        return poolSnapshots()
    poolName, snapshotName = name.split('@', maxsplit=1)
    if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
        return poolSnapshots()
    
    cloneName = poolName + "/" + snapshotName + "Clone"
    
    runCloneSnapshot(name, cloneName, password)
    updateStorageStatus()
    return poolSnapshots()

@app.route("/DeleteSnapshot", methods = ['POST'])
def deleteSnapshot():
    name = request.args.get("name", None)
    password = PasswordHandler.decrypt(request.form.get("cryptPass", b''))

    if password == None or name == None or '@' not in name:
        return poolSnapshots()
    poolName, snapshotName = name.split('@', maxsplit=1)
    if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
        return poolSnapshots()
    
    runDestroySnap(name, password)
    updateStorageStatus()
    return poolSnapshots()

@app.route("/DeleteClone", methods = ['POST'])
def deleteClone():
    name = request.args.get("name", None)
    password = PasswordHandler.decrypt(request.form.get("cryptPass", b''))
    
    if password == None or name == None or '/' not in name:
        return poolSnapshots()
    poolName, snapshotName = name.split('/', maxsplit=1)
    if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
        return poolSnapshots()
    
    runDestroyClone(name, password)
    updateStorageStatus()
    return poolSnapshots()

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
                           user="\"" + getSubprocessUser() + "\"",
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           pubKey=PasswordHandler.getPublicKeyPEM())



@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico')

@app.route('/spinner.svg')
def spinner():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'spinner.svg')