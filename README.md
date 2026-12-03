<h1 align="center">StorageControl</h1>

<p align="center"> <a href="#features">Features</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="#installation">Installation</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="#usage">Usage</a></p>

**Disclaimer: I am not a security professional and this application has not been hardened. It is provided as-is under the AGPLv3 license and I currently recommend running it exclusively on a private network, virtual or physical.**

### Features

When you on-prem the big data into your living room, sometimes you need a lightweight user-space tool to manage and monitor your storage. StorageContol gives you exactly that, a simple interactive suite of tools to manage your ZFS pools and the data in them on the browser, from any device on your network. It runs side-by-side with any custom environment you choose, on any distribution (as long as it's Debian/Ubuntu for now, but feel free to use [General Installation](#general-install) anywhere else!). Properly packaged release coming soon™.

#### Synchronize Many Storage Servers

Have your files distributed over 5 different Mac minis you picked up at a yard sale? No problem. Simply point each StorageControl server to a shared database and you can monitor all of them on one page. Need to create a snapshot on one, check the drive temps on another, and cherry pick an old file on the third? Let StorageControl automatically forward your commands to the machine your data is sitting on. See more details in [configuration](#configuration).

#### ChronoBrowser

Sometimes you really need a time machine to track down that file you deleted six months ago, or perhaps when a whole directory looked a little different. Well, in the ChronoBrowser tab, you can compare any two snapshots as easily as using a file browser! If that doesn't sound good enough, the ability to restore, promote, and track individual file history is in development, so stay tuned!

![Sample ChronoBrowser](doc/SampleChronoBrowser.png)

#### Monitoring and Notifications

With the update engine running as a Cronjob, you'll get Ntfy, Discord, or Slack notifications when your disk space is critical, your drives get too hot, your pools encounter correctable errors, or a variety of other scenarios. You can choose when to receive notifications, critical thresholds, and how long to store status history. Eventually, you'll be able to set these per-pool, add more notification conditions, @ the user whose problem it is, and more! See [Monitoring](#monitoring) for more detail

![Sample Discord Notifications](doc/SampleDiscordNotifications.png)

#### Backups

Like eating your vegetables, everyone's gotta do it. Here you can offload the headache of managing your backup hosts! Monitor and send to remote ZFS hosts via SSH, create server-local backup files (perhaps on external cold storage), or push it to a different network drive. We'll track your progress on your first-time-this-year 5TB dump, as well as which snapshot to increment from! Support for cloud hosts and custom backup pipelines (e.g. cherrypick, compress, encrypt, test, then upload) is on the roadmap

#### Disk Usage

Man, what's eating all my storage? I've deleted everything in there! With the Usage page, you can easily see the amount of disk you're using to store crusty old snapshots, as well as a breakdown of the currently referenced directory tree. Sorting options, file deletion, and more are on their way!

![Sample Pool Usage](doc/SampleUsagePage.png)

#### Snapshots

The backbone of copy-on-write filesystems, managing snapshots and clones is a staple of storage management. This is currently a basic set of snap/clone/delete tools, but promotion and cronjob management is in the works!

#### Status

Everyone just clears those disk errors, right? Maybe, but a graph of corrected errors over time will surely inform your rush order of replacement drives. 

![Sample Pool Status](doc/SampleStatusPage.png)

#### Drives

The beating heart of your enormous, encrypted homework folder, each drive can be monitored individually. SMART information is naturally available through integration with smartmontools, as well as a graph of recent temperature. Use it to push notifications when drives are overheating, or simply monitor the temperature swings of a northeast apartment with no centrail air conditioning. Notice the configurable site-wide dark theme!

![Sample Drive Status](doc/SampleDrivesPage.png)

### Installation

#### Debian/Ubuntu Install

Release .deb packages will be provided in GitHub releases. They can be downloaded and installed like any other package, replacing the path below with wherever you've downloaded the package. If the package enforces newer dependency versions than your system can provide, I'm happy to consider and test backwards compatibility. Otherwise, feel free to go through general installation

```
$ sudo apt install /path/to/storagecontrol.deb
```

This installation will also automatically create a crontab for running status updates every ten minutes in /etc/cron.d/storagecontrol and a heartbeat update every two minutes, a configuration file at /etc/storagecontrol/conf, and a defualt workspace directory at /var/lib/storagecontrol.

#### General Install

First, you'll need the non-python system dependencies listed below, most of which you're likely to have already.

- zfsutils-linux (>=2.1.0)
- gzip
- openssh-client
- diffutils
- smartmontools

The easiest way for most systems to install StorageControl is by grabbing the source and using pip to install from the setup.py. We'll do this in a new python virtual environment below. Note that the workspace will need to be setup manually. Creation of the default /var/lib/storagecontrol directory is shown, but see [configuration](#configuration) for configuring an alternate workspace via /etc/storagecontrol/conf. 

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
echo "*/10 * * * * root StorageControlUpdate" >> /etc/cron.d/storagecontrol
echo "*/2 * * * * root StorageControlUpdate -b" >> /etc/cron.d/storagecontrol
echo "1 2 * * * root StorageControlUpdate -d" >> /etc/cron.d/storagecontrol
chmod 644 /etc/cron.d/storagecontrol
```

### Usage

#### Server

Run the server as below. Since there can be inconsistencies in gunicorn installation, there is an option to test using the '--flask' argument. However, this is slow and insecure, and I recommend addressing this issue with a system-level gunicorn install instead

```
StorageControlServe                                 # When installed via debian package
~/.virtualenvs/StorageControl/StorageControlServe   # If following above venv naming
StorageControlServe
```

When connecting to the server, hopefully you have either a static IP configured or a hostname routable from within your LAN (as you should already if you have a network drive, Jellyfin, or anything of that nature). If not, the IP address of your server will be subject to change. In either case, you can connect in the browser with e.g. http://192.168.1.1:5001 or http://nas.local:5001 by default, or modify the port as in [configuration](#configuration).

#### Monitoring

Storage status updates can be run separately and automated with cron using the entrypoint below. This is done automatically in Debian installation. The --du argument controls whether the pool directory tree is walked to generate a usage breakdown. For a monitoring cronjob, it is not necessary and can be omitted if desired. Similarly, the --heartbeat argument can typically be left out on manual update, but is run every two minutes using the default cron config. The heartbeat notifies other StorageControl servers using the same database the status of the reporting host.

```
StorageControlUpdate --du
```

Notifications are controlled through the settings page. Globally enabled/disable notifications, set the critical disk usage and temperature, and configure webhook URLs to recieve notifications through your [Ntfy topic](https://docs.ntfy.sh/publish/), [Discord server](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks), or [Slack channel](https://api.slack.com/messaging/webhooks). You'll also recieve notifications for correctable errors, a non-passing SMART check, a drive that isn't connected, or a failed update.

#### Configuration

Configuration can be changed with the /etc/storagecontrol/conf file. Below is the default state. The application workspace can be placed anywhere with general read and write permissions, but it should be kept consistent. 

The database options are important. If only one NAS/server is present, then db_type can be left as 'local' and the following settings can be ignored. However, in order for several StorageControl servers to work in unison, they must connect to a central Postgres database with db_type 'postgres'. The following settings illustrate precisely that using the default Postgres config specified in the sample docker-compose.yml file provided at the base of the repo. In that case, the external IP address may also be provided if some servers are not on the same network. If all servers are reachable internally, this can be left as 'local-auto'. With these settings configured, StorageControl servers that are able to find the database will automatically synchronize and you can connect to any individual server with commands forwarded to the machine where they are needed!

```
# Persistent storage location for storage status and application state
workspace=/var/lib/storagecontrol
default_port=5001
default_host=0.0.0.0

# Database configuration for monitoring and reporting
db_type=local
# Following is required when using db_type=postgres above
# These correspond to the sample docker-compose.yaml running locally. Please change them accordingly
pg_host=127.0.0.1
pg_port=5432
pg_name=storagecontrol_state
pg_user=storagecontrol
pg_pass=abcd

# Following is the IP address other nodes can use to reach this host, if using multiple servers
# Using local-auto or global-auto will attempt to detect LAN and external IPs respectively. Best to set manually though
external_ip=local-auto
```

#### Account Setup

On the first startup, one account can be freely created and will recieve administrator permissions. Afterward, account creation must be done with the permission of an existing administrator. Log in to an admin account and navigate to the settings page. Here there are options to view account creation and admin creation keys. One of these must be used to create every following account, with each key bestowing its associated permissions to the created account. Non-administrator accounts cannot view these keys and hence cannot allow account creation. Each key is specific to the StorageControl server handling account creation. After any key is used, both will be automatically rotated out, or any admin may rotate the keys manually.

If you manage to lose access to every administrator account like the bumbling fool you are, recovery must be performed using the following steps.
1. Shut down the server
2. In /etc/storagecontrol/conf, add an additional line containing "admin_creation_key=XXX" where XXX will be your temporary admin account creation key
3. Restart the server and use the temporary key above to create a new admin account. The key will then be automatically rotated to an unknown one
4. Remove the temporary key from /etc/storagecontrol/conf to prevent it from being reloaded the next time the server is restarted


### Contributors

I won't be accepting other contributors at this time. I am still assessing licensing and I want to retain the ability to switch to a more permissive license in the future. When I sort terms out and publicize the repo more broadly, I will reconsider. Please feel free to file any issues, but I can't yet make solid commitments for attending to them. Thank you!