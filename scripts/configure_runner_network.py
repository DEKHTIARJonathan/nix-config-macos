"""Merge the runner's LAN exception into the root account's macOS defaults."""

import sys

from mac_preferences import Preferences


def allow_subnet(preferences, domain, subnet):
    current = preferences.read(domain)
    updates = {}
    for key in (
        "AllowedEthernetLocalNetworkAddresses",
        "AllowedWiFiLocalNetworkAddresses",
    ):
        addresses = current.get(key, [])
        if not isinstance(addresses, list):
            raise ValueError(f"{domain}: {key} must be an array")
        if subnet not in addresses:
            updates[key] = [*addresses, subnet]
    if updates:
        preferences.write(domain, updates)


if __name__ == "__main__":
    allow_subnet(Preferences(), "com.apple.network.local-network", sys.argv[1])
