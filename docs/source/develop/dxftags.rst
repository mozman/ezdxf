.. automodule:: ezdxf.lldxf.types

DXFTag Factory Functions
========================

.. autofunction:: dxftag

.. autofunction:: tuples_to_tags

Tag Validation and Value Conversion
-----------------------------------

The :func:`dxftag` and :func:`tuples_to_tags` factories use the same validation
and value conversion rules. The group code must be an int. Point group codes
create :class:`DXFVertex` objects with two or three finite coordinates. Binary
data group codes create :class:`DXFBinaryTag` objects.

The binary data factories accept bytes-like values and copy them to ``bytes``.
They decode string values from hexadecimal notation. A :class:`DXFBinaryTag`
constructor accepts only ``bytes`` values.

The :func:`tuples_to_tags` factory yields existing :class:`DXFTag` objects
unchanged. Plain ``(code, value)`` tuples use the same conversion path as
:func:`dxftag`.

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

A :class:`DXFBinaryTag` stores immutable binary data as ``bytes``. Use
:meth:`DXFBinaryTag.from_string` to decode hexadecimal data. Use
:meth:`DXFBinaryTag.tostring` to get an uppercase hexadecimal string.

DXFVertex
=========

.. autoclass:: DXFVertex(DXFTag)
    :members:

A :class:`DXFVertex` stores two or three finite coordinates. The group code
must be a point group code. Equality and hashing match a ``(code, value)``
tuple and a :class:`DXFTag` with the same content.


NONE_TAG
========

.. attribute:: NONE_TAG

    Special tag that represents a missing tag.

Marker Constants
================

Marker group codes are defined in ``ezdxf.lldxf.const`` and re-exported from
``ezdxf.lldxf.types``. ``XDATA_MARKER`` and ``EXT_DATA_MARKER`` are aliases for
group code 1001.
