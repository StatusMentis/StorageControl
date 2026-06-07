from datetime import timedelta
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit

from configManager import ConfigManager
from userManager import UserManager
from dbManager.DBManager import DBManager
from flask import Flask, Response, jsonify, render_template, request, redirect, send_from_directory, flash
from flask_login import LoginManager, current_user, login_user, logout_user, login_required

from exceptions import NoPoolsFoundError
from hostManager import HostManager
from journalists.BackupWriter import BackupWriter
from journalists.Util import toTimeString, toSizeString
from reporters.backupReporter import BackupReporter
from reporters.contentsReporter import ContentsReporter
from reporters.endpointReporter import EndpointReporter
from reporters.structureReporter import StructureReporter
from reporters.statusReporter import StatusReporter
from backupManager import BackupManager
from sysInterface import SysInterface
from themes import Theme
from zfsUtil import ZfsUtil
import datetime

app = Flask(__name__, static_folder="static", template_folder="templates/..")
app.jinja_env.globals.update(zip=zip)
app.jinja_env.globals.update(toTimeString=toTimeString)
app.jinja_env.globals.update(toSizeString=toSizeString)

app.config['SECRET_KEY'] = secrets.token_hex(32)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

dbm: DBManager = ConfigManager.getDBManager()
structReporter: StructureReporter = StructureReporter(dbm, timedelta(seconds=10).total_seconds())
contReporter: ContentsReporter = ContentsReporter(dbm, timedelta(seconds=10).total_seconds())
statReporter: StatusReporter = StatusReporter(dbm, timedelta(seconds=10).total_seconds())
backupHandler: BackupManager = BackupManager(BackupReporter(dbm, timedelta(seconds=10).total_seconds()), structReporter, BackupWriter(dbm))
hostManager: HostManager = HostManager(EndpointReporter(dbm, timedelta(seconds=10).total_seconds()), BackupWriter(dbm), statReporter)
userManager: UserManager = UserManager(dbm, timedelta(seconds=10).total_seconds())


@app.before_request
def update_status_first():
    app.before_request_funcs[None].remove(update_status_first)
    updateAndRefresh(True)

def updateAndRefresh(updateDU: bool, triggerAll=False):
    ZfsUtil.updateLocalStorageStatus(updateDU)
    structReporter.invalidateCache()
    contReporter.invalidateCache()
    statReporter.invalidateCache()
    backupHandler.invalidateCache()
    ConfigManager.invalidateCache()
    userManager.invalidateCache()
    if triggerAll:
        hostManager.updateOthers()

@app.route("/")
def home():
    return redirect("/Usage")

@app.route("/Update", methods=['GET'])
@login_required
def update():
    updateAndRefresh(True)
    return Response(status=204)

@app.route("/Heartbeat", methods=['GET'])
def heartbeat():
    return Response(status=204)



@login_manager.user_loader
def load_user(id):
    return userManager.getUserById(id)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect('/Usage')
    
    if request.method == "POST":
        username = request.form.get("login-username")
        password = request.form.get("login-password")
        if len(username) == 0 or len(password) == 0:
            flash('Invalid username or password')
            return redirect('/login')
        user = userManager.getUserByName(username)
        if user is None or not user.check_password(password):
            flash('Invalid username or password')
            return redirect('/login')
        if not login_user(user):
            flash('Login failed. Account may be suspended or logged in elsewhere')
            return redirect('/login')
        next_page = request.args.get('next')
        if not next_page or urlsplit(next_page).netloc != '':
            next_page = '/Usage'
        return redirect(next_page)

    next_page = request.args.get('next')
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template('templates/loginTemplate.html', title='Sign In', next_page=next_page, theme=theme)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect('/Usage')
    
    if request.method == "POST":
        username = request.form.get("signup-username", "")
        password = request.form.get("signup-password", "")
        passConfirm = request.form.get("signup-confirm-password", "")
        acctKey = request.form.get("signup-key", "")
        if len(username) == 0 or len(password) == 0 or len(passConfirm) == 0 or password != passConfirm:
            flash('Invalid username, password, or password confirmation')
            return redirect('/register')
        user = userManager.getUserByName(username)
        if user is not None:
            flash('Username taken')
            return redirect('/register')
        if userManager.getUserCount() > 0 and (acctKey != ConfigManager.getAcctCreationKey() and acctKey != ConfigManager.getAdminCreationKey()):
            flash("Invalid account creation key")
            return redirect('/register')
        if userManager.createUser(username, password, 0 if userManager.getUserCount() == 0 or acctKey == ConfigManager.getAdminCreationKey() else 1) is None:
            flash('Failed to create user')
            return redirect('/register')
        ConfigManager.rotateCreationKeys()
        flash('Successfully created user ' + username + ". Please log in now")
        userManager.invalidateCache()
        return redirect('/login')
    
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template('templates/registerTemplate.html', title='Sign Up', require_acct_key=(userManager.getUserCount() > 0), theme=theme)

