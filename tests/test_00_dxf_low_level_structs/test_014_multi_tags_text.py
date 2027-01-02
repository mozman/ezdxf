# Copyright (c) 2018-2027 Manfred Moitzi
# License: MIT License
import pytest

from ezdxf.lldxf.tags import DXFTag, Tags, text_to_multi_tags, multi_tags_to_text

TEST_TEXT = """Lorem ipsum dolor sit amet, consetetur sadipscing elitr, 
sed diam nonumy eirmod tempor invidunt ut labore et dolore 
magna aliquyam erat, sed diam voluptua. At vero eos et accusam 
et justo duo dolores et ea rebum. Stet clita kasd 
gubergren, no sea takimata sanctus est Lorem ipsum dolor sit amet. 
Lorem ipsum dolor sit amet, consetetur sadipscing 
elitr, sed diam nonumy eirmod tempor invidunt ut labore et dolore magna 
aliquyam erat, sed diam voluptua. At vero 
eos et accusam et justo duo dolores et ea rebum. Stet clita kasd gubergren, no sea 
takimata sanctus est Lorem ipsum dolor sit amet.
"""


def test_text_to_multi_tags():
    tags = text_to_multi_tags(TEST_TEXT, code=303, size=40)
    assert len(tags) == 16
    assert tags[0].code == 303
    assert len(tags[0].value) == 40

    text = multi_tags_to_text(tags)
    assert text == TEST_TEXT


@pytest.mark.parametrize("size", [0, -1])
def test_text_to_multi_tags_rejects_invalid_size(size):
    with pytest.raises(ValueError):
        text_to_multi_tags(TEST_TEXT, size=size)


@pytest.mark.parametrize("size", [True, 1.5])
def test_text_to_multi_tags_rejects_non_integer_size(size):
    with pytest.raises(TypeError):
        text_to_multi_tags(TEST_TEXT, size=size)


def test_multi_tags_to_text_rejects_non_string_values():
    with pytest.raises(TypeError):
        multi_tags_to_text(Tags([DXFTag(303, "TEXT"), DXFTag(303, 42)]))
