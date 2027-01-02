# Copyright (c) 2011-2027, Manfred Moitzi
# License: MIT License
import pytest
from io import StringIO
from copy import deepcopy
from ezdxf.lldxf.tags import (
    Tags,
    DXFTag,
    xdata_list,
    NotFoundException,
    get_start_and_end_of_named_list_in_xdata,
    get_named_list_from_xdata,
    remove_named_list_from_xdata,
    find_begin_and_end_of_encoded_xdata_tags,
)
from ezdxf.lldxf.types import DXFBinaryTag, DXFVertex
from ezdxf.lldxf.tagwriter import TagWriter
from ezdxf.lldxf.const import DXFStructureError, DXFValueError
from ezdxf.lldxf import types

TEST_TAGREADER = """  0
SECTION
  2
HEADER
  9
$ACADVER
  1
AC1018
  9
$DWGCODEPAGE
  3
ANSI_1252
  0
ENDSEC
  0
EOF
"""

TEST_TAGREADER_COMMENTS = """999
Comment0
  0
SECTION
  2
HEADER
  9
$ACADVER
999
Comment1
  1
AC1018
  9
$DWGCODEPAGE
  3
ANSI_1252
  0
ENDSEC
  0
EOF
"""

TESTHANDLE5 = """ 0
TEST
  5
F5
"""

TESTHANDLE105 = """ 0
TEST
105
F105
"""

TESTFINDALL = """  0
TEST0
  0
TEST1
  0
TEST2
"""

TAGS_WITH_VERTEX = """  0
TEST
 10
1.0
 20
2.0
 30
3.0
"""


class HandlesMock:
    calls = 0

    @property
    def next(self):
        self.calls += 1
        return "FF"