@app.route('/logout')
def logout():
    logout_user()
    return redirect('/login')


@app.route("/Usage")
@login_required
def usage():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    selPool = structReporter.getPool(poolId)

    sort = request.args.get("sort", "sizeDown")
    directories = getSortedDirectories(sort, poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/UsageTemplate.html", page="Usage", poolId=poolId, curPool=selPool, 
                           usageDataString=contReporter.getLatestPoolUsageStr(poolId), allPools=structReporter.getActivePools(), 
                           mountPoint=selPool.mountpoint, directories=directories, directorySort=sort, theme=theme, 
                           toast=None, toastCause=None)

@app.route("/PoolUsage")
@login_required
def poolUsage():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    selPool = structReporter.getPool(poolId)

    sort = request.args.get("sort", "sizeDown")
    directories = getSortedDirectories(sort, poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/allUsageComponents.html", curPool=selPool, 
                           usageDataString=contReporter.getLatestPoolUsageStr(poolId), mountPoint=selPool.mountpoint, 
                           directories=directories, directorySort=sort, theme=theme, toast=None, toastCause=None)

@app.route("/PoolUsageSummaryGraph")
@login_required
def poolUsageSummaryGraph():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    selPool = structReporter.getPool(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/usageSummaryGraph.html", curPool=selPool, 
                           usageDataString=contReporter.getLatestPoolUsageStr(poolId), theme=theme)

@app.route("/PoolUsageDirectoryTable")
@login_required
def poolUsageDirectoryTable():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    selPool = structReporter.getPool(poolId)

    sort = request.args.get("sort", "sizeDown")
    directories = getSortedDirectories(sort, poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/directoryBreakdownTable.html", curPool=selPool, mountPoint=selPool.mountpoint, 
                           directories=directories, directorySort=sort, theme=theme)

def getSortedDirectories(sort: str, poolId: str):
    directories = contReporter.getPoolDirectories(poolId, ConfigManager.getUsageTreeDepth())
    if "size" in sort:
        directories.sort(key=lambda dir : dir.size, reverse=("Down" in sort))
    elif "modified" in sort:
        directories.sort(key=lambda dir : dir.timeMod, reverse=("Down" in sort))
    else:
        directories.sort(key=lambda dir : dir.name, reverse=("Down" in sort))
    return directories

@app.route("/UpdatedPoolUsage")
@login_required
def updatedUsage():
    updateAndRefresh(True, True)
    return poolUsage()




@app.route("/Status")
@login_required
def status():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    pool = structReporter.getPool(poolId)

    poolStatuses = statReporter.getRecentStatusTree(poolId)
    historyJsons = statReporter.getHistoryJson(poolId)
    lifetimeErrors = statReporter.getLifetimeErrorMap(poolId)
    timestamp = datetime.datetime.now().isoformat()

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/StatusTemplate.html", page="Status", poolId=poolId, 
                           curPool=pool, allPools=structReporter.getActivePools(),
                           historyJsons=historyJsons, faultTotals=lifetimeErrors,
                           poolStatuses=poolStatuses, toast=None,
                           toastCause=None, theme=theme,
                           timestamp=timestamp)

@app.route("/PoolStatus")
@login_required
def poolStatus(toast=None, toastCause=None):
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)

    poolStatuses = statReporter.getRecentStatusTree(poolId)
    historyJsons = statReporter.getHistoryJson(poolId)
    lifetimeErrors = statReporter.getLifetimeErrorMap(poolId)
    timestamp = datetime.datetime.now().isoformat()

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/allStatusComponents.html",
                           curPool=pool, allPools=structReporter.getActivePools(),
                           historyJsons=historyJsons, faultTotals=lifetimeErrors,
                           poolStatuses=poolStatuses, toast=toast,
                           toastCause=toastCause, theme=theme,
                           timestamp=timestamp)

