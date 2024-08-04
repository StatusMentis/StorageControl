#!/bin/bash

RUN_DU=$1

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
WORKSPACE="$SCRIPT_DIR/StatusFilesWorkspace"
USAGE_LIST_FILE="$WORKSPACE/zfsList.txt"
POOL_LIST_FILE="$WORKSPACE/list.txt"
STATUS_FILE="$WORKSPACE/status.txt"
SNAPSHOTS_FILE="$WORKSPACE/snapshots.txt"

timestamp() {
    date +"%T"
}

if ! [ -d $WORKSPACE ]; then
    echo "$(timestamp): Workspace $WORKSPACE does not exist. Creating it..."
    mkdir -m 777 $WORKSPACE
    if [ $? == 1 ]; then
        echo "$(timestamp): Failed to create workspace directory. Aborting status update"
        exit 1
    fi
fi

echo "$(timestamp): Executing ZFS status update commands."

zfs list -o name,used,avail,refer,origin,mountpoint > $USAGE_LIST_FILE 2>&1
zpool list > $POOL_LIST_FILE 2>&1
zpool status > $STATUS_FILE 2>&1
zfs list -t snapshot -o name,used,refer,creation > $SNAPSHOTS_FILE 2>&1

if ! [[ -f $USAGE_LIST_FILE  && -f $STATUS_FILE && -f $SNAPSHOTS_FILE ]]; then
    echo "$(timestamp): Failed to create ZFS command output files. Aborting status update"
    exit 1
fi

echo "$(timestamp): Processing status update..."

python3 "$SCRIPT_DIR/processStatus.py" $WORKSPACE $1
STATUS_CODE=$?

if [ $STATUS_CODE == 1 ]; then
    echo "$(timestamp): Failed to update storage status"
    exit 1
elif [ $STATUS_CODE == 2 ]; then
    echo "$(timestamp): Updated status successfully, but storage failures present"
    exit 1
elif [ $STATUS_CODE == 3 ]; then
    echo "$(timestamp): Updated status successfully, but disk usage critical"
    exit 1
else
    echo "$(timestamp): Updated status successfully. All pools healthy"
    exit 0
fi