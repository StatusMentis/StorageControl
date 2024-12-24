import datetime, base64
from typing import Set

from Cryptodome.PublicKey import RSA
from Cryptodome.Cipher import PKCS1_v1_5
from Cryptodome import Random

class RSAUtil:
    privateKey = ""
    publicKeyPEM = ""
    seenNonces: Set[datetime.datetime] = set()

    NONCE_TIMEOUT_SECS = 120

    def __init__(self):
        self.privateKey = RSA.generate(2048, Random.new().read)
        self.publicKeyPEM = self.privateKey.publickey().exportKey(format="PEM")

    def verifyNonce(self, nonce: str) -> bool:
        self.seenNonces = {seenNonce for seenNonce in self.seenNonces
                           if (datetime.datetime.now() - seenNonce).total_seconds() < self.NONCE_TIMEOUT_SECS}

        nonceDate = datetime.datetime.fromtimestamp(int(nonce) / 1000)
        if nonceDate in self.seenNonces or (datetime.datetime.now() - nonceDate).total_seconds() > self.NONCE_TIMEOUT_SECS:
            return False
        
        self.seenNonces.add(nonceDate)
        return True
    
    def decrypt(self, encryptedBytes: str) -> str:
        encryptedStr = base64.b64decode(encryptedBytes)
        decryptor = PKCS1_v1_5.new(self.privateKey)
        decryptedPhrases = decryptor.decrypt(encryptedStr, '').decode("utf-8").split('\n', maxsplit=1)
        if len(decryptedPhrases) != 2:
            return None
        cleartext = decryptedPhrases[0]
        nonce = decryptedPhrases[1]
        if not self.verifyNonce(nonce.strip()):
            return None
        return cleartext
    
    def getPublicKeyPEM(self) -> str:
        return self.publicKeyPEM