@app.route("/PoolStatusTable")
@login_required
def poolStatusTable():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)

    poolStatuses = statReporter.getRecentStatusTree(poolId)
    lifetimeErrors = statReporter.getLifetimeErrorMap(poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/statusErrorTable.html",
                           curPool=pool, allPools=structReporter.getActivePools(),
                           faultTotals=lifetimeErrors,
                           poolStatuses=poolStatuses, theme=theme)

@app.route("/UpdatedPoolStatus")
@login_required
def updatedStatus():
    updateAndRefresh(False, True)
    return poolStatus()

@app.route("/ClearStatus", methods=['POST'])
@login_required
def clearStatus():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)

    errStr = ZfsUtil.runClearStatus(pool.name)
    toast = None if errStr == None else "Failed to Clear Errors"
    updateAndRefresh(False)
    return poolStatus(toast, errStr)

@app.route("/StatusConfirmModal", methods=['POST'])
@login_required
def statusConfirmModal():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)

    reqType = request.args.get("type", None)
    if reqType == None:
        return Response(status=204)
    completionUrl = ""
    commandStatement = ""
    confirmTitle = ""
    if reqType == "clearStatus":
        confirmTitle = "Clear Corrected Errors"
        completionUrl = "/ClearStatus?poolId=" + poolId
        commandStatement = "clear errors in " + pool.name + ". Lifetime errors will still be tracked"
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/confirmModal.html",
                           poolId=poolId,
                           confirmTitle=confirmTitle,
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           warningMsg="",
                           swapTarget="#status-components-container",
                           theme=theme)




@app.route("/Snapshots")
@login_required
def snapshots():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    pool = structReporter.getPool(poolId)
    snapsort = request.args.get("snapsort", "timeDown")
    clonesort = request.args.get("clonesort", "referDown")

    deletableSnaps = structReporter.getSnapshotsDeletable(poolId)
    deletableClones = structReporter.getClonesDeletable(poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/SnapshotsTemplate.html", page="Snapshots", poolId=poolId, 
                           curPool=pool, allPools=structReporter.getActivePools(),
                           snapshots=getSortedSnapshotGroups(snapsort, poolId),
                           snapshotSort=snapsort, cloneSort=clonesort,
                           clones=getSortedClones(clonesort, poolId),
                           datasets=structReporter.getPoolDatasets(poolId),
                           volumes=structReporter.getPoolVolumes(poolId),
                           snapsDeletable=deletableSnaps, clonesDeletable=deletableClones,
                           toastCause=None, toast=None, theme=theme)

@app.route("/PoolSnapshots")
@login_required
def poolSnapshots(toast: str = None, toastCause: str = None):
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    snapsort = request.args.get("snapsort", "timeDown")
    clonesort = request.args.get("clonesort", "referDown")

    deletableSnaps = structReporter.getSnapshotsDeletable(poolId)
    deletableClones = structReporter.getClonesDeletable(poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/allSnapshotComponents.html",
                           curPool=pool, allPools=structReporter.getActivePools(),
                           snapshots=getSortedSnapshotGroups(snapsort, poolId),
                           snapshotSort=snapsort, cloneSort=clonesort,
                           clones=getSortedClones(clonesort, poolId),
                           datasets=structReporter.getPoolDatasets(poolId),
                           volumes=structReporter.getPoolVolumes(poolId),
                           snapsDeletable=deletableSnaps, clonesDeletable=deletableClones,
                           toastCause=toastCause, toast=toast, theme=theme)

@app.route("/PoolSnapshotTable")
@login_required
def poolSnapshotTable():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    snapsort = request.args.get("snapsort", "timeDown")

    deletableSnaps = structReporter.getSnapshotsDeletable(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/snapshotTable.html",
                           curPool=pool, snapshots=getSortedSnapshotGroups(snapsort, poolId),
                           snapshotSort=snapsort,
                           datasets=structReporter.getPoolDatasets(poolId),
                           volumes=structReporter.getPoolVolumes(poolId),
                           snapsDeletable=deletableSnaps,
                           toastCause=None, toast=None, theme=theme)

def getSortedSnapshotGroups(sort: str, poolId: str):
    snapGroups = structReporter.getSnapshotsInTXGroups(poolId)
    if "time" in sort:
        snapGroups.sort(key = lambda group : group.creationTime, reverse=("Down" in sort))
    elif "name" in sort:
        snapGroups.sort(key = lambda group : group.name, reverse=("Down" in sort))
    elif "unique" in sort:
        snapGroups.sort(key = lambda group : group.used, reverse=("Down" in sort))
    elif "refer" in sort:
        snapGroups.sort(key = lambda group : group.refer, reverse=("Down" in sort))
    return snapGroups

