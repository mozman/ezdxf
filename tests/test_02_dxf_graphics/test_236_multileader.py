# Copyright (c) 2018-2022 Manfred Moitzi
# License: MIT License
from ezdxf.lldxf.types import is_null_handle
from io import StringIO
from math import pi, radians

import pytest

import ezdxf
from ezdxf.audit import Auditor
from ezdxf.layouts import VirtualLayout
from ezdxf import colors
from ezdxf.entities import DXFTagStorage, factory
from ezdxf.entities.xdict import ExtensionDict
from ezdxf.lldxf import const
from ezdxf.lldxf.tags import Tags
from ezdxf.lldxf.extendedtags import ExtendedTags
from ezdxf.lldxf.types import DXFTag, tuples_to_tags
from ezdxf.math import Matrix44, Z_AXIS, Vec2, Vec3, WCSTransform, X_AXIS

from ezdxf.entities.mleader import (
    LeaderLine,
    LeaderData,
    compile_context_tags,
    MLeaderContext,
    MultiLeader,
    BlockData,
    MTextData,
)
from ezdxf.lldxf.tagwriter import TagCollector, basic_tags_from_text


@pytest.fixture
def msp():
    return VirtualLayout()


def test_new_multileader(msp):
    """Tests for building a new MULTILEADER in test suite 713."""
    mleader = msp.new_entity("MULTILEADER", {})
    assert mleader.dxftype() == "MULTILEADER"
    assert is_null_handle(mleader.dxf.style_handle)


def test_synonym_mleader(msp):
    mleader = msp.new_entity("MLEADER", {})
    assert mleader.dxftype() == "MLEADER"
    assert is_null_handle(mleader.dxf.style_handle)


class TestMLeaderStyle:
    @pytest.fixture
    def doc(self):
        return ezdxf.new("R2007")

    @pytest.fixture
    def new_style(self, doc):
        return doc.mleader_styles.new("TEST1")

    def test_standard_mleader_style(self, doc):
        """The MLEADERSTYLE entity is more a template, most attributes are stored
        in the MULTILEADER entity itself.

        """
        mleader_style = doc.mleader_styles.get("Standard")
        assert mleader_style.dxftype() == "MLEADERSTYLE"
        assert mleader_style.dxf.content_type == 2
        textstyle_handle = mleader_style.dxf.text_style_handle
        standard = doc.entitydb.get(textstyle_handle)
        assert standard.dxf.name == "Standard"
        assert is_null_handle(
            mleader_style.dxf.leader_linetype_handle
        ), "default linetype handle is not set (BYLAYER)"
        assert is_null_handle(
            mleader_style.dxf.arrow_head_handle
        ), "default arrow handle is not set (closed filled)"
        assert is_null_handle(
            mleader_style.dxf.block_record_handle
        ), "BLOCK_RECORD handle is not set"

    def test_audit_fixes_invalid_text_style_handle(self, doc, new_style):
        new_style.dxf.text_style_handle = "ABBA"
        auditor = Auditor(doc)
        new_style.audit(auditor)
        assert len(auditor.fixes) == 1
        text_style = doc.entitydb.get(new_style.dxf.text_style_handle)
        assert text_style.dxf.name == "Standard"

    def test_audit_fixes_invalid_arrow_head_handle(self, doc, new_style):
        new_style.dxf.arrow_head_handle = "ABBA"
        auditor = Auditor(doc)
        new_style.audit(auditor)
        assert len(auditor.fixes) == 1
        assert is_null_handle(new_style.dxf.arrow_head_handle), "reset to None"

    def test_audit_fixes_invalid_block_record_handle(self, doc, new_style):
        new_style.dxf.block_record_handle = "ABBA"
        auditor = Auditor(doc)
        new_style.audit(auditor)
        assert len(auditor.fixes) == 1
        assert is_null_handle(new_style.dxf.block_record_handle), "reset to None"


def matrix(scale=1.0, rotate=0, tx=0, ty=0, tz=0) -> Matrix44:
    return (
        Matrix44.scale(scale)
        @ Matrix44.z_rotate(radians(rotate))
        @ Matrix44.translate(tx, ty, tz)
    )