class TestTags:
    @pytest.fixture
    def tags(self):
        return Tags.from_text(TEST_TAGREADER)

    def test_from_text(self, tags):
        assert 8, len(tags)

    def test_from_tuples_uses_tag_factory(self):
        tags = Tags.from_tuples(
            [
                (10, (1, 2, 3)),
                (310, "FEFE"),
                (40, "1.5"),
            ]
        )
        assert isinstance(tags[0], DXFVertex)
        assert isinstance(tags[1], DXFBinaryTag)
        assert tags == [
            (10, (1.0, 2.0, 3.0)),
            (310, b"\xfe\xfe"),
            (40, 1.5),
        ]

    def test_xdata_list_contains_typed_tags(self):
        tags = xdata_list(
            "DATA",
            [
                (1010, (1, 2, 3)),
                (1004, "FEFE"),
                (1040, "1.5"),
            ],
        )
        assert all(isinstance(tag, DXFTag) for tag in tags)
        assert isinstance(tags[2], DXFVertex)
        assert isinstance(tags[3], DXFBinaryTag)
        assert tags == [
            (1000, "DATA"),
            (1002, "{"),
            (1010, (1.0, 2.0, 3.0)),
            (1004, b"\xfe\xfe"),
            (1040, 1.5),
            (1002, "}"),
        ]

    def test_write(self, tags):
        stream = StringIO()
        tagwriter = TagWriter(stream)
        tagwriter.write_tags(tags)
        result = stream.getvalue()
        stream.close()
        assert TEST_TAGREADER == result

    def test_update(self, tags):
        tags.update(DXFTag(2, "XHEADER"))
        assert "XHEADER" == tags[1].value

    def test_update_error(self, tags):
        with pytest.raises(DXFValueError):
            tags.update(DXFTag(999, "DOESNOTEXIST"))

    def test_find_first(self, tags):
        value = tags.get_first_value(9)
        assert "$ACADVER" == value

    def test_find_first_default(self, tags):
        value = tags.get_first_value(1234, default=999)
        assert 999 == value

    def test_find_first_error(self, tags):
        with pytest.raises(DXFValueError):
            tags.get_first_value(1234)

    def test_find_first_default_exception_class(self, tags):
        assert tags.get_first_value(1234, default=DXFValueError) is DXFValueError
        assert tags.get_first_tag(1234, default=DXFValueError) is DXFValueError

    def test_get_first_tag(self, tags):
        tag = tags.get_first_tag(9)
        assert tag == (9, "$ACADVER")

    def test_get_first_tag_error(self, tags):
        with pytest.raises(DXFValueError):
            tags.get_first_tag(1234)

    def test_get_handle_5(self):
        tags = Tags.from_text(TESTHANDLE5)
        assert "F5" == tags.get_handle()

    def test_get_handle_105(self):
        tags = Tags.from_text(TESTHANDLE105)
        assert "F105" == tags.get_handle()

    @pytest.mark.parametrize("code", [5, 105])
    def test_get_handle_single_tag_container(self, code):
        tags = Tags([DXFTag(code, "FF")])
        assert tags.get_handle() == "FF"

    def test_get_handle_create_new(self, tags):
        with pytest.raises(DXFValueError) as exc_info:
            tags.get_handle()
        assert exc_info.value.__cause__ is None

    def test_find_all(self):
        tags = Tags.from_text(TESTFINDALL)
        assert 3 == len(tags.find_all(0))

    def test_find_all_preserves_subclass(self):
        class CustomTags(Tags):
            pass

        tags = CustomTags.from_tuples([(0, "TEST"), (1, "VALUE")])
        assert isinstance(tags.find_all(0), CustomTags)

    def test_pointer_getters_preserve_subclass(self):
        class CustomTags(Tags):
            pass

        tags = CustomTags.from_tuples([(330, "100"), (360, "200")])
        assert isinstance(tags.get_soft_pointers(), CustomTags)
        assert isinstance(tags.get_hard_owner_handles(), CustomTags)
        assert isinstance(tags.get_translatable_pointers(), CustomTags)

    def test_tag_index(self):
        tags = Tags.from_text(TESTFINDALL)
        index = tags.tag_index(0)
        assert 0 == index
        index = tags.tag_index(0, index + 1)
        assert 1 == index

    def test_tag_index_clamps_end(self):
        tags = Tags.from_text(TESTFINDALL)
        assert tags.tag_index(0, end=len(tags) + 10) == 0
        with pytest.raises(DXFValueError):
            tags.tag_index(1, end=len(tags) + 10)

    def test_tag_index_rejects_invalid_range(self):
        tags = Tags.from_text(TESTFINDALL)
        with pytest.raises(ValueError):
            tags.tag_index(0, start=-1)
        with pytest.raises(ValueError):
            tags.tag_index(0, end=-1)
        with pytest.raises(TypeError):
            tags.tag_index(0, start=True)
        with pytest.raises(TypeError):
            tags.tag_index(0, end=1.5)

    def test_find_first_value_error(self):
        tags = Tags.from_text(TESTFINDALL)
        with pytest.raises(DXFValueError):
            tags.tag_index(1)

    def test_clone_is_equal(self, tags):
        clone = tags.clone()
        assert id(tags) != id(clone)
        assert tags == clone

    def test_clone_is_independent(self, tags):
        clone = tags.clone()
        clone.pop()
        assert self.tags != clone

    def test_deepcopy(self):
        tags = Tags.from_text(TAGS_WITH_VERTEX)
        assert len(tags) == 2
        v = tags[1]
        assert v.value == (1.0, 2.0, 3.0)

        tags2 = deepcopy(tags)
        assert id(tags) != id(tags2)
        assert tags == tags2, "same content"
        # same ids, DXFTags are immutable
        assert id(v) == id(tags[1])

    def test_replace_handle_5(self):
        tags = Tags.from_text(TESTHANDLE5)
        tags.replace_handle("AA")
        assert "AA" == tags.get_handle()

    def test_replace_handle_105(self):
        tags = Tags.from_text(TESTHANDLE105)
        tags.replace_handle("AA")
        assert "AA" == tags.get_handle()

    def test_replace_no_handle_without_error(self, tags):
        tags.replace_handle("AA")
        with pytest.raises(DXFValueError):
            tags.get_handle()  # handle still doesn't exist

    def test_remove_tags(self, tags):
        tags.remove_tags(codes=(0,))
        assert 5 == len(tags)

    def test_remove_tags_accepts_one_shot_iterator(self):
        tags = Tags.from_tuples([(1, "a"), (2, "b"), (3, "c")])
        tags.remove_tags(iter((1, 2, 3)))
        assert tags == []

    def test_strip_tags(self, tags):
        tags.remove_tags(codes=(0,))
        result = Tags.strip(tags, codes=(0,))
        assert 5 == len(result)
        assert isinstance(result, Tags)

    def test_strip_tags_accepts_one_shot_iterator(self):
        tags = Tags.from_tuples([(1, "a"), (2, "b"), (3, "c")])
        result = Tags.strip(tags, iter((1, 2, 3)))
        assert result == []

    def test_dxftype(self, tags):
        assert tags.dxftype() == "SECTION"

    def test_dxftype_of_empty_tags_raises_structure_error(self):
        with pytest.raises(DXFStructureError, match="empty"):
            Tags().dxftype()

    @pytest.mark.parametrize(
        "tag", [DXFTag(1, "LINE"), DXFTag(0, 42), DXFTag(0, ""), DXFTag(0, None)]
    )
    def test_dxftype_rejects_malformed_first_tag(self, tag):
        with pytest.raises(DXFStructureError):
            Tags([tag]).dxftype()

    def test_has_tag(self, tags):
        assert tags.has_tag(2)

    def test_has_not_tag(self, tags):
        assert tags.has_tag(7) is False

    def test_pop_tags(self):
        tags = Tags(
            [
                DXFTag(1, "name1"),
                DXFTag(40, 1),
                DXFTag(40, 2),
                DXFTag(1, "name2"),
                DXFTag(40, 3),
                DXFTag(1, "name3"),
                DXFTag(40, 4),
                DXFTag(1, "name4"),
            ]
        )
        result = list(tags.pop_tags(codes=(40,)))
        assert len(result) == 4
        assert result[0] == (40, 1)
        assert result[-1] == (40, 4)

        assert len(tags) == 4
        assert tags[0] == (1, "name1")
        assert tags[-1] == (1, "name4")

    def test_pop_tags_removes_before_iteration(self):
        tags = Tags.from_tuples([(1, "name"), (40, 1), (40, 2)])
        result = tags.pop_tags(codes=iter((40,)))
        assert tags == [(1, "name")]
        assert next(result) == (40, 1)
        assert tags == [(1, "name")]

    def test_pop_tags_partial_consumption_keeps_removal(self):
        tags = Tags.from_tuples([(1, "a"), (40, 1), (40, 2), (1, "b")])
        result = tags.pop_tags(codes=(40,))
        assert next(result) == (40, 1)
        assert tags == [(1, "a"), (1, "b")]


