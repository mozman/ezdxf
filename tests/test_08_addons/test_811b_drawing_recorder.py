# Copyright (c) 2023, Manfred Moitzi
# License: MIT License

import pickle
import pytest
import ezdxf
import ezdxf.path
from ezdxf.npshapes import NumpyPath2d
from ezdxf.math import Vec2
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.backend import (
    BackendInterface,
    _FilledPathContext,
    filled_path_context,
)
from ezdxf.addons.drawing.properties import Properties
from ezdxf.addons.drawing.recorder import (
    Recorder,
    BackendProperties,
    Override,
    FilledPathsRecord,
)
from ezdxf.addons.drawing.debug_backend import PathBackend
from ezdxf.entities import DXFGraphic, factory


class MyTestFrontend(Frontend):
    def __init__(self, ctx, backend):
        super().__init__(ctx, backend)
        self.out = backend


@pytest.fixture
def doc():
    d = ezdxf.new()
    d.layers.new("Test1")
    d.styles.add("DEJAVU", font="DejaVuSans.ttf")
    return d


@pytest.fixture
def msp(doc):
    return doc.modelspace()


@pytest.fixture
def ctx(doc):
    return RenderContext(doc)


@pytest.fixture
def frontend(doc, ctx):
    return MyTestFrontend(ctx, Recorder())


def replay(frontend, backend):
    player = frontend.out.player().copy()
    player.replay(backend)
    return backend.collector


def test_replay_layout(msp, frontend):
    msp.add_point((0, 0))
    msp.add_point((0, 0))
    frontend.draw_layout(msp)
    bg, pt0, pt1 = replay(frontend, PathBackend())
    assert bg[0] == "bgcolor"
    assert pt0[0] == "point"
    assert pt1[0] == "point"


def test_points(msp, frontend):
    msp.add_point((0, 0), dxfattribs={"layer": "Test1"})
    msp.add_point((0, 0), dxfattribs={"layer": "fail"})
    frontend.draw_entities(msp)
    bg, pt0, pt1 = replay(frontend, PathBackend())
    assert bg[0] == "bgcolor"
    assert pt0[0] == "point"
    assert pt0[-1].layer == "Test1"
    assert pt1[0] == "point"
    assert pt1[-1].layer == "fail"


def test_line(msp, frontend):
    msp.add_line((0, 0), (1, 0))
    frontend.draw_entities(msp)
    _, line = replay(frontend, PathBackend())
    assert line[0] == "line"


def test_lwpolyline_as_path(msp, frontend):
    msp.add_lwpolyline([(0, 0), (1, 0), (2, 0)])
    frontend.draw_entities(msp)
    _, path = replay(frontend, PathBackend())
    assert path[0] == "path"


def test_replay_properties(msp, frontend):
    pline = msp.add_lwpolyline(
        [(0, 0), (1, 0), (2, 0)], dxfattribs={"color": 1, "lineweight": 70}
    )
    frontend.draw_entities(msp)
    _, path = replay(frontend, PathBackend())
    properties = path[2]
    assert properties.color == "#ff0000"
    assert properties.lineweight == pytest.approx(0.7)
    assert properties.layer == "0"
    assert properties.pen == 1
    assert properties.handle == pline.dxf.handle


def test_override_properties_at_replay(msp, ctx):
    def override(_: BackendProperties) -> Override:
        return Override(properties=BackendProperties("#00ff00", 0.5, "1", 2, "FEFE"))

    msp.add_lwpolyline(
        [(0, 0), (1, 0), (2, 0)], dxfattribs={"color": 1, "lineweight": 70}
    )
    # recording:
    backend_recorder = Recorder()
    MyTestFrontend(ctx, backend_recorder).draw_entities(msp)

    # replay:
    player = backend_recorder.player().copy()
    replay_backend = PathBackend()
    player.replay(replay_backend, override)

    properties = replay_backend.collector[1][2]
    assert properties.color == "#00ff00"
    assert properties.lineweight == pytest.approx(0.5)
    assert properties.layer == "1"
    assert properties.pen == 2
    assert properties.handle == "FEFE"


