# Reporting a security issue

Use private vulnerability reporting under the repository's **Security** tab if
the option is available. Otherwise, contact a maintainer privately through their
GitHub profile. Include the affected version, impact, and reproduction steps that
use synthetic data. Remove access tokens, credentials, and customer content.

For deployments, run personal mode on loopback. Use HTTPS for public endpoints,
configure trusted proxy addresses, and keep production authentication enabled.
The [authentication guide](docs/authentication/README.md) explains each mode's
credential requirements.