class TestGetPointers:
    @pytest.fixture
    def tags(self) -> Tags:
        return Tags.from_tuples(
            [
                (0, "Entity"),
                # entity handle
                (5, "1"),
                # DIMSTYLE entity handle
                (105, "2"),
                # soft pointers - Translated during INSERT and XREF operations
                (330, "100"),
                (339, "101"),
                # soft owners - Translated during INSERT and XREF operations
                (350, "102"),
                (359, "103"),
                # hard pointers - Translated during INSERT and XREF operations
                (340, "200"),
                (349, "202"),
                # hard owners - Translated during INSERT and XREF operations
                (360, "203"),
                (369, "205"),
                # plotstylename (hard pointer) Translated during INSERT and XREF operations
                (390, "206"),
                (399, "207"),
                # hard pointers - Translated during INSERT and XREF operations
                (480, "208"),
                (481, "209"),
                # Arbitrary object handles; handle values that are taken "as is". They are not translated during INSERT and XREF operations
                (320, "300"),
                (329, "301"),
                # XDATA soft-pointer
                (1005, "400"),
            ]
        )

    def test_get_handle(self, tags):
        assert tags.get_handle() == "1"

    def test_get_soft_pointers(self, tags):
        assert tags.get_soft_pointers() == Tags.from_tuples(
            [
                (330, "100"),
                (339, "101"),
                (1005, "400"),
            ]
        )

    def test_get_soft_owners(self, tags):
        assert tags.get_soft_owner_handles() == Tags.from_tuples(
            [
                (350, "102"),
                (359, "103"),
            ]
        )

    def test_get_hard_pointers(self, tags):
        assert tags.get_hard_pointers() == Tags.from_tuples(
            [
                (340, "200"),
                (349, "202"),
                (390, "206"),
                (399, "207"),
                (480, "208"),
                (481, "209"),
            ]
        )

    def test_get_hard_owners(self, tags):
        assert tags.get_hard_owner_handles() == Tags.from_tuples(
            [
                (360, "203"),
                (369, "205"),
            ]
        )

    def test_get_translatable_pointers(self, tags):
        assert tags.get_hard_owner_handles() == Tags.from_tuples(
            [
                (360, "203"),
                (369, "205"),
            ]
        )

    def test_is_translatable_pointer(self, tags):
        assert tags.get_translatable_pointers() == Tags.from_tuples(
            [
                # soft pointers - Translated during INSERT and XREF operations
                (330, "100"),
                (339, "101"),
                # soft owners - Translated during INSERT and XREF operations
                (350, "102"),
                (359, "103"),
                # hard pointers - Translated during INSERT and XREF operations
                (340, "200"),
                (349, "202"),
                # hard owners - Translated during INSERT and XREF operations
                (360, "203"),
                (369, "205"),
                # plotstylename (hard pointer) Translated during INSERT and XREF operations
                (390, "206"),
                (399, "207"),
                # hard pointers - Translated during INSERT and XREF operations
                (480, "208"),
                (481, "209"),
                (1005, "400"),  # XDATA soft-pointer
            ]
        )

    def test_has_translatable_pointer(self):
        assert Tags.from_tuples([(5, "100")]).has_translatable_pointers() is False
        assert Tags.from_tuples([(330, "100")]).has_translatable_pointers() is True
        assert Tags.from_tuples([(320, "100")]).has_translatable_pointers() is False


