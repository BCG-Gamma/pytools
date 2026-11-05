# Copyright (C) 2019-2026 Boston Consulting Group

# SLF001 (private-member-access) is disabled for this module: class Drawer drives the
# protected lifecycle state of class DrawingStyle (its lock, status and status
# constants), which the two classes of this module share by design.
# ruff: noqa: SLF001

"""
The GAMMA visualization library.

Provides `model/view/controller` oriented classes for rendering data in different
shapes, styles and formats, e.g., as matplot charts or plain text.
"""

import logging
from abc import ABCMeta, abstractmethod
from collections.abc import Callable, Iterable
from collections.abc import Set as AbstractSet
from multiprocessing import Lock
from typing import Any, Generic, Self, TypeVar, cast

from .color import ColorScheme
from pytools.api import AllTracker, inheritdoc

log = logging.getLogger(__name__)

#
# Exported names
#

__all__ = ["ColoredStyle", "Drawer", "DrawingStyle"]

#
# Type variables
#

T = TypeVar("T")
T_Model = TypeVar("T_Model")
T_Style = TypeVar("T_Style", bound="DrawingStyle")
T_ColorScheme = TypeVar("T_ColorScheme", bound=ColorScheme)


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Classes
#


# View: class DrawingStyle


class DrawingStyle(metaclass=ABCMeta):
    """
    Base class for styles used by :class:`.Drawer` objects.

    Provides low-level rendering methods used by specific type of :class:`.Drawer`.
    Typically, there are several drawing styles for one drawer type, implementing
    different rendering methods for the same data type (e.g., matplot output vs. text
    output).
    The style class and its rendering methods should not be aware of the actual object
    to be rendered; overall control of the rendering process stays with the
    :class:`.Drawer`; the associated style object only carries out the low-level
    rendering and controls formatting.

    For example, a :class:`.MatrixDrawer` requires a :class:`.MatrixStyle` to render
    matrices.
    :class:`.MatrixStyle` is an abstract subclass of :class:`DrawingStyle` and has three
    implementations to output matrices as matplot charts or as a text report:
    :class:`.MatrixMatplotStyle`, :class:`.PercentageMatrixMatplotStyle`,
    and :class:`.MatrixReportStyle`.

    Many style objects can be further parameterised to control how objects are rendered.
    """

    #: drawer status: drawing not started, started, finalized
    _status: int

    #: drawer status value: drawing not started
    _STATUS_NOT_STARTED = 0

    #: drawer status value: drawing started
    _STATUS_STARTED = 1

    #: drawer status value: drawing finalized
    _STATUS_FINALIZED = 2

    def __init__(self) -> None:
        super().__init__()
        self._lock = Lock()

    @classmethod
    def get_named_styles(cls) -> dict[str, Callable[..., Self]]:
        """
        Get a mapping of names to default instances of this style class.

        :return: a dictionary mapping of names to default instances of this style class
        """
        return {cls.get_default_style_name(): cls}

    @classmethod
    @abstractmethod
    def get_default_style_name(cls) -> str:
        """
        Get the name of the default style associated with this style class.

        The default style is obtained by instantiating this style class without
        parameters.

        Common examples for default style names are `matplot` and `text`.

        :return: the name of the default style
        """

    # hook for subclasses, which may use the title and keyword arguments
    def start_drawing(self, *, title: str, **kwargs: Any) -> None:  # NOSONAR  # noqa: ARG002
        """
        Prepare a new chart for drawing, using the given title.

        Any additional drawer-specific arguments, obtained from
        method :meth:`Drawer.get_style_kwargs`, will be passed
        as keyword arguments.

        Subclasses overriding this method must call ``super().start_drawing()``
        *before* executing their own drawer-specific initializations.

        :param title: the title of the chart
        :param kwargs: additional drawer-specific arguments
        :raise ValueError: additional keyword arguments were specified
        """
        self._status = DrawingStyle._STATUS_STARTED

    # hook for subclasses, which may use the keyword arguments
    def finalize_drawing(self, **kwargs: Any) -> None:  # NOSONAR  # noqa: ARG002
        """
        Finalize the drawing.

        Any additional drawer-specific arguments, obtained from
        method :meth:`.Drawer.get_style_kwargs`, will be passed
        as keyword arguments.

        Subclasses overriding this method must call ``super().finalize_drawing()``
        *after* executing their own drawer-specific finalization.

        :param kwargs: additional drawer-specific arguments
        """
        self._status = DrawingStyle._STATUS_FINALIZED


@inheritdoc(match="See superclass.")
class ColoredStyle(DrawingStyle, Generic[T_ColorScheme], metaclass=ABCMeta):
    """
    A drawing style that supports color output.
    """

    #: the color scheme used by this drawing style
    _colors: T_ColorScheme

    def __init__(self, *, colors: T_ColorScheme | None = None) -> None:
        """
        :param colors: the color scheme to be used by this drawing style
            (default: :class:`.%%COLORS_DEFAULT%%`)
        """  # noqa: D205
        super().__init__()
        self._colors = colors or cast("T_ColorScheme", ColorScheme.DEFAULT)

    __init__.__doc__ = cast("str", __init__.__doc__).replace(
        "%%COLORS_DEFAULT%%", type(ColorScheme.DEFAULT).__name__
    )

    @classmethod
    def get_named_styles(
        cls,
    ) -> dict[str, Callable[..., Self]]:
        """See superclass."""
        named_styles: dict[str, Callable[..., Self]] = cast(
            "type[Self]", super()
        ).get_named_styles()

        return {
            **named_styles,
            **{
                f"{name}_dark": cast(
                    "Callable[..., Self]",
                    lambda s=style: s(colors=ColorScheme.DEFAULT_DARK),
                )
                for name, style in named_styles.items()
                if isinstance(style, type)
            },
        }

    @property
    def colors(self) -> T_ColorScheme:
        """
        The color scheme used by this style.
        """
        return self._colors


