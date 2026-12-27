.. _Annotation Scale:

Annotation Scale
================

An annotative DXF entity can store a separate graphical representation for an
annotation scale such as ``1:50``. CAD applications use these representations
to display annotations at a consistent paper size across viewports.

Autodesk does not document the annotation scale object graph in the DXF
Reference. This page describes the DXF tag structures observed in the AutoCAD
2023 sample from issue `#840 <https://github.com/mozman/ezdxf/issues/840>`_ and
in `ezdxf` test fixtures, together with the current `ezdxf` behavior.

.. seealso::

    - :ref:`objects_section_internals`
    - :ref:`Root DICTIONARY`
    - :ref:`extension_dict_internals`
    - :ref:`Handles`
    - :ref:`MLEADER Internals`

Object Graph Overview
---------------------

Annotation scaling connects two structures in a DXF document:

1. The ``ACAD_SCALELIST`` dictionary in the OBJECTS section stores the
   drawing-wide SCALE definitions.
2. An entity's extension dictionary links to per-scale context objects in the
   OBJECTS section through ``AcDbContextDataManager`` and
   ``ACDB_ANNOTATIONSCALES``.

In the inspected context objects, the first group code 340 in the
``AcDbAnnotScaleObjectContextData`` subclass is a hard-pointer handle to a
SCALE object. The relationship graph below uses the handles from the AutoCAD
2023 drawing in issue #840:

