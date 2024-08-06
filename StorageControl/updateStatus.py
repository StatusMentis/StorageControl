import subprocess, os, pathlib, logging
from argparse import ArgumentParser
from processStatus import process
from sysInterface import SysInterface

def main():
    arg_parser = ArgumentParser()
    arg_parser.add_argument("-d", "--du", action="store_true", help="Enable directory tree crawling to create disk usage breakdown")
    options = arg_parser.parse_args()
    run(SysInterface.getWorkspace(), options.du)

def run(workspace: str, runDU: bool):
    if not pathlib.Path(workspace).exists():
        logging.info("Workspace " + workspace + " does not exist. Creating it...")
        pathlib.Path(workspace).mkdir()

    usage_list_file = os.path.join(workspace, 'zfsList.txt')
    pool_list_file = os.path.join(workspace, 'list.txt')
    status_file = os.path.join(workspace, 'status.txt')
    snapshots_file = os.path.join(workspace, 'snapshots.txt')
    
    logging.info("Executing ZFS status update commands...")

    with open(usage_list_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zfs'), 'list', '-o', 'name,used,avail,refer,origin,mountpoint'], stdout=f)
    with open(pool_list_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zpool'), 'list'], stdout=f)
    with open(status_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zpool'), 'status'], stdout=f)
    with open(snapshots_file, 'w') as f:
        subprocess.run([SysInterface.getCommandLoc('zfs'), 'list', '-t', 'snapshot', '-o', 'name,used,refer,creation'], stdout=f)

    if not (pathlib.Path(usage_list_file).exists() and pathlib.Path(pool_list_file).exists() and pathlib.Path(status_file).exists() and pathlib.Path(snapshots_file).exists()):
        logging.error("Failed to create ZFS command output files. Aborting status update")

    logging.info("Processing status update...")
    status_code = process(workspace, runDU)
    if status_code == 0:
        logging.info("Updated status successfully. All pools healthy")
    elif status_code == 1:
        logging.error("Failed to update storage status")
    elif status_code == 2:
        logging.warn("Updated status successfully, but storage failures present")
    elif status_code == 3:
        logging.warn("Updated status successfully, but disk usage critical")


if __name__ == '__main__':
    main()