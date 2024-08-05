<h1 align="center">StorageControl</h1>

<p align="center"> <a href="#features">Features</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="#installation">Installation</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="#usage">Usage</a></p>

### Features

When you on-prem the big data into your living room, sometimes you need a lightweight user-space tool to manage your storage. StorageContol give you exactly that, a simple interactive suite of tools to manage your ZFS pools and the data in them on the browser, from any device on your network. It runs side-by-side with any custom environment you choose, on any distribution (as long as it's Debian/Ubuntu for now, but feel free to run the python from source while I figure out how to package for others!).

#### ChronoBrowser

Sometimes you really need a time machine to track down that file you deleted six months ago, or perhaps when a whole directory looked a little different. Well, in the ChronoBrowser tab, you can compare any two snapshots as easily as using a file browser! If that doesn't good enough, the ability to restore, promote, and track individual file history is in development, so stay tuned!

![Sample ChronoBrowser](https://private-user-images.githubusercontent.com/122134152/354754902-fd7626a7-2655-4b9e-8865-bfe990525a48.png?jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJnaXRodWIuY29tIiwiYXVkIjoicmF3LmdpdGh1YnVzZXJjb250ZW50LmNvbSIsImtleSI6ImtleTUiLCJleHAiOjE3MjI3MjgxNjcsIm5iZiI6MTcyMjcyNzg2NywicGF0aCI6Ii8xMjIxMzQxNTIvMzU0NzU0OTAyLWZkNzYyNmE3LTI2NTUtNGI5ZS04ODY1LWJmZTk5MDUyNWE0OC5wbmc_WC1BbXotQWxnb3JpdGhtPUFXUzQtSE1BQy1TSEEyNTYmWC1BbXotQ3JlZGVudGlhbD1BS0lBVkNPRFlMU0E1M1BRSzRaQSUyRjIwMjQwODAzJTJGdXMtZWFzdC0xJTJGczMlMkZhd3M0X3JlcXVlc3QmWC1BbXotRGF0ZT0yMDI0MDgwM1QyMzMxMDdaJlgtQW16LUV4cGlyZXM9MzAwJlgtQW16LVNpZ25hdHVyZT1mYTE4NzljOWViYzJkYWYyM2M2MGY4ODIxOTFiODljMDgyZDVkOWJkZDBiNWUxYjMyNmFmN2EzMWMzMDI2OThlJlgtQW16LVNpZ25lZEhlYWRlcnM9aG9zdCZhY3Rvcl9pZD0wJmtleV9pZD0wJnJlcG9faWQ9MCJ9.8-QNv4BPA1fc5ylCp5ph903l2D6CL-P12QxcJV-Jla8)

#### Monitoring

Run the updater engine as a service or cronjob and you'll get emails when your disk space is critical, your pools encounter read, write, or checksum errors, or pool health degrades. Soon this will be configurable per-pool, so that you can forward email spam to whoever is munching your disk I/O!

#### Backups

Like eating your vegetables, everyone's gotta do it. Here you can offload the headache of managing your backup hosts! Monitor and send to remote ZFS hosts via SSH, create server-local backup files (perhaps on external cold storage), or push it to a different network drive. We'll track your progress on your first-time-this-year 5TB dump, as well as which snapshot to increment from! Considering support for cloud storage hosts, depends on interest.

#### Disk Usage

Man, what's eating all my storage? I've deleted everything in there! Well, with the Usage page, you can easily see the amount of disk you're using to store crusty old snapshots, as well as a breakdown of the currently referenced directory tree! Sorting, file deletion, and tree depth options are on their way!

![Sample Pool Usage](https://private-user-images.githubusercontent.com/122134152/347654468-20e283af-e83f-40a0-b9c9-aa85b6dd7707.png?jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJnaXRodWIuY29tIiwiYXVkIjoicmF3LmdpdGh1YnVzZXJjb250ZW50LmNvbSIsImtleSI6ImtleTUiLCJleHAiOjE3MjI3MjgyODAsIm5iZiI6MTcyMjcyNzk4MCwicGF0aCI6Ii8xMjIxMzQxNTIvMzQ3NjU0NDY4LTIwZTI4M2FmLWU4M2YtNDBhMC1iOWM5LWFhODViNmRkNzcwNy5wbmc_WC1BbXotQWxnb3JpdGhtPUFXUzQtSE1BQy1TSEEyNTYmWC1BbXotQ3JlZGVudGlhbD1BS0lBVkNPRFlMU0E1M1BRSzRaQSUyRjIwMjQwODAzJTJGdXMtZWFzdC0xJTJGczMlMkZhd3M0X3JlcXVlc3QmWC1BbXotRGF0ZT0yMDI0MDgwM1QyMzMzMDBaJlgtQW16LUV4cGlyZXM9MzAwJlgtQW16LVNpZ25hdHVyZT1mZWRhZGRmYmI3MzY5NTFlOGNjMjdjMGFiMzc5YzBkNWJhMDFlNTgyYjVmM2RhNGVlN2JmMDBiNDBhNmI0MzQxJlgtQW16LVNpZ25lZEhlYWRlcnM9aG9zdCZhY3Rvcl9pZD0wJmtleV9pZD0wJnJlcG9faWQ9MCJ9.zxvoR_zlj5Up8lHjAXD2pGmN46aBMWU29hklwCC6Na0)

#### Snapshots

The backbone of copy-on-write filesystems, managing snapshots and clones is a staple of storage management. This is currently a basic set of snap/clone/delete tools, but promotion and cronjob management is in the works!

#### Status

Everyone just clears those disk errors, right? Well maybe, but a graph of failures over time will surely inform your rush order of replacement drives. Optional integration with SMART monitoring tools is in development.

![Sample Pool Status](https://private-user-images.githubusercontent.com/122134152/347654089-e60618ba-11bf-46b0-b67a-21a96d4bcbf4.png?jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJnaXRodWIuY29tIiwiYXVkIjoicmF3LmdpdGh1YnVzZXJjb250ZW50LmNvbSIsImtleSI6ImtleTUiLCJleHAiOjE3MjI3MjgyODAsIm5iZiI6MTcyMjcyNzk4MCwicGF0aCI6Ii8xMjIxMzQxNTIvMzQ3NjU0MDg5LWU2MDYxOGJhLTExYmYtNDZiMC1iNjdhLTIxYTk2ZDRiY2JmNC5wbmc_WC1BbXotQWxnb3JpdGhtPUFXUzQtSE1BQy1TSEEyNTYmWC1BbXotQ3JlZGVudGlhbD1BS0lBVkNPRFlMU0E1M1BRSzRaQSUyRjIwMjQwODAzJTJGdXMtZWFzdC0xJTJGczMlMkZhd3M0X3JlcXVlc3QmWC1BbXotRGF0ZT0yMDI0MDgwM1QyMzMzMDBaJlgtQW16LUV4cGlyZXM9MzAwJlgtQW16LVNpZ25hdHVyZT04OTMyYmUwZmRlZDZkNjQ2ZGFjNjgzOTMyMmMzOWRkZDQyZjA3NzZhM2RjMDc1NWIwMzMwNjA4YzliMTk3MGU0JlgtQW16LVNpZ25lZEhlYWRlcnM9aG9zdCZhY3Rvcl9pZD0wJmtleV9pZD0wJnJlcG9faWQ9MCJ9.xqdH7EEO3I-UNRVuFIoYgeCXJKm2N3sZLT9N0jhOS6I)

### Installation

#### Debian/Ubuntu Install

Release .deb packages will be provided in GitHub releases. They can be downloaded and installed like any other package, replacing the path below with wherever you've downloaded the package. If the package enforces newer dependency versions than your system can provide, I'm happy to consider and test backwards compatibility. Otherwise, feel free to go through general installation

```
$ sudo apt install /path/to/storagecontrol.deb
```

This installation will also automatically create a crontab for running status updates once an hour in /etc/cron.d/storagecontrol, a configuration file at /etc/storagecontrol/conf, and a defualt workspace directory at /var/lib/storagecontrol.

#### General Install

First, you'll need the non-python system dependencies listed below, all of which you're likely to have already.

- zfsutils-linux (>=2.1.0)
- gzip
- openssh-client
- sudo

The easiest way for most systems to install StorageControl is by grabbing the source and using pip to install from the setup.py. We'll do this in a new python virtual environment below. Note that the workspace will need to be setup manually. Creation of the default /var/lib/storagecontrol directory is shown, but see [configuration](#shared-conf-file) for configuring an alternate workspace via /etc/storagecontrol/conf. 

```
git clone https://github.com/StatusMentis/StorageControl.git
cd StorageControl
python3 -m venv ~/.virtualenvs/StorageControl
~/.virtualenvs/StorageControl/activate
pip3 install .
sudo mkdir -m 777 /var/lib/storagecontrol
```

While the Debian package also installs an hourly monitoring crontab, this will also have to be done manually. It is technically optional, but recommended. This can be achieved as below, substituting your virtual env path

```
echo "00 * * * * ~/.virtualenvs/StorageControl/StorageControlUpdate" > /etc/cron.d/storagecontrol
```

### Usage

#### Server

Run the server as below. Since there can be inconsistencies in gunicorn installation, there is an option to test using the '--flask' argument. However, this is slow and insecure, and I recommend addressing this issue with a system-level gunicorn install instead

```
StorageControlServe                                 # When installed via debian package
~/.virtualenvs/StorageControl/StorageControlServe   # If following above venv naming
StorageControlServe --host 0.0.0.0 --port 5001      # These values are default without a conf file
```

When connecting to the server, hopefully you have either a static IP configured or a hostname routable from within your LAN (as you should already if you have a network drive, Jellyfin, or anything of that nature). If not, the IP address of your server will be subject to change. In either case, you can connect in the browser with e.g. http://192.168.1.1:5001 or http://nas.local:5001

#### Monitoring

Storage status updates can be run separately and automated with cron using the entrypoint below. This is done automatically in Debian installation. The --du argument controls whether the pool directory tree is walked to generate a usage breakdown. For a monitoring cronjob, it is not necessary and can be omitted if desired

```
StorageControlUpdate --du
```

#### Shared Conf File

Configuration can be changed with the /etc/storagecontrol/conf file. Below is the default state. The application workspace can be placed anywhere with general read and write permissions, but it should be kept consistent. Command line arguments override the default host and port settings

```
workspace=/var/lib/storagecontrol
default_port=5001
default_host=0.0.0.0
```