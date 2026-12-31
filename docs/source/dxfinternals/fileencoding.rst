.. _DXF File Encoding:

DXF File Encoding
=================

DXF R2004 and prior
-------------------

Drawing files of DXF R2004 (AC1018) and prior are saved as ASCII files with the encoding set by the header
variable $DWGCODEPAGE, which is ``ANSI_1252`` by default if $DWGCODEPAGE is not set.

Characters used in the drawing which do not exist in the chosen ASCII encoding are encoded as unicode characters with
the schema ``\U+nnnn``. see `Unicode table`_

Known $DWGCODEPAGE encodings
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

========= ====== ================
DXF       Python Name
========= ====== ================
ANSI_874  cp874  Thai
ANSI_932  cp932  Japanese
ANSI_936  gbk    UnifiedChinese
ANSI_949  cp949  Korean
ANSI_950  cp950  TradChinese
ANSI_1250 cp1250 CentralEurope
ANSI_1251 cp1251 Cyrillic
ANSI_1252 cp1252 WesternEurope
ANSI_1253 cp1253 Greek
ANSI_1254 cp1254 Turkish
ANSI_1255 cp1255 Hebrew
ANSI_1256 cp1256 Arabic
ANSI_1257 cp1257 Baltic
ANSI_1258 cp1258 Vietnam
========= ====== ================

DXF R2007 and later
-------------------

Starting with DXF R2007 (AC1021) the drawing file is UTF-8 encoded, the header variable
$DWGCODEPAGE is still in use, but I don't know, if the setting still has any meaning.

Encoding characters in the unicode schema ``\U+nnnn`` is still functional.

.. _Unicode Escape Formats:

Unicode escape formats
----------------------

DXF supports two escape formats for Unicode characters in string values:
CIF (Common Interchange Format) and MIF (Maker Interchange Format). Both
formats can occur in the string group codes listed in
:ref:`String Value Encoding`.

CIF uses the escape ``\U+XXXX``:

- ``XXXX`` is exactly four hexadecimal digits.
- Each escape represents one UTF-16 code unit.
- A character above U+FFFF uses a surrogate pair of two ``\U+XXXX`` escapes.
  For example, ``\U+D83D\U+DE00`` represents U+1F600.
- DXF does not define an eight-digit escape form.

AutoCAD 2007 and later writes string values as UTF-8 and can store non-BMP
characters directly. AutoCAD still reads CIF and MIF escapes in these files.
AutoCAD 2004 and earlier writes plain ASCII and CIF escapes. AutoCAD reads
plain ASCII, CIF and MIF escapes in these files.

MIF uses the escape ``\M+nXXXX``. The index ``n`` selects the code page and
``XXXX`` contains two bytes of that code page as four hexadecimal digits:

===== ========= =================== ===================
Index Code page Name                Language
===== ========= =================== ===================
1     cp932     Shift-JIS           Japanese
2     cp950     Big5                Traditional Chinese
3     cp949     Wansung             Korean
4     cp1361    Johab               Korean
5     cp936     GB 2312             Simplified Chinese
===== ========= =================== ===================

An undecodable MIF escape is preserved as literal text. MIF decoding depends
on the available code pages. A malformed CIF or MIF token also remains
unchanged as literal text. A decoder combines only adjacent high and low
surrogate escapes into one non-BMP character and keeps lone surrogate escapes
unchanged as literal text. AutoCAD decodes CIF escapes before MTEXT
formatting codes.

The regular loading functions :func:`ezdxf.readfile` and :func:`ezdxf.read`
keep CIF and MIF escapes as literal text. Only :mod:`ezdxf.recover` decodes
both escape formats automatically.

MTEXT splits long text into 250-character chunks. CAD applications accept CIF
and MIF escapes that span a chunk border. This behavior was verified manually
with DWG TrueView 2024 and BricsCAD 2027.

Implementation: `encoding.py`_ (``src/ezdxf/lldxf/encoding.py``, module
:mod:`ezdxf.lldxf.encoding`).

.. seealso::

    :ref:`String Value Encoding`

.. _Unicode Table: https://symbl.cc/en/

.. _encoding.py: https://github.com/mozman/ezdxf/blob/master/src/ezdxf/lldxf/encoding.py
