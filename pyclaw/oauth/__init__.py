"""OAuth — OAuth2 flow support.

Mirrors Go's internal/oauth/.
Provides OAuth2 authorization code flow for connecting external services.
"""
from pyclaw.oauth.manager import OAuthManager, OAuthProvider, OAuthToken

__all__ = ["OAuthManager", "OAuthProvider", "OAuthToken"]
