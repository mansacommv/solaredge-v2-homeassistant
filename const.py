"""Constants for the SolarEdge V2 integration."""

from datetime import timedelta

DOMAIN = "solaredge_v2"

BASE_URL = "https://monitoringapi.solaredge.com/v2"
AUTHORIZE_URL = "https://connect.solaredge.com/authorize"
TOKEN_URL = f"{BASE_URL}/oauth2/token"

AUTH_METHOD_API_KEY = "api_key"
AUTH_METHOD_OAUTH = "oauth"

CONF_AUTH_METHOD = "auth_method"
CONF_API_KEY = "api_key"
CONF_SITE_ID = "site_id"
CONF_SITE_NAME = "site_name"

# One poll costs 1 credit (overview only). Polling every 30 minutes uses about
# 1,440 credits per month, within the Free tier allowance of 2,000.
DEFAULT_SCAN_INTERVAL = timedelta(minutes=30)
