# Secret references for `op run --env-file .env.tpl`. Every value is a 1Password secret
# reference; no secret is ever written to this file. Item arcgis-hub in the luminosity vault
# has one field per variable, named exactly like the variable's last path segment.
ARCGIS_HUB_USERNAME=op://luminosity/arcgis-hub/username
ARCGIS_HUB_PASSWORD=op://luminosity/arcgis-hub/password
DISCORD_WEBHOOK_URL=op://luminosity/arcgis-hub/DISCORD_WEBHOOK_URL
