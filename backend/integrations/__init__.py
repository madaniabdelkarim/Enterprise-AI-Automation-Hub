"""Optional Microsoft-ecosystem integration adapters.

Every adapter has two modes:
- ``mock``  : fully local, always available, writes to the outbox / local files.
- ``live``  : real HTTP implementation, enabled ONLY when credentials are set.

Live code paths are implemented but UNTESTED without real credentials/licences.
The application never claims a Microsoft connection succeeded unless a real
HTTP call returned success.
"""
