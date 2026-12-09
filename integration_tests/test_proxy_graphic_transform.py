#  Copyright (c) 2026, Manfred Moitzi
#  License: MIT License
from pathlib import Path

import pytest

import ezdxf
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.config import (
    Configuration,
    ImagePolicy,
    ProxyGraphicPolicy,
    TextPolicy,
)
from ezdxf.addons.drawing.recorder import Recorder
from ezdxf.math import Vec2

EXAMPLES = Path(__file__).parent.parent / "examples_dxf"


def drawn_bounds(doc, entity, policy):
    recorder = Recorder()
    config = Configuration(
        proxy_graphic_policy=policy,
        image_policy=ImagePolicy.RECT,
        text_policy=TextPolicy.IGNORE,
    )
    Frontend(RenderContext(doc), recorder, config).draw_entities([entity])
    return recorder.player().bbox()


@pytest.mark.parametrize(
    "filename, handle",
    [
        pytest.param("wipeout_door.dxf", "318", id="WIPEOUT"),
        pytest.param("image/images.dxf", "147", id="IMAGE"),
        pytest.param("uncommon.dxf", "3F6", id="ARC_DIMENSION"),
        pytest.param("uncommon.dxf", "37C", id="LARGE_RADIAL_DIMENSION"),
        pytest.param("uncommon.dxf", "4CB", id="MESH"),
    ],
)
def test_preferred_proxy_graphic_in_translated_block(filename, handle):
    doc = ezdxf.readfile(EXAMPLES / filename)
    entity = doc.entitydb[handle]
    expected = drawn_bounds(doc, entity, ProxyGraphicPolicy.SHOW)
    offset = Vec2(1000, 2000)

    block = doc.blocks.new("TRANSLATED")
    block.add_entity(entity.copy())
    insert = doc.modelspace().add_blockref(block.name, offset)
    actual = drawn_bounds(doc, insert, ProxyGraphicPolicy.PREFER)

    assert actual.extmin.isclose(expected.extmin + offset)
    assert actual.extmax.isclose(expected.extmax + offset)
