"""Builders for the two column fonts of the Full Translation table."""

from PySide6.QtGui import QFont

from oeapp.ui.full_translation.constants import ME_FONT_PX, OE_FONT_PX
from oeapp.ui.theming import OE_FAMILY


class ColumnFonts:
    """Build the Old English and Modern English column fonts, sized in pixels."""

    @staticmethod
    def old_english() -> QFont:
        """
        Build the Old English font: Junicode at ``OE_FONT_PX`` pixels.

        Returns:
            A pixel-sized font.

        """
        font = QFont(OE_FAMILY)
        font.setPixelSize(OE_FONT_PX)
        return font

    @staticmethod
    def modern_english() -> QFont:
        """
        Build the Modern English font: the application font (Inter) at ``ME_FONT_PX``.

        Returns:
            A pixel-sized font that names no family, so Inter is inherited.

        """
        font = QFont()
        font.setPixelSize(ME_FONT_PX)
        return font
