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

    .. automethod:: from_tuples(tags: Iterable[tuple[int, Any]]) -> Tags

    .. automethod:: get_handle

    .. automethod:: replace_handle

    .. automethod:: dxftype

    .. automethod:: has_tag

    .. automethod:: get_first_tag

    .. automethod:: get_first_value

    .. automethod:: find_all(code: int) -> Tags

    .. automethod:: collect_consecutive_tags(codes: Iterable[int], start: int = 0, end: int = None) -> Tags

    .. automethod:: tag_index

    .. automethod:: update(tag: DXFTag)

    .. automethod:: remove_tags

    .. automethod:: pop_tags(codes: Iterable[int]) -> Iterable[DXFTag]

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

.. class:: ExtendedTags(tags: Iterable[DXFTag]=None, legacy=False)

    :class:`ExtendedTags` represents the extended DXF tag structure introduced
    with DXF R13.

    Args:
        tags: iterable of :class:`~ezdxf.lldxf.types.DXFTag`
        legacy: flag for DXF R12 tags

    .. attribute:: appdata

        Application defined data as a list of :class:`Tags`

    .. attribute:: subclasses

        Subclasses as a list of :class:`Tags`

    .. attribute:: xdata

        XDATA as a list of :class:`Tags`

    .. attribute:: embedded_objects

        Embedded objects as a list of :class:`Tags`

    .. autoattribute:: noclass

    .. automethod:: get_handle

    .. automethod:: dxftype

    .. automethod:: replace_handle

    .. automethod:: legacy_repair

    .. automethod:: clone() -> ExtendedTags

    .. automethod:: flatten_subclasses

    .. automethod:: get_subclass(name: str, pos: int = 0) -> Tags

    .. automethod:: has_xdata

    .. automethod:: get_xdata(appid: str) -> Tags

    .. automethod:: set_xdata

    .. automethod:: new_xdata(appid: str, tags: 'IterableTags' = None) -> Tags

    .. automethod:: has_app_data

    .. automethod:: get_app_data(appid: str) -> Tags

    .. automethod:: get_app_data_content(appid: str) -> Tags

    .. automethod:: set_app_data_content

    .. automethod:: new_app_data(appid: str, tags: 'IterableTags' = None, subclass_name: str = None) -> Tags

    .. automethod:: from_text(text: str, legacy: bool = False) -> ExtendedTags


.. module:: ezdxf.lldxf.packedtags

Packed DXF Tags
---------------

Packed tags store DXF tag values in compact data structures as ``list`` or
:class:`array.array` objects to reduce memory usage.

.. class:: TagList(data: Iterable = None)

    :class:`TagList` stores data in a standard Python ``list``.

    Args:
        data: iterable of DXF tag values

    .. attribute:: values

        Data storage as ``list``.

    .. automethod:: clone() -> TagList

    .. automethod:: from_tags(tags: Tags, code: int) -> TagList

    .. automethod:: clear

.. class:: TagArray(data: Iterable = None)

    :class:`TagArray` is a subclass of :class:`TagList` that stores data in an
    :class:`array.array`. The array type is defined by the class variable
    ``DTYPE``.

    Args:
        data: iterable of DXF tag values

    .. attribute:: DTYPE

        :class:`array.array` type as string

    .. attribute:: values

        Data storage as :class:`array.array`.

    .. automethod:: set_values

.. class:: VertexArray(data: Iterable = None)

    :class:`VertexArray` stores vertices in an ``array.array('d')``. The
    vertex size is defined by the class variable :attr:`VERTEX_SIZE`.

    Args:
        data: iterable of vertex values as a linear list, for example
            ``[x1, y1, x2, y2, x3, y3, ...]``

    .. attribute:: VERTEX_SIZE

        Size of a vertex in axes (2 or 3).

    .. automethod:: __len__

    .. automethod:: __getitem__

    .. automethod:: __setitem__

    .. automethod:: __delitem__

    .. automethod:: __iter__

    .. automethod:: __str__

    .. automethod:: insert

    .. automethod:: append

    .. automethod:: extend

    .. automethod:: set

    .. automethod:: clear

    .. automethod:: clone() -> VertexArray

    .. automethod:: from_tags(tags: Iterable[DXFTag], code: int = 10) -> VertexArray

    .. automethod:: export_dxf
