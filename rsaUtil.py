import datetime, base64
from typing import Set

from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5
from Crypto import Random

class RSAUtil:
    privateKey = ""
    publicKeyPEM = ""
    seenNonces: Set[datetime.datetime] = set()

    NONCE_TIMEOUT_SECS = 120

    def __init__(self):
        self.privateKey = RSA.generate(2048, Random.new().read)
        self.publicKeyPEM = self.privateKey.publickey().exportKey(format="PEM")

    def verifyNonce(self, nonce: str) -> bool:
        for seenNonce in self.seenNonces.copy():
            if (datetime.datetime.now() - seenNonce).seconds > self.NONCE_TIMEOUT_SECS:
                self.seenNonces.remove(seenNonce)

        nonceDate = datetime.datetime.fromtimestamp(int(nonce) / 1000)
        if nonceDate in self.seenNonces or (datetime.datetime.now() - nonceDate).seconds > self.NONCE_TIMEOUT_SECS:
            return False
        
        self.seenNonces.add(nonceDate)
        return True
    
    def decrypt(self, encryptedBytes: str) -> str:
        encryptedStr = base64.b64decode(encryptedBytes)
        decryptor = PKCS1_v1_5.new(self.privateKey)
        decryptedPhrases = decryptor.decrypt(encryptedStr, '').decode("utf-8").split('\n', maxsplit=1)
        if len(decryptedPhrases) != 2:
            print("No nonce found")
            return None
        cleartext = decryptedPhrases[0]
        nonce = decryptedPhrases[1]
        if not self.verifyNonce(nonce):
            print("Nonce failed: " + nonce)
            return None
        print("Nonce passed: " + nonce)
        return cleartext
    
    def getPublicKeyPEM(self) -> str:
        return self.publicKeyPEM