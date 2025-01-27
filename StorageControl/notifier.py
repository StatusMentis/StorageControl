import time
from typing import List
import requests, logging

from configManager import ConfigManager
from dbManager.messageSchema import StorageStatusMessage

def notifyStatus(messages: List[StorageStatusMessage]):
    if not ConfigManager.getEnableNotify():
        return
    messages.sort(key=lambda msg: msg.code)
    messages.reverse()
    logNotifyStatus(messages)
    ntfyNotifyStatus(messages)
    discordNotifyStatus(messages)
    slackNotifyStatus(messages)

def logNotifyStatus(messages: List[StorageStatusMessage]):
    logging.info("New status update (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + "):\n")
    for msg in messages:
        if msg.code < 1000:
            logging.info(msg.message)
        elif msg.code < 2000:
            logging.warn(msg.message)
        else:
            logging.error(msg.message)

def ntfyNotifyStatus(messages: List[StorageStatusMessage]):
    hookUrl = ConfigManager.getNtfyWebhook()
    if len(hookUrl) == 0:
        return
    
    batchMsg = ""
    priority = "low"
    for msg in messages:
        if msg.code < 1000:
            batchMsg += "ℹ️  " + msg.message + "\n"
        elif msg.code < 2000:
            batchMsg += "⚠️  " + msg.message + "\n"
            if not priority == "urgent":
                priority = "default"
        else:
            batchMsg += "❗  " + msg.message + "\n"
            priority = "urgent"
    
    response = requests.post(hookUrl, data=batchMsg.encode('utf-8'), headers={"Priority": priority})
    if response.status_code != 200:
        logging.error("Failed to send Ntfy notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())


def discordNotifyStatus(messages: List[StorageStatusMessage]):
    hookUrl = ConfigManager.getDiscordWebhook()
    if len(hookUrl) == 0:
        return
    
    batchMsg = "New status update (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + "):\n"
    for msg in messages:
        if msg.code < 1000:
            batchMsg += "ℹ️  " + msg.message + "\n"
        elif msg.code < 2000:
            batchMsg += "⚠️  " + msg.message + "\n"
        else:
            batchMsg += "❗  " + msg.message + "\n"
    
    response = requests.post(hookUrl, json={"content": batchMsg})
    if response.status_code != 204:
        logging.error("Failed to send Discord notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())
        
def slackNotifyStatus(messages: List[StorageStatusMessage]):
    hookUrl = ConfigManager.getSlackWebhook()
    if len(hookUrl) == 0:
        return
    
    batchMsg = "New status update (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + "):\n"
    for msg in messages:
        if msg.code < 1000:
            batchMsg += "ℹ️  " + msg.message + "\n"
        elif msg.code < 2000:
            batchMsg += "⚠️  " + msg.message + "\n"
        else:
            batchMsg += "❗  " + msg.message + "\n"
    
    response = requests.post(hookUrl, json={"text": batchMsg})
    if response.status_code != 204:
        logging.error("Failed to send Slack notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())
        
def notifyBackupStart(pool: str, snap: str, method: str, location: str, size: str):
    if not ConfigManager.getEnableNotify():
        return
    logNotifyBackupStart(pool, snap, method, location, size)
    ntfyNotifyBackupStart(pool, snap, method, location, size)
    discordNotifyBackupStart(pool, snap, method, location, size)
    slackNotifyBackupStart(pool, snap, method, location, size)

def logNotifyBackupStart(pool: str, snap: str, method: str, location: str, size: str):
    logging.info("New backup started for snapshot " + snap + " of pool " + pool + ". Backing up approximately " + size + " to " + method + \
                 " at " + location)
    
def ntfyNotifyBackupStart(pool: str, snap: str, method: str, location: str, size: str):
    hookUrl = ConfigManager.getNtfyWebhook()
    if len(hookUrl) == 0:
        return
    
    msg = "📝  Backup started for snapshot " + snap + \
        " of pool " + pool + ". Sending approximately " + size + " to " + method + " at " + location
    
    response = requests.post(hookUrl, data=msg.encode('utf-8'), headers={"Priority": "low"})
    if response.status_code != 200:
        logging.error("Failed to send Ntfy notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())


def discordNotifyBackupStart(pool: str, snap: str, method: str, location: str, size: str):
    hookUrl = ConfigManager.getDiscordWebhook()
    if len(hookUrl) == 0:
        return
    
    msg = "📝  Backup started (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + ") for snapshot " + snap + \
        " of pool " + pool + ". Backing up approximately " + size + " to " + method + " at " + location
    
    response = requests.post(hookUrl, json={"content": msg})
    if response.status_code != 204:
        logging.error("Failed to send Discord notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())
        
def slackNotifyBackupStart(pool: str, snap: str, method: str, location: str, size: str):
    hookUrl = ConfigManager.getSlackWebhook()
    if len(hookUrl) == 0:
        return
    
    msg = "📝  Backup started (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + ") for snapshot " + snap + \
        " of pool " + pool + ". Backing up approximately " + size + " to " + method + " at " + location
    
    response = requests.post(hookUrl, json={"text": msg})
    if response.status_code != 204:
        logging.error("Failed to send Slack notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())
        
def notifyBackupEnd(pool: str, snap: str, status: int):
    if not ConfigManager.getEnableNotify():
        return
    logNotifyBackupEnd(pool, snap, status)
    ntfyNotifyBackupEnd(pool, snap, status)
    discordNotifyBackupEnd(pool, snap, status)
    slackNotifyBackupEnd(pool, snap, status)

def logNotifyBackupEnd(pool: str, snap: str, status: int):
    if status == 0:
        logging.info("Backup complete for snapshot " + snap + " of pool " + pool + "!")
    elif status == 1:
        logging.error("Backup canceled for snapshot " + snap + " of pool " + pool)
    else:
        logging.error("Backup failed for snapshot " + snap + " of pool " + pool)

def ntfyNotifyBackupEnd(pool: str, snap: str, status: int):
    hookUrl = ConfigManager.getNtfyWebhook()
    if len(hookUrl) == 0:
        return
    
    if status == 0:
        msg = "✅  Backup complete for snapshot " + snap + " of pool " + pool + "!"
        priority = "default"
    elif status == 1:
        msg = "🔄  Backup canceled for snapshot " + snap + " of pool " + pool
        priority = "low"
    else:
        msg = "❗  Backup failed for snapshot " + snap + " of pool " + pool
        priority = "high"

    response = requests.post(hookUrl, data=msg.encode('utf-8'), headers={"Priority": priority})
    if response.status_code != 200:
        logging.error("Failed to send Ntfy notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())


def discordNotifyBackupEnd(pool: str, snap: str, status: int):
    hookUrl = ConfigManager.getDiscordWebhook()
    if len(hookUrl) == 0:
        return
    
    if status == 0:
        msg = "✅  Backup complete for snapshot " + snap + " of pool " + pool + "!"
    elif status == 1:
        msg = "🔄  Backup canceled for snapshot " + snap + " of pool " + pool
    else:
        msg = "❗  Backup failed for snapshot " + snap + " of pool " + pool
    
    response = requests.post(hookUrl, json={"content": msg})
    if response.status_code != 204:
        logging.error("Failed to send Discord notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())
        
def slackNotifyBackupEnd(pool: str, snap: str, status: int):
    hookUrl = ConfigManager.getSlackWebhook()
    if len(hookUrl) == 0:
        return
    
    if status == 0:
        msg = "✅  Backup complete for snapshot " + snap + " of pool " + pool + "!"
    elif status == 1:
        msg = "🔄  Backup canceled for snapshot " + snap + " of pool " + pool
    else:
        msg = "❗  Backup failed for snapshot " + snap + " of pool " + pool
    
    response = requests.post(hookUrl, json={"text": msg})
    if response.status_code != 204:
        logging.error("Failed to send Slack notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())