@app.route("/PoolCloneTable")
@login_required
def poolCloneTable():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    clonesort = request.args.get("clonesort", "referDown")

    deletableClones = structReporter.getClonesDeletable(poolId)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/cloneTable.html",
                           curPool=pool, clones=getSortedClones(clonesort, poolId),
                           clonesDeletable=deletableClones, cloneSort=clonesort,
                           toastCause=None, toast=None, theme=theme)

def getSortedClones(sort: str, poolId: str):
    clones = structReporter.getClones(poolId)
    if "name" in sort:
        clones.sort(key = lambda clone : clone.name, reverse=("Down" in sort))
    elif "origin" in sort:
        clones.sort(key = lambda clone : clone.origin, reverse=("Down" in sort))
    elif "unique" in sort:
        clones.sort(key = lambda clone : clone.used, reverse=("Down" in sort))
    elif "refer" in sort:
        clones.sort(key = lambda clone : clone.refer, reverse=("Down" in sort))
    return clones


@app.route("/UpdatedPoolSnapshots")
@login_required
def updatedSnapshots():
    updateAndRefresh(False, True)
    return poolSnapshots()

@app.route("/CreateSnapshot", methods = ['POST'])
@login_required
def createSnapshot():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        return poolSnapshots("Snapshot Creation Failed", "Pool ID was not found")
    pool = structReporter.getPool(poolId)
    if pool == None:
        return poolSnapshots("Snapshot Creation Failed", "Pool ID was not found")
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)

    name = request.args.get("name", None)
    recurse = request.args.get("recurse", None) == "True"

    if not ZfsUtil.isValidSnapshotName(name):
        return poolSnapshots("Failed Snapshot Creation", "Snapshot name " + name + " is invalid")  
    if structReporter.snapshotNameExists(name, poolId):
        return poolSnapshots("Failed Snapshot Creation", "Snapshot with name " + name + " already exists")
    
    # TODO: Run all ZfsUtils commands on host associated with pool
    errMsg = ZfsUtil.runCreateSnapshot(name, recurse)
    if errMsg != None:
        return poolSnapshots("Failed Snapshot Creation", errMsg)
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/CloneSnapshot", methods = ['POST'])
@login_required
def cloneSnapshot():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        return poolSnapshots("Snapshot Cloning Failed", "Pool ID was not found or did not match pool on record")
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    
    name = request.args.get("name", None)

    if not ZfsUtil.isValidSnapshotName(name):
        return poolSnapshots("Failed Snapshot Cloning", "Snapshot name " + name + " is invalid")  
    if not structReporter.snapshotNameExists(name, poolId):
        return poolSnapshots("Failed Snapshot Cloning", "Snapshot with name " + name + " does not exist")
    
    cloneName = structReporter.generateCloneNameForSnap(name, poolId)
    errMsg = ZfsUtil.runCloneSnapshot(name, cloneName)
    if errMsg != None:
        return poolSnapshots("Failed Snapshot Cloning", errMsg)
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/DeleteSnapshot", methods = ['POST'])
@login_required
def deleteSnapshot():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        return poolSnapshots("Snapshot Deletion Failed", "Pool ID was not found or did not match pool on record")
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    
    name = request.args.get("name", None)

    if not ZfsUtil.isValidSnapshotName(name):
        return poolSnapshots("Failed Snapshot Deletion", "Snapshot name " + name + " is invalid")  
    if not structReporter.snapshotNameExists(name, poolId):
        return poolSnapshots("Failed Snapshot Deletion", "Snapshot with name " + name + " does not exist")
    
    errMsg = ZfsUtil.runDestroySnap(name)
    if errMsg != None:
        return poolSnapshots("Failed Snapshot Deletion", errMsg)
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/DeleteClone", methods = ['POST'])
@login_required
def deleteClone():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        return poolSnapshots("Clone Deletion Failed", "Pool ID was not found or did not match pool on record")
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    
    name = request.args.get("name", None)
    
    if not ZfsUtil.isValidCloneName(name):
        return poolSnapshots("Failed Clone Deletion", "Clone name " + name + " is invalid")  
    if not structReporter.cloneNameExists(name, poolId):
        return poolSnapshots("Failed Clone Deletion", "Clone with name " + name + " does not exist")
    
    errMsg = ZfsUtil.runDestroyClone(name)
    if errMsg != None:
        return poolSnapshots("Failed Clone Deletion", errMsg)
    updateAndRefresh(False)
    return poolSnapshots()