.. code-block:: none

    ENTITIES section                         OBJECTS section
    ================                         ===============
    MULTILEADER (#234)
      +-- {ACAD_XDICTIONARY (360) ---------> DICTIONARY (#243, hard_owned=1)
      |                                        `-- "AcDbContextDataManager" (360)
      |                                              `--> DICTIONARY (#244)
      |                                                     `-- "ACDB_ANNOTATIONSCALES" (350)
      |                                                           `--> DICTIONARY (#245)
      |                                                                  `-- "*A1" (350)
      |                                                                        `--> ACDB_MLEADEROBJECTCONTEXTDATA_CLASS (#279)
      |                                                                               +-- AcDbObjectContextData
      |                                                                               `-- AcDbAnnotScaleObjectContextData
      |                                                                                     +-- 340 --> SCALE (#B7)
      |                                                                                     `-- context payload (304 "TEST")
      +-- AcDbEntity (proxy graphic)
      `-- AcDbMLeader
            +-- CONTEXT_DATA{ ... 304 "TEST" ... }
            `-- 293: 1 (is_annotative)

                                             Root DICTIONARY (#C)
                                               +-- "ACAD_SCALELIST" (350) ---------> DICTIONARY (#B6)
                                               |                                       +-- "A0" (350) --> SCALE (#B7)  "1:1"
                                               |                                       +-- "A1" (350) --> SCALE (#124) "1:2"
                                               |                                       `-- ...
                                               `-- "AcDbVariableDictionary" (350) -> DICTIONARY (#66)
                                                                                       `-- "CANNOSCALE" (350) -> DICTIONARYVAR (#F0) "1:1"

The following three identifiers have different purposes:

- ``"A0"`` and ``"A1"`` are entry keys in the ``ACAD_SCALELIST`` DICTIONARY.
- ``"1:1"`` and ``"1:2"`` are display names stored in group code 300 of SCALE
  objects.
- ``"*A1"`` is an anonymous entry key in the ``ACDB_ANNOTATIONSCALES``
  DICTIONARY.

Scale Definitions
-----------------

The root DICTIONARY contains an ``ACAD_SCALELIST`` entry that references a
DICTIONARY of SCALE objects. New `ezdxf` documents create an empty
``ACAD_SCALELIST`` DICTIONARY during setup. For DXF R2000 and later, `ezdxf`
registers the SCALE (``AcDbScale``) CLASS definition when it exports the
document.

Abbreviated excerpt of ``ACAD_SCALELIST`` from issue #840 (remaining scale
entries omitted):

.. code-block:: none

    0
    DICTIONARY
    5       <<< handle of the ACAD_SCALELIST dictionary
    B6
    102
    {ACAD_REACTORS
    330     <<< persistent reactor to root DICTIONARY
    C
    102
    }
    330     <<< owner handle (root DICTIONARY)
    C
    100
    AcDbDictionary
    281     <<< duplicate record cloning flag (1 = keep existing)
    1
    3       <<< dictionary entry key, independent of the scale name
    A0
    350     <<< soft-owner handle to SCALE object
    B7
    3
    A1
    350
    124

SCALE Object
~~~~~~~~~~~~

`ezdxf` does not implement a dedicated wrapper class for SCALE objects. The
loader stores each SCALE record as an internal ``DXFTagStorage`` object and
exports its parsed tags again.

Complete SCALE record ``#B7`` from issue #840:

.. code-block:: none

    0
    SCALE
    5       <<< handle
    B7
    102
    {ACAD_REACTORS
    330     <<< persistent reactor to ACAD_SCALELIST dictionary
    B6
    102
    }
    330     <<< owner handle (ACAD_SCALELIST dictionary)
    B6
    100
    AcDbScale
    70      <<< integer value (0 in inspected files, meaning unknown)
    0
    300     <<< scale name
    1:1
    140     <<< paper units
    1.0
    141     <<< drawing units
    1.0
    290     <<< unit-scale flag according to the ODA specification
    1

Observed ``AcDbScale`` values in AutoCAD fixtures:

================== ======= ======= ===
Name (300)         140     141     290
================== ======= ======= ===
``1:1``            1.0     1.0     1
``1:2``            1.0     2.0     0
``1:50``           1.0     50.0    0
``2:1``            2.0     1.0     0
``1/4" = 1'-0"``   0.25    12.0    0
``1'-0" = 1'-0"``  12.0    12.0    0
================== ======= ======= ===

In the inspected files, group code 290 is 1 for the scale named ``1:1``. The
scale named ``1'-0" = 1'-0"`` has equal paper and drawing units and group code
290 set to 0.

Current Annotation Scale
~~~~~~~~~~~~~~~~~~~~~~~~

In the inspected AutoCAD files, ``CANNOSCALE`` and ``ANNOALLVISIBLE`` are
stored as DICTIONARYVAR (:class:`~ezdxf.entities.DictionaryVar`) objects in
``AcDbVariableDictionary`` under :attr:`~ezdxf.document.Drawing.rootdict`, not
as HEADER section variables.

Abbreviated excerpt from ``tests/test_05_tools/read_zip_test.zip``
(``AC1027.dxf``, reactor groups and unrelated entries omitted):

.. code-block:: none

    0
    DICTIONARY
    5
    66
    330     <<< owner handle (root DICTIONARY #C)
    C
    100
    AcDbDictionary
    281
    1
    3
    ANNOALLVISIBLE
    350
    38E
    3
    CANNOSCALE
    350
    F0
    0
    DICTIONARYVAR
    5
    F0
    330     <<< owner handle (AcDbVariableDictionary #66)
    66
    100
    DictionaryVariables
    280     <<< object schema number
    0
    1       <<< current annotation scale name
    1:1

Group code 1 stores the scale name as a string. Scale context objects
reference SCALE definitions by handle instead of by name.

In paperspace layouts, a VIEWPORT entity can also reference a SCALE object
through an ``ASDK_XREC_ANNOTATION_SCALE_INFO`` entry in its extension
dictionary. Abbreviated excerpt from ``examples_dxf/text.dxf`` (``{ACAD_REACTORS``
on the XRECORD omitted):

.. code-block:: none

    0
    DICTIONARY
    5
    467
    330     <<< owner handle (VIEWPORT #466)
    466
    100
    AcDbDictionary
    280     <<< hard-owner flag
    1
    281     <<< duplicate record cloning flag
    1
    3
    ASDK_XREC_ANNOTATION_SCALE_INFO
    360     <<< hard-owner handle to XRECORD
    468
    0
    XRECORD
    5
    468
    330     <<< owner handle (extension DICTIONARY #467)
    467
    100
    AcDbXrecord
    280     <<< duplicate record cloning flag
    1
    90      <<< integer value (1 in inspected files, meaning unknown)
    1
    340     <<< hard-pointer handle to SCALE object (#10D, "1:1")
    10D

Annotative Flags and XDATA
--------------------------

The inspected files contain two mechanisms for recording annotative state:

1. Dedicated subclass attributes on MULTILEADER and MLEADERSTYLE:

   - MULTILEADER stores :attr:`~ezdxf.entities.MultiLeader.dxf.is_annotative`
     in group code 293 of ``AcDbMLeader`` (0 or 1), located after the closing
     ``(301, "}")`` tag of ``CONTEXT_DATA{``.
   - MLEADERSTYLE stores :attr:`~ezdxf.entities.MLeaderStyle.dxf.is_annotative`
     in group code 296 of ``AcDbMLeaderStyle`` (0 or 1).
   - In issue #840, MULTILEADER ``#234`` has ``(293, 1)``, carries no
     ``AcadAnnotative`` XDATA, and references the non-annotative ``"Standard"``
     MLEADERSTYLE ``#D8`` (``(296, 0)``). `ezdxf` checks the entity's own
     ``dxf.is_annotative`` attribute before updating existing scale contexts.

2. :ref:`XDATA <xdata_internals>` under the APPID ``AcadAnnotative``, observed
   on MTEXT, ATTDEF, ATTRIB, STYLE, DIMSTYLE, and BLOCK_RECORD records:

   .. code-block:: none

       1001
       AcadAnnotative
       1000
       AnnotativeData
       1002
       {
       1070    <<< always 1 in inspected files, meaning unknown
       1
       1070    <<< apparent annotative state (0 or 1)
       1
       1002
       }

Per-Entity Context Dictionary Chain
-----------------------------------

In the inspected AutoCAD drawings, an entity attaches its annotation scale
contexts through three nested DICTIONARY objects in the OBJECTS section:

1. The entity's ``{ACAD_XDICTIONARY`` AppData block references the extension
   DICTIONARY with hard-owner code 360. That DICTIONARY sets ``(280, 1)``.
2. The entry ``AcDbContextDataManager`` references a second DICTIONARY that
   manages context collections.
3. The entry ``ACDB_ANNOTATIONSCALES`` references a third DICTIONARY that maps
   anonymous keys (``*A1``, ``*A2``, ...) to scale context objects.

Complete three-dictionary chain from issue #840:

.. code-block:: none

    0
    DICTIONARY
    5       <<< extension DICTIONARY of MULTILEADER #234
    243
    330     <<< owner handle (MULTILEADER #234)
    234
    100
    AcDbDictionary
    280     <<< hard-owner flag (1 = entries are hard-owned)
    1
    281
    1
    3
    AcDbContextDataManager
    360     <<< hard-owner handle to context manager DICTIONARY
    244
    0
    DICTIONARY
    5       <<< AcDbContextDataManager DICTIONARY
    244
    102
    {ACAD_REACTORS
    330
    243
    102
    }
    330     <<< owner handle (extension DICTIONARY #243)
    243
    100
    AcDbDictionary
    281     <<< group code 280 omitted; ezdxf defaults hard_owned to 0
    1
    3
    ACDB_ANNOTATIONSCALES
    350     <<< soft-owner handle to annotation scales DICTIONARY
    245
    0
    DICTIONARY
    5       <<< ACDB_ANNOTATIONSCALES DICTIONARY
    245
    102
    {ACAD_REACTORS
    330
    244
    102
    }
    330     <<< owner handle (AcDbContextDataManager #244)
    244
    100
    AcDbDictionary
    281     <<< group code 280 omitted; ezdxf defaults hard_owned to 0
    1
    3       <<< anonymous entry key
    *A1
    350     <<< soft-owner handle to context data object
    279

.. note::

    - Group code 330 inside ``{ACAD_REACTORS ... }`` is a persistent reactor
      pointer. The top-level 330 before ``(100, "AcDbDictionary")`` is the
      owner handle of the object.
    - Some MTEXT entities in ``examples_dxf/`` have ``AcadAnnotative`` XDATA
      with ``(1070, 0)`` alongside this three-dictionary chain and an empty
      ``ACDB_ANNOTATIONSCALES`` dictionary. The dictionary chain can exist
      without any scale context objects.

Object Context Data Classes
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Scale context classes reside in the OBJECTS section (CLASS flag ``(281, 0)``)
and use ``ObjectDBX Classes`` as their application name in the CLASSES section:

============================================== ======================================= ==================================================
DXF Type (CLASS code 1)                        C++ Class Name (CLASS code 2)           Verified In
============================================== ======================================= ==================================================
``ACDB_MLEADEROBJECTCONTEXTDATA_CLASS``        ``AcDbMLeaderObjectContextData``        CLASS and MULTILEADER object (issue #840)
``ACDB_MTEXTATTRIBUTEOBJECTCONTEXTDATA_CLASS`` ``AcDbMTextAttributeObjectContextData`` CLASS and ATTDEF/ATTRIB objects (``dynblk0.dxf``)
``ACDB_MTEXTOBJECTCONTEXTDATA_CLASS``          ``AcDbMTextObjectContextData``          CLASS entry (``examples_dxf/text.dxf``)
``ACDB_TEXTOBJECTCONTEXTDATA_CLASS``           ``AcDbTextObjectContextData``           CLASS entry (``examples_dxf/image/images.dxf``)
============================================== ======================================= ==================================================

The inspected ``ACDB_MLEADEROBJECTCONTEXTDATA_CLASS`` and
``ACDB_MTEXTATTRIBUTEOBJECTCONTEXTDATA_CLASS`` object instances serialize two
subclass markers:

1. ``(100, "AcDbObjectContextData")`` contains ``(70, 4)`` and ``(290, 1)`` in
   the inspected files. The meanings of both values are unknown.
2. ``(100, "AcDbAnnotScaleObjectContextData")`` begins with
   ``(340, <scale_handle>)`` and continues directly with the entity-specific
   tags without a third ``(100, ...)`` subclass marker.

Complete ATTDEF scale context record ``#5D7`` from
``integration_tests/data/dynblks.zip`` (``dynblk0.dxf``):

.. code-block:: none

    0
    ACDB_MTEXTATTRIBUTEOBJECTCONTEXTDATA_CLASS
    5
    5D7
    102
    {ACAD_REACTORS
    330
    5D6
    102
    }
    330     <<< owner handle (ACDB_ANNOTATIONSCALES DICTIONARY #5D6)
    5D6
    100
    AcDbObjectContextData
    70      <<< integer value (4 in inspected files, meaning unknown)
    4
    290     <<< boolean value (1 in inspected files, meaning unknown)
    1
    100
    AcDbAnnotScaleObjectContextData
    340     <<< hard-pointer handle to SCALE object (#10D, "1:1")
    10D
    70      <<< attribute context tags follow without a third subclass marker
    1
    50
    0.0
    10
    15.78359481582537
    20
    48.75
    11
    25.0
    21
    50.0
    290
    0

`ezdxf` loads unregistered context data classes as ``DXFTagStorage`` objects
and exports their stored subclass tags without interpreting entity-specific
fields unless an entity method updates them explicitly.

Annotative MULTILEADER Structure
--------------------------------

A :class:`~ezdxf.entities.MultiLeader` stores its main context inside
``(300, "CONTEXT_DATA{") ... (301, "}")`` in the ``AcDbMLeader`` subclass.
`ezdxf` parses this block into :attr:`MultiLeader.context <ezdxf.entities.MultiLeader.context>`
(see :ref:`MLEADER Internals`).

In issue #840, ``ACDB_MLEADEROBJECTCONTEXTDATA_CLASS`` (``#279``) stores the
same 74 context tags as the main ``CONTEXT_DATA{`` block of MULTILEADER
``#234`` directly after ``(340, "B7")``, with the outer
``(300, "CONTEXT_DATA{")`` and ``(301, "}")`` tags omitted. Other scale
contexts can store scale-specific geometry and text settings with the same tag
layout.

Abbreviated ``ACDB_MLEADEROBJECTCONTEXTDATA_CLASS`` record ``#279`` from issue
#840 (coordinates rounded to two decimal places, intermediate MTEXT tags
omitted; field names follow :class:`~ezdxf.entities.MLeaderContext`):

.. code-block:: none

    0
    ACDB_MLEADEROBJECTCONTEXTDATA_CLASS
    5
    279
    102
    {ACAD_REACTORS
    330
    245
    102
    }
    330     <<< owner handle (ACDB_ANNOTATIONSCALES DICTIONARY #245)
    245
    100
    AcDbObjectContextData
    70
    4
    290     <<< boolean value in AcDbObjectContextData (meaning unknown)
    1
    100
    AcDbAnnotScaleObjectContextData
    340     <<< hard-pointer handle to SCALE object (#B7, "1:1")
    B7
    40      <<< content scale (payload starts without 300 CONTEXT_DATA{)
    1.0
    10      <<< content base point (10, 20, 30)
    0.71
    20
    0.57
    30
    0.0
    41      <<< text height
    0.18
    140     <<< arrowhead size
    0.18
    145     <<< landing gap size
    0.09
    174     <<< left attachment
    1
    175     <<< right attachment
    1
    176     <<< text align type
    0
    177     <<< attachment type
    0
    290     <<< has_mtext_content = 1 (starts MTEXT content data)
    1
    304     <<< MTEXT default_content string
    TEST
    11      <<< MTEXT extrusion (11, 21, 31)
    0.0
    21
    0.0
    31
    1.0
    340     <<< MTEXT text STYLE handle
    11
    ...     <<< remaining MTEXT tags omitted (includes 293 use_auto_height)
    296     <<< has_block_content = 0
    0
    110     <<< plane origin (110, 120, 130)
    0.0
    ...     <<< plane x-axis (111), plane y-axis (112), normal reversed (297)
    302     <<< start of leader branch
    LEADER{
    290     <<< has_last_leader_line
    1
    291     <<< has_dogleg_vector
    1
    ...     <<< last_leader_point (10), dogleg_vector (11), index (90), length (40)
    304     <<< start of leader line
    LEADER_LINE{
    10      <<< vertex (10, 20, 30)
    0.0
    20
    0.0
    30
    0.0
    91      <<< leader line index (optional color tag 92 omitted by AutoCAD)
    0
    305     <<< end of LEADER_LINE{
    }
    271     <<< attachment direction (DXF R2010+)
    0
    303     <<< end of LEADER{
    }
    272     <<< top attachment (DXF R2010+)
    9
    273     <<< bottom attachment (DXF R2010+, payload ends without 301 })
    9

A CAD application can display the scale context associated with the active
annotation scale instead of the entity's main ``CONTEXT_DATA{`` block. In issue
#840, changing only :attr:`MultiLeader.context <ezdxf.entities.MultiLeader.context>`
left the previous text visible in BricsCAD and DWG TrueView even after clearing
the proxy graphic.

Group Code Collisions
~~~~~~~~~~~~~~~~~~~~~

Group codes alone do not identify individual fields in a MULTILEADER or its
scale contexts because several codes are reused across sections:

========== ================================================ =====================================
Group Code Location                                         Meaning
========== ================================================ =====================================
``290``    ``AcDbObjectContextData``                        Boolean value (meaning unknown)
``290``    Context header before MTEXT content data         ``has_mtext_content`` (1 = MTEXT)
``290``    Inside ``(302, "LEADER{")``                      ``has_last_leader_line``
``290``    ``AcDbMLeader`` after ``(301, "}")``             ``has_landing``
``293``    MTEXT content data                               ``use_auto_height``
``293``    ``AcDbMLeader`` after ``(301, "}")``             ``is_annotative``
``304``    MTEXT content data                               MTEXT string (``default_content``)
``304``    Inside ``(302, "LEADER{")``                      ``"LEADER_LINE{"`` section marker
``340``    First tag in ``AcDbAnnotScaleObjectContextData`` SCALE object handle
``340``    MTEXT content data                               Text STYLE handle
``340``    ``AcDbMLeader`` after ``(301, "}")``             MLEADERSTYLE handle
========== ================================================ =====================================

When the main context contains MTEXT,
:meth:`ezdxf.entities.MultiLeader.set_mtext_content` normalizes the text (line
breaks become ``\P``, truncated to 2049 characters) and updates the main
context. If :attr:`~ezdxf.entities.MultiLeader.dxf.is_annotative` is non-zero,
the method also scans the ``AcDbAnnotScaleObjectContextData`` subclass of each
owned ``ACDB_MLEADEROBJECTCONTEXTDATA_CLASS`` object:

1. Before MTEXT content starts, ``(290, 1)`` enters the MTEXT section. Any
   other ``290`` value, ``296``, ``302``, or an early ``304`` stops the scan.
2. Inside the MTEXT section, only group codes defined in ``MTextData.ATTRIBS``
   are accepted before ``304``. Any other group code stops the scan.
3. At the first ``304`` tag inside the MTEXT section, the tag value is replaced
   unless the existing value is ``"LEADER_LINE{"``, and scanning stops.

.. warning::

    Do not use the literal string ``"LEADER_LINE{"`` as MTEXT content. Both the
    scale-context scanner and the main ``CONTEXT_DATA{`` parser treat
    ``(304, "LEADER_LINE{")`` as a leader-line delimiter, so reloading the DXF
    file can discard the main MULTILEADER context.

Ownership Chain and Copying Pitfalls
------------------------------------

In the AutoCAD drawing from issue #840, the context dictionary chain mixes hard
and soft ownership:

- Extension DICTIONARY ``#243`` sets ``(280, 1)`` (``dxf.hard_owned = 1``) and
  references ``AcDbContextDataManager`` (``#244``) with hard-owner code 360.
- ``AcDbContextDataManager`` (``#244``) and ``ACDB_ANNOTATIONSCALES`` (``#245``)
  omit group code 280 (``dxf.hard_owned = 0``) and reference their entries with
  soft-owner code 350.

During ``mleader.copy()``, ``Dictionary.copy_data()`` deep-copies entries of
hard-owned dictionaries (``dxf.hard_owned == 1``) and shallow-copies the Python
entry mapping of soft-owned dictionaries (``dxf.hard_owned == 0``). In
addition, ``DXFTagStorage.copy()`` raises ``CopyNotSupported``; under the
default ``CopyStrategy`` (``ignore_copy_errors_in_linked_entities = True``), a
hard-owned dictionary skips unsupported tag-storage entries instead of cloning
them.

As a result, the copy immediately receives a new extension dictionary and a new
``AcDbContextDataManager`` dictionary whose ``ACDB_ANNOTATIONSCALES`` entry
still points to the source entity's ``#245`` dictionary. Binding the copy to a
layout assigns handles to the copied dictionaries without cloning ``#245``:

.. code-block:: none

    Source MULTILEADER (#234)
      `-- Extension DICTIONARY (#243, owner=#234, hard_owned=1)
            `-- AcDbContextDataManager (#244, owner=#243, hard_owned=0)
                  |
                  +---> ACDB_ANNOTATIONSCALES (#245, owner=#244)
                  |       `-- "*A1" -> ACDB_MLEADEROBJECTCONTEXTDATA_CLASS (#279, owner=#245)
                  |
                  +--- (shared soft-owner reference 350)
                  |
            `-- AcDbContextDataManager (#286, owner=#285, hard_owned=0)
      `-- Extension DICTIONARY (#285, owner=#284, hard_owned=1)
    Copied MULTILEADER (#284)

To protect the scale data of ``#234`` when ``#284`` is edited,
:meth:`~ezdxf.entities.MultiLeader.set_mtext_content` checks ``dxf.owner`` at
every hop:

- ``xdict.dxf.owner == mleader.dxf.handle``
- ``context_manager.dxf.owner == xdict.dxf.handle``
- ``annotation_scales.dxf.owner == context_manager.dxf.handle``
- ``scale_context.dxf.owner == annotation_scales.dxf.handle``

For both unbound virtual copies (``context_manager.dxf.handle is None``) and
bound copies (``"244" != "286"``), the owner check stops at
``ACDB_ANNOTATIONSCALES`` and leaves the source entity's scale contexts
intact. Because the reference is shared, subsequent updates to the source
entity still modify the scale context referenced by the copy.

.. warning::

    Calling :meth:`~ezdxf.entities.MultiLeader.set_mtext_content` on a copied
    annotative MULTILEADER updates only the copy's main ``CONTEXT_DATA{`` block
    while the shared scale context keeps the source entity's text. CAD
    applications can therefore display the source text for the copy.

To detach a copy from the shared scale dictionary and make it non-annotative
without removing unrelated extension dictionary entries (and without calling
``discard_extension_dict()`` on an unbound virtual copy, which raises
``ValueError`` because virtual hard-owned sub-dictionaries are not yet in the
OBJECTS section):

.. code-block:: python

    from ezdxf.entities import Dictionary

    clone = mleader.copy()
    if clone.has_extension_dict:
        xdict = clone.get_extension_dict()
        manager = xdict.get("AcDbContextDataManager")
        source_manager = (
            mleader.get_extension_dict().get("AcDbContextDataManager")
            if mleader.has_extension_dict
            else None
        )
        if isinstance(manager, Dictionary) and manager is not source_manager:
            manager.discard("ACDB_ANNOTATIONSCALES")
    clone.dxf.is_annotative = 0
    clone.set_mtext_content("Independent copy text")
    clone.update_proxy_graphic()
    msp.add_entity(clone)

Proxy Graphics Interaction
--------------------------

AutoCAD can store a cached binary proxy graphic in the ``AcDbEntity`` subclass
of a MULTILEADER entity. The byte count uses group code 92 up to DXF R2010 and
group code 160 in DXF R2013 and later, followed by binary chunk tags with group
code 310.

Cached proxy graphics and annotation scale contexts are separate sources of
outdated graphical representations:

- CAD applications can render an annotative MULTILEADER from its
  ``ACDB_MLEADEROBJECTCONTEXTDATA_CLASS`` scale contexts.
- Consumers of cached proxy graphics (such as the `ezdxf` ``drawing`` add-on
  when proxy graphic rendering is enabled) decode the stored proxy graphic
  until it is cleared.

:meth:`~ezdxf.entities.MultiLeader.set_mtext_content` leaves ``proxy_graphic``
unchanged. Call :code:`update_proxy_graphic()` after the final modification to
clear the cached proxy graphic (``entity.proxy_graphic = None``; `ezdxf` does
not regenerate a replacement proxy graphic):

.. code-block:: python

    from ezdxf.entities import MultiLeader

    for entity in doc.modelspace():
        if isinstance(entity, MultiLeader) and entity.has_mtext_content:
            entity.set_mtext_content("Updated text")
            entity.update_proxy_graphic()