def test_banded_lwpolyline_as_filled_polygon(msp, frontend):
    msp.add_lwpolyline([(0, 0), (1, 0), (2, 0)], dxfattribs={"const_width": 0.1})
    frontend.draw_entities(msp)
    _, filled_polygon = replay(frontend, PathBackend())
    assert filled_polygon[0] == "filled_polygon"


def test_2d_text_as_filled_paths(msp, frontend):
    # since v1.0.4 the frontend does the text rendering and passes only filled
    # polygons to the backend
    msp.add_text(
        "test\ntest", dxfattribs={"style": "DEJAVU"}
    )  # \n shouldn't be  problem. Will be ignored
    frontend.draw_entities(msp)
    _, *filled_paths = replay(frontend, PathBackend())
    assert filled_paths[0][0] == "filled_path"
    text_paths = filled_paths[0][1]
    assert len(text_paths) == 8, "expected a path for each character"


def test_bounding_box(msp, frontend):
    recorder = frontend.out
    assert isinstance(recorder, Recorder)

    msp.add_lwpolyline([(0, 0), (200, 0), (200, 100), (0, 100)])
    frontend.draw_layout(msp)
    player = recorder.player().copy()
    player.replay(PathBackend())
    bbox = player.bbox()
    assert bbox.extmin.isclose((0, 0))
    assert bbox.extmax.isclose((200, 100))


class TestCroppingRecords:
    """Clipping is tested in 822 and 618!"""

    def test_null_sized_crop_box_removes_everything(self):
        """A cropping box of size zero in any dimension should remove all records."""
        props = BackendProperties()
        recorder = Recorder()
        recorder.draw_point(Vec2(0, 0), props)

        # 0 x 0
        player = recorder.player().copy()
        assert len(player.records) == 1
        player.crop_rect((0, 0), (0, 0), 1)
        assert len(player.records) == 0

        # 0 x 1
        player = recorder.player().copy()
        player.crop_rect((0, 0), (0, 1), 1)
        assert len(player.records) == 0

        # 1 x 0
        player = recorder.player().copy()
        player.crop_rect((0, 0), (1, 0), 1)
        assert len(player.records) == 0

    def test_remove_entities_outside(self):
        """Records complete outside the crop box should be removed."""
        props = BackendProperties()
        recorder = Recorder()

        # point outside:
        recorder.draw_point(Vec2(1000, 1000), props)

        # line coincident with crop box side is outside!
        recorder.draw_line(Vec2(100, 0), Vec2(100, 100), props)

        # path coincident with crop box side is outside!
        path = NumpyPath2d.from_vertices(Vec2.list([(0, 100), (50, 100), (100, 100)]))
        recorder.draw_path(path, props)

        player = recorder.player()
        assert len(player.records) == 3

        # crop recordings:
        player.crop_rect((0, 0), (100, 100), 1)

        assert len(player.records) == 0

    def test_entities_inside_crop_box_do_not_change(self):
        """Records complete inside the crop box should not be processed in any kind."""
        props = BackendProperties()
        recorder = Recorder()
        recorder.draw_point(Vec2(50, 50), props)

        player = recorder.player()
        rec0 = player.records[0]
        player.crop_rect((0, 0), (100, 100), 1)

        assert player.records[0] is rec0, "should be identical to original record"

    def test_crop_filled_paths(self):
        props = BackendProperties()
        recorder = Recorder()
        square = NumpyPath2d(ezdxf.path.rect(100, 100))  # center = (0, 0)
        hole = NumpyPath2d(ezdxf.path.rect(50, 50))  # center = (0, 0)
        recorder.draw_filled_paths([square, hole], props)

        player = recorder.player()
        record0 = player.records[0]
        assert isinstance(record0, FilledPathsRecord)
        paths0 = record0.paths

        player.crop_rect((0, 0), (100, 100), 1)
        record1 = player.records[0]
        assert isinstance(record1, FilledPathsRecord)
        assert record1.paths is not paths0, "should be new record data"

        paths = record1.paths
        assert paths[0].extents() == ((0, 0), (50, 50)), "should be cropped"
        assert paths[1].extents() == ((0, 0), (25, 25)), "should be cropped"

    def test_does_not_crop_holes_inside_crop_box(self):
        props = BackendProperties()
        recorder = Recorder()
        square = NumpyPath2d(ezdxf.path.rect(100, 100))  # center = (0, 0)
        hole = NumpyPath2d.from_vertices(
            Vec2.list([(10, 10), (20, 10), (20, 20), (10, 20)]), close=True
        )
        recorder.draw_filled_paths([square, hole], props)

        player = recorder.player()
        record0 = player.records[0]
        assert isinstance(record0, FilledPathsRecord)

        paths0 = record0.paths
        hole0 = paths0[1]
        player.crop_rect((0, 0), (100, 100), 1)

        record1 = player.records[0]
        assert isinstance(record1, FilledPathsRecord)

        paths = record1.paths
        assert paths[1] is hole0, "should be identical to original hole"

    def test_does_remove_holes_outside_crop_box(self):
        props = BackendProperties()
        recorder = Recorder()

        square = NumpyPath2d(ezdxf.path.rect(100, 100))  # center = (0, 0)
        hole = NumpyPath2d.from_vertices(
            Vec2.list([(-10, -10), (-20, -10), (-20, -20), (-10, -20)]), close=True
        )
        recorder.draw_filled_paths([square, hole], props)

        player = recorder.player()
        player.crop_rect((0, 0), (100, 100), 1)

        record0 = player.records[0]
        assert isinstance(record0, FilledPathsRecord)

        assert len(record0.paths) == 1, "hole should be removed"