class TestLeaderLine:
    @pytest.fixture
    def tags(self):
        return Tags.from_text(LEADER_LINE_1)

    def test_parse(self, tags):
        line = LeaderLine.load(tags)
        assert len(line.vertices) == 1
        assert len(line.breaks) == 3
        assert line.index == 0
        assert line.color == colors.BY_BLOCK_RAW_VALUE

    def test_export_dxf(self, tags):
        expected = basic_tags_from_text(LEADER_LINE_1)
        line = LeaderLine.load(tags)
        collector = TagCollector()
        line.export_dxf(collector)
        assert collector.tags == expected

    def test_transform(self):
        point = Vec3(2, 3, 0)
        marker_value = 777
        m = matrix(rotate=30, tx=7, ty=9)
        point_transformed = m.transform(point)

        line = LeaderLine()
        line.vertices.append(point)
        line.breaks.append(point)
        line.index = marker_value
        line.color = marker_value
        line.transform(WCSTransform(m))

        assert line.vertices[0].isclose(point_transformed)
        assert line.breaks[0].isclose(point_transformed)
        assert line.index == marker_value
        assert line.color == marker_value


LEADER_LINE_1 = """304
LEADER_LINE{
 10
181.0
 20
176.0
 30
0.0
 90
0
 11
204.0
 21
159.0
 31
0.0
 12
206.0
 22
158.0
 32
0.0
 91
0
 92
-1056964608
305
}
"""


class TestLeader:
    @pytest.fixture
    def tags(self):
        return Tags.from_text(LEADER_1)

    def test_parse(self, tags):
        ctx = compile_context_tags(tags, 303)
        leader = LeaderData.load(ctx)
        assert len(leader.lines) == 1
        assert leader.has_last_leader_line == 1
        assert leader.has_dogleg_vector == 1
        assert leader.last_leader_point == (213.9, 199.1, 0)
        assert leader.dogleg_vector == (1, 0, 0)
        assert len(leader.breaks) == 2
        assert leader.dogleg_length == 8.0
        assert leader.index == 0

    def test_export_dxf(self, tags):
        expected = basic_tags_from_text(LEADER_1)
        ctx = compile_context_tags(tags, 303)
        leader = LeaderData.load(ctx)
        collector = TagCollector()
        leader.export_dxf(collector)
        assert collector.tags == expected

    def test_transform(self):
        point = Vec3(2, 3, 0)
        marker_value = 777
        dogleg_length = 1.0
        m = matrix(rotate=30, tx=7, ty=9)
        point_transformed = m.transform(point)
        direction_transformed = m.transform_direction(point)

        leader = LeaderData()
        leader.last_leader_point = point
        leader.dogleg_vector = point
        leader.dogleg_length = dogleg_length
        leader.breaks.append(point)
        leader.has_last_leader_line = marker_value
        leader.has_dogleg_vector = marker_value

        leader.transform(WCSTransform(m))
        assert leader.last_leader_point.isclose(point_transformed)
        assert leader.dogleg_vector.isclose(direction_transformed.normalize())
        assert leader.dogleg_length == pytest.approx(dogleg_length)
        assert leader.breaks[0].isclose(point_transformed)
        assert leader.has_last_leader_line == marker_value
        assert leader.has_dogleg_vector == marker_value

    def test_scaling(self):
        dogleg_length = 2.0
        scale = 3.0
        m = matrix(scale=scale, rotate=30, tx=7, ty=9)
        leader = LeaderData()
        leader.dogleg_length = dogleg_length
        leader.transform(WCSTransform(m))
        assert leader.dogleg_length == pytest.approx(dogleg_length * scale)


LEADER_1 = """302
LEADER{
290
1
291
1
10
213.9
20
199.1
30
0.0
11
1.0
21
0.0
31
0.0
12
215.2
22
199.1
32
0.0
13
219.0
23
199.1
33
0.0
90
0
40
8.0
304
LEADER_LINE{
10
195.8
20
176.1
30
0.0
91
0
92
-1056964608
305
}
271
0
303
}
"""


class MLeaderTesting:
    @pytest.fixture
    def tags(self, text):
        tags = Tags.from_text(text)
        return MultiLeader.extract_context_data(tags)

    @pytest.fixture
    def ctx(self, tags):
        return MLeaderContext.load(compile_context_tags(tags, 301))

    @pytest.fixture
    def mleader(self, text):
        return MultiLeader.load(ExtendedTags.from_text(text))

    def test_context_attribs_definition(self, ctx):
        for name in ctx.ATTRIBS.values():
            assert hasattr(ctx, name) is True

    def test_mleader_export_dxf(self, text, mleader):
        expected = basic_tags_from_text(text)
        collector = TagCollector(dxfversion=const.DXF2010)
        mleader.export_dxf(collector)
        assert collector.tags == expected