@app.route("/SnapshotsConfirmModal")
@login_required
def snapshotsConfirmModal():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    reqType = request.args.get("type", None)
    name = request.args.get("name", None)
    dset = request.args.get("dset-selection", None)
    recurse = request.args.get("snap-recursive", None)
    if reqType == None:
        return errorModal("Request Malformed", "No request type supplied, command cannot be prepared")
    if name == None or len(name) == 0:
        errorMsg = "Cannot create snapshot" if reqType == "createSnap" else ("Cannot delete snapshot" if reqType == "deleteSnap" else ("Cannot create clone" if reqType == "cloneSnap" else ("Cannot delete clone")))
        return errorModal(errorMsg, "Target name cannot be empty")
    if reqType == "createSnap":
        if dset == None or dset == "Choose dataset...":
            return errorModal("Cannot create snapshot", "Target dataset must be selected")
        name = dset + "@" + name
        recurse = recurse == "on"
    completionUrl = ""
    commandStatement = ""
    confirmTitle = ""
    warning = ""
    if reqType == "deleteSnap":
        confirmTitle = "Delete Snapshot"
        completionUrl = "/DeleteSnapshot?name=" + name + "&poolId=" + poolId
        commandStatement = "delete snapshot " + name
        warning = "This action cannot be easily undone"
    elif reqType == "deleteClone":
        confirmTitle = "Delete Clone"
        completionUrl = "/DeleteClone?name=" + name + "&poolId=" + poolId
        commandStatement = "delete clone " + name
        warning = "This action cannot be easily undone"
    elif reqType == "createSnap":
        confirmTitle = "Create Snapshot"
        completionUrl = "/CreateSnapshot?name=" + name + "&poolId=" + poolId + "&recurse=" + ("True" if recurse else "False")
        commandStatement = ("create snapshot " + name) if not recurse else ("create recursive snapshot " + name)
    elif reqType == "cloneSnap":
        confirmTitle = "Clone Snapshot"
        completionUrl = "/CloneSnapshot?name=" + name + "&poolId=" + poolId
        commandStatement = "clone snapshot " + name
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/confirmModal.html",
                           poolId=poolId,
                           confirmTitle=confirmTitle,
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           warningMsg=warning,
                           swapTarget="#snapshot-component-container",
                           theme=theme)

def errorModal(title: str, msg: str):
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/errorModal.html", errorTitle=title, errorMsg=msg, theme=theme)






@app.route("/ServerFileSelector", methods = ['POST'])
@login_required
def fileSelector():
    request.get_data()
    poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    curDir = request.form.get("currentDir", "/")
    subDirs = SysInterface.getDirectoryInfoIn(curDir)
    files = SysInterface.getFileInfoIn(curDir)
    writeable = SysInterface.getCreatePermission(curDir)
    browseTargetId = request.form.get("browseTargetId", "")
    filenameSelect = request.form.get("filenameSelect", "")
    enableFilenameSelect = request.form.get("enableFilenameSelect", "false") == "true"
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/fileNavModal.html",
                    curPool=pool,
                    currentDirectory=curDir,
                    dirList=subDirs,
                    fileList=files,
                    writeable=writeable,
                    browseTargetId=browseTargetId,
                    editableFilename=filenameSelect,
                    enableFilenameSelect=enableFilenameSelect,
                    theme=theme)

@app.route("/ServerCreateDir", methods = ["POST"])
@login_required
def createServerDir():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    curDir = request.form.get("currentDir", "/")
    newDirName = request.form.get("addDirName", "")
    SysInterface.createDir(curDir, newDirName)
    return fileSelector()


@app.route("/Backups")
@login_required
def backups():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/BackupsTemplate.html", page="Backups", poolId=poolId, curPool=pool,
                           allPools=structReporter.getActivePools(), backupHosts=backupHandler.getBackupHosts(poolId),
                           toast=None, toastCause=None, theme=theme)

@app.route("/PoolBackups")
@login_required
def poolBackups(toast: str = None, toastCause: str = None):
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)

    if toast == None:
        toast = request.args.get("reflectToast", None)
        toastCause = request.args.get("reflectToastCause", None)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/backupComponents/poolBackups.html", curPool=pool,
                           allPools=structReporter.getActivePools(), backupHosts=backupHandler.getBackupHosts(poolId),
                           toast=toast, toastCause=toastCause, theme=theme)

@app.route("/UpdatedBackups")
@login_required
def updatedBackups():
    updateAndRefresh(False, True)
    return poolBackups()

