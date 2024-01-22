#! /bin/bash

SNAPSHOT_NAME=$1
if [[ "$SNAPSHOT_NAME" == *"@"* ]]; then
    zfs destroy "$SNAPSHOT_NAME"
fi