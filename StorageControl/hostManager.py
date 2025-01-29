import logging
from typing import List

from flask import Response
import requests

from dbManager import schema
from reporters.endpointReporter import EndpointReporter


class HostManager:

    def __init__(self, endpointReporter: EndpointReporter):
        self.reporter = endpointReporter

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
        res = requests.request(request.method,
                                url=request.url.replace(request.host_url, f'{hostUrl}/'),
                                headers={k:v for k,v in request.headers if k.lower() != 'host'},
                                data=request.get_data(),
                                cookies=request.cookies,
                                allow_redirects = False,
                                timeout=10)
        
        excluded_headers = ['content-encoding', 'content-length', 'transfer-encoding', 'connection'] 
        headers = [
            (k,v) for k,v in res.raw.headers.items()
            if k.lower() not in excluded_headers
        ]
        return Response(res.content, res.status_code, headers)
    
    def updateOthers(self):
        for host in self.getOtherHosts():
            hostUrl = "http://" + host.endpoint + ":" + host.port + "/Update"
            res = requests.request(method='GET', url=hostUrl)
            if res.status_code != 200 and res.status_code != 204:
                logging.error("Failed to update remote host at " + hostUrl)