DUPLICATETAGS = """  0
FIRST
  0
LAST
  1
TEST2
"""

COLLECT_1 = """  0
ZERO
  1
ONE
  2
TWO
  3
THREE
  4
FOUR
  0
ZERO
  1
ONE
  2
TWO
  3
THREE
  4
FOUR
"""


class TestTagsCollect:
    @pytest.fixture
    def tags(self):
        return Tags.from_text(COLLECT_1)

    def test_with_start_param(self, tags):
        collected_tags = tags.collect_consecutive_tags([1, 2, 3], start=1)
        assert 3 == len(collected_tags)
        assert "THREE" == collected_tags[2].value

    def test_with_end_param(self, tags):
        collected_tags = tags.collect_consecutive_tags([0, 1, 2, 3], end=3)
        assert 3 == len(collected_tags)
        assert "TWO" == collected_tags[2].value

    def test_with_start_and_end_param(self, tags):
        collected_tags = tags.collect_consecutive_tags([1, 2, 3], start=6, end=9)
        assert 3 == len(collected_tags)
        assert "THREE" == collected_tags[2].value

    def test_none_existing_codes(self, tags):
        collected_tags = tags.collect_consecutive_tags([7, 8, 9])
        assert 0 == len(collected_tags)

    def test_all_codes(self, tags):
        collected_tags = tags.collect_consecutive_tags([0, 1, 2, 3, 4])
        assert 10 == len(collected_tags)

    def test_emtpy_tags(self):
        tags = Tags()
        collected_tags = tags.collect_consecutive_tags([0, 1, 2, 3, 4])
        assert 0 == len(collected_tags)

    def test_clamps_end_index(self, tags):
        collected_tags = tags.collect_consecutive_tags([0, 1, 2], end=100)
        assert len(collected_tags) == 3

    def test_rejects_invalid_range(self, tags):
        with pytest.raises(ValueError):
            tags.collect_consecutive_tags([0], start=-1)
        with pytest.raises(ValueError):
            tags.collect_consecutive_tags([0], end=-1)
        with pytest.raises(TypeError):
            tags.collect_consecutive_tags([0], start=True)
        with pytest.raises(TypeError):
            tags.collect_consecutive_tags([0], end=1.5)


