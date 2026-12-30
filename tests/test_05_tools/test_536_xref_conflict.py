#  Copyright (c) 2023-2026, Manfred Moitzi
#  License: MIT License
from __future__ import annotations
from typing import TYPE_CHECKING
import pytest
import ezdxf

from io import StringIO
from ezdxf import xref, colors
from ezdxf.document import Drawing

if TYPE_CHECKING:
    from ezdxf.layouts import BlockLayout
    from ezdxf.entities import DXFGraphic


def document_has_no_errors(doc: Drawing) -> bool:
    auditor = doc.audit()
    return not auditor.has_issues


class TestLoadLayers:
    @pytest.fixture(scope="class")
    @classmethod
    def sdoc(cls) -> Drawing:
        doc = ezdxf.new()
        doc.filename = "xref.dxf"
        doc.layers.add("Layer0", color=colors.RED)
        doc.layers.add("Layer1", color=colors.GREEN)
        doc.layers.add("Layer2", color=colors.BLUE)
        return doc

    @staticmethod
    def load_layers(sdoc, tdoc, policy):
        loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
        loader.load_layers(["layer0", "layer1", "layer2"])
        loader.execute()

    def test_conflict_policy_keep(self, sdoc):
        """KEEP: Layer0 of the target doc shouldn't be renamed."""
        tdoc = ezdxf.new()
        tdoc.layers.add("Layer0", color=colors.CYAN)
        self.load_layers(sdoc, tdoc, xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        # Layers "0" and "DEFPOINTS" should not be loaded:
        assert len(tdoc.layers) == 3 + 2

        layer0 = tdoc.layers.get("layer0")
        assert layer0.dxf.color == colors.CYAN, "expected Layer0 to be preserved"

    def test_xref_rename_policy(self, sdoc):
        """All layers of the external reference should be renamed.

        Layers "0" and "Defpoints" are always preserved, never renamed.
        """
        tdoc = ezdxf.new()
        tdoc.layers.add("Layer0", color=colors.CYAN)
        self.load_layers(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Layers "0" and "DEFPOINTS" should not be loaded:
        assert len(tdoc.layers) == 4 + 2

        layer0 = tdoc.layers.get("layer0")
        assert layer0.dxf.color == colors.CYAN, "expected Layer0 to be preserved"

        # check if all loaded layers are renamed:
        xref_layer0 = tdoc.layers.get("xref$0$Layer0")
        assert xref_layer0.dxf.color == colors.RED, "expected loaded Layer0"
        assert xref_layer0.dxf.name == "xref$0$Layer0", "expected updated name"
        assert tdoc.layers.has_entry("xref$0$Layer1"), "expected loaded Layer1"
        assert tdoc.layers.has_entry("xref$0$Layer2"), "expected loaded Layer2"

    def test_xref_rename_policy_load_2_times(self, sdoc):
        """At the 2nd loading process the layer names conflict with the names of the
        1st loading process.
        """
        tdoc = ezdxf.new()
        tdoc.layers.add("Layer0", color=colors.CYAN)
        self.load_layers(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        self.load_layers(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # check if layers of 2nd loading process exist:
        assert tdoc.layers.get("xref$1$Layer0").dxf.name == "xref$1$Layer0"
        assert tdoc.layers.has_entry("xref$1$Layer1") is True
        assert tdoc.layers.has_entry("xref$1$Layer2") is True

    def test_numbered_rename_policy(self, sdoc):
        """Only layers with name conflicts should be renamed.

        Layers "0" and "Defpoints" are always preserved, never renamed.
        """
        tdoc = ezdxf.new()
        tdoc.layers.add("Layer0", color=colors.CYAN)
        self.load_layers(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Layers "0" and "DEFPOINTS" should not be loaded:
        assert len(tdoc.layers) == 4 + 2

        layer0 = tdoc.layers.get("layer0")
        assert layer0.dxf.color == colors.CYAN, "expected Layer0 to be preserved"

        # check if loaded layers with name conflicts are renamed:
        xref_layer0 = tdoc.layers.get("$0$Layer0")
        assert xref_layer0.dxf.color == colors.RED, "expected loaded Layer0"
        assert xref_layer0.dxf.name == "$0$Layer0", "expected updated name"

        # check if loaded layers without name conflicts preserve their names:
        assert tdoc.layers.has_entry("Layer1") is True
        assert tdoc.layers.has_entry("Layer2") is True

    def test_numbered_rename_policy_load_2_times(self, sdoc):
        """At the 2nd loading process the layer names conflict with the names of the
        1st loading process.
        """
        tdoc = ezdxf.new()
        tdoc.layers.add("Layer0", color=colors.CYAN)
        self.load_layers(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        self.load_layers(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        assert tdoc.layers.has_entry("Layer0") is True, "expected preserved Layer0"

        # check renaming schema of 1st loading process:
        assert tdoc.layers.has_entry("$0$Layer0") is True
        assert tdoc.layers.has_entry("Layer1") is True
        assert tdoc.layers.has_entry("Layer2") is True

        # check renaming schema of 2nd loading process:
        assert tdoc.layers.has_entry("$1$Layer0") is True
        assert tdoc.layers.has_entry("$0$Layer1") is True
        assert tdoc.layers.has_entry("$0$Layer2") is True


class TestLoadLinetypes:
    """The implementation in the xref module should be the same as for layers, so these
    tests are as minimal as possible.
    """

    @pytest.fixture(scope="class")
    @classmethod
    def sdoc(cls) -> Drawing:
        doc = ezdxf.new()
        doc.filename = "xref.dxf"
        doc.linetypes.add("LType0", [0.0], description="xref0")
        doc.linetypes.add("LType1", [0.0], description="xref1")
        return doc

    @staticmethod
    def load_linetypes(sdoc, tdoc, policy):
        loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
        loader.load_linetypes(["LType0", "LType1"])
        loader.execute()

    def test_conflict_policy_keep(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.linetypes.add("LType0", [0.0], description="preserve")
        self.load_linetypes(sdoc, tdoc, xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        # Linetypes "CONTINUOUS", "BYLAYER" and "BYBLOCK" should not be loaded:
        assert len(tdoc.linetypes) == 2 + 3

        ltype0 = tdoc.linetypes.get("LType0")
        assert ltype0.dxf.description == "preserve"
        assert tdoc.linetypes.has_entry("LType1")

    def test_xref_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.linetypes.add("LType0", [0.0], description="preserve")
        self.load_linetypes(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Linetypes "CONTINUOUS", "BYLAYER" and "BYBLOCK" should not be loaded:
        assert len(tdoc.linetypes) == 3 + 3

        ltype0 = tdoc.linetypes.get("LType0")
        assert ltype0.dxf.description == "preserve"
        assert tdoc.linetypes.get("xref$0$LType0").dxf.name == "xref$0$LType0"
        assert tdoc.linetypes.has_entry("xref$0$LType1") is True

    def test_numbered_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.linetypes.add("LType0", [0.0], description="preserve")
        self.load_linetypes(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Linetypes "CONTINUOUS", "BYLAYER" and "BYBLOCK" should not be loaded:
        assert len(tdoc.linetypes) == 3 + 3

        ltype0 = tdoc.linetypes.get("LType0")
        assert ltype0.dxf.description == "preserve"
        assert tdoc.linetypes.get("$0$LType0").dxf.name == "$0$LType0"
        assert tdoc.linetypes.has_entry("LType1") is True


class TestLoadTextStyles:
    """The implementation in the xref module should be the same as for layers, so these
    tests are as minimal as possible.
    """

    @pytest.fixture(scope="class")
    @classmethod
    def sdoc(cls) -> Drawing:
        doc = ezdxf.new()
        doc.filename = "xref.dxf"
        doc.styles.add("Style0", font="style0.ttf")
        doc.styles.add("Style1", font="style1.ttf")
        return doc

    @staticmethod
    def load_styles(sdoc, tdoc, policy):
        loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
        loader.load_text_styles(["Style0", "Style1", "Standard"])
        loader.execute()

    def test_conflict_policy_keep(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.styles.add("Style0", font="preserve.ttf")
        self.load_styles(sdoc, tdoc, xref.ConflictPolicy.KEEP)

        # style "STANDARD" should not be loaded:
        assert len(tdoc.styles) == 1 + 2

        style0 = tdoc.styles.get("Style0")
        assert style0.dxf.font == "preserve.ttf"
        assert tdoc.styles.has_entry("Style1")

    def test_xref_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.styles.add("Style0", font="preserve.ttf")
        self.load_styles(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Load 3 text styles from source doc
        assert len(tdoc.styles) == 2 + 3

        style0 = tdoc.styles.get("Style0")
        assert style0.dxf.font == "preserve.ttf"
        assert tdoc.styles.get("xref$0$Style0").dxf.name == "xref$0$Style0"
        assert tdoc.styles.has_entry("xref$0$Style1") is True

        # Text style "Standard" should be loaded and renamed
        assert tdoc.styles.get("xref$0$Standard").dxf.name == "xref$0$Standard"

    def test_numbered_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.styles.add("Style0", font="preserve.ttf")
        self.load_styles(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Load 3 text styles from source doc
        assert len(tdoc.styles) == 3 + 2

        style0 = tdoc.styles.get("Style0")
        assert style0.dxf.font == "preserve.ttf"
        assert tdoc.styles.get("$0$Style0").dxf.name == "$0$Style0"
        assert tdoc.styles.has_entry("Style1") is True

        # Text style "Standard" should be loaded and renamed
        assert tdoc.styles.get("$0$Standard").dxf.name == "$0$Standard"


class TestLoadDimStyles:
    """The implementation in the xref module should be the same as for layers, so these
    tests are as minimal as possible.
    """

    @pytest.fixture(scope="class")
    @classmethod
    def sdoc(cls) -> Drawing:
        doc = ezdxf.new()
        doc.filename = "xref.dxf"
        doc.dimstyles.add("Style0", dxfattribs={"dimpost": "xref"})
        doc.dimstyles.add("Style1", dxfattribs={"dimpost": "xref"})
        return doc

    @staticmethod
    def load_styles(sdoc, tdoc, policy):
        loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
        loader.load_dim_styles(["Style0", "Style1", "Standard"])
        loader.execute()

    def test_conflict_policy_keep(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.dimstyles.add("Style0", dxfattribs={"dimpost": "preserve"})
        self.load_styles(sdoc, tdoc, xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True
        assert len(tdoc.dimstyles) == 1 + 2

        style0 = tdoc.dimstyles.get("Style0")
        assert style0.dxf.dimpost == "preserve"
        assert tdoc.dimstyles.has_entry("Style1")

    def test_xref_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.dimstyles.add("Style0", dxfattribs={"dimpost": "preserve"})
        self.load_styles(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Load 3 dim styles from source doc
        assert len(tdoc.dimstyles) == 2 + 3

        style0 = tdoc.dimstyles.get("Style0")
        assert style0.dxf.dimpost == "preserve"
        assert tdoc.dimstyles.get("xref$0$Style0").dxf.name == "xref$0$Style0"
        assert tdoc.dimstyles.has_entry("xref$0$Style1") is True

        # Dim style "Standard" should be loaded and renamed
        assert tdoc.dimstyles.get("xref$0$Standard").dxf.name == "xref$0$Standard"

    def test_numbered_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.dimstyles.add("Style0", dxfattribs={"dimpost": "preserve"})
        self.load_styles(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # Load 3 dim styles from source doc
        assert len(tdoc.dimstyles) == 2 + 3

        style0 = tdoc.dimstyles.get("Style0")
        assert style0.dxf.dimpost == "preserve"
        assert tdoc.dimstyles.get("$0$Style0").dxf.name == "$0$Style0"
        assert tdoc.dimstyles.has_entry("Style1") is True

        # Dim style "Standard" should be loaded and renamed
        assert tdoc.dimstyles.get("$0$Standard").dxf.name == "$0$Standard"


class TestLoadMaterials:
    """Materials are stored in object collections which work differently than tables."""

    @pytest.fixture(scope="class")
    @classmethod
    def sdoc(cls) -> Drawing:
        doc = ezdxf.new()
        doc.filename = "xref.dxf"
        doc.materials.new("Mat0").dxf.description = "XrefMat0"
        doc.materials.new("Mat1").dxf.description = "XrefMat1"
        return doc

    @staticmethod
    def load_materials(sdoc, tdoc, policy):
        loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
        loader.load_materials(["mat0", "mat1"])
        loader.execute()

    def test_conflict_policy_keep(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.materials.new("Mat0").dxf.description = "preserve"
        self.load_materials(sdoc, tdoc, xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        # material "GLOBAL", "BYLAYER" and "BYBLOCK" should not be loaded:
        assert len(tdoc.materials) == 3 + 2

        mat0 = tdoc.materials.get("Mat0")
        assert mat0.dxf.description == "preserve"
        assert tdoc.materials.has_entry("Mat1") is True

    def test_xref_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.materials.new("Mat0").dxf.description = "preserve"
        self.load_materials(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # material "GLOBAL", "BYLAYER" and "BYBLOCK" should not be loaded:
        assert len(tdoc.materials) == 3 + 3

        mat0 = tdoc.materials.get("Mat0")
        assert mat0.dxf.description == "preserve"
        assert tdoc.materials.get("xref$0$Mat0").dxf.name == "xref$0$Mat0"
        assert tdoc.materials.has_entry("xref$0$Mat1") is True

    def test_numbered_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.materials.new("Mat0").dxf.description = "preserve"
        self.load_materials(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # material "GLOBAL", "BYLAYER" and "BYBLOCK" should not be loaded:
        assert len(tdoc.materials) == 3 + 3

        mat0 = tdoc.materials.get("Mat0")
        assert mat0.dxf.description == "preserve"
        assert tdoc.materials.get("$0$Mat0").dxf.name == "$0$Mat0"
        assert tdoc.materials.has_entry("Mat1") is True


class TestLoadMLineStyles:
    """MLineStyles are stored in object collections like Materials."""

    def test_rename_linetype_in_copied_style_only(self):
        sdoc = ezdxf.new()
        sdoc.linetypes.add("DASH", [0.75, 0.5, -0.25])
        style = sdoc.mline_styles.new("Wall")
        style.elements.append(0.5, linetype="DASH")
        tdoc = ezdxf.new()
        tdoc.linetypes.add("DASH", [0.0])

        loader = xref.Loader(sdoc, tdoc, conflict_policy=xref.ConflictPolicy.NUM_PREFIX)
        loader.load_mline_styles(["Wall"])
        loader.execute()

        assert style.elements[0].linetype == "DASH"
        assert tdoc.mline_styles.get("Wall").elements[0].linetype == "$0$DASH"

    @pytest.fixture(scope="class")
    @classmethod
    def sdoc(cls) -> Drawing:
        doc = ezdxf.new()
        doc.filename = "xref.dxf"
        mline_style0 = doc.mline_styles.new("Style0")
        mline_style0.dxf.description = "XrefStyle0"
        mline_style0.elements.append(1)  # type: ignore

        mline_style1 = doc.mline_styles.new("Style1")
        mline_style1.dxf.description = "XrefStyle1"
        mline_style1.elements.append(1)  # type: ignore
        return doc

    @staticmethod
    def load_mline_styles(sdoc, tdoc, policy):
        loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
        loader.load_mline_styles(["style0", "style1"])
        loader.execute()

    def test_conflict_policy_keep(self, sdoc):
        tdoc = ezdxf.new()
        mline_style0 = tdoc.mline_styles.new("Style0")
        mline_style0.dxf.description = "preserve"
        mline_style0.elements.append(1)  # type: ignore

        self.load_mline_styles(sdoc, tdoc, xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        # style "Standard" should not be loaded:
        assert len(tdoc.mline_styles) == 1 + 2

        style0 = tdoc.mline_styles.get("Style0")
        assert style0.dxf.description == "preserve"
        assert tdoc.mline_styles.has_entry("Style1") is True

    def test_xref_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        mline_style0 = tdoc.mline_styles.new("Style0")
        mline_style0.dxf.description = "preserve"
        mline_style0.elements.append(1)  # type: ignore

        self.load_mline_styles(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # style "Standard" should not be loaded:
        assert len(tdoc.mline_styles) == 1 + 3

        style0 = tdoc.mline_styles.get("Style0")
        assert style0.dxf.description == "preserve"
        assert tdoc.mline_styles.get("xref$0$Style0").dxf.name == "xref$0$Style0"
        assert tdoc.mline_styles.has_entry("xref$0$Style1") is True

    def test_numbered_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        mline_style0 = tdoc.mline_styles.new("Style0")
        mline_style0.dxf.description = "preserve"
        mline_style0.elements.append(1)  # type: ignore

        self.load_mline_styles(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # style "Standard" should not be loaded:
        assert len(tdoc.mline_styles) == 1 + 3

        style0 = tdoc.mline_styles.get("Style0")
        assert style0.dxf.description == "preserve"
        assert tdoc.mline_styles.get("$0$Style0").dxf.name == "$0$Style0"
        assert tdoc.mline_styles.has_entry("Style1") is True


class TestLoadMLeaderStyles:
    """MLeaderStyles are stored in object collections like Materials."""

    @pytest.fixture(scope="class")
    @classmethod
    def sdoc(cls) -> Drawing:
        doc = ezdxf.new()
        doc.filename = "xref.dxf"
        doc.mleader_styles.new("Style0").dxf.default_text_content = "XrefStyle0"
        doc.mleader_styles.new("Style1").dxf.default_text_content = "XrefStyle1"
        return doc

    @staticmethod
    def load_mleader_styles(sdoc, tdoc, policy):
        loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
        loader.load_mleader_styles(["style0", "style1"])
        loader.execute()

    def test_conflict_policy_keep(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.mleader_styles.new("Style0").dxf.default_text_content = "preserve"
        self.load_mleader_styles(sdoc, tdoc, xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        # style "Standard" should not be loaded:
        assert len(tdoc.mleader_styles) == 1 + 2

        style0 = tdoc.mleader_styles.get("Style0")
        assert style0.dxf.default_text_content == "preserve"
        assert tdoc.mleader_styles.has_entry("Style1") is True

    def test_xref_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.mleader_styles.new("Style0").dxf.default_text_content = "preserve"
        self.load_mleader_styles(sdoc, tdoc, xref.ConflictPolicy.XREF_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # style "Standard" should not be loaded:
        assert len(tdoc.mleader_styles) == 1 + 3

        style0 = tdoc.mleader_styles.get("Style0")
        assert style0.dxf.default_text_content == "preserve"
        assert tdoc.mleader_styles.get("xref$0$Style0").dxf.name == "xref$0$Style0"
        assert tdoc.mleader_styles.has_entry("xref$0$Style1") is True

    def test_numbered_rename_policy(self, sdoc):
        tdoc = ezdxf.new()
        tdoc.mleader_styles.new("Style0").dxf.default_text_content = "preserve"
        self.load_mleader_styles(sdoc, tdoc, xref.ConflictPolicy.NUM_PREFIX)
        assert document_has_no_errors(tdoc) is True

        # style "Standard" should not be loaded:
        assert len(tdoc.mleader_styles) == 1 + 3

        style0 = tdoc.mleader_styles.get("Style0")
        assert style0.dxf.default_text_content == "preserve"
        assert tdoc.mleader_styles.get("$0$Style0").dxf.name == "$0$Style0"
        assert tdoc.mleader_styles.has_entry("Style1") is True


class TestLoadTextWithExistingTextstyle:
    def make_doc(self, font: str) -> Drawing:
        doc = ezdxf.new()
        doc.styles.add("Style0", font=font)
        msp = doc.modelspace()
        msp.add_text("MyText", dxfattribs={"style": "Style0"})
        return doc

    def test_keep_policy(self):
        sdoc = self.make_doc("arial.ttf")
        tdoc = self.make_doc("times.ttf")

        xref.load_modelspace(sdoc, tdoc, conflict_policy=xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        assert len(tdoc.styles) == 2
        assert tdoc.styles.get("Style0").dxf.font == "times.ttf"

        existing_text, loaded_text = tdoc.modelspace()
        assert existing_text.dxf.style == "Style0"
        assert loaded_text.dxf.style == "Style0"

    def test_xref_policy(self):
        sdoc = self.make_doc("arial.ttf")
        sdoc.filename = "xref.dxf"
        tdoc = self.make_doc("times.ttf")

        xref.load_modelspace(
            sdoc, tdoc, conflict_policy=xref.ConflictPolicy.XREF_PREFIX
        )
        assert document_has_no_errors(tdoc) is True

        assert len(tdoc.styles) == 3  # includes "Standard" style
        assert tdoc.styles.get("Style0").dxf.font == "times.ttf"
        assert tdoc.styles.get("xref$0$Style0").dxf.font == "arial.ttf"

        existing_text, loaded_text = tdoc.modelspace()
        assert existing_text.dxf.style == "Style0", "expected style for tdoc"
        assert loaded_text.dxf.style == "xref$0$Style0", "expected mapped style name"


class TestLoadLineWithExistingLinetype:
    def make_doc(self, desc: str) -> Drawing:
        doc = ezdxf.new()
        doc.linetypes.add("LType0", [0.0], description=desc)
        msp = doc.modelspace()
        msp.add_line((0, 0), (1, 0), dxfattribs={"linetype": "LType0"})
        return doc

    def test_keep_policy(self):
        sdoc = self.make_doc("source")
        tdoc = self.make_doc("keep")

        xref.load_modelspace(sdoc, tdoc, conflict_policy=xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        assert len(tdoc.linetypes) == 4  # incl. CONTINUOUS, BYLAYER, BYBLOCK
        assert tdoc.linetypes.get("LType0").dxf.description == "keep"

        existing_line, loaded_line = tdoc.modelspace()
        assert existing_line.dxf.linetype == "LType0"
        assert loaded_line.dxf.linetype == "LType0"

    def test_xref_policy(self):
        sdoc = self.make_doc("source")
        sdoc.filename = "xref.dxf"
        tdoc = self.make_doc("keep")

        xref.load_modelspace(
            sdoc, tdoc, conflict_policy=xref.ConflictPolicy.XREF_PREFIX
        )
        assert document_has_no_errors(tdoc) is True

        assert len(tdoc.linetypes) == 5  # incl. CONTINUOUS, BYLAYER, BYBLOCK
        assert tdoc.linetypes.get("LType0").dxf.description == "keep"
        assert tdoc.linetypes.get("xref$0$LType0").dxf.description == "source"

        existing_line, loaded_line = tdoc.modelspace()
        assert existing_line.dxf.linetype == "LType0", "expected style for tdoc"
        assert (
            loaded_line.dxf.linetype == "xref$0$LType0"
        ), "expected mapped linetype name"


class TestLoadLineWithExistingComplexLinetype:
    def make_doc(self) -> Drawing:
        doc = ezdxf.new()
        doc.styles.add_shx("ltypeshp.shx")
        doc.linetypes.add(  # see also: complex_line_type_example.py
            "SQUARE",
            pattern="A,.25,-.1,[132,ltypeshp.shx,x=-.1,s=.1],-.1,1",
            description="Square -[]-----[]-----[]-----[]----[]----",
            length=1.45,
        )
        msp = doc.modelspace()
        msp.add_line((0, 0), (1, 0), dxfattribs={"linetype": "SQUARE"})
        return doc

    def test_xref_policy(self):
        """Shape files do not get renamed at loading process.

        The style handle of the loaded linetype 'xref$0$SQUARE' should be replaced by
        the handle of the existing shape file 'ltypeshp.shx' in tdoc.
        """
        sdoc = self.make_doc()
        sdoc.filename = "xref.dxf"

        tdoc = self.make_doc()
        existing_shape_file = tdoc.styles.find_shx("ltypeshp.shx")
        xref.load_modelspace(
            sdoc, tdoc, conflict_policy=xref.ConflictPolicy.XREF_PREFIX
        )
        assert document_has_no_errors(tdoc) is True

        shape_file = tdoc.styles.find_shx("ltypeshp.shx")
        assert shape_file is existing_shape_file
        loaded_ltype = tdoc.linetypes.get("xref$0$SQUARE")
        assert (
            loaded_ltype.pattern_tags.get_style_handle() == shape_file.dxf.handle
        ), "expected handle is mapped to existing shape file"


class TestLoadEntityWithExistingMaterial:
    def make_doc(self, desc: str) -> Drawing:
        doc = ezdxf.new()
        mat0 = doc.materials.new("Mat0")
        mat0.dxf.description = desc
        msp = doc.modelspace()
        msp.add_line((0, 0), (1, 0), dxfattribs={"material_handle": mat0.dxf.handle})
        return doc

    def test_keep_policy(self):
        """The material_handle of the loaded entity should be the handle of the existing
        material "Mat0" in tdoc
        """
        sdoc = self.make_doc("source")
        tdoc = self.make_doc("keep")

        xref.load_modelspace(sdoc, tdoc, conflict_policy=xref.ConflictPolicy.KEEP)
        assert document_has_no_errors(tdoc) is True

        assert len(tdoc.materials) == 4  # incl. GLOBAL, BYLAYER, BYBLOCK
        mat0 = tdoc.materials.get("Mat0")
        assert mat0.dxf.description == "keep"
        existing_line, loaded_line = tdoc.modelspace()
        assert existing_line.dxf.material_handle == mat0.dxf.handle
        assert loaded_line.dxf.material_handle == mat0.dxf.handle

    def test_xref_policy(self):
        """The material_handle of the loaded entity should be the handle of the loaded
        material "xref$0$Mat0".
        """
        sdoc = self.make_doc("source")
        sdoc.filename = "xref.dxf"
        tdoc = self.make_doc("keep")

        xref.load_modelspace(
            sdoc, tdoc, conflict_policy=xref.ConflictPolicy.XREF_PREFIX
        )
        assert document_has_no_errors(tdoc) is True
        assert len(tdoc.materials) == 5  # incl. GLOBAL, BYLAYER, BYBLOCK

        existing_mat0 = tdoc.materials.get("Mat0")
        loaded_mat0 = tdoc.materials.get("xref$0$Mat0")
        assert loaded_mat0.dxf.name == "xref$0$Mat0"
        assert loaded_mat0.dxf.description == "source"

        existing_line, loaded_line = tdoc.modelspace()
        assert existing_line.dxf.material_handle == existing_mat0.dxf.handle
        assert loaded_line.dxf.material_handle == loaded_mat0.dxf.handle


CASE_INSENSITIVE_NAMES = ["Resource", "resource", "rEsOuRcE"]
CONFLICT_POLICIES = list(xref.ConflictPolicy)


def write_and_read(doc: Drawing) -> Drawing:
    """Write `doc` to a text stream and read the document back."""
    stream = StringIO()
    doc.write(stream)
    return ezdxf.read(StringIO(stream.getvalue()))


def load_modelspace_as_xref(
    sdoc: Drawing, tdoc: Drawing, policy: xref.ConflictPolicy
) -> Drawing:
    """Load the modelspace of `sdoc` into `tdoc` and return the reloaded target.

    The target document is written to a text stream and read back, to verify the
    names stored in the DXF file and not only the in memory state.
    """
    loader = xref.Loader(sdoc, tdoc, conflict_policy=policy)
    loader.load_modelspace()
    loader.execute(xref_prefix="xref")
    return write_and_read(tdoc)


def loaded_resource_name(
    canonical_name: str, reference_name: str, policy: xref.ConflictPolicy
) -> str:
    """Returns the resource name the loaded entity should reference.

    The KEEP policy keeps the existing target resource and thus the name used in
    the source document, the other policies rename the loaded resource.
    """
    prefix = {
        xref.ConflictPolicy.NUM_PREFIX: "$0$",
        xref.ConflictPolicy.XREF_PREFIX: "xref$0$",
    }.get(policy)
    return reference_name if prefix is None else prefix + canonical_name


def first_msp_entity(doc: Drawing) -> DXFGraphic:
    return doc.modelspace()[0]


@pytest.mark.parametrize("reference_name", CASE_INSENSITIVE_NAMES)
@pytest.mark.parametrize("policy", CONFLICT_POLICIES)
def test_loaded_layer_resource_names_are_case_insensitive(reference_name, policy):
    """The loaded entity references the layer by a case variant of its name."""
    sdoc = ezdxf.new("R2018")
    sdoc.layers.add("Resource", color=colors.RED)
    sdoc.modelspace().add_line((0, 0), (2, 0), dxfattribs={"layer": reference_name})
    sdoc = write_and_read(sdoc)
    assert first_msp_entity(sdoc).dxf.layer == reference_name
    assert sdoc.layers.get("Resource").dxf.color == colors.RED

    tdoc = ezdxf.new("R2018")
    tdoc.layers.add("RESOURCE", color=colors.CYAN)
    restored = load_modelspace_as_xref(sdoc, tdoc, policy)

    keep = policy is xref.ConflictPolicy.KEEP
    name = loaded_resource_name("Resource", reference_name, policy)
    assert first_msp_entity(restored).dxf.layer == name
    assert restored.layers.get(name).dxf.color == (colors.CYAN if keep else colors.RED)
    assert restored.layers.get("RESOURCE").dxf.color == colors.CYAN

    # the source document is not modified:
    assert first_msp_entity(sdoc).dxf.layer == reference_name
    assert sdoc.layers.get("Resource").dxf.color == colors.RED


@pytest.mark.parametrize("reference_name", CASE_INSENSITIVE_NAMES)
@pytest.mark.parametrize("policy", CONFLICT_POLICIES)
def test_loaded_linetype_resource_names_are_case_insensitive(reference_name, policy):
    """The loaded entity references the linetype by a case variant of its name."""
    sdoc = ezdxf.new("R2018")
    sdoc.linetypes.add("Resource", [0.4, 0.2, -0.2], description="source")
    sdoc.modelspace().add_line((0, 0), (2, 0), dxfattribs={"linetype": reference_name})
    sdoc = write_and_read(sdoc)
    assert first_msp_entity(sdoc).dxf.linetype == reference_name
    assert sdoc.linetypes.get("Resource").dxf.description == "source"

    tdoc = ezdxf.new("R2018")
    tdoc.linetypes.add("RESOURCE", [0.0], description="target")
    restored = load_modelspace_as_xref(sdoc, tdoc, policy)

    keep = policy is xref.ConflictPolicy.KEEP
    name = loaded_resource_name("Resource", reference_name, policy)
    assert first_msp_entity(restored).dxf.linetype == name
    assert restored.linetypes.get(name).dxf.description == (
        "target" if keep else "source"
    )
    assert restored.linetypes.get("RESOURCE").dxf.description == "target"

    # the source document is not modified:
    assert first_msp_entity(sdoc).dxf.linetype == reference_name
    assert sdoc.linetypes.get("Resource").dxf.description == "source"


@pytest.mark.parametrize("reference_name", CASE_INSENSITIVE_NAMES)
@pytest.mark.parametrize("policy", CONFLICT_POLICIES)
def test_loaded_style_resource_names_are_case_insensitive(reference_name, policy):
    """The loaded entity references the text style by a case variant of its name."""
    sdoc = ezdxf.new("R2018")
    sdoc.styles.add("Resource", font="source.shx")
    sdoc.modelspace().add_text("test", dxfattribs={"style": reference_name})
    sdoc = write_and_read(sdoc)
    assert first_msp_entity(sdoc).dxf.style == reference_name
    assert sdoc.styles.get("Resource").dxf.font == "source.shx"

    tdoc = ezdxf.new("R2018")
    tdoc.styles.add("RESOURCE", font="target.shx")
    restored = load_modelspace_as_xref(sdoc, tdoc, policy)

    keep = policy is xref.ConflictPolicy.KEEP
    name = loaded_resource_name("Resource", reference_name, policy)
    assert first_msp_entity(restored).dxf.style == name
    assert restored.styles.get(name).dxf.font == (
        "target.shx" if keep else "source.shx"
    )
    assert restored.styles.get("RESOURCE").dxf.font == "target.shx"

    # the source document is not modified:
    assert first_msp_entity(sdoc).dxf.style == reference_name
    assert sdoc.styles.get("Resource").dxf.font == "source.shx"


@pytest.mark.parametrize("reference_name", CASE_INSENSITIVE_NAMES)
@pytest.mark.parametrize("policy", CONFLICT_POLICIES)
def test_loaded_dimstyle_resource_names_are_case_insensitive(reference_name, policy):
    """The loaded entity references the dimension style by a case variant of its name."""
    sdoc = ezdxf.new("R2018")
    sdoc.dimstyles.add("Resource", dxfattribs={"dimpost": "source"})
    dimension = (
        sdoc.modelspace()
        .add_linear_dim(base=(0, 1), p1=(0, 0), p2=(2, 0), dimstyle=reference_name)
        .dimension
    )
    geometry = sdoc.blocks.new("DimensionGeometry")
    geometry.add_line((0, 0), (2, 0))
    dimension.dxf.geometry = geometry.name
    dimension.dxf.text_midpoint = (1, 1, 0)
    sdoc = write_and_read(sdoc)
    assert first_msp_entity(sdoc).dxf.dimstyle == reference_name
    assert sdoc.dimstyles.get("Resource").dxf.dimpost == "source"

    tdoc = ezdxf.new("R2018")
    tdoc.dimstyles.add("RESOURCE", dxfattribs={"dimpost": "target"})
    restored = load_modelspace_as_xref(sdoc, tdoc, policy)

    keep = policy is xref.ConflictPolicy.KEEP
    name = loaded_resource_name("Resource", reference_name, policy)
    assert first_msp_entity(restored).dxf.dimstyle == name
    assert restored.dimstyles.get(name).dxf.dimpost == ("target" if keep else "source")
    assert restored.dimstyles.get("RESOURCE").dxf.dimpost == "target"

    # the source document is not modified:
    assert first_msp_entity(sdoc).dxf.dimstyle == reference_name
    assert sdoc.dimstyles.get("Resource").dxf.dimpost == "source"


def end_x_of_first_line(block: BlockLayout) -> float:
    return block.query("LINE").first.dxf.end.x


@pytest.mark.parametrize("reference_name", CASE_INSENSITIVE_NAMES)
@pytest.mark.parametrize("policy", CONFLICT_POLICIES)
def test_loaded_block_resource_names_are_case_insensitive(reference_name, policy):
    """The loaded entity references the block by a case variant of its name."""
    sdoc = ezdxf.new("R2018")
    sdoc.blocks.new("Resource").add_line((0, 0), (2, 0))
    sdoc.modelspace().add_blockref(reference_name, (0, 0))
    sdoc = write_and_read(sdoc)
    assert first_msp_entity(sdoc).dxf.name == reference_name
    assert end_x_of_first_line(sdoc.blocks["Resource"]) == 2

    tdoc = ezdxf.new("R2018")
    tdoc.blocks.new("RESOURCE").add_line((0, 0), (9, 0))
    restored = load_modelspace_as_xref(sdoc, tdoc, policy)

    keep = policy is xref.ConflictPolicy.KEEP
    name = loaded_resource_name("Resource", reference_name, policy)
    assert first_msp_entity(restored).dxf.name == name
    assert end_x_of_first_line(restored.blocks[name]) == (9 if keep else 2)
    assert end_x_of_first_line(restored.blocks["RESOURCE"]) == 9

    # the source document is not modified:
    assert first_msp_entity(sdoc).dxf.name == reference_name
    assert end_x_of_first_line(sdoc.blocks["Resource"]) == 2


if __name__ == "__main__":
    pytest.main([__file__])
