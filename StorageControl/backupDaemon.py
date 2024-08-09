import datetime
import math
import signal
import os, sys
from pathlib import Path
import subprocess
from time import sleep
import daemon
import daemon.pidfile

from notifier import notifyBackupEnd, notifyBackupStart
from sysInterface import SysInterface

class BackupDaemon:
    workspace: str
    pool: str
    snapName: str
    incrementalFromSnapName: str
    password: str
    uuid: str
    expectedSize: int

    def __init__(self, workspace, uuid, pool, snapName, incrementalFromSnapName, password, expectedSize):
        self.workspace = workspace
        self.pool = pool
        self.snapName = snapName
        self.incrementalFromSnapName = incrementalFromSnapName
        self.password = password
        self.uuid = uuid
        self.expectedSize = expectedSize
        self.setupLogFiles()

    def setupLogFiles(self):
        self.infoLog = os.path.join(self.workspace, self.uuid + ".info")
        self.completeLog = os.path.join(self.workspace, self.uuid + ".complete")

    def runSSHBackup(self, remoteHost: str, remoteUser: str, remotePool: str):
        err_str, sendProcess, recvProcess = self.sendSnapToSSH(remoteHost, remoteUser, remotePool)
        if err_str is not None:
            with open(self.completeLog, "w") as f:
                f.write("Complete\n")
                f.write("Status: Error\n")
                f.write(err_str + "\n")
            return
        
        notifyBackupStart(self.pool, self.snapName, "remote pool", remotePool + "@" + remoteHost)
        
        ret_code = None
        while ret_code is None:
            sleep(1)
            progress = BackupDaemon.getCompletionPercent(self.expectedSize, sendProcess)
            with open(self.infoLog, "w") as f:
                f.write("PercentComplete: " + progress + "\n")
                f.write("Updated: " + datetime.datetime.now().isoformat() + "\n")
            ret_code = BackupDaemon.pollReturnCode(sendProcess, recvProcess)
            
        with open(self.completeLog, "w") as f:
            f.write("Complete\n")
            if ret_code == 0:
                f.write("Status: Success\n")
            else:
                f.write("Status: Failure\n")
                f.write("Status code " + str(ret_code) + "\n")
            notifyBackupEnd(self.pool, self.snapName, 0 if ret_code == 0 else 2)

    def runLocalBackup(self, directory: str, fileFormat: str):
        err_str, sendProcess, recvProcess = self.sendSnapToLocalDir(directory, fileFormat)
        if err_str is not None:
            with open(self.completeLog, "w") as f:
                f.write("Complete\n")
                f.write("Status: Error\n")
                f.write("Msg: " + err_str + "\n")
            return
        
        notifyBackupStart(self.pool, self.snapName, "local directory", directory)
        
        ret_code = None
        while ret_code is None:
            sleep(1)
            progress = BackupDaemon.getCompletionPercent(self.expectedSize, sendProcess)
            with open(self.infoLog, "w") as f:
                f.write("PercentComplete: " + progress + "\n")
                f.write("Updated: " + datetime.datetime.now().isoformat() + "\n")
            ret_code = BackupDaemon.pollReturnCode(sendProcess, recvProcess)

        with open(self.completeLog, "w") as f:
            f.write("Complete\n")
            if ret_code == 0:
                f.write("Status: Success\n")
            else:
                f.write("Status: Failure\n")
                f.write("Msg: Status code " + str(ret_code) + "\n")
            notifyBackupEnd(self.pool, self.snapName, 0 if ret_code == 0 else 2)

    def pollReturnCode(sendProcess: subprocess.Popen, recvProcess: subprocess.Popen) -> int | None:
        sendRetCode = sendProcess.poll()
        if recvProcess is not None:
            recvRetCode = recvProcess.poll()
            if recvRetCode is not None:
                if sendRetCode is not None:
                    # Receiving process terminated, but sender will hang until killed
                    sendProcess.kill()
                return recvRetCode
        return sendRetCode
    
    def getCompletionPercent(expectedSize: int, sendProcess: subprocess.Popen) -> str:
        sendProcess.stderr.flush()
        lastReport = sendProcess.stderr.readline().decode().split('\t')
        if len(lastReport) < 2 or not lastReport[1].isnumeric():
            return "0"
        return str(math.floor(min(100.0, 100.0 * float(lastReport[1]) / float(expectedSize))))

    def sendSnapToSSH(self, remoteHost: str, remoteUser: str, remotePool: str) \
            -> tuple[str, subprocess.Popen, subprocess.Popen]:
        sshTest = subprocess.run([SysInterface.getCommandLoc('ssh'), '-n', '-o', 'PasswordAuthentication=no', remoteUser + '@' + remoteHost])
        if sshTest.returncode != 0:
            return "SSH not configured on server, or password-less authentication has not been enabled", None, None

        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "allow", SysInterface.getSubprocessUser(), "send,snapshot,hold", self.pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(self.password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password", None, None
        
        sendCmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', self.pool + '@' + self.snapName] if len(self.incrementalFromSnapName) == 0 else \
                [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', '-i', self.incrementalFromSnapName, self.pool + '@' + self.snapName]
        sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        sshProc = subprocess.Popen([SysInterface.getCommandLoc('ssh'), remoteUser + '@' + remoteHost, 'zfs', 'recv', '-F', remotePool],
                                stdin=sendProc.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # Disallowing seems fine after the send process is started. Keep an eye on this though
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "unallow", SysInterface.getSubprocessUser(), "send,snapshot,hold", self.pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(self.password.encode())
        return None, sendProc, sshProc

    def getLocalBackupPath(snapName, incrementalFromSnapName, directory: str, fileFormat: str) -> str:
        filename = (directory + '/' + snapName) if len(incrementalFromSnapName) == 0 else \
            (directory + '/' + incrementalFromSnapName.split('@')[1] + '--' + snapName)
        if fileFormat == "Uncompressed":
            return filename + ".backup"
        elif fileFormat == "Gzip":
            return filename + ".gz"
        else:
            return filename + ".backup"

    def sendSnapToLocalDir(self, directory: str, fileFormat: str) -> tuple[str, subprocess.Popen, subprocess.Popen]:
        self.directory = directory
        self.fileFormat = fileFormat
        if not Path(directory).is_dir():
            Path(directory).mkdir(mode=0o777)
            if not Path(directory).is_dir():
                return "Directory does not exist and failed to create it", None, None
        backupFilename = BackupDaemon.getLocalBackupPath(self.snapName, self.incrementalFromSnapName, directory, fileFormat)
        if Path(backupFilename).exists():
            return "Backup file already exists", None, None

        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "allow", SysInterface.getSubprocessUser(), "send,snapshot,hold", self.pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(self.password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password", None, None

        sendCmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', self.pool + '@' + self.snapName] if len(self.incrementalFromSnapName) == 0 else \
                [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', '-i', self.incrementalFromSnapName, self.pool + '@' + self.snapName]
        sendProc, recvProc = None, None
        with open(backupFilename, "w") as f:
            if fileFormat != "Gzip":
                sendProc = subprocess.Popen(sendCmd, stdout=f)
            else:
                sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                recvProc = subprocess.Popen(SysInterface.getCommandLoc('gzip'), stdin=sendProc.stdout, stdout=f, stderr=subprocess.PIPE)

        # Disallowing seems fine after the send process is started. Keep an eye on this though
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "unallow", SysInterface.getSubprocessUser(), "send,snapshot,hold", self.pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(self.password.encode())
        return None, sendProc, recvProc

    '''
        Previously used for downloading snapshots. Currently deprecated
    '''
    def sendSnapToStream(self) -> subprocess.Popen:
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "allow", SysInterface.getSubprocessUser(), "send,snapshot,hold", self.pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(self.password.encode())
        stderr = stderr.decode()
        if "incorrect" in stderr or "no password" in stderr:
            return "Wrong sudo password", None, None
        
        sendCmd = [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', self.pool + '@' + self.snapName] if len(self.incrementalFromSnapName) == 0 else \
                [SysInterface.getCommandLoc('zfs'), 'send', '-Pv', '-i', self.incrementalFromSnapName, self.pool + '@' + self.snapName]
        sendProc = subprocess.Popen(sendCmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        compressProc = subprocess.Popen([SysInterface.getCommandLoc('gzip')], stdin=sendProc.stdout, stdout=subprocess.PIPE)
        
        sudoProc = subprocess.Popen([SysInterface.getCommandLoc('sudo'), "-kS", SysInterface.getCommandLoc('zfs'), "unallow", SysInterface.getSubprocessUser(), "send,snapshot,hold", self.pool],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _, stderr = sudoProc.communicate(self.password.encode())
        return compressProc
    
    def cleanupAbort(self):
        self.cleanup()
        notifyBackupEnd(self.pool, self.snapName, 1)

    def cleanup(self):
        if self.directory is not None and self.fileFormat is not None:
            partial_path = BackupDaemon.getLocalBackupPath(self.snapName, self.incrementalFromSnapName, self.directory, self.fileFormat)
            Path(partial_path).unlink(True)

def main():
    job = BackupDaemon(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], int(sys.argv[7]))
    with daemon.DaemonContext(
            pidfile=daemon.pidfile.PIDLockFile(os.path.join(sys.argv[1], sys.argv[2] + ".pid")),
            signal_map={signal.SIGTERM: job.cleanupAbort}):
    
        try:
            if sys.argv[8] == "ZFS":
                job.runSSHBackup(sys.argv[9], sys.argv[10], sys.argv[11])
            else:
                job.runLocalBackup(sys.argv[9], sys.argv[10])
        except Exception as e:
            with open(job.completeLog, "w") as f:
                f.write("Complete\n")
                f.write("Status: Failure\n")
                f.write("Msg: " + str(e) + "\n")
            job.cleanup()
            notifyBackupEnd(job.pool, job.snapName, 2)

if __name__ == "__main__":
    main()