#!/bin/bash

# Debian package and clean
dpkg-buildpackage -us -uc
dh_clean