class TestXDataHelpers:
    def test_get_start_and_end_of_named_list(self):
        tags = Tags.from_tuples(
            [
                (1000, "OTHER"),
                (1000, "LIST"),
                (1002, "{"),
                (1000, "VALUE"),
                (1002, "}"),
                (1000, "TAIL"),
            ]
        )
        assert get_start_and_end_of_named_list_in_xdata("LIST", tags) == (1, 5)

    def test_trailing_name_tag_raises_not_found(self):
        tags = Tags.from_tuples([(1000, "LIST")])
        with pytest.raises(NotFoundException, match="LIST"):
            get_start_and_end_of_named_list_in_xdata("LIST", tags)

    def test_unclosed_named_list_raises_structure_error(self):
        tags = Tags.from_tuples([(1000, "LIST"), (1002, "{"), (1000, "VALUE")])
        with pytest.raises(DXFStructureError):
            get_start_and_end_of_named_list_in_xdata("LIST", tags)

    def test_get_named_list_returns_new_tags(self):
        tags = Tags.from_tuples(
            [(1000, "LIST"), (1002, "{"), (1000, "VALUE"), (1002, "}")]
        )
        result = get_named_list_from_xdata("LIST", tags)
        assert isinstance(result, Tags)
        assert result is not tags
        assert result == tags

    def test_remove_named_list_mutates_and_returns_same_tags(self):
        tags = Tags.from_tuples(
            [
                (1001, "APPID"),
                (1000, "LIST"),
                (1002, "{"),
                (1000, "VALUE"),
                (1002, "}"),
                (1000, "TAIL"),
            ]
        )
        result = remove_named_list_from_xdata("LIST", tags)
        assert result is tags
        assert tags == [(1001, "APPID"), (1000, "TAIL")]


class TestEncodedXDataTags:
    def test_find_begin_and_end(self):
        tags = Tags.from_tuples(
            [
                (1001, "APPID"),
                (1000, "DATA_BEGIN"),
                (1000, "VALUE"),
                (1000, "DATA_END"),
            ]
        )
        assert find_begin_and_end_of_encoded_xdata_tags("DATA", tags) == (1, 4)

    def test_not_found_includes_name(self):
        tags = Tags.from_tuples([(1001, "APPID")])
        with pytest.raises(NotFoundException, match="DATA"):
            find_begin_and_end_of_encoded_xdata_tags("DATA", tags)

    def test_duplicate_begin_raises_structure_error(self):
        tags = Tags.from_tuples(
            [
                (1000, "DATA_BEGIN"),
                (1000, "DATA_BEGIN"),
                (1000, "DATA_END"),
            ]
        )
        with pytest.raises(DXFStructureError):
            find_begin_and_end_of_encoded_xdata_tags("DATA", tags)

    def test_end_before_begin_raises_structure_error(self):
        tags = Tags.from_tuples(
            [
                (1000, "DATA_END"),
                (1000, "DATA_BEGIN"),
                (1000, "DATA_END"),
            ]
        )
        with pytest.raises(DXFStructureError):
            find_begin_and_end_of_encoded_xdata_tags("DATA", tags)

    def test_missing_end_raises_structure_error(self):
        tags = Tags.from_tuples([(1000, "DATA_BEGIN"), (1000, "VALUE")])
        with pytest.raises(DXFStructureError):
            find_begin_and_end_of_encoded_xdata_tags("DATA", tags)
