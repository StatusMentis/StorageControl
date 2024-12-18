#! /bin/bash

apt remove storagecontrol -y
./package-and-clean.sh
apt install ../storagecontrol_0.1_all.deb
StorageControlServe