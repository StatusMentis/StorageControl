import time
from typing import List
import requests, logging

from processStatus import StorageStatusMessage
from sysInterface import SysInterface

def notify(messages: List[StorageStatusMessage]):
    messages.sort(key=lambda msg: msg.code.value)
    messages.reverse()
    logNotify(messages)
    discordNotify(messages)
    slackNotify(messages)

def logNotify(messages: List[StorageStatusMessage]):
    logging.info("New status update (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + "):\n")
    for msg in messages:
        if msg.code.value < 1000:
            logging.info(msg.message)
        elif msg.code.value < 2000:
            logging.warn(msg.message)
        else:
            logging.error(msg.message)

def discordNotify(messages: List[StorageStatusMessage]):
    hookUrl = SysInterface.getDiscordWebhook()
    if len(hookUrl) == 0:
        return
    
    batchMsg = "New status update (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + "):\n"
    for msg in messages:
        if msg.code.value < 1000:
            batchMsg += "ℹ️  " + msg.message + "\n"
        elif msg.code.value < 2000:
            batchMsg += "⚠️  " + msg.message + "\n"
        else:
            batchMsg += "❗  " + msg.message + "\n"
    
    response = requests.post(hookUrl, json={"content": batchMsg})
    if response.status_code != 204:
        logging.error("Failed to send Discord notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())
        
def slackNotify(messages: List[StorageStatusMessage]):
    hookUrl = SysInterface.getSlackWebhook()
    if len(hookUrl) == 0:
        return
    
    batchMsg = "New status update (" + time.strftime('%l:%M%p %Z on %b %d, %Y').strip() + "):\n"
    for msg in messages:
        if msg.code.value < 1000:
            batchMsg += "ℹ️  " + msg.message + "\n"
        elif msg.code.value < 2000:
            batchMsg += "⚠️  " + msg.message + "\n"
        else:
            batchMsg += "❗  " + msg.message + "\n"
    
    response = requests.post(hookUrl, json={"text": batchMsg})
    if response.status_code != 204:
        logging.error("Failed to send Slack notification via webhook. Please check URL validity. Response content: "
                      + response.content.decode())