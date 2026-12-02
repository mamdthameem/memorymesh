"""Open a Neo4j driver that works the same on Windows (dev) and Linux (Render).

Why not pass the Aura `neo4j+s://` URI straight to the driver? Aura's TLS certificate chains to
the "SSL.com TLS RSA Root CA 2022" root. Python on Windows only trusts roots that are already in
the Windows certificate store, and that one is often missing, so the handshake fails with
"self-signed certificate in certificate chain". We therefore connect with `neo4j://` plus
explicit encryption, trusting Mozilla's CA list shipped in `certifi`. The connection is just as
encrypted and verified; only the list of trusted roots is different.
"""

from __future__ import annotations

from urllib.parse import urlparse

import certifi
from neo4j import Driver, GraphDatabase, TrustCustomCAs

from app.config import Settings, get_settings

# Secure URI schemes -> the same scheme without "+s" (encryption is then configured explicitly)
_SECURE_SCHEMES = {"neo4j+s": "neo4j", "bolt+s": "bolt"}


def create_neo4j_driver(settings: Settings | None = None) -> Driver:
    s = settings or get_settings()
    if not (s.neo4j_uri and s.neo4j_username and s.neo4j_password):
        raise RuntimeError("Set NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD (see .env.example)")
    auth = (s.neo4j_username, s.neo4j_password)
    parsed = urlparse(s.neo4j_uri.strip())
    if parsed.scheme in _SECURE_SCHEMES:
        return GraphDatabase.driver(
            f"{_SECURE_SCHEMES[parsed.scheme]}://{parsed.netloc}",
            auth=auth,
            encrypted=True,
            trusted_certificates=TrustCustomCAs(certifi.where()),
        )
    return GraphDatabase.driver(s.neo4j_uri.strip(), auth=auth)  # e.g. a local neo4j://localhost
