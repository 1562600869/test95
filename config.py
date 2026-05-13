import os
import hashlib
import binascii

ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'admin123'

def hash_password(password, salt=None):
    if salt is None:
        salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
    return binascii.hexlify(salt).decode() + ':' + binascii.hexlify(dk).decode()

ADMIN_PASSWORD_HASH = hash_password(ADMIN_PASSWORD)

SECRET_KEY = os.urandom(32).hex()
SESSION_EXPIRE_SECONDS = 1800
PER_PAGE = 10
RSS_COUNT = 20