@app.route("/AddBackupHost", methods = ['POST'])
@login_required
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
        return poolBackups("Failed Adding Host", "Backup host form incomplete. All input fields are required")
    if hostType == "ZFS" and '/' not in hostDestPool:
        return poolBackups("Failed Adding Host",
            "Target dataset is invalid. Must target a new dataset within an existing pool. E.g. ExistingPool/NewDataset")
    if backupHandler.similarHostExists(poolId, hostType, hostLoc, hostDestPool):
        return poolBackups("Failed Adding Host",
            "Host with similar type, location, and (for remote ZFS hosts) destination pool already exists")
    
    backupHandler.addBackupHost(poolId, hostType, hostLoc, hostDestUser, hostDestPool, hostFileFormat)
    updateAndRefresh(False)
    return poolBackups()

@app.route("/RemoveHost", methods = ['POST'])
@login_required
def removeBackup():
    hostUuid = request.form.get("uuid", "")
    if len(hostUuid) != 0:
        backupHandler.removeBackupHost(hostUuid)
    updateAndRefresh(False)
    return poolBackups()

@app.route("/SendHostSnapshot", methods = ['POST'])
@login_required
def sendHostSnapshot():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    
    hostUuid = request.form.get("uuid", "")
    snapshot = request.form.get("snap", "")
    incremental = request.form.get("incremental", None) == 'true'
    
    if len(hostUuid) == 0 or len(snapshot) == 0 or incremental == None:
        return poolBackups("Failed Sending Snapshot", "Failed to read host, snapshot, or incremental checkbox")
    
    errMsg = backupHandler.sendSnapToHost(poolId, hostUuid, snapshot, incremental)
    if errMsg != None:
        return poolBackups("Failed Sending Snapshot", errMsg)
    updateAndRefresh(False)
    return poolBackups()

@app.route("/PollBackupJob")
@login_required
def pollBackupJob():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    
    hostUuid = request.args.get("uuid", "")

    inProgressSnap = backupHandler.getInProgressSnap(hostUuid)
    status, completionPercent, msg = backupHandler.pollBackupJob(hostUuid)
    if completionPercent == "Done":
        updateAndRefresh(False)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    
    refToast, refToastCause = None, None
    if status == "LOST":
        refToast = "Backup Job Failed"
        refToastCause = "Backup daemon lost or unresponsive"
    elif status == "CANCEL":
        refToast = "Backup Job Canceled"
        refToastCause = "Backup process terminated due to receiving shutdown signal"
    elif status == "FAIL":
        refToast = "Backup Job Failed"
        refToastCause = "Error encountered in backup process: " + msg
    return render_template("/templates/backupComponents/jobProgressBar.html",
                           percentComplete=completionPercent, inProgressSnap=inProgressSnap,
                           hostUuid=hostUuid, curPool=pool, theme=theme, reflectToast=refToast,
                           reflectToastCause=refToastCause)

@app.route("/CancelBackupJob")
@login_required
def cancelBackupJob():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    hostUuid = request.args.get("uuid", "")
    backupHandler.cancelBackupJob(hostUuid)
    return pollBackupJob()

@app.route("/BackupCancelConfirmationModal")
@login_required
def cancelModal():
    hostUuid = request.args.get("uuid", "")
    poolId = request.args.get("poolId", "")
    swapTarget = "#backupProgressIndicator-" + hostUuid
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/backupComponents/cancelConfirmModal.html",
                           commandStatement="cancel backup job in progress", swapTarget=swapTarget,
                           completionURL="/CancelBackupJob?uuid=" + hostUuid + "&poolId=" + poolId, 
                           confirmTitle="Cancel Backup", theme=theme)

