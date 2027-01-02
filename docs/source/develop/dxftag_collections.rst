.. automodule:: ezdxf.lldxf.tags

.. class:: Tags

    :class:`Tags` is a list of :class:`~ezdxf.lldxf.types.DXFTag` objects for
    low-level DXF handling. It inherits from the Python ``list`` class and
    keeps the tag order.

    :meth:`from_text`, :meth:`from_tuples` and :func:`xdata_list` create real
    :class:`~ezdxf.lldxf.types.DXFTag` objects. :meth:`from_tuples` uses the
    :func:`~ezdxf.lldxf.types.dxftag` factory.

    Range methods treat the `end` index as exclusive. Methods with a `codes`
    argument accept any iterable of group codes, including one-shot iterators.
    :meth:`pop_tags` removes the matching tags before it returns the iterator.

    .. automethod:: from_text(text: str) -> Tags

    .. automethod:: from_tuples(tags: Iterable[tuple[int, Any] | DXFTag]) -> Tags

    .. automethod:: get_handle

    .. automethod:: replace_handle

    .. automethod:: dxftype

    .. automethod:: has_tag

    .. automethod:: get_first_tag

    .. automethod:: get_first_value

    .. automethod:: find_all(code: int) -> Tags

    .. automethod:: collect_consecutive_tags(codes: Iterable[int], start: int = 0, end: int | None = None) -> Tags

    .. automethod:: tag_index

    .. automethod:: update(tag: DXFTag)

    .. automethod:: remove_tags

    .. automethod:: pop_tags(codes: Iterable[int]) -> Iterator[DXFTag]

    .. automethod:: strip(tags: Tags, codes: Iterable[int]) -> Tags

    .. automethod:: get_soft_pointers

    .. automethod:: get_hard_pointers

    .. automethod:: get_soft_owner_handles

    .. automethod:: get_hard_owner_handles

    .. automethod:: has_translatable_pointers

    .. automethod:: get_translatable_pointers

.. autofunction:: xdata_list(name: str, xdata_tags: Iterable[DXFTag | tuple[int, Any]]) -> Tags

.. autofunction:: remove_named_list_from_xdata(name: str, tags: Tags) -> Tags

.. autofunction:: get_named_list_from_xdata(name: str, tags: Tags) -> Tags

.. autofunction:: get_start_and_end_of_named_list_in_xdata(name: str, tags: Tags) -> tuple[int, int]

.. autofunction:: find_begin_and_end_of_encoded_xdata_tags(name: str, tags: Tags) -> tuple[int, int]

.. autofunction:: group_tags(tags: Iterable[DXFTag], splitcode: int = 0) -> Iterable[Tags]

.. autofunction:: text_to_multi_tags(text: str, code: int = 303, size: int = 255, line_ending: str = "^J") -> Tags

.. autofunction:: multi_tags_to_text(tags: Tags, line_ending: str = "^J") -> str

.. autofunction:: binary_data_to_dxf_tags(data: bytes | bytearray | memoryview, length_group_code: int = 160, value_group_code: int = 310, value_size: int = 127) -> Tags


.. module:: ezdxf.lldxf.extendedtags

.. class:: ExtendedTags(tags: Iterable[DXFTag] | None = None)

    :class:`ExtendedTags` stores the extended DXF tag structure of an entity.
    The structure contains the base class and subclasses, AppData, XDATA and
    embedded objects.

    Structure markers are classified by their position. Subclass markers start
    subclasses in the base class and in subclasses. XDATA markers start XDATA
    everywhere. Embedded object markers start embedded objects in the base
    class, in subclasses, and in embedded objects. Literal ``(101, ...)`` tags
    stay data, and AppData markers are collected only in the base class.

    Args:
        tags: iterable of :class:`~ezdxf.lldxf.types.DXFTag`

    Raises:
        DXFValueError: `tags` is a string
        DXFStructureError: malformed structure markers or data

    .. attribute:: appdata

        Application-defined data as a list of :class:`Tags`

    .. attribute:: subclasses

        Subclasses as a list of :class:`Tags`

    .. attribute:: xdata

        XDATA as a list of :class:`Tags`

    .. attribute:: embedded_objects

        Embedded objects as a list of :class:`Tags`

    .. automethod:: get_handle

    .. automethod:: dxftype

    .. automethod:: get_subclass(name: str, pos: int = 0) -> Tags

    .. automethod:: has_subclass(name: str) -> bool

    .. automethod:: from_text(text: str) -> ExtendedTags


.. module:: ezdxf.lldxf.packedtags

Packed DXF Tags
---------------

Packed tags store DXF tag values in compact data structures to reduce memory
usage.

.. class:: TagList(data: Iterable | None = None)

    :class:`TagList` stores data in a Python ``list``.

    Args:
        data: iterable of DXF tag values, or ``None`` for an empty list

    .. attribute:: values

        Data storage as ``list``.

    .. automethod:: clone() -> TagList

.. class:: TagArray(data: Iterable | None = None)

    :class:`TagArray` is a subclass of :class:`TagList`. It stores data in an
    :class:`array.array`. The class variable ``DTYPE`` defines the array type.

    Args:
        data: iterable of DXF tag values, or ``None`` for an empty array

    .. attribute:: DTYPE

        :class:`array.array` type as string.

    .. attribute:: values

        Data storage as :class:`array.array`.

.. class:: VertexArray(data: Iterable[Sequence[float]] | None = None)

    :class:`VertexArray` stores vertices in a 2D ``numpy.ndarray`` with shape
    ``(n, VERTEX_SIZE)``. The class variable :attr:`VERTEX_SIZE` defines the
    count of columns. Coordinates must be finite. NumPy arrays must have a
    floating or integer dtype and shape ``(n, VERTEX_SIZE)``. Strings, bytes,
    bytearrays, mappings and sets are rejected. Indexing and iteration return
    tuples and do not expose the internal storage.

    Args:
        data: ordered iterable of vertex rows with exactly
            :attr:`VERTEX_SIZE` components, or ``None`` for an empty array.
            Rows must be ordered sequences.

    Raises:
        TypeError: `data` is not an ordered iterable of vertex rows, or it
            contains non-real values
        ValueError: a vertex row has an invalid shape, or a coordinate is not
            finite

    .. attribute:: VERTEX_SIZE

        Count of vertex components. :meth:`transform` and :meth:`export_dxf`
        support 2 and 3 components.

    .. attribute:: values

        Vertex storage as writable C-contiguous ``numpy.ndarray`` of
        ``numpy.float64`` with shape ``(n, VERTEX_SIZE)``. Direct writes to
        this attribute bypass validation.

    .. automethod:: __len__

    .. automethod:: __getitem__

    .. automethod:: __setitem__

    .. automethod:: __delitem__

    .. automethod:: __iter__

    .. automethod:: insert

    .. automethod:: append

    .. automethod:: extend

    .. automethod:: clear

    .. automethod:: export_dxf

    .. automethod:: transform