class TestAnnotativeMText:
    @pytest.fixture
    def annotative_mleader(self):
        doc = ezdxf.new("R2010")
        builder = doc.modelspace().add_multileader_mtext()
        builder.set_content("TEST")
        builder.build(insert=Vec2())
        mleader = builder.multileader
        mleader.dxf.is_annotative = 1
        return mleader

    @pytest.fixture
    def scales(self, annotative_mleader):
        xdict = annotative_mleader.new_extension_dict()
        # AutoCAD uses soft ownership for both dictionaries in issue #840.
        manager = xdict.add_dictionary("AcDbContextDataManager", hard_owned=False)
        return manager.add_new_dict("ACDB_ANNOTATIONSCALES")

    @pytest.fixture
    def add_scale_context(self, scales):
        def add(
            name,
            mtext_tags=((290, 1), (304, "TEST")),
            dxftype="ACDB_MLEADEROBJECTCONTEXTDATA_CLASS",
            subclass="AcDbAnnotScaleObjectContextData",
        ):
            tags = [
                (0, dxftype),
                (330, scales.dxf.handle),
                (100, "AcDbObjectContextData"),
                (290, 1),
                (100, subclass),
                (340, "B7"),
                *mtext_tags,
                (302, "LEADER{"),
                (290, 1),
                (304, "LEADER_LINE{"),
                (305, "}"),
                (303, "}"),
            ]
            doc = scales.doc
            context = DXFTagStorage.load(ExtendedTags(tuples_to_tags(tags)), doc)
            factory.bind(context, doc)
            doc.objects.add_object(context)
            scales[name] = context
            return context

        return add

    def test_set_mtext_content_updates_annotation_scale(
        self, annotative_mleader, add_scale_context
    ):
        context = add_scale_context("*A1")
        tags = context.xtags.get_subclass("AcDbAnnotScaleObjectContextData")
        expected = tags.clone()
        expected.update(DXFTag(304, "@@@"))
        annotative_mleader.proxy_graphic = b"proxy"

        annotative_mleader.set_mtext_content("@@@")

        assert annotative_mleader.get_mtext_content() == "@@@"
        assert tags == expected
        assert annotative_mleader.dxf.is_annotative == 1
        assert annotative_mleader.proxy_graphic == b"proxy"

    @pytest.mark.parametrize("bind_copy", [False, True])
    def test_editing_copy_preserves_original_scale_text(
        self, annotative_mleader, add_scale_context, bind_copy
    ):
        context = add_scale_context("*A1")
        copy = annotative_mleader.copy()
        if bind_copy:
            annotative_mleader.doc.modelspace().add_entity(copy)

        copy.set_mtext_content("COPY")

        assert copy.get_mtext_content() == "COPY"
        assert annotative_mleader.get_mtext_content() == "TEST"
        tags = context.xtags.get_subclass("AcDbAnnotScaleObjectContextData")
        assert tags.get_first_value(304) == "TEST"

    def test_multiline_mtext_persists_in_all_annotation_scales(
        self, annotative_mleader, add_scale_context
    ):
        def reload(mleader):
            stream = StringIO()
            mleader.doc.write(stream)
            stream.seek(0)
            return ezdxf.read(stream).modelspace().query("MULTILEADER").first

        first = add_scale_context("*A1")
        second = add_scale_context("*A2", ((290, 1), (42, 0.0), (304, "TEST")))
        mleader = reload(annotative_mleader)
        mleader.set_mtext_content("first\nsecond")

        mleader = reload(mleader)

        assert mleader.get_mtext_content() == r"first\Psecond"
        assert mleader.dxf.is_annotative == 1
        manager = mleader.get_extension_dict()["AcDbContextDataManager"]
        scales = manager["ACDB_ANNOTATIONSCALES"]
        for name, original in [("*A1", first), ("*A2", second)]:
            context = scales[name]
            assert context.dxf.handle == original.dxf.handle
            tags = context.xtags.get_subclass("AcDbAnnotScaleObjectContextData")
            assert tags.find_all(304) == [
                (304, r"first\Psecond"),
                (304, "LEADER_LINE{"),
            ]

    def test_set_mtext_content_non_annotative(
        self, annotative_mleader, add_scale_context
    ):
        context = add_scale_context("*A1")
        tags = context.xtags.get_subclass("AcDbAnnotScaleObjectContextData")
        annotative_mleader.dxf.is_annotative = 0

        annotative_mleader.set_mtext_content("@@@")

        assert annotative_mleader.get_mtext_content() == "@@@"
        assert tags.get_first_value(304) == "TEST"

    def test_set_mtext_content_with_block(self, annotative_mleader, add_scale_context):
        context = add_scale_context("*A1")
        tags = context.xtags.get_subclass("AcDbAnnotScaleObjectContextData")
        block = BlockData()
        annotative_mleader.context.block = block
        annotative_mleader.context.mtext = None
        annotative_mleader.dxf.content_type = 1

        annotative_mleader.set_mtext_content("@@@")

        assert annotative_mleader.context.block is block
        assert not annotative_mleader.has_mtext_content
        assert tags.get_first_value(304) == "TEST"

    @pytest.mark.parametrize("extension_dict", [None, ExtensionDict("FFFF")])
    def test_set_mtext_content_without_loaded_extension_dict(
        self, annotative_mleader, extension_dict
    ):
        annotative_mleader.extension_dict = extension_dict

        annotative_mleader.set_mtext_content("@@@")

        assert annotative_mleader.get_mtext_content() == "@@@"
        assert annotative_mleader.extension_dict is extension_dict

    def test_set_mtext_content_skips_invalid_annotation_scales(
        self, annotative_mleader, scales, add_scale_context
    ):
        scales["*A1"] = "FFFF"
        contexts = [
            add_scale_context("*A2", dxftype="UNKNOWN_CONTEXT"),
            add_scale_context("*A3", subclass="AcDbObjectContextData"),
            add_scale_context("*A4", ((290, 1),)),
            add_scale_context("*A5", ((290, 1), (304, "LEADER_LINE{"))),
            add_scale_context("*A6", ((290, 0), (304, "TEST"))),
            add_scale_context("*A7", ((290, 1), (296, 1), (304, "TEST"))),
            add_scale_context("*A8", ()),
        ]
        foreign = add_scale_context("*A9")
        foreign.dxf.owner = "FFFF"
        contexts.append(foreign)
        add_scale_context("*A10").destroy()
        valid = add_scale_context("*A11")

        def snapshot():
            return [
                [list(subclass) for subclass in context.xtags.subclasses]
                for context in contexts
            ]

        original_tags = snapshot()

        annotative_mleader.set_mtext_content("@@@")

        assert annotative_mleader.get_mtext_content() == "@@@"
        assert snapshot() == original_tags
        assert scales["*A1"] == "FFFF"
        tags = valid.xtags.get_subclass("AcDbAnnotScaleObjectContextData")
        assert tags.get_first_value(304) == "@@@"


