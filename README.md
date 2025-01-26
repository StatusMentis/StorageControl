<h1 align="center">StorageControl</h1>

<p align="center"> <a href="#features">Features</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="#installation">Installation</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="#usage">Usage</a></p>

### Features

When you on-prem the big data into your living room, sometimes you need a lightweight user-space tool to manage and monitor your storage. StorageContol gives you exactly that, a simple interactive suite of tools to manage your ZFS pools and the data in them on the browser, from any device on your network. It runs side-by-side with any custom environment you choose, on any distribution (as long as it's Debian/Ubuntu for now, but feel free to use [General Installation](#general-install) anywhere else!).

#### ChronoBrowser

Sometimes you really need a time machine to track down that file you deleted six months ago, or perhaps when a whole directory looked a little different. Well, in the ChronoBrowser tab, you can compare any two snapshots as easily as using a file browser! If that doesn't sound good enough, the ability to restore, promote, and track individual file history is in development, so stay tuned!

![Sample ChronoBrowser](doc/SampleChronoBrowser.png)

#### Monitoring and Notifications

With the update engine running as a Cronjob, you'll get Discord or Slack notifications when your disk space is critical, your pools encounter read, write, or checksum errors, or pool health degrades. You can choose when to receive notifications, the critical space threshold, and how long to store status history. Soon you'll be able to set these per-pool, add more notification conditions, @ the user whose problem it is, and more! I also aim to support ntfy.sh and email, but these aren't free and will depend on interest.

![Sample Discord Notifications](doc/SampleDiscordNotifications.png)

#### Backups

Like eating your vegetables, everyone's gotta do it. Here you can offload the headache of managing your backup hosts! Monitor and send to remote ZFS hosts via SSH, create server-local backup files (perhaps on external cold storage), or push it to a different network drive. We'll track your progress on your first-time-this-year 5TB dump, as well as which snapshot to increment from! Considering support for cloud storage hosts, depends on interest.

#### Disk Usage

Man, what's eating all my storage? I've deleted everything in there! Well, with the Usage page, you can easily see the amount of disk you're using to store crusty old snapshots, as well as a breakdown of the currently referenced directory tree! Sorting, file deletion, and tree depth options are on their way!

![Sample Pool Usage](doc/SampleUsagePage.png)

#### Snapshots

The backbone of copy-on-write filesystems, managing snapshots and clones is a staple of storage management. This is currently a basic set of snap/clone/delete tools, but promotion and cronjob management is in the works!

#### Status

Everyone just clears those disk errors, right? Well maybe, but a graph of corrected errors over time will surely inform your rush order of replacement drives. Optional integration with SMART monitoring tools is in development.

![Sample Pool Status](doc/SampleStatusPage.png)

### Installation

#### Debian/Ubuntu Install

Release .deb packages will be provided in GitHub releases. They can be downloaded and installed like any other package, replacing the path below with wherever you've downloaded the package. If the package enforces newer dependency versions than your system can provide, I'm happy to consider and test backwards compatibility. Otherwise, feel free to go through general installation

```
$ sudo apt install /path/to/storagecontrol.deb
```

This installation will also automatically create a crontab for running status updates once an hour in /etc/cron.d/storagecontrol, a configuration file at /etc/storagecontrol/conf, and a defualt workspace directory at /var/lib/storagecontrol.

#### General Install

First, you'll need the non-python system dependencies listed below, most of which you're likely to have already.

- zfsutils-linux (>=2.1.0)
- gzip
- openssh-client
- sudo
- diffutils
- smartmontools

The easiest way for most systems to install StorageControl is by grabbing the source and using pip to install from the setup.py. We'll do this in a new python virtual environment below. Note that the workspace will need to be setup manually. Creation of the default /var/lib/storagecontrol directory is shown, but see [configuration](#shared-conf-file) for configuring an alternate workspace via /etc/storagecontrol/conf. 

```
git clone https://github.com/StatusMentis/StorageControl.git
cd StorageControl
python3 -m venv ~/.virtualenvs/StorageControl
~/.virtualenvs/StorageControl/activate
pip3 install .
sudo mkdir -m 777 /var/lib/storagecontrol
```

While the Debian package also installs an hourly monitoring crontab, this will have to be done manually too. It is technically optional, but recommended. This can be achieved as below, substituting your virtual env path.

```
sudo -i
echo "00 * * * * root ~/.virtualenvs/StorageControl/StorageControlUpdate" > /etc/cron.d/storagecontrol
chmod 644 /etc/cron.d/storagecontrol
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

Notifications are controlled by the following values in /etc/storagecontrol/conf. Check here for details on generating webhook URLs in your [Discord server](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks) and [Slack channel](https://api.slack.com/messaging/webhooks). Just paste your URLs after 'webhook=' and you're good to go! Set 'crit_usage_percent' to the usage percentage you'd like to receive notifications above. Remember ZFS can run into serious problems if your usage is too high!

```
always_notify=False
crit_usage_percent=80
discord_webhook=
slack_webhook=
```

#### Shared Conf File

Configuration can be changed with the /etc/storagecontrol/conf file. Below is the default state. The application workspace can be placed anywhere with general read and write permissions, but it should be kept consistent. See [Monitoring](#monitoring) for notification settings. Usage tree depth controls how deep the directory breakdown is on your [Usage](#disk-usage) page and 'days_to_keep_status' sets how far back the graphs on your [Status](#status) page go.

```
# Persistent storage location for storage status and application state
workspace=/var/lib/storagecontrol
# Command line arguments override these default host and port settings
default_port=5001
default_host=0.0.0.0
# Control status updates and notifications
always_notify=False
crit_usage_percent=80
days_to_keep_status=90
usage_tree_depth=3
discord_webhook=
slack_webhook=
```