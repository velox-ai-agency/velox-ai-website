#!/usr/bin/env python3
"""Decrypt n8n credential to read the Evolution 'server-url'."""
import json
import sqlite3
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import base64

DB = 'file:/var/lib/docker/volumes/n8n_data/_data/database.sqlite?mode=ro'
CFG = '/var/lib/docker/volumes/n8n_data/_data/config'

encryption_key = json.load(open(CFG))['encryptionKey'].encode()
con = sqlite3.connect(DB, uri=True)
data = con.execute(
    "SELECT data FROM credentials_entity WHERE type='evolutionApi'").fetchone()[0]
env = json.loads(data)['data']

# n8n: data = [t, salt, iv, ciphertext+tag]  (t and salt are 'n8n' when keyPath not set)
t, salt, iv, ct = env
key = encryption_key if t == 'n8n' else encryption_key + salt.encode()
plain = AESGCM(key).decrypt(bytes(iv), base64.b64decode(ct), None)
print(json.dumps(json.loads(plain), indent=1))
