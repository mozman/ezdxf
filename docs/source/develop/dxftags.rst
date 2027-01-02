.. automodule:: ezdxf.lldxf.types

DXFTag Factory Functions
========================

.. autofunction:: dxftag

.. autofunction:: tuples_to_tags

Tag Validation and Value Conversion
-----------------------------------

The :func:`dxftag` and :func:`tuples_to_tags` factories use the same validation
and value conversion rules. The group code must be an ``int`` in the range 0 to
``MAX_GROUP_CODE``. Point group codes create :class:`DXFVertex` objects with
two or three finite coordinates. Binary data group codes create
:class:`DXFBinaryTag` objects.

The binary data factories accept bytes-like values and copy them to ``bytes``.
They decode string values from hexadecimal notation. A :class:`DXFBinaryTag`
constructor accepts only ``bytes`` values and a binary data group code.

The :func:`tuples_to_tags` factory yields existing :class:`DXFTag` objects
unchanged. Plain ``(code, value)`` tuples use the same conversion path as
:func:`dxftag`. :meth:`Tags.from_tuples` and :func:`xdata_list` use this
conversion path and store real tag objects.

The casting helpers :func:`cast_tag_value` and :func:`cast_value` convert
scalar, point and binary values. Binary data group codes convert strings and
bytes-like values to ``bytes``. ``None`` values are rejected with a
``TypeError`` that names the group code. Handle and pointer group codes accept
the null handle ``"0"``. Unsupported binary value types raise a ``TypeError``.

The low-level ``is_null_handle()`` helper (internal API) checks for the null
handle ``"0"``. It returns ``False`` for ``None``.

Handle and Pointer Attribute Defaults
-------------------------------------

DXF has no ``None`` tag value. Handle and pointer attributes use the null
handle ``"0"`` as the unset value. Custom entity classes must define handle and
pointer ``DXFAttr`` fields with ``default=NULL_HANDLE`` from
``ezdxf.lldxf.const``. Internal code uses ``is_null_handle()`` for null checks,
and that helper returns ``False`` for ``None``.

.. code-block:: python

    from ezdxf.lldxf.attributes import DXFAttr
    from ezdxf.lldxf.const import NULL_HANDLE

    owner = DXFAttr(330, default=NULL_HANDLE)

:func:`get_xcode_for` maps a DXF group code to an XDATA group code. It returns
valid XDATA group codes unchanged. It raises a ``ValueError`` for INT64 group
codes without an XDATA equivalent.

DXFTag
======

.. autoclass:: DXFTag
    :members: __str__, __repr__, __getitem__, __iter__, __eq__, __hash__, dxfstr, clone

    .. attribute:: code

        Group code as int. Do not change this value.

    .. attribute:: value

        Tag value as a read-only property.

DXFBinaryTag
============

.. autoclass:: DXFBinaryTag(DXFTag)
    :members:

A :class:`DXFBinaryTag` stores immutable binary data as ``bytes``. The group
code must be a binary data group code. Use :meth:`DXFBinaryTag.from_string` to
decode hexadecimal data. Use :meth:`DXFBinaryTag.tostring` to get an uppercase
hexadecimal string.

DXFVertex
=========

.. autoclass:: DXFVertex(DXFTag)
    :members:

A :class:`DXFVertex` stores two or three finite coordinates. The group code
must be a point group code. The coordinate value cannot be a string or a
bytes-like value. Equality and hashing match a ``(code, value)`` tuple and a
:class:`DXFTag` with the same content.

NONE_TAG
========

.. attribute:: NONE_TAG

    Special tag that represents a missing tag.

Marker Constants
================

Marker group codes are defined in ``ezdxf.lldxf.const`` and re-exported from
``ezdxf.lldxf.types``. ``XDATA_MARKER`` and ``EXT_DATA_MARKER`` are aliases for
group code 1001.

DXF Tag Loaders
===============

.. module:: ezdxf.lldxf.tagger

The tag loaders read untrusted DXF data and yield low-level
:class:`~ezdxf.lldxf.types.DXFTag` objects. They do not combine point components
into :class:`~ezdxf.lldxf.types.DXFVertex` objects.
Use :func:`tag_compiler` to convert low-level tag values into typed DXF tags and
to combine point components. The loaders reject invalid group codes and
malformed data with a ``DXFStructureError``. The ASCII and binary loaders stop
at the EOF tag and ignore trailing data after EOF. The JSON loader requires
JSON integers for numeric values of integer group codes.

:func:`tag_compiler` is strict and raises ``DXFStructureError`` for invalid
values. The recovery compiler ``ezdxf.recover.byte_tag_compiler()`` repairs
invalid values and records messages. The two compilers are independent and use
different error policies.

.. autofunction:: ascii_tags_loader

.. autofunction:: binary_tags_loader

.. autofunction:: json_tag_loader

.. autofunction:: tag_compiler