class TestMTextContext(MLeaderTesting):
    @pytest.fixture
    def text(self):
        return MTEXT_MLEADER_R2010

    def test_mtext_data_attribs_definition(self, ctx):
        mtext = ctx.mtext
        for name in mtext.ATTRIBS.values():
            assert hasattr(mtext, name) is True

    def test_load_mtext_context(self, ctx):
        # Leader() class is tested in TestLeader():
        assert len(ctx.leaders) == 2
        assert ctx.scale == 1
        assert ctx.base_point == (187.4, 185, 0)
        assert ctx.char_height == 5
        assert ctx.arrow_head_size == 3
        assert ctx.landing_gap_size == 2.5
        assert ctx.left_attachment == 1
        assert ctx.right_attachment == 1
        assert ctx.attachment_type == 0
        assert ctx.mtext is not None  # see test_mtext_data()
        assert ctx.block is None
        assert ctx.plane_origin == (1, 2, 3)
        assert ctx.plane_x_axis == (0, 1, 0)
        assert ctx.plane_y_axis == (1, 0, 0)
        assert ctx.plane_normal_reversed == 1
        assert ctx.top_attachment == 8
        assert ctx.bottom_attachment == 8
        assert ctx.plane_z_axis.isclose(Z_AXIS)

    def test_mtext_data(self, ctx):
        mtext = ctx.mtext
        assert mtext.default_content == "MTEXT-DATA-CONTENT"
        assert mtext.extrusion == (1, 0, 0)
        assert mtext.style_handle == "FEFE"  # handle of TextStyle() table entry
        assert mtext.insert == (236.6, 187.0, 0)
        assert mtext.text_direction == (0, 1, 0)
        assert mtext.rotation == 0.2  # in radians!
        assert mtext.width == 104.6
        assert mtext.line_spacing_factor == 1.5
        assert mtext.line_spacing_style == 1
        assert mtext.color == colors.BY_BLOCK_RAW_VALUE
        assert mtext.alignment == 3
        assert mtext.flow_direction == 1
        assert mtext.bg_color == -939524096  # use window background color?
        assert mtext.bg_scale_factor == 2
        assert mtext.bg_transparency == 0
        assert mtext.use_window_bg_color == 0
        assert mtext.has_bg_fill == 0
        assert mtext.column_type == 0
        assert mtext.use_auto_height == 0
        assert mtext.column_width == 0.0
        assert mtext.column_gutter_width == 0.0
        assert mtext.column_flow_reversed == 0
        assert len(mtext.column_sizes) == 0
        assert mtext.use_word_break == 0

    def test_transform_context(self):
        point = Vec3(2, 3, 0)
        marker_value = 777
        length = 1.0
        scale = 3.0
        m = matrix(scale=scale, rotate=30, tx=7, ty=9)
        point_transformed = m.transform(point)

        ctx = MLeaderContext()
        ctx.base_point = point
        ctx.char_height = length
        ctx.arrow_head_size = length
        ctx.landing_gap_size = length
        ctx.left_attachment = marker_value
        ctx.right_attachment = marker_value
        ctx.top_attachment = marker_value
        ctx.bottom_attachment = marker_value
        ctx.text_align_type = marker_value
        ctx.attachment_type = marker_value

        ctx.transform(WCSTransform(m))
        assert ctx.scale == pytest.approx(scale)
        assert ctx.base_point.isclose(point_transformed)
        assert ctx.char_height == pytest.approx(scale * length)
        assert ctx.arrow_head_size == pytest.approx(scale * length)
        assert ctx.landing_gap_size == pytest.approx(scale * length)
        assert ctx.left_attachment == marker_value
        assert ctx.right_attachment == marker_value
        assert ctx.top_attachment == marker_value
        assert ctx.bottom_attachment == marker_value
        assert ctx.text_align_type == marker_value
        assert ctx.attachment_type == marker_value
        assert ctx.plane_origin.isclose(m.transform((0, 0, 0)))
        assert ctx.plane_x_axis.isclose(m.transform_direction((1, 0, 0)).normalize())
        assert ctx.plane_y_axis.isclose(m.transform_direction((0, 1, 0)).normalize())
        assert ctx.plane_normal_reversed == 0

    def test_transform_context_reversed_extrusion(self):
        ctx = MLeaderContext()
        ctx.transform(WCSTransform(Matrix44.scale(-1, 1, 1)))
        assert ctx.plane_normal_reversed == 1

    def test_transform_mtext_data(self):
        point = Vec3(2, 3, 0)
        length = 1.5
        scale = 3.0
        m = matrix(scale=scale, rotate=30, tx=7, ty=9)
        point_transformed = m.transform(point)

        mtext = MTextData()
        mtext.insert = point
        mtext.width = length
        mtext.defined_height = length
        mtext.column_width = length
        mtext.column_gutter_width = length
        mtext.column_sizes = [length]
        mtext.transform(WCSTransform(m))

        assert mtext.insert.isclose(point_transformed)
        assert mtext.text_direction.isclose(
            m.transform_direction(X_AXIS, normalize=True)
        )
        # rotation in radians!
        assert mtext.rotation == pytest.approx(radians(30))
        assert mtext.width == pytest.approx(scale * length)
        assert mtext.defined_height == pytest.approx(scale * length)
        assert mtext.column_width == pytest.approx(scale * length)
        assert mtext.column_gutter_width == pytest.approx(scale * length)
        assert mtext.column_sizes[0] == pytest.approx(scale * length)

    def test_transform_mtext_extrusion(self):
        """The extrusion vector is always created by the right-hand-rule from
        the transformed x- and y-axis: Z = X "cross" Y.
        """
        mtext = MTextData()
        m = Matrix44.scale(-1, 1, 1)
        mtext.transform(WCSTransform(m))
        assert mtext.text_direction.isclose(m.transform(X_AXIS))
        assert mtext.extrusion.isclose(-m.transform(Z_AXIS)), "expected reversed z-axis"