@app.route("/BackupsConfirmModal", methods = ['POST'])
@login_required
def backupsConfirmModal():
    request.get_data()
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    
    reqType = request.args.get("type", "")
    hostUuid = request.args.get("uuid", "")
    fromSnap = request.form.get("fromSnap", "")
    snapshot = request.form.get("snap", "")
    incremental = request.form.get("incremental", None)

    if len(reqType) == 0 or len(snapshot) == 0 or (reqType == "sendSnap" and (len(hostUuid) == 0 or incremental == None)) \
        or (reqType == "downloadSnap" and len(fromSnap) == 0):
        return Response(status=204)
    
    backupHost = backupHandler.getBackupHost(poolId, hostUuid)

    completionUrl = ""
    commandStatement = ""
    warningMsg = ""
    swapTarget = ""
    redType = ""
    if reqType == "sendSnap":
        confirmTitle="Send Snapshot"
        completionUrl = "/SendHostSnapshot?poolId=" + poolId
        commandStatement = "send snapshot " + pool.name + "@" + snapshot + (" to ZFS pool at " if backupHost.type == "ZFS" else " to directory ") + backupHost.location
        warningMsg = "For the duration of backup, the host user will receive ZFS-delegated permissions for send, snapshot, and hold"
        swapTarget="#backup-components-container"
        redType = "htmx"
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/confirmModal.html",
                           confirmTitle=confirmTitle,
                           commandStatement=commandStatement,
                           completionURL=completionUrl,
                           uuid=hostUuid,
                           snap=snapshot,
                           incremental=incremental,
                           poolId=poolId,
                           fromSnap=fromSnap,
                           warningMsg=warningMsg,
                           swapTarget=swapTarget,
                           type=redType,
                           theme=theme)





@app.route("/ChronoBrowser")
@login_required
def chronoBrowser():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    pool = structReporter.getPool(poolId)
    snapshots = structReporter.getSnapshots(poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/chronoBrowserTemplate.html", page="ChronoBrowser", poolId=poolId, curPool=pool,
                           allPools=structReporter.getActivePools(), snapshots=snapshots, toast=None, theme=theme)

@app.route("/PoolChronoBrowser")
@login_required
def poolChronoBrowser():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    snapshots = structReporter.getSnapshots(poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/chronoBrowserComponents/chronoBrowser.html", curPool=pool,
                           allPools=structReporter.getActivePools(), snapshots=snapshots, toast=None, theme=theme)

@app.route("/UpdatedChronoBrowser")
@login_required
def updatedChronoBrowser():
    updateAndRefresh(True, True)
    return poolChronoBrowser()

@app.route("/SnapshotBrowser")
@login_required
def snapshotBrowser():
    poolId = request.form.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    snapshots = structReporter.getSnapshots(poolId)
    snapshots.sort(key= lambda snap : snap.creationTime)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/chronoBrowserComponents/tableSnapshotBrowser.html", curPool=pool,
                           snapshots=snapshots, theme=theme)

@app.route('/ChronoFileBrowser', methods=['POST'])
@login_required
def chronoFileBrowser():
    request.get_data()
    poolId = request.form.get("poolId", "")
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    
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
@login_required
def chronoDiff():
    poolId = request.args.get("poolId", "")
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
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
@login_required
def chronoCopy():
    request.get_data()
    poolId = request.form.get("poolId", "")
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    originSnap = request.form.get("snap", "")
    targetFile = request.form.get("targetFile", "")
    destinationDir = request.form.get("destDir", "")
    snapFileLoc = ZfsUtil.getDirInSnapshot(pool.mountpoint, originSnap, targetFile)

    if Path(destinationDir).is_file():
        success = False
        toastCause = "Failed to copy to " + destinationDir + ". Target already exists"
    else:
        success = SysInterface.copyTo(snapFileLoc, destinationDir)
        toastCause = "Successfully copied" + targetFile + " to " + destinationDir if success else "Failed to copy " + targetFile + " to " + destinationDir
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/statusComponents/toast.html", toast="Cherry Pick Succeeded" if success else "Cherry Pick Failed",
                           toastCause=toastCause, theme=theme)

@app.route('/ChronoDownload', methods=['GET'])
@login_required
def chronoDownload():
    poolId = request.args.get("poolId", "")
    pool = structReporter.getPool(poolId)
    if pool.hostid != hostManager.getMyHostId():
        hostUrl = hostManager.getHostUrl(pool.hostid)
        return hostManager.forwardRequestToHost(request, hostUrl)
    selSnap = request.args.get("selSnap", "")
    targetFile = request.args.get("targetFile", "")

    snapName = selSnap.split('@')[1] if '@' in selSnap else "Current"
    selSnapDir = ZfsUtil.getDirInSnapshot(pool.mountpoint, selSnap, targetFile)

    fileGen = SysInterface.buildFileGenerator(selSnapDir)
    
    res = Response(fileGen(), mimetype='application/octet-stream')
    res.headers['Content-Disposition'] = 'attachment;filename=' + snapName + "_" + targetFile.split('/')[-1]
    res.headers['Content-Length'] = str(SysInterface.getFileSizeBytes(selSnapDir))
    return res





