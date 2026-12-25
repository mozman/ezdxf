.. _mtxpl_addon:

MTextExplode
============

This tool is meant to explode MTEXT entities into single line TEXT entities by
replicating the MTEXT layout as close as possible. This tool requires the
optional Matplotlib package to create usable results, nonetheless it also
works without Matplotlib, but then uses a mono-spaced replacement font for
text size measuring which leads to very inaccurate results.

The supported MTEXT features are:

-  changing text color
-  text strokes: underline, overline and strike through
-  changing text size, width and oblique
-  changing font faces
-  stacked text (fractions)
-  multi-column support
-  background color
-  text frame

The tool requires an initialized DXF document io implement all these features
by creating additional text styles. When exploding multiple MTEXT entities,
they can share this new text styles. Call the :meth:`MTextExplode.finalize`
method just once after all MTEXT entities are processed to create the
required text styles, or use :class:`MTextExplode` as context manager by
using the ``with`` statement, see examples below.

There are also many limitations:

-  A 100% accurate result cannot be achieved.
-  Character tracking is not supported.
-  Tabulator stops have only limited support for LEFT and JUSTIFIED aligned
   paragraphs to support numbered and bullet lists. An excessive use of tabs
   will lead to incorrect results.
-  The DISTRIBUTED alignment will be replaced by the JUSTIFIED alignment.
-  Horizontal MTEXT uses a left-to-right paragraph base. This matches the
   English AutoCAD 2027 engine in the supplied examples. Paragraph alignment
   does not change the base direction.

   -  The layout applies UAX #9 to paragraphs with strong RTL letters or
      explicit RTL directives (``RLE``, ``RLO``, ``RLI``).
   -  For layout, ASCII digits act like Latin letters. This keeps a measurement
      such as ``250 mm`` together in reading order after an Arabic label.
      Arabic-Indic digits keep their Unicode class. The output keeps the original digits.
   -  The layout can move the last RTL word to the next line with a
      following LTR label if both fit. Wrapping can differ between fonts.
   -  A plain space between two decorated runs separates their word order.
   -  Tab fields start at their left-to-right stops. Each field can contain
      RTL words. A tab without a stop acts as a space and keeps its segment boundary.
   -  The CAD application orders and shapes the glyphs in each TEXT entity.
      Separate entities cannot share Arabic joining or ligatures.
   -  The layout removes explicit bidi controls from active paragraphs.
      It keeps the shaping joiners ``ZWJ`` and ``ZWNJ``.
   -  Direction marks alone do not activate this layout. The same applies to
      Arabic-Indic digits alone. These paragraphs keep their original characters.
   -  The layout reverses and mirrors standalone neutral runs at odd levels.
      It keeps combining marks with their base characters. The bracket and
      mirroring tables use Unicode 16.0.0.
   -  A change in embedding level can split a word into multiple TEXT entities.
      This can change kerning and ligatures.
-  The line spacing mostly corresponds to the "EXACT" style, except for
   stacked text (fractions), which corresponds more to the "AT LEAST" style,
   but not precisely. This behavior maybe will improve in the future.
-  FIELDS are not evaluated by *ezdxf*.

The default font metrics use isolated glyphs. This can increase the space
between Arabic words and change the line breaks. Install ``ezdxf[rtl]`` and
set ``use_harfbuzz=True`` to measure connected Arabic glyphs in TrueType fonts.
Words with combining marks keep the default width to reduce the risk of
overlap. This option changes the advances only. The CAD application still renders
the original text. The drawing add-on and the text size tools use their
existing metrics.

.. autoclass:: ezdxf.addons.MTextExplode(layout, doc=None, spacing_factor = 1.0, *, use_harfbuzz=False)

    .. automethod:: explode

    .. automethod:: finalize

Example to explode all MTEXT entities in the DXF file "mtext.dxf":

.. code-block:: python

    import ezdxf
    from ezdxf.addons import MTextExplode

    doc = ezdxf.readfile("mtext.dxf")
    msp = doc.modelspace()
    with MTextExplode(msp) as xpl:
        for mtext in msp.query("MTEXT"):
            xpl.explode(mtext)
    doc.saveas("xpl_mtext.dxf")

Explode all MTEXT entities into the block "EXPLODE":

.. code-block:: python

    import ezdxf
    from ezdxf.addons import MTextExplode

    doc = ezdxf.readfile("mtext.dxf")
    msp = doc.modelspace()
    blk = doc.blocks.new("EXPLODE")
    with MTextExplode(blk) as xpl:
        for mtext in msp.query("MTEXT"):
            xpl.explode(mtext)
    msp.add_block_ref("EXPLODE", (0, 0))
    doc.saveas("xpl_into_block.dxf")