MTEXT_MLEADER_R2010 = """0
MULTILEADER
5
98
330
1F
100
AcDbEntity
8
0
100
AcDbMLeader
270
2
300
CONTEXT_DATA{
40
1.0
10
187.4
20
185.0
30
0.0
41
5.0
140
3.0
145
2.5
174
1
175
1
176
2
177
0
290
1
304
MTEXT-DATA-CONTENT
11
1.0
21
0.0
31
0.0
340
FEFE
12
236.6
22
187.0
32
0.0
13
0.0
23
1.0
33
0.0
42
0.2
43
104.6
44
0.0
45
1.5
170
1
90
-1056964608
171
3
172
1
91
-939524096
141
2.0
92
0
291
0
292
0
173
0
293
0
142
0.0
143
0.0
294
0
295
0
296
0
110
1.0
120
2.0
130
3.0
111
0.0
121
1.0
131
0.0
112
1.0
122
0.0
132
0.0
297
1
302
LEADER{
290
1
291
1
10
246.6
20
185.0
30
0.0
11
-1.0
21
0.0
31
0.0
90
0
40
8.0
304
LEADER_LINE{
10
287.3
20
220.5
30
0.0
91
0
92
-1056964608
305
}
271
0
303
}
302
LEADER{
290
1
291
1
10
179.4
20
185.0
30
0.0
11
1.0
21
0.0
31
0.0
90
1
40
8.0
304
LEADER_LINE{
10
146.5
20
149.0
30
0.0
91
1
92
-1056964608
305
}
271
0
303
}
272
8
273
8
301
}
340
6D
90
330752
170
1
91
-1056964608
341
14
171
-2
290
1
291
1
41
8.0
42
4.0
172
2
343
11
173
1
95
1
174
1
175
0
92
-1056964608
292
0
93
-1056964608
10
1.0
20
1.0
30
1.0
43
0.0
176
0
293
0
294
0
178
0
179
1
45
1.0
271
0
272
9
273
9
"""


