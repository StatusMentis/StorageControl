import os, subprocess, time, pickle
from typing import Dict

from flask import Flask, render_template, request, redirect, send_from_directory

from MonitorJob import sharedSummaryClasses

app = Flask(__name__, static_folder="static", template_folder="templates/..")
STATUS_FILE_WORKSPACE = os.path.join(app.root_path, 'MonitorJob/StatusFilesWorkspace')

StorageStatus: Dict[str, sharedSummaryClasses.PoolSummary] = []
StatusUpdated = time.time()


def updateStorageStatus():
    _ = subprocess.run("./MonitorJob/updateStatus.sh")
    readStorageStatus()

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

def runDeleteSnapshot(name: str):
    _ = subprocess.run(["./ModificationUtilities/deleteSnapshot.sh", name])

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
                           curPool=selectedPool, poolNames=StorageStatus.keys(), poolStatuses=StorageStatus)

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
                           curPool=selectedPool, poolNames=StorageStatus.keys(), snapshots=StorageStatus[selectedPool].snapshots)

@app.route("/UpdatedPoolSnapshots")
def updatedSnapshots():
    updateStorageStatus()
    return poolSnapshots()

@app.route("/DeleteSnapshot")
def deleteSnapshot():
    name = request.args.get("name", None)
    if name == None or '@' not in name:
        return poolSnapshots()
    poolName, snapshotName = name.split('@', maxsplit=1)
    if snapshotName == None or poolName == None or len(snapshotName) == 0 or len(poolName) == 0:
        return poolSnapshots()
    runDeleteSnapshot()
    updateStorageStatus()
    return poolSnapshots()


@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico')

@app.route('/spinner.svg')
def spinner():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'spinner.svg')