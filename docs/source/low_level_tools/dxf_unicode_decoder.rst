.. _DXF Unicode Decoder:

DXF Unicode Decoder
===================

DXF string values can contain two Unicode escape formats: CIF
(``\U+XXXX``) and MIF (``\M+nXXXX``). See :ref:`Unicode Escape Formats`
for the syntax of both formats.

The regular loading functions :func:`ezdxf.readfile` and :func:`ezdxf.read`
keep CIF and MIF escapes as literal text. This behavior avoids a decoding
pass in the fast loading path. The :func:`ezdxf.recover.read`,
:func:`ezdxf.recover.readfile` and :func:`ezdxf.recover.explore` functions
decode both escape formats in a single pass. The
:func:`~ezdxf.lldxf.encoding.decode_dxf_escapes` function decodes both escape
formats in a single pass without scanning decoded text again.

The :func:`ezdxf.has_dxf_unicode` and :func:`ezdxf.decode_dxf_unicode`
functions check and decode CIF escapes manually. CIF decoding combines
adjacent high and low surrogate escapes into one non-BMP character. Lone
surrogate escapes and malformed tokens remain unchanged as literal text.
The :mod:`ezdxf.lldxf.encoding` module provides equivalent functions for MIF
escapes: :func:`~ezdxf.lldxf.encoding.has_mif_encoding` and
:func:`~ezdxf.lldxf.encoding.decode_mif_to_unicode`.

.. autofunction:: ezdxf.has_dxf_unicode

.. autofunction:: ezdxf.decode_dxf_unicode

.. autofunction:: ezdxf.lldxf.encoding.has_mif_encoding

.. autofunction:: ezdxf.lldxf.encoding.decode_mif_to_unicode

.. autofunction:: ezdxf.lldxf.encoding.decode_dxf_escapes
