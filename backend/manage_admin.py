"""Gestion locale de l'administrateur COAST-IA sur la base Redis de production.

À placer dans backend/manage_admin.py, puis exécuter à la racine:
    python -m backend.manage_admin

Aucune route HTTP de réinitialisation, aucun secret enregistré dans le code.
"""
import getpass
import os
import secrets
import sys
import warnings
from urllib.parse import urlsplit

from . import accounts, sharedstore


def secret(prompt):
    # Ne jamais accepter le repli de getpass sur une saisie visible.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def provision(email, name, password, previous):
    """Crée ou actualise un seul compte, avec invalidation des anciennes sessions."""
    email = accounts.validate_email(email)
    accounts.validate_password(password)
    key = "user:" + accounts.uid(email)
    if previous is None:
        candidate = accounts.new_user(email, name, password, "admin")
        return accounts.put(key, candidate, nx=True)
    updated = {
        **previous,
        "password": accounts.password_hash(password),
        "role": "admin",
        "active": True,
        "version": secrets.token_hex(16),
    }
    return accounts.replace_if_current(key, previous, updated)


def main():
    print("\nCOAST-IA — Création / réinitialisation administrateur")
    print("Utilisez la même base Upstash que votre application Vercel en production.")
    url = input("REST URL Upstash (https://...upstash.io) : ").strip()
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname
        or not parsed.hostname.endswith(".upstash.io")
        or parsed.username or parsed.password or parsed.port not in (None,443)
        or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        print("URL invalide. Copiez le REST URL officiel de votre base Upstash.")
        return 1
    token = secret("REST TOKEN Upstash (lecture/écriture, saisie masquée) : ").strip()
    if not token:
        print("Token manquant.")
        return 1
    # Exclusivement en mémoire pour le processus local.
    os.environ["UPSTASH_REDIS_REST_URL"] = url.rstrip("/")
    os.environ["UPSTASH_REDIS_REST_TOKEN"] = token
    sharedstore.ENABLED = True
    if not sharedstore.ready():
        print("Connexion Redis impossible. Vérifiez l'URL, le token et Internet.")
        return 1
    print("Connexion Redis réussie.")
    email = accounts.validate_email(input("Adresse e-mail administrateur : "))
    key = "user:" + accounts.uid(email)
    previous = accounts.get(key)
    if previous:
        print("Compte existant — rôle actuel :", previous.get("role"))
        print("Seul ce compte sera modifié. Ses anciennes sessions seront invalidées.")
        name = previous.get("name", "Administrateur COAST-IA")
    else:
        print("Ce compte n'existe pas : création d'un nouvel administrateur.")
        name = input("Nom complet (entrée = Administrateur COAST-IA) : ").strip() or "Administrateur COAST-IA"
        if not 2 <= len(name) <= 80:
            print("Nom invalide (2 à 80 caractères).")
            return 1
    password = secret("Nouveau mot de passe COAST-IA (12 à 128 caractères) : ")
    if not 12 <= len(password) <= 128:
        print("Le mot de passe doit contenir 12 à 128 caractères.")
        return 1
    if password != secret("Confirmer le nouveau mot de passe : "):
        print("Les mots de passe ne correspondent pas.")
        return 1
    print("Adresse ciblée :", email)
    print("Le rôle final sera Administrateur. Tous les autres comptes restent inchangés.")
    if input("Tapez OUI pour confirmer : ").strip().upper() != "OUI":
        print("Opération annulée.")
        return 1
    if not provision(email, name, password, previous):
        print("Le compte a changé pendant l'opération. Relancez le script.")
        return 1
    saved = accounts.get(key)
    if not saved or saved["role"] != "admin" or not saved["active"] or not accounts.verify(password, saved["password"]):
        print("Vérification du compte impossible. Ne relancez pas sans vérifier la base.")
        return 1
    print("SUCCÈS : compte administrateur enregistré et vérifié dans Redis.")
    print("Connectez-vous à COAST-IA avec cette adresse et votre nouveau mot de passe.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nOpération interrompue. Si vous aviez confirmé, vérifiez la connexion avant de recommencer.")
        sys.exit(1)
    except getpass.GetPassWarning:
        print("La saisie masquée est indisponible. Utilisez le terminal PowerShell de VS Code.")
        sys.exit(1)
    except Exception as exc:
        # Ne jamais afficher les données de requête, URL secrète ou token.
        if isinstance(exc, accounts.HTTPException):
            print(exc.detail)
        else:
            print("Échec de l'opération Redis ou de la configuration Python. Vérifiez la base, le token et la connexion.")
        sys.exit(1)