class TestBlockContext(MLeaderTesting):
    @pytest.fixture
    def text(self):
        return BLOCK_MLEADER_R2010

    def test_block_data_attribs_definition(self, ctx):
        block = ctx.block
        for name in block.ATTRIBS.values():
            assert hasattr(block, name) is True

    def test_load_block_context(self, ctx):
        # Leader() class is tested in TestLeader():
        assert len(ctx.leaders) == 1
        assert ctx.scale == 1
        assert ctx.base_point == (8.42, 0.70, 0)
        assert ctx.char_height == 5
        assert ctx.arrow_head_size == 3
        assert ctx.landing_gap_size == 2.5
        assert ctx.left_attachment == 1
        assert ctx.right_attachment == 1
        assert ctx.attachment_type == 0
        assert ctx.mtext is None
        assert ctx.block is not None  # see test_block_data()
        assert ctx.plane_origin == (1, 2, 3)
        assert ctx.plane_x_axis == (0, 1, 0)
        assert ctx.plane_y_axis == (1, 0, 0)
        assert ctx.plane_normal_reversed == 1
        assert ctx.top_attachment == 8
        assert ctx.bottom_attachment == 8

    def test_block_data(self, ctx):
        block = ctx.block
        assert block.block_record_handle == "FEFE"
        assert block.extrusion == (0, 0, 1)
        assert block.insert == (18.42, 0.70, 0)
        assert block.scale == (1.0, 2.0, 3.0)
        assert block.rotation == 0.2
        assert block.color == colors.BY_BLOCK_RAW_VALUE

    def test_get_transformation_matrix(self, ctx):
        # The transformation matrix is stored in transposed order
        # of ezdxf.math.Matrix44()!
        # fmt: off
        assert ctx.block._matrix == [
            1, 0, 0, 18.42,
            0, 1, 0, 0.70,
            0, 0, 1, 0,
            0, 0, 0, 1,
        ]
        assert ctx.block.matrix44.get_row(3) == (18.42, 0.70, 0, 1)
        # fmt: on

    def test_set_transformation_matrix(self):
        m = Matrix44()
        m.set_row(3, (4, 3, 2, 1))
        block = BlockData()
        block.matrix44 = m
        # The transformation matrix is stored in transposed order
        # of ezdxf.math.Matrix44()!
        # fmt: off
        assert block._matrix == [
            1, 0, 0, 4,
            0, 1, 0, 3,
            0, 0, 1, 2,
            0, 0, 0, 1,
        ]
        # fmt: on

    def test_transform_block_data(self):
        point = Vec3(2, 3, 0)
        scale = 3.0
        m = matrix(scale=scale, rotate=30, tx=7, ty=9)

        block = BlockData()
        block.insert = point
        block.transform(WCSTransform(m))
        assert block.insert.isclose(m.transform(point))
        assert block.scale.isclose(Vec3(scale, scale, scale))
        assert block.rotation == pytest.approx(radians(30))
        assert list(block.matrix44) == pytest.approx(list(m))

    def test_transform_block_data_x_reflection(self):
        block = BlockData()
        block.transform(WCSTransform(Matrix44.scale(-1, 1, 1)))
        assert block.extrusion.isclose(-Z_AXIS)
        assert block.scale.isclose((1, 1, -1))
        assert block.rotation == pytest.approx(0)

    def test_transform_block_data_y_reflection(self):
        block = BlockData()
        block.transform(WCSTransform(Matrix44.scale(1, -1, 1)))
        assert block.extrusion.isclose(-Z_AXIS)
        assert block.scale.isclose((1, 1, -1))
        assert abs(block.rotation) == pytest.approx(pi)

    def test_transform_block_data_xy_reflection(self):
        block = BlockData()
        block.transform(WCSTransform(Matrix44.scale(-1, -1, 1)))
        assert block.extrusion.isclose(Z_AXIS)
        assert block.scale.isclose((1, 1, 1))
        assert abs(block.rotation) == pytest.approx(pi)

    @pytest.mark.parametrize(
        "m",
        [
            Matrix44.scale(2, 2, 2),
            Matrix44.scale(-1, 1, 1),
            Matrix44.scale(2, -2, 1),
            Matrix44.scale(1, 1, -1),
            Matrix44.scale(-1, -1, -1),
            Matrix44.scale(-1, 1, 1) @ Matrix44.xyz_rotate(0.5, 0.9, 0.4),
        ],
    )
    def test_transform_block_content(self, m):
        def block_axes():
            insert = next(e for e in ml.virtual_entities() if e.dxftype() == "INSERT")
            return list(insert.matrix44().transform_vertices(vertices))

        vertices = Vec3.list([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)])
        doc = ezdxf.new()
        doc.blocks.new("CONTENT").add_line((0, 0), (1, 1))
        builder = doc.modelspace().add_multileader_block()
        builder.set_content("CONTENT")
        builder.build(insert=Vec2(3, 1), rotation=30)
        ml = builder.multileader
        expected = list(m.transform_vertices(block_axes()))

        ml.transform(m)
        for vertex, expected_vertex in zip(block_axes(), expected):
            assert vertex.isclose(expected_vertex)


