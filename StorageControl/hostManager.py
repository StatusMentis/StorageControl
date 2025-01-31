from datetime import datetime
import logging
from typing import List

from flask import Response
import requests

from configManager import ConfigManager
from dbManager import schema
from journalists.HostWriter import HostWriter
from reporters.endpointReporter import EndpointReporter
from reporters.statusReporter import StatusReporter


class HostManager:

    def __init__(self, endpointReporter: EndpointReporter, hostWriter: HostWriter, statReporter: StatusReporter):
        self.statReporter = statReporter
        self.reporter = endpointReporter
        self.writer = hostWriter

    def getMyHostId(self) -> str:
        return self.reporter.getMyHostId()
    
    def getHostUrl(self, hostId: str) -> str:
        return self.reporter.getHostUrl(hostId)
    
    def getOtherHosts(self) -> List[schema.Host]:
        return self.reporter.getOtherHosts(self.getMyHostId())
    
    def forwardRequestToHost(self, request, hostUrl: str):
        # When forwarding POST requests, data must be parsed with request.get_data() BEFORE ANY
        # access to request.form or request.json. Otherwise, the request data will be destroyed

        # https://stackoverflow.com/questions/6656363/proxying-to-another-web-service-with-flask
        try:
            res = requests.request(request.method,
                                    url=request.url.replace(request.host_url, f'{hostUrl}/'),
                                    headers={k:v for k,v in request.headers if k.lower() != 'host'},
                                    data=request.get_data(),
                                    cookies=request.cookies,
                                    allow_redirects = False,
                                    timeout=10)
        except Exception:
            logging.error("Failed to reach remote host at url " + request.url.replace(request.host_url, f'{hostUrl}/'))
            return Response(status=500)
        
        excluded_headers = ['content-encoding', 'content-length', 'transfer-encoding', 'connection'] 
        headers = [
            (k,v) for k,v in res.raw.headers.items()
            if k.lower() not in excluded_headers
        ]
        return Response(res.content, res.status_code, headers)
    
    def updateOthers(self):
        for host in self.getOtherHosts():
            hostUrl = "http://" + host.endpoint + ":" + host.port + "/Update"
            try:
                res = requests.request(method='GET', url=hostUrl, timeout=10)
                if res.status_code != 200 and res.status_code != 204:
                    logging.error("Failed to update remote host at " + hostUrl)
            except Exception as e:
                logging.error("Failed to update remote host at " + hostUrl)

    def writeOwnHost(self, hostId: str):
        self.writer.journal(hostId, ConfigManager.getExternalIP(), ConfigManager.getPort())

    def purgeStaleHosts(self):
        hosts = self.getOtherHosts()
        for host in hosts:
            if (datetime.now() - datetime.fromtimestamp(host.lastUpdate)).days > ConfigManager.getPurgeAfterDays():
                self.purgeHost(host.hostId)

    def purgeHost(self, hostId: str):
        pools = [pool.guid for pool in self.reporter.getHostPools(hostId)]
        deviceIds = []
        for pool in pools:
            vdevs, devs = self.statReporter.getPoolDevices(pool)
            deviceIds += [vdev.guid for vdev in vdevs] + [dev.guid for dev in devs]
        self.writer.purgeHost(hostId)
        self.writer.purgeHostPools(pools)
        self.writer.purgeHostDevices(deviceIds)