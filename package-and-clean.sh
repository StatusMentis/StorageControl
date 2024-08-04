#!/bin/bash

# Debian package and clean
dpkg-buildpackage -us -uc
dh_clean
sudo rm -rf .pybuild
sudo rm -rf storagecontrol.egg-info
sudo rm -rf StorageControl/storagecontrol.egg-info