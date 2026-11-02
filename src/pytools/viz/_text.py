# Copyright (C) 2019-2026 Boston Consulting Group

"""
Text styles for the visualization library.
"""

import logging
import sys
from abc import ABCMeta
from typing import Any, TextIO

from ._viz import DrawingStyle
from pytools.api import AllTracker, inheritdoc

log = logging.getLogger(__name__)


#
# Exported names
#

__all__ = ["TextStyle"]


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Classes
#


@inheritdoc(match="See superclass.")
class TextStyle(DrawingStyle, metaclass=ABCMeta):
    """
    Base class of drawing styles producing plain text output.
    """

    #: The output stream this style instance writes to.
    out: TextIO

    #: The maximum width of the text to be produced.
    width: int

    def __init__(self, out: TextIO | None = None, width: int = 80) -> None:
        """
        :param out: the output stream this style instance writes to
            (defaults to :obj:`sys.stdout`)
        :param width: the maximum width available to render the text, defaults to 80
        """  # noqa: D205
        super().__init__()

        if width <= 0:
            msg = f"arg width expected to be positive integer but is {width}"
            raise ValueError(msg)
        self.out = sys.stdout if out is None else out
        self.width = width

    @classmethod
    def get_default_style_name(cls) -> str:
        """See superclass."""
        return "text"

    def start_drawing(self, *, title: str, **kwargs: Any) -> None:
        """
        Write the title to :attr:`out`.

        :param title: the title of the drawing
        :param kwargs: additional drawer-specific arguments
        """
        super().start_drawing(title=title, **kwargs)

        print(f"{f' {title} ':=^{self.width}s}\n", file=self.out)

    def finalize_drawing(self, **kwargs: Any) -> None:
        """
        Add a blank line to the end of the text output.

        :param kwargs: additional drawer-specific arguments
        """
        try:
            print(file=self.out)

        finally:
            super().finalize_drawing(**kwargs)


__tracker.validate()
