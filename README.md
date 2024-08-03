## StorageControl

When you on-prem the big data into your living room, sometimes you need a lightweight user-space tool to manage your storage. StorageContol give you exactly that, a simple interactive suite of tools to manage your ZFS pools and the data in them on the browser, from any device on your network. It runs side-by-side with any custom environment you choose, on any distribution (as long as it's Debian/Ubuntu for now, but feel free to run the python from source while I figure out how to package for others!).

### ChronoBrowser

Sometimes you really need a time machine to track down that file you deleted six months ago, or perhaps when a whole directory looked a little different. Well, in the ChronoBrowser tab, you can compare any two snapshots as easily as using a file browser! If that doesn't good enough, the ability to restore, promote, and track individual file history is in development, so stay tuned!

![Sample ChronoBrowser](https://private-user-images.githubusercontent.com/122134152/354754902-fd7626a7-2655-4b9e-8865-bfe990525a48.png?jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJnaXRodWIuY29tIiwiYXVkIjoicmF3LmdpdGh1YnVzZXJjb250ZW50LmNvbSIsImtleSI6ImtleTUiLCJleHAiOjE3MjI3MjgxNjcsIm5iZiI6MTcyMjcyNzg2NywicGF0aCI6Ii8xMjIxMzQxNTIvMzU0NzU0OTAyLWZkNzYyNmE3LTI2NTUtNGI5ZS04ODY1LWJmZTk5MDUyNWE0OC5wbmc_WC1BbXotQWxnb3JpdGhtPUFXUzQtSE1BQy1TSEEyNTYmWC1BbXotQ3JlZGVudGlhbD1BS0lBVkNPRFlMU0E1M1BRSzRaQSUyRjIwMjQwODAzJTJGdXMtZWFzdC0xJTJGczMlMkZhd3M0X3JlcXVlc3QmWC1BbXotRGF0ZT0yMDI0MDgwM1QyMzMxMDdaJlgtQW16LUV4cGlyZXM9MzAwJlgtQW16LVNpZ25hdHVyZT1mYTE4NzljOWViYzJkYWYyM2M2MGY4ODIxOTFiODljMDgyZDVkOWJkZDBiNWUxYjMyNmFmN2EzMWMzMDI2OThlJlgtQW16LVNpZ25lZEhlYWRlcnM9aG9zdCZhY3Rvcl9pZD0wJmtleV9pZD0wJnJlcG9faWQ9MCJ9.8-QNv4BPA1fc5ylCp5ph903l2D6CL-P12QxcJV-Jla8)

### Monitoring

Run the updater engine as a service or cronjob and you'll get emails when your disk space is critical, your pools encounter read, write, or checksum errors, or pool health degrades. Soon this will be configurable per-pool, so that you can forward email spam to whoever is munching your disk I/O!

### Backups

Like eating your vegetables, everyone's gotta do it. Here you can offload the headache of managing your backup hosts! Monitor and send to remote ZFS hosts via SSH, create server-local backup files (perhaps on external cold storage), or push it to a different network drive. We'll track your progress on your first-time-this-year 5TB dump, as well as which snapshot to increment from! Considering support for cloud storage hosts, depends on interest.

### Usage

Man, what's eating all my storage? I've deleted everything in there! Well, with the Usage page, you can easily see the amount of disk you're using to store crusty old snapshots, as well as a breakdown of the currently referenced directory tree! Sorting, file deletion, and tree depth options are on their way!

![Sample Pool Usage](https://private-user-images.githubusercontent.com/122134152/347654468-20e283af-e83f-40a0-b9c9-aa85b6dd7707.png?jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJnaXRodWIuY29tIiwiYXVkIjoicmF3LmdpdGh1YnVzZXJjb250ZW50LmNvbSIsImtleSI6ImtleTUiLCJleHAiOjE3MjI3MjgyODAsIm5iZiI6MTcyMjcyNzk4MCwicGF0aCI6Ii8xMjIxMzQxNTIvMzQ3NjU0NDY4LTIwZTI4M2FmLWU4M2YtNDBhMC1iOWM5LWFhODViNmRkNzcwNy5wbmc_WC1BbXotQWxnb3JpdGhtPUFXUzQtSE1BQy1TSEEyNTYmWC1BbXotQ3JlZGVudGlhbD1BS0lBVkNPRFlMU0E1M1BRSzRaQSUyRjIwMjQwODAzJTJGdXMtZWFzdC0xJTJGczMlMkZhd3M0X3JlcXVlc3QmWC1BbXotRGF0ZT0yMDI0MDgwM1QyMzMzMDBaJlgtQW16LUV4cGlyZXM9MzAwJlgtQW16LVNpZ25hdHVyZT1mZWRhZGRmYmI3MzY5NTFlOGNjMjdjMGFiMzc5YzBkNWJhMDFlNTgyYjVmM2RhNGVlN2JmMDBiNDBhNmI0MzQxJlgtQW16LVNpZ25lZEhlYWRlcnM9aG9zdCZhY3Rvcl9pZD0wJmtleV9pZD0wJnJlcG9faWQ9MCJ9.zxvoR_zlj5Up8lHjAXD2pGmN46aBMWU29hklwCC6Na0)

### Snapshots

The backbone of copy-on-write filesystems, managing snapshots and clones is a staple of storage management. This is currently a basic set of snap/clone/delete tools, but promotion and cronjob management is in the works!

### Status

Everyone just clears those disk errors, right? Well maybe, but a graph of failures over time will surely inform your rush order of replacement drives. Optional integration with SMART monitoring tools is in development.

![Sample Pool Status](https://private-user-images.githubusercontent.com/122134152/347654089-e60618ba-11bf-46b0-b67a-21a96d4bcbf4.png?jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJnaXRodWIuY29tIiwiYXVkIjoicmF3LmdpdGh1YnVzZXJjb250ZW50LmNvbSIsImtleSI6ImtleTUiLCJleHAiOjE3MjI3MjgyODAsIm5iZiI6MTcyMjcyNzk4MCwicGF0aCI6Ii8xMjIxMzQxNTIvMzQ3NjU0MDg5LWU2MDYxOGJhLTExYmYtNDZiMC1iNjdhLTIxYTk2ZDRiY2JmNC5wbmc_WC1BbXotQWxnb3JpdGhtPUFXUzQtSE1BQy1TSEEyNTYmWC1BbXotQ3JlZGVudGlhbD1BS0lBVkNPRFlMU0E1M1BRSzRaQSUyRjIwMjQwODAzJTJGdXMtZWFzdC0xJTJGczMlMkZhd3M0X3JlcXVlc3QmWC1BbXotRGF0ZT0yMDI0MDgwM1QyMzMzMDBaJlgtQW16LUV4cGlyZXM9MzAwJlgtQW16LVNpZ25hdHVyZT04OTMyYmUwZmRlZDZkNjQ2ZGFjNjgzOTMyMmMzOWRkZDQyZjA3NzZhM2RjMDc1NWIwMzMwNjA4YzliMTk3MGU0JlgtQW16LVNpZ25lZEhlYWRlcnM9aG9zdCZhY3Rvcl9pZD0wJmtleV9pZD0wJnJlcG9faWQ9MCJ9.xqdH7EEO3I-UNRVuFIoYgeCXJKm2N3sZLT9N0jhOS6I)