BLOCK_MLEADER_R2010 = """  0
MULTILEADER
5
B5
330
1F
100
AcDbEntity
8
0
100
AcDbMLeader
270
2
300
CONTEXT_DATA{
40
1.0
10
8.42
20
0.70
30
0.0
41
5.0
140
3.0
145
2.5
174
1
175
1
176
0
177
0
290
0
296
1
341
FEFE
14
0.0
24
0.0
34
1.0
15
18.42
25
0.70
35
0.0
16
1.0
26
2.0
36
3.0
46
0.2
93
-1056964608
47
1.0
47
0.0
47
0.0
47
18.42
47
0.0
47
1.0
47
0.0
47
0.70
47
0.0
47
0.0
47
1.0
47
0.0
47
0.0
47
0.0
47
0.0
47
1.0
110
1.0
120
2.0
130
3.0
111
0.0
121
1.0
131
0.0
112
1.0
122
0.0
132
0.0
297
1
302
LEADER{
290
1
291
1
10
9.42
20
0.70
30
0.0
11
1.0
21
0.0
31
0.0
90
0
40
8.0
304
LEADER_LINE{
10
1.15
20
-10.40
30
0.0
91
0
92
-1056964608
305
}
271
0
303
}
272
8
273
8
301
}
340
6D
90
6816768
170
1
91
-1056964608
341
14
171
-2
290
1
291
1
41
8.0
42
4.0
172
1
343
11
173
1
95
1
174
1
175
0
92
-1056964608
292
0
344
94
93
-1056964608
10
1.0
20
1.0
30
1.0
43
0.0
176
0
293
0
330
A3
177
1
44
0.0
302
B
294
0
178
0
179
1
45
1.0
271
0
272
9
273
9
"""
