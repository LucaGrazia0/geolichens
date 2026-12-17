# SPDX-FileCopyrightText: 2026 Luca Grazia
# SPDX-License-Identifier: MIT

def classFactory(iface):
    from .plugin import GeoLichenPlugin
    return GeoLichenPlugin(iface)