# Controller: class Drawer


class Drawer(Generic[T_Model, T_Style], metaclass=ABCMeta):
    """
    Base class for drawers.

    Drawers follow a `Model-View-Controller` design `(MVC)`.
    Each :class:`Drawer` (the `controller`) is associated with a :class:`.DrawingStyle`
    object (the `view`) and renders objects of a specific type (the `model`),
    using the low-level drawing methods provided by the style object.

    While the drawer controls the overall drawing process (e.g., drawing a tree or a
    matrix), the style objects determines the format of the output, e.g., a text or
    a line drawing.
    """

    #: The :class:`.DrawingStyle` used by this drawer.
    style: T_Style

    #: The class-level named styles for this drawer type.
    __named_styles: dict[str, Callable[[], T_Style]] | None = None

    def __init__(self, style: T_Style | str | None = None) -> None:
        """
        :param style: the style to be used for drawing; either as a
            :class:`.DrawingStyle` instance, or as the name of a named style supported
            by this drawer type; if not specified, the default style will be used
            as returned by :meth:`get_default_style`
        """  # noqa: D205
        if style is None:
            self.style = self.get_default_style()
        elif isinstance(style, str):
            self.style = self.get_style(style)
        elif isinstance(style, DrawingStyle):
            self.style = style
        else:
            msg = (
                "arg style expected to be a string, or an instance of class "
                f"{DrawingStyle.__name__}"
            )
            raise TypeError(msg)

    @classmethod
    def _get_named_style_lookup(cls) -> dict[str, Callable[[], T_Style]]:
        """
        Get a mapping of names to style factories for all named styles.

        The named styles are those recognized by this drawer's initializer.

        A factory is a class or function with no mandatory parameters.
        """
        if cls.__named_styles is None:
            # Lazily initialize the named styles lookup table.
            cls.__named_styles = {
                name: style
                for style_class in cls.get_style_classes()
                for name, style in style_class.get_named_styles().items()
            }

        return cls.__named_styles

    @classmethod
    def get_named_styles(cls) -> AbstractSet[str]:
        """
        Get a mapping of names to style factories for all named styles.

        The named styles are those recognized by this drawer's initializer.

        A factory is a class or function with no mandatory parameters.
        """
        return cls._get_named_style_lookup().keys()

    @classmethod
    def get_style(cls, name: str) -> T_Style:
        """
        Get a style object by name.

        :param name: the name of the style
        :return: the style object
        :raises KeyError: if the style name is not recognized
        """
        style_factory: Callable[[], T_Style] = cls._get_named_style_lookup()[name]
        return style_factory()

    @classmethod
    @abstractmethod
    def get_style_classes(cls) -> Iterable[type[T_Style]]:
        """
        Get all style classes available for this drawer type.

        :returns: an iterable of style classes
        """

    @classmethod
    @abstractmethod
    def get_default_style(cls) -> T_Style:
        """
        Get the default style for this drawer.

        :return: the default style for this drawer
        """

    def draw(self, data: T_Model, *, title: str) -> None:
        """
        Render the data using the style associated with this drawer.

        Creates a thread-safe lock on this drawer, then calls the following methods in
        sequence:

        1. Method :meth:`~.DrawingStyle.start_drawing` of this drawer's :attr:`~style`
           attribute, passing the title and additional keyword arguments obtained from
           this drawer's :meth:`~get_style_kwargs`
        2. Method :meth:`._draw`, passing along the ``data`` argument
        3. Method :meth:`~.DrawingStyle.finalize_drawing` of this drawer's
           :attr:`~style` attribute, passing the keyword arguments obtained from this
           drawer's :meth:`~get_style_kwargs`

        :param data: the data to be rendered
        :param title: the title of the resulting chart
        """
        style = self.style

        # styles might hold some drawing context, so make sure we are thread safe
        # noinspection PyProtectedMember
        with style._lock:
            style_attributes = self.get_style_kwargs(data)

            # noinspection PyProtectedMember
            style._status = style._STATUS_NOT_STARTED
            style.start_drawing(title=title, **style_attributes)
            # noinspection PyProtectedMember
            if style._status != DrawingStyle._STATUS_STARTED:
                msg = "DrawingStyle.start_drawing() not called from overloaded method"
                raise AssertionError(msg)

            self._draw(data)

            style.finalize_drawing(**style_attributes)
            # noinspection PyProtectedMember
            if style._status != DrawingStyle._STATUS_FINALIZED:
                msg = (
                    "DrawingStyle.finalize_drawing() not called from overloaded method"
                )
                raise AssertionError(msg)

    # hook for subclasses, which use the data to derive the style arguments
    def get_style_kwargs(self, data: T_Model) -> dict[str, Any]:  # noqa: ARG002
        """
        Derive keyword arguments for the style from the given data object.

        The arguments are passed to the style's :meth:`~.DrawingStyle.start_drawing` and
        :meth:`~.DrawingStyle.finalize_drawing` methods.

        :param data: the data to be rendered
        :returns: the style attributes for the given data object
        """
        return {}

    @abstractmethod
    def _draw(self, data: T_Model) -> None:
        """
        Core drawing method invoked my method :meth:`.draw`.

        Must be implemented by subclasses of :class:`.Drawer`.

        :meta public:
        :param data: the data to be rendered
        """


__tracker.validate()
