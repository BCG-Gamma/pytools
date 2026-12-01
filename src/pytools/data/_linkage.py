# Copyright (C) 2019-2026 Boston Consulting Group

"""
Linkage Tree.

:class:`LinkageTree` is the internal representation of dendrograms.

:class:`LinkageNode` and :class:`LeafNode` are the building blocks of
:class:`LinkageTree`. Both these classes inherit from :class:`BaseNode`.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from copy import copy
from typing import Any

import numpy as np
import numpy.typing as npt

from .linkage import LeafNode, LinkageNode, Node
from pytools.api import AllTracker, inheritdoc
from pytools.expression import Expression, HasExpressionRepr
from pytools.expression.atomic import Id

#
# Exported names
#

__all__ = ["LinkageTree"]


#
# Type variables
#

LinkageMatrix = npt.NDArray[np.float64]


#
# Ensure all symbols introduced below are included in __all__
#

__tracker = AllTracker(globals())


#
# Class definitions
#


@inheritdoc(match="See superclass.")
class LinkageTree(HasExpressionRepr):
    """
    A traversable tree derived from a SciPy linkage matrix.

    Supports :func:`len`, numerical indexing, and node iteration.
    """

    __F_CHILD_LEFT = 0
    __F_CHILD_RIGHT = 1
    __F_CHILDREN_DISTANCE = 2

    #: The original linkage matrix created by :func:`scipy.cluster.hierarchy.linkage`.
    #:
    #: One row of the scipy linkage matrix is a quadruple:
    #: `(<index of left child>,
    #: <index of right child>,
    #: <distance between children>,
    #: <number of descendant nodes>)`,
    #: where the descendant nodes include the nodes from the entire sub-tree,
    #: from direct children down to leaf nodes.
    scipy_linkage_matrix: LinkageMatrix

    #: The maximum possible distance in the linkage tree; this determines the height of
    #: the tree to be drawn.
    max_distance: float

    #: A label describing the type/unit of distances
    #: passed in arg `scipy_linkage_matrix` (optional).
    distance_label: str | None

    #: A label describing the type of names
    #: passed in arg `leaf_names` (optional).
    leaf_label: str | None

    #: A label describing the type/unit of weights
    #: passed in arg `leaf_weights` (optional).
    weight_label: str | None

    def __init__(
        self,
        *,
        scipy_linkage_matrix: LinkageMatrix,
        leaf_names: Iterable[str],
        leaf_weights: Iterable[float],
        max_distance: float | None = None,
        distance_label: str | None = None,
        leaf_label: str | None = None,
        weight_label: str | None = None,
    ) -> None:
        """
        :param scipy_linkage_matrix: linkage matrix calculated by function
            :func:`scipy.cluster.hierarchy.linkage`
        :param leaf_names: labels of the leaves
        :param leaf_weights: weight of the leaves; all values must range between `0.0`
            and `1.0`, and should add up to `1.0`
        :param max_distance: maximum theoretical distance value; this must be equal
            to, or greater than the maximum distance in arg `scipy_linkage_matrix`
            (optional)
        :param distance_label: a label describing the type and/or unit of distances
            passed in arg `scipy_linkage_matrix` (optional)
        :param leaf_label: a label describing the type of names
            passed in arg `leaf_names` (optional)
        :param weight_label: a label describing the type and/or unit of weights
            passed in arg `leaf_weights` (optional)
        """  # noqa: D205
        n_branches = len(scipy_linkage_matrix)
        n_leaves = n_branches + 1

        def _validate_leaves(var: Sequence[Any], var_name: str) -> None:
            if len(var) != n_leaves:
                msg = f"expected {n_leaves} values for arg {var_name}"
                raise ValueError(msg)

        self.scipy_linkage_matrix = scipy_linkage_matrix

        leaf_names = [str(name) for name in leaf_names]
        leaf_weights = [float(weight) for weight in leaf_weights]

        _validate_leaves(leaf_names, "leaf_labels")
        _validate_leaves(leaf_weights, "leaf_weights")

        if any(not (0.0 <= weight <= 1.0) for weight in leaf_weights):
            msg = (
                "all values in arg leaf_weights are required to be in the range "
                "from 0.0 to 1.0"
            )
            raise ValueError(msg)

        self._nodes: list[Node] = [
            *[
                LeafNode(index=index, name=label, weight=weight)
                for index, (label, weight) in enumerate(
                    zip(leaf_names, leaf_weights, strict=False)
                )
            ],
            *[
                LinkageNode(
                    index=index + n_leaves,
                    children_distance=scipy_linkage_matrix[index][
                        LinkageTree.__F_CHILDREN_DISTANCE
                    ],
                )
                for index in range(n_branches)
            ],
        ]

        root_children_distance = self._nodes[-1].children_distance
        if max_distance is None:
            max_distance = root_children_distance
        elif max_distance < root_children_distance:
            msg = (
                f"arg max_distance={max_distance} must be equal to or greater than "
                f"the maximum distance (= {root_children_distance}) in the linkage tree"
            )
            raise ValueError(msg)

        self.max_distance = max_distance
        self.leaf_label = leaf_label
        self.weight_label = weight_label
        self.distance_label = distance_label

    @property
    def root(self) -> Node:
        """
        The root node of the linkage tree.
        """
        return self._nodes[-1]

    def children(self, node: Node) -> tuple[Node, Node] | None:
        """
        Get the children of the given node.

        :param node: the node for which to get the children
        :return: ``None`` if the node is a leaf, otherwise the pair of children
        """
        node_index = node.index
        nodes = self._nodes

        # check that the node is included in this tree
        if node_index >= len(nodes) or node is not nodes[node_index]:
            msg = "arg node is not a node in this linkage tree"
            raise ValueError(msg)

        if node.is_leaf:
            return None
        # noinspection PyProtectedMember
        node_linkage = self.scipy_linkage_matrix[node_index - self.n_leaves]
        ix_c1, ix_c2 = node_linkage[
            [LinkageTree.__F_CHILD_LEFT, LinkageTree.__F_CHILD_RIGHT]
        ].astype(int)
        return nodes[ix_c1], nodes[ix_c2]

    @property
    def n_leaves(self) -> int:
        """
        The number of leave nodes in this linkage tree.
        """
        return len(self) - len(self.scipy_linkage_matrix)

    def sort_by_weight(self) -> LinkageTree:
        """
        Create a copy of this linkage tree with sorted branches.

        Switches the left and right nodes of branches such that the mean leaf weight of
        any left node is always greater than the mean leaf weight in the right node.

        :return: a copy of this linkage tree with sorting applied
        """
        linkage: LinkageMatrix = self.scipy_linkage_matrix.copy()

        def _sort_node(n: Node) -> tuple[float, int]:
            # sort a linkage node and return its total weight and leaf count

            children = self.children(n)
            if children is None:
                # n is a leaf
                return n.weight, 1

            left, r = children

            weight_left, leaves_left = _sort_node(left)
            weight_right, leaves_right = _sort_node(r)

            if weight_left / leaves_left < weight_right / leaves_right:
                # swap nodes if the right node has the higher weight
                n_linkage = linkage[n.index - self.n_leaves]
                n_linkage[[LinkageTree.__F_CHILD_RIGHT, LinkageTree.__F_CHILD_LEFT]] = (
                    n_linkage[[LinkageTree.__F_CHILD_LEFT, LinkageTree.__F_CHILD_RIGHT]]
                )

            return weight_left + weight_right, leaves_left + leaves_right

        _sort_node(self.root)

        linkage_sorted = copy(self)
        linkage_sorted.scipy_linkage_matrix = linkage
        return linkage_sorted

    def iter_nodes(self, *, inner: bool = True) -> Iterator[Node]:
        """
        Traverse this linkage tree depth-first and return all nodes.

        :param inner: if ``True``, iterate inner nodes; if ``False``, iterate
           leaf nodes only
        :return: an iterator for all nodes
        """

        def _iter(n: Node) -> Iterator[Node]:
            children = self.children(n)
            if children is None:
                # n is a leaf
                yield n
            else:
                if inner:
                    yield n
                left, r = children
                yield from _iter(left)
                yield from _iter(r)

        yield from _iter(self.root)

    def __len__(self) -> int:
        return len(self._nodes)

    def __getitem__(self, item: int) -> Node:
        return self._nodes[item]

    def to_expression(self) -> Expression:
        """See superclass."""

        def _expr(n: Node) -> Expression:
            children = self.children(n)
            if children is None:
                # n is a leaf
                return n.to_expression()
            left, r = children
            return n.to_expression()[_expr(left), _expr(r)]

        return Id(type(self))(
            _expr(self.root),
            max_distance=self.max_distance,
            leaf_label=self.leaf_label,
            weight_label=self.weight_label,
            distance_label=self.distance_label,
        )


__tracker.validate()
