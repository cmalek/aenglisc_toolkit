"""Build composite Shots from staged inputs (ADR 0036, D7)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PIL import Image

if TYPE_CHECKING:
    from pathlib import Path

    from qtscreenshotter.shotlist import Shot, ShotList

#: Seam position when a composite declares no ``split``.
_DEFAULT_SPLIT = 0.5

#: Number of inputs a composite joins.
_INPUTS = 2


class CompositeBuilder:
    """
    Join two staged images along a vertical seam.

    The left part comes from the first input, the right part from the
    second; both are cropped to the shorter height.

    Args:
        shotlist: The Shot List, used to resolve input ids.

    """

    def __init__(self, shotlist: ShotList) -> None:
        """
        Store the Shot List.

        Args:
            shotlist: The Shot List, used to resolve input ids.

        """
        #: The Shot List.
        self.shotlist = shotlist

    def build(self, shot: Shot, staged_dir: Path) -> Path:
        """
        Build one composite from its staged inputs.

        Args:
            shot: The composite Shot.
            staged_dir: Directory holding ``<id>.png`` staged images.

        Returns:
            The path of the staged composite ``<id>.png``.

        Raises:
            ValueError: If the Shot is not a two-input composite, or the
                inputs differ in width.
            FileNotFoundError: If an input image is not staged.

        Side Effects:
            Writes ``<staged_dir>/<id>.png``.

        """
        if len(shot.inputs) != _INPUTS:
            msg = f"composite '{shot.id}' needs exactly two inputs"
            raise ValueError(msg)
        left_id, right_id = (self.shotlist.get(i).id for i in shot.inputs)
        with (
            Image.open(staged_dir / f"{left_id}.png") as left,
            Image.open(staged_dir / f"{right_id}.png") as right,
        ):
            if left.width != right.width:
                msg = (
                    f"composite '{shot.id}': inputs differ in width "
                    f"({left.width} vs {right.width} px)"
                )
                raise ValueError(msg)
            height = min(left.height, right.height)
            seam = round(left.width * (shot.split or _DEFAULT_SPLIT))
            out = Image.new("RGBA", (left.width, height))
            out.paste(left.convert("RGBA").crop((0, 0, seam, height)), (0, 0))
            out.paste(
                right.convert("RGBA").crop((seam, 0, right.width, height)), (seam, 0)
            )
            dpi = left.info.get("dpi")
        target = staged_dir / f"{shot.id}.png"
        if dpi:
            out.save(target, dpi=dpi)
        else:
            out.save(target)
        return target
