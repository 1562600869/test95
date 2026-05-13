import os
import time
import hashlib
import binascii
import hmac
from config import ADMIN_USERNAME, ADMIN_PASSWORD_HASH, SESSION_EXPIRE_SECONDS

sessions = {}

def verify_password(password, stored_hash):
    salt_hex, dk_hex = stored_hash.split(':')
    salt = binascii.unhexlify(salt_hex)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
    computed_hash = binascii.hexlify(dk).decode()
    return hmac.compare_digest(dk_hex.encode(), computed_hash.encode())

def login(username, password):
    if username != ADMIN_USERNAME:
        return None
    if not verify_password(password, ADMIN_PASSWORD_HASH):
        return None
    token = os.urandom(32).hex()
    sessions[token] = {'expires': time.time() + SESSION_EXPIRE_SECONDS}
    return token

def logout(token):
    if token in sessions:
        del sessions[token]

def check_session(token):
    if not token or token not in sessions:
        return False
    session = sessions[token]
    if time.time() > session['expires']:
        del sessions[token]
        return False
    session['expires'] = time.time() + SESSION_EXPIRE_SECONDS
    return True