@app.route('/Drives', methods=['GET'])
@login_required
def drives():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    if poolId == None:
        raise NoPoolsFoundError()
    pool = structReporter.getPool(poolId)
    drives = statReporter.getPoolFullDevInfo(poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/DrivesTemplate.html", page="Drives", poolId=poolId, curPool=pool,
                           allPools=structReporter.getActivePools(), drives=drives,
                           toast=None, toastCause=None, theme=theme)

@app.route('/PoolDrives', methods=['GET'])
@login_required
def poolDrives(toast: str = None, toastCause: str = None):
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    drives = statReporter.getPoolFullDevInfo(poolId)

    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/poolDrives.html", curPool=pool,
                           allPools=structReporter.getActivePools(), drives=drives,
                           toast=toast, toastCause=toastCause, theme=theme)

@app.route('/UpdatedPoolDrives', methods=['GET'])
@login_required
def updatedPoolDrives():
    updateAndRefresh(False, True)
    return poolDrives()



@app.route('/DriveInfo', methods=['GET'])
@login_required
def driveInfo():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    deviceId = request.args.get("deviceId", "")
    drive = statReporter.getFullDevInfo(deviceId)
    tempUnit = request.args.get("tempUnit", "C")

    tempJson = statReporter.getDeviceTempHistJson(deviceId, tempUnit)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/DriveInfoTemplate.html", poolId=poolId, page="Drives", deviceId=deviceId, curPool=pool,
                           tempUnit=tempUnit, drive=drive, tempJson=tempJson, theme=theme, toast=None)

@app.route('/DeviceInfo', methods=['GET'])
@login_required
def deviceInfo():
    poolId = request.args.get("poolId", "")
    if len(poolId) == 0:
        poolId = structReporter.getDefaultPoolId()
    pool = structReporter.getPool(poolId)
    deviceId = request.args.get("deviceId", "")
    drive = statReporter.getFullDevInfo(deviceId)
    tempUnit = request.args.get("tempUnit", "C")

    tempJson = statReporter.getDeviceTempHistJson(deviceId, tempUnit)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/allDriveInfoComponents.html", curPool=pool, tempUnit=tempUnit,
                           deviceId=deviceId, drive=drive, tempJson=tempJson, theme=theme, toast=None)

@app.route('/DeviceTemperatureGraph')
@login_required
def deviceTemperatureGraph():
    deviceId = request.args.get("deviceId", "")
    tempUnit = request.args.get("tempUnit", "C")
    tempJson = statReporter.getDeviceTempHistJson(deviceId, tempUnit)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("templates/statusComponents/driveTemperatureGraph.html", tempUnit=tempUnit,
                           deviceId=deviceId, tempJson=tempJson, theme=theme, toast=None)

@app.route('/UpdatedDeviceInfo', methods=['GET'])
@login_required
def updatedDriveInfo():
    updateAndRefresh(False, True)
    return deviceInfo()





@app.route('/Settings', methods=['GET'])
@login_required
def settingsMenu():
    isAdmin = current_user.permission_level == 0
    globalConfig = ConfigManager.getGlobalConfigState()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/SettingsTemplate.html", isAdmin=isAdmin, configState=globalConfig, theme=theme)

@app.route('/AcctKeyModal', methods=['GET'])
@login_required
def accountCreationKeyModal():
    isAdmin = current_user.permission_level == 0
    if not isAdmin:
        return Response(status=403)
    key = ConfigManager.getAcctCreationKey()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/InfoModal.html", modalTitle="Account Creation Key", copyable=True, modalInfo=key, theme=theme)

@app.route('/AdminKeyModal', methods=['GET'])
@login_required
def adminCreationKeyModal():
    isAdmin = current_user.permission_level == 0
    if not isAdmin:
        return Response(status=403)
    key = ConfigManager.getAdminCreationKey()
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    return render_template("/templates/InfoModal.html", modalTitle="Admin Account Creation Key", copyable=True, modalInfo=key, theme=theme)

@app.route('/RotateAcctKey', methods=['GET'])
@login_required
def rotateAccountCreationKey():
    isAdmin = current_user.permission_level == 0
    if not isAdmin:
        return Response(status=403)
    theme = Theme.getThemeByName(ConfigManager.getThemeName())
    ConfigManager.rotateCreationKeys()
    return render_template("/templates/InfoModal.html", modalTitle="Account Keys Rotated", copyable=False, 
                           modalInfo="Account and admin creation keys were successfully rotated", theme=theme)

@app.route('/SaveSettings', methods=['PUT'])
@login_required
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