class TestFilledPathsHoleDetectionMetadata:
    def test_filled_paths_record_defaults_to_hole_detection(self):
        square = NumpyPath2d(ezdxf.path.rect(10, 10))
        record = FilledPathsRecord((square,))
        assert record.detect_holes is True

    @pytest.mark.parametrize("dxftype", ["TEXT", "MTEXT", "ATTRIB", "ATTDEF"])
    def test_recorder_preserves_text_winding(self, dxftype: str):
        recorder = Recorder()
        entity = factory.new(dxftype)
        assert isinstance(entity, DXFGraphic)
        square = NumpyPath2d(ezdxf.path.rect(10, 10))
        recorder.enter_entity(entity, Properties())
        recorder.draw_filled_paths([square], BackendProperties())
        recorder.exit_entity(entity)

        record = recorder.records[0]
        assert isinstance(record, FilledPathsRecord)
        assert record.detect_holes is False

    def test_recorder_detects_hatch_holes_and_default_context(self):
        recorder = Recorder()
        square = NumpyPath2d(ezdxf.path.rect(10, 10))
        hatch = factory.new("HATCH")
        assert isinstance(hatch, DXFGraphic)

        recorder.enter_entity(hatch, Properties())
        recorder.draw_filled_paths([square], BackendProperties())
        recorder.exit_entity(hatch)
        recorder.draw_filled_paths([square], BackendProperties())

        rec0, rec1 = recorder.records
        assert isinstance(rec0, FilledPathsRecord) and rec0.detect_holes is True
        assert isinstance(rec1, FilledPathsRecord) and rec1.detect_holes is True

    def test_nested_entity_restores_parent_fill_rule(self):
        recorder = Recorder()
        square = NumpyPath2d(ezdxf.path.rect(10, 10))
        hatch = factory.new("HATCH")
        text = factory.new("TEXT")
        assert isinstance(hatch, DXFGraphic) and isinstance(text, DXFGraphic)

        recorder.enter_entity(hatch, Properties())
        recorder.enter_entity(text, Properties())
        recorder.draw_filled_paths([square], BackendProperties())
        recorder.exit_entity(text)
        recorder.draw_filled_paths([square], BackendProperties())
        recorder.exit_entity(hatch)

        rec_text, rec_hatch = recorder.records
        assert (
            isinstance(rec_text, FilledPathsRecord) and rec_text.detect_holes is False
        )
        assert (
            isinstance(rec_hatch, FilledPathsRecord) and rec_hatch.detect_holes is True
        )

    def test_replay_copy_and_crop_preserve_fill_rule(self, msp, frontend):
        msp.add_text(
            "A", dxfattribs={"style": "DEJAVU", "insert": (10, 10), "height": 20}
        )
        hatch = msp.add_hatch(color=1)
        hatch.paths.add_polyline_path(
            [(0, 0), (50, 0), (50, 50), (0, 50)], is_closed=True
        )
        frontend.draw_entities(msp)

        copied_player = frontend.out.player().copy()
        copied_player.crop_rect((5, 5), (40, 40), 0.5)

        target_recorder = Recorder()
        copied_player.replay(
            target_recorder,
            override=lambda props: Override(properties=props, is_visible=True),
        )
        fill_rules = [
            rec.detect_holes
            for rec in target_recorder.records
            if isinstance(rec, FilledPathsRecord)
        ]
        assert fill_rules == [False, True]

    def test_replay_to_custom_backend_without_context_mixin(self):
        class MinimalCustomBackend(BackendInterface):
            def __init__(self) -> None:
                self.filled_calls: list[
                    tuple[tuple[NumpyPath2d, ...], BackendProperties]
                ] = []

            def configure(self, config) -> None:
                pass

            def enter_entity(self, entity, properties) -> None:
                pass

            def exit_entity(self, entity) -> None:
                pass

            def set_background(self, color) -> None:
                pass

            def draw_point(self, pos, properties) -> None:
                pass

            def draw_line(self, start, end, properties) -> None:
                pass

            def draw_solid_lines(self, lines, properties) -> None:
                pass

            def draw_path(self, path, properties) -> None:
                pass

            def draw_filled_paths(self, paths, properties) -> None:
                self.filled_calls.append((tuple(paths), properties))

            def draw_filled_polygon(self, points, properties) -> None:
                pass

            def draw_image(self, image_data, properties) -> None:
                pass

            def clear(self) -> None:
                pass

            def finalize(self) -> None:
                pass

        recorder = Recorder()
        text = factory.new("TEXT")
        assert isinstance(text, DXFGraphic)
        square = NumpyPath2d(ezdxf.path.rect(10, 10))
        recorder.enter_entity(text, Properties())
        recorder.draw_filled_paths([square], BackendProperties())
        recorder.exit_entity(text)

        custom = MinimalCustomBackend()
        assert not isinstance(custom, _FilledPathContext)
        recorder.player().replay(custom)
        assert len(custom.filled_calls) == 1

    def test_filled_path_context_restores_override_after_exception(self):
        recorder = Recorder()
        assert recorder._detect_holes_override is None
        with filled_path_context(recorder, detect_holes=True):
            assert recorder._detect_holes_override is True
            with pytest.raises(RuntimeError):
                with filled_path_context(recorder, detect_holes=False):
                    assert recorder._detect_holes_override is False
                    raise RuntimeError("boom")
            assert recorder._detect_holes_override is True
        assert recorder._detect_holes_override is None

    def test_legacy_unpickled_recorder_initializes_stack(self):
        legacy = Recorder()
        legacy_state = dict(legacy.__dict__)
        del legacy_state["_detect_holes_stack"]

        restored = Recorder.__new__(Recorder)
        restored.__setstate__(legacy_state)
        roundtripped = pickle.loads(pickle.dumps(restored))

        text = factory.new("TEXT")
        assert isinstance(text, DXFGraphic)
        square = NumpyPath2d(ezdxf.path.rect(10, 10))
        roundtripped.enter_entity(text, Properties())
        roundtripped.draw_filled_paths([square], BackendProperties())
        roundtripped.exit_entity(text)

        rec = roundtripped.records[0]
        assert isinstance(rec, FilledPathsRecord) and rec.detect_holes is False

    def test_draw_entity_exception_still_exits_entity_on_recorder(
        self, msp, ctx, monkeypatch
    ):
        recorder = Recorder()
        fe = Frontend(ctx, recorder)
        text = msp.add_text("A", dxfattribs={"style": "DEJAVU", "height": 2})

        def boom(*args, **kwargs):
            raise RuntimeError("draw failed")

        monkeypatch.setattr(fe, "draw_text_entity_2d", boom)
        with pytest.raises(RuntimeError, match="draw failed"):
            fe.draw_entity(text, ctx.resolve_all(text))

        assert recorder._detect_holes_stack == []
        square = NumpyPath2d(ezdxf.path.rect(10, 10))
        recorder.draw_filled_paths([square], BackendProperties())
        rec = recorder.records[0]
        assert isinstance(rec, FilledPathsRecord) and rec.detect_holes is True
