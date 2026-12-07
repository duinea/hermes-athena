"""Public client settings and API access-token validation for the local identity service."""
import os
from functools import lru_cache

import jwt
from fastapi import HTTPException


def config():
    url = os.getenv("KEYCLOAK_URL")
    if not url:
        return {"provider": "local"}
    app = os.environ["APP"]
    return {"provider": "keycloak", "url": url, "realm": app, "clientId": app}


@lru_cache(maxsize=2)
def keys(uri):
    return jwt.PyJWKClient(uri, timeout=4)


def identity(token):
    settings = config()
    app = settings["clientId"]
    issuer = f"{settings['url']}/realms/{app}"
    uri = f"{os.environ['KEYCLOAK_INTERNAL_URL']}/realms/{app}/protocol/openid-connect/certs"
    try:
        key = keys(uri).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], issuer=issuer, audience=app,
                            options={"require": ["exp", "iat", "sub", "preferred_username"]})
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "Serviciul de identitate este indisponibil")
    except jwt.PyJWTError:
        raise HTTPException(401, "Token de acces invalid")
    if claims.get("typ") != "Bearer" or claims.get("azp") != app:
        raise HTTPException(401, "Token de acces invalid")
    roles = claims.get("resource_access", {}).get(app, {}).get("roles", [])
    for role in ("admin", "analist", "cititor"):
        if role in roles:
            return {"username": claims["preferred_username"], "role": role}
    raise HTTPException(403, "Contul nu are un rol în aplicație")
