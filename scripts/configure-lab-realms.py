#!/usr/bin/env python3
"""Bootstrap each application realm once, retaining its local accounts and roles."""
import base64
import getpass
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

KUBECTL = ["kubectl", "--context", "hermes-athena-lab"]
SERVER = "http://10.96.0.45:8080"


def call(path, *, token=None, data=None, form=None):
    headers = {}
    body = None
    if token:
        headers["Authorization"] = "Bearer " + token
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(SERVER + path, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as reply:
        raw = reply.read()
        return json.loads(raw) if raw else None


def existing_users(app, saved):
    # Verification runs inside the existing API. Passwords travel on stdin only.
    fetch = """
from packages.runtime.db import tx
import json
with tx() as cur:
    cur.execute('select username,user_role from app_users order by username')
    print(json.dumps(cur.fetchall()))
"""
    verify = """
import json, sys
from packages.runtime.users import matches
from packages.runtime.db import tx
username, password = json.load(sys.stdin)
with tx() as cur:
    cur.execute('select salt,verifier from app_users where username=:1', [username])
    sys.exit(0 if matches(password, *cur.fetchone()) else 1)
"""
    command = KUBECTL + ["-n", app, "exec", "-i", "deploy/api", "--", "python", "-c"]
    accounts = json.loads(subprocess.check_output(command + [fetch]))
    users = []
    for username, role in accounts:
        if role not in ("admin", "analist", "cititor"):
            raise ValueError(f"{app}/{username}: rol necunoscut")
        if saved.get("username") == username:
            password = saved["password"]
        else:
            password = getpass.getpass(f"Parola existentă pentru {app}/{username}: ")
        subprocess.run(command + [verify], input=json.dumps([username, password]).encode(), check=True)
        users.append({"username": username, "enabled": True, "clientRoles": {app: [role]},
                      "credentials": [{"type": "password", "value": password, "temporary": False}]})
    return users


def realm(app, users):
    origin = f"http://{app}.localhost:8088"
    return {
        "realm": app, "displayName": app.capitalize(), "enabled": True,
        "sslRequired": "none", "loginTheme": app, "bruteForceProtected": True,
        "registrationAllowed": False, "loginWithEmailAllowed": False,
        "roles": {"client": {app: [{"name": r} for r in ("admin", "analist", "cititor")]}},
        "clients": [{
            "clientId": app, "protocol": "openid-connect", "publicClient": True,
            "standardFlowEnabled": True, "directAccessGrantsEnabled": False,
            "implicitFlowEnabled": False, "redirectUris": [origin + "/"], "webOrigins": [origin],
            "attributes": {"pkce.code.challenge.method": "S256", "login_theme": app,
                           "post.logout.redirect.uris": origin + "/"},
            "protocolMappers": [{
                "name": "application-audience", "protocol": "openid-connect",
                "protocolMapper": "oidc-audience-mapper",
                "config": {"included.client.audience": app, "access.token.claim": "true",
                           "id.token.claim": "false"},
            }],
        }],
        # The local accounts have only a username. Additional profile fields are optional.
        "components": {"org.keycloak.userprofile.UserProfileProvider": [{
            "name": "declarative-user-profile", "providerId": "declarative-user-profile",
            "config": {"kc.user.profile.config": [json.dumps({"attributes": [
                {"name": name, "permissions": {"view": ["admin", "user"], "edit": ["admin"]}}
                for name in ("username", "email", "firstName", "lastName")
            ]})]},
        }]},
        "users": users,
    }


def main():
    admin = subprocess.check_output(KUBECTL + ["-n", "identity", "get", "secret", "admin",
                                              "-o", "jsonpath={.data.password}"])
    token = call("/realms/master/protocol/openid-connect/token", form={
        "grant_type": "password", "client_id": "admin-cli", "username": "lab-admin",
        "password": base64.b64decode(admin).decode(),
    })["access_token"]
    credentials = os.environ.get("LAB_OPERATOR_CREDENTIALS")
    saved = json.loads(Path(credentials).read_text()) if credentials else {}
    for app in ("hermes", "athena"):
        try:
            call("/admin/realms/" + app, token=token)
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            users = existing_users(app, saved.get(app, {}))
            call("/admin/realms", token=token, data=realm(app, users))
            print(f"{app}: domeniu creat, {len(users)} conturi importate.")
        else:
            print(f"{app}: domeniu existent.")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        sys.exit(f"Keycloak: HTTP {error.code} ({error.reason})")
