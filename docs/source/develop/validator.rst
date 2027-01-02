.. _dxf_validation:

DXF Validation
==============

.. module:: ezdxf.lldxf.validator

The :mod:`ezdxf.lldxf.validator` module contains low-level predicates and
fixers for DXF values, tag streams, and files. These functions are cheap
checks for DXF types and do not replace a complete DXF audit.

Name validators decode CIF and MIF escapes before they check a name. A decoded
table name must contain 1 to 255 characters and must not contain forbidden
characters. Block, layer, and viewport validators check the leading ``*`` rule
first and use the same table name validation for the remainder. Text style
names can be empty for SHX shape file entries, so :func:`is_valid_style_name`
accepts an empty string.

The :func:`header_validator` requires one value tag after each ``(9, ...)``
variable name. It raises :class:`DXFStructureError` if a value is missing.
The :func:`entity_structure_validator` checks AppData and XDATA structures.
Group code 102 tags in XRECORD entities are data, not AppData markers, so the
validator does not check them as AppData. The XDATA rules still apply to
XRECORD entities.

The scalar zero check uses the fixed absolute tolerance ``ZERO_TOLERANCE``.
The null vector check compares the vector magnitude with the fixed absolute
tolerance ``NULL_VECTOR_TOLERANCE``. Both validators reject non-finite values.
The integer validators reject ``bool`` values and non-integer values.
The :func:`is_in_float_range` validator returns ``False`` for non-numeric
values and ``bool`` values. The :func:`is_one_of` validator rejects ``bool``
values if the set contains no ``bool`` values.

The :func:`fix_lineweight` fixer returns ``LINEWEIGHT_DEFAULT`` if the input
value is not an integer.

DXF Information
---------------

.. autoclass:: DXFInfo
    :members:

.. autofunction:: dxf_info

.. autofunction:: binary_dxf_info

Stream and Entity Validation
----------------------------

.. autofunction:: header_validator

.. autofunction:: entity_structure_validator

File Detection
--------------

The file probes return ``False`` if the file cannot be opened.
:func:`dwg_version` returns ``None`` in this case.

.. autofunction:: is_dxf_file

.. autofunction:: is_binary_dxf_file

.. autofunction:: is_dwg_file

.. autofunction:: dwg_version

.. autofunction:: is_dxf_stream

Names
-----

.. autofunction:: is_valid_table_name

.. autofunction:: is_valid_style_name

.. autofunction:: make_table_key

.. autofunction:: is_valid_layer_name

.. autofunction:: is_adsk_special_layer

.. autofunction:: is_valid_block_name

.. autofunction:: is_valid_vport_name

Values
------

.. autofunction:: is_valid_lineweight

.. autofunction:: is_valid_aci_color

.. autofunction:: is_valid_rgb

.. autofunction:: is_valid_one_line_text

.. autofunction:: is_handle

.. autofunction:: is_transparency

.. autofunction:: is_not_zero

.. autofunction:: is_not_null_vector

.. autofunction:: is_not_negative

.. autofunction:: is_positive

.. autofunction:: is_integer_bool

.. autofunction:: is_valid_bitmask

.. autofunction:: is_one_of

Range Factories
---------------

.. autofunction:: is_in_integer_range

.. autofunction:: is_in_float_range

.. autofunction:: fit_into_integer_range

.. autofunction:: fit_into_float_range

Fixers
------

.. autofunction:: fix_lineweight

.. autofunction:: fix_one_line_text

.. autofunction:: fix_attrib_tag

.. autofunction:: fix_bitmask

.. autofunction:: fix_integer_bool
