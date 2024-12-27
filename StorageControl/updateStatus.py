import subprocess, os, pathlib, logging
from argparse import ArgumentParser
from notifier import notifyStatus
from processStatus import process
from sysInterface import SysInterface

def main():
    arg_parser = ArgumentParser()
    arg_parser.add_argument("-d", "--du", action="store_true", help="Enable directory tree crawling to create disk usage breakdown")
    arg_parser.add_argument("-s", "--silent", action="store_true", help="Overrides notification settings to run silently unless failure is present")
    options = arg_parser.parse_args()

    config_ok = SysInterface.loadSystemConfig()
    if not config_ok:
        exit(1)

    run(SysInterface.getWorkspace(), options.du, options.silent)

def run(workspace: str, runDU: bool, silent: bool):
    if not pathlib.Path(workspace).exists():
        logging.info("Workspace " + workspace + " does not exist. Creating it...")
        pathlib.Path(workspace).mkdir()

    usage_list_file = os.path.join(workspace, 'zfsList.txt')
    pool_list_file = os.path.join(workspace, 'list.txt')
    status_file = os.path.join(workspace, 'status.txt')
    snapshots_file = os.path.join(workspace, 'snapshots.txt')
    
    logging.info("Executing ZFS status update commands...")

    with open(usage_list_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zfs'), 'list', '-o', 'name,used,avail,refer,origin,mountpoint,creation,guid'], stdout=f)
    with open(pool_list_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zpool'), 'list'], stdout=f)
    with open(status_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zpool'), 'status'], stdout=f)
    with open(snapshots_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zfs'), 'list', '-t', 'snapshot', '-o', 'name,used,refer,creation,guid'], stdout=f)

    if not (pathlib.Path(usage_list_file).exists() and pathlib.Path(pool_list_file).exists() and pathlib.Path(status_file).exists() and pathlib.Path(snapshots_file).exists()):
        logging.error("Failed to create ZFS command output files. Aborting status update")

    logging.info("Processing status update...")
    allOk, statusMessages = process(workspace, runDU)
    logging.info("Status update succeeded")
    if not allOk or (not silent and SysInterface.getAlwaysNotify()):
        notifyStatus(statusMessages)

if __name__ == '__main__':
    main()