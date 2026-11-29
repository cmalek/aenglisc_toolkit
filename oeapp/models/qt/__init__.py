# Qt view-adapter models (QAbstractTableModel, QSortFilterProxyModel).
# Deliberately NOT imported by oeapp.models.__init__: that package is the
# ORM namespace (mapped classes registered on Base, imported by Alembic).
# These classes are not mapped and they import ORM classes, so importing
# them from oeapp.models would be circular.
# Import by full path, e.g.
# from oeapp.models.qt.log_table_model import LogTableModel.
