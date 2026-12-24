"""Mots de passe : seule une empreinte salée (scrypt) est enregistrée."""
import hashlib, hmac, os

def hacher(mdp):
    sel = os.urandom(16)
    return sel.hex() + "$" + hashlib.scrypt(mdp.encode(), salt=sel, n=2**14, r=8, p=1).hex()

def verifier(mdp, empreinte):
    if not empreinte:
        return False
    sel, h = empreinte.split("$")
    essai = hashlib.scrypt(mdp.encode(), salt=bytes.fromhex(sel), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(essai, h)
