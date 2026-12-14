"""
Application identity (organization and application names).

Imports only ``PySide6.QtCore`` so a process can set its identity, and then
redirect ``QSettings``, before any other ``oeapp`` code runs.
"""

from PySide6.QtCore import QCoreApplication

#: Organization name; it selects the ``QSettings`` location.
ORG_NAME = "Chris Malek"  # Can be any string

#: Application name; it selects the ``QSettings`` location.
APP_NAME = "Ænglisc Toolkit"  # Name in the menu bar


def configure_identity() -> None:
    """
    Set the organization and application names.

    Side Effects:
        Sets ``QCoreApplication`` organization and application names.

    """
    QCoreApplication.setOrganizationName(ORG_NAME)
    QCoreApplication.setApplicationName(APP_NAME)
