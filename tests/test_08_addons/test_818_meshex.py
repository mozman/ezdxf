#  Copyright (c) 2022, Manfred Moitzi
#  License: MIT License

import pytest
from ezdxf.addons import meshex
from ezdxf.render import MeshBuilder, MeshVertexMerger
from ezdxf.render.forms import cube, cylinder
from ezdxf.version import __version__


class TestStlLoader:
    def test_empty_file_returns_empty_mesh(self):
        mesh = meshex.stl_loads("")
        assert len(mesh.vertices) == 0

    def test_load_a_single_face(self):
        """This is the minimum required format accuracy the parser needs"""
        mesh = meshex.stl_loads("vertex 0 0 0\nvertex 1 0 0\nvertex 1 1 0\nendloop\n")
        assert mesh.vertices[0] == (0, 0, 0)
        assert mesh.vertices[1] == (1, 0, 0)
        assert mesh.vertices[2] == (1, 1, 0)
        assert mesh.faces[0] == (0, 1, 2)

    def test_load_tab_indented_triangle(self):
        mesh = meshex.stl_loads(STL_SINGLE_TRIANGLE.replace("  ", "\t"))
        assert mesh.vertices == [(0, 0, 0), (1, 0, 0), (1, 1, 0)]
        assert mesh.faces == [(0, 1, 2)]

    def test_parsing_error_too_few_axis(self):
        with pytest.raises(meshex.ParsingError):
            meshex.stl_loads("vertex 0 0")

    def test_parsing_error_invalid_coordinate_format(self):
        with pytest.raises(meshex.ParsingError):
            meshex.stl_loads("vertex 0, 0, 0")

    def test_parsing_error_invalid_floats(self):
        with pytest.raises(meshex.ParsingError):
            meshex.stl_loads("vertex 0 0 z")

    def test_binary_buffer_too_short_for_header(self):
        # a buffer shorter than the 84-byte binary STL header should raise
        # ParsingError (as the docstring promises), not a raw struct.error
        with pytest.raises(meshex.ParsingError):
            meshex.stl_loadb(b"\x00" * 20)

    def test_read_binary_file_with_solid_header(self, tmp_path):
        # Some CAD applications write binary STL files with a header that
        # starts with "solid".
        data = meshex.stl_dumpb(cube())
        header = b"solid cube".ljust(80)
        filename = tmp_path / "cube.stl"
        filename.write_bytes(header + data[80:])
        mesh = meshex.stl_readfile(filename)
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 12

    def test_read_binary_file_with_solid_header_and_trailing_bytes(self, tmp_path):
        data = meshex.stl_dumpb(cube())
        header = b"solid cube".ljust(80)
        filename = tmp_path / "cube.stl"
        filename.write_bytes(header + data[80:] + b"\n")
        mesh = meshex.stl_readfile(filename)
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 12

    def test_read_ascii_file(self, tmp_path):
        filename = tmp_path / "cube.stl"
        filename.write_text(meshex.stl_dumps(cube()))
        mesh = meshex.stl_readfile(filename)
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 12


OFF_VALID_1 = """OFF
# just a comment
8 6 0
-0.500000 -0.500000 0.500000  #  ignor this
0.500000 -0.500000 0.500000
-0.500000 0.500000 0.500000
0.500000 0.500000 0.500000
-0.500000 0.500000 -0.500000
0.500000 0.500000 -0.500000
-0.500000 -0.500000 -0.500000
0.500000 -0.500000 -0.500000
4 0 1 3 2  # ignore this
4 2 3 5 4
4 4 5 7 6
4 6 7 1 0
4 1 7 5 3
4 6 0 2 4
"""

OFF_VALID_2 = """OFF 8 6 0  # ignore this
-0.500000 -0.500000 0.500000  #  ignore this
0.500000 -0.500000 0.500000
-0.500000 0.500000 0.500000
0.500000 0.500000 0.500000
-0.500000 0.500000 -0.500000
0.500000 0.500000 -0.500000
-0.500000 -0.500000 -0.500000
0.500000 -0.500000 -0.500000
4 0 1 3 2  # ignore this
4 2 3 5 4
4 4 5 7 6
4 6 7 1 0
4 1 7 5 3
4 6 0 2 4


# ignore this
"""


class TestOFFLoader:
    @pytest.mark.parametrize("data", [OFF_VALID_1, OFF_VALID_2])
    def test_valid_data(self, data):
        mesh = meshex.off_loads(data)
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 6

    def test_minimal_data(self):
        mesh = meshex.off_loads("3 1 0\n0 0 0\n 0 1 0\n1 1 0\n3 0 1 2")
        assert len(mesh.vertices) == 3
        assert len(mesh.faces) == 1

    def test_header_with_tab_separator(self):
        mesh = meshex.off_loads("OFF\t3 1 0\n0 0 0\n0 1 0\n1 1 0\n3 0 1 2")
        assert len(mesh.vertices) == 3
        assert len(mesh.faces) == 1

    def test_empty_mesh_data(self):
        mesh = meshex.off_loads("OFF\n0 0 0\n")
        assert len(mesh.vertices) == 0
        assert len(mesh.faces) == 0

    def test_ignores_tab_only_line(self):
        mesh = meshex.off_loads("OFF\n3 1 0\n0 0 0\n1 0 0\n0 1 0\n\t\n3 0 1 2\n")
        assert len(mesh.vertices) == 3
        assert mesh.faces == [(0, 1, 2)]

    def test_inline_comment_on_header_line(self):
        mesh = meshex.off_loads(
            "OFF # generated\n3 1 0\n0 0 0\n0 1 0\n1 1 0\n3 0 1 2\n"
        )
        assert len(mesh.faces) == 1

    def test_vertex_with_inline_comment(self):
        mesh = meshex.off_loads("OFF\n3 1 0\n0 0 0 # p0\n0 1 0\n1 1 0\n3 0 1 2\n")
        assert len(mesh.vertices) == 3

    @pytest.mark.parametrize("variant", ["COFF", "NOFF", "4OFF", "nOFF", "STOFF"])
    def test_unsupported_off_variant(self, variant):
        data = f"{variant}\n3 1 0\n0 0 0\n0 1 0\n1 1 0\n3 0 1 2\n"
        with pytest.raises(meshex.ParsingError, match="unsupported OFF variant"):
            meshex.off_loads(data)

    def test_lowercase_off_keyword_is_invalid(self):
        data = "off\n3 1 0\n0 0 0\n0 1 0\n1 1 0\n3 0 1 2\n"
        with pytest.raises(meshex.ParsingError) as exc_info:
            meshex.off_loads(data)
        assert "variant" not in str(exc_info.value)

    @pytest.mark.parametrize(
        "data",
        [
            "OFF 3 1 0 0 0 0 1 0 0 0 1 3 0 1 2",  # tokens on one line
            "OFF\n3 1 0\n0 0 0 0 1 0\n1 1 0\n3 0 1 2\n",  # two vertices per line
        ],
    )
    @pytest.mark.xfail(
        strict=True, reason="line-based parser does not support free-format OFF data"
    )
    def test_free_format_is_not_supported(self, data):
        meshex.off_loads(data)

    @pytest.mark.parametrize(
        "data",
        [
            "",  # no data
            "OFF",  # no data
            "OFF\n3\n",  # missing face count
            "OFF 8 6 0",  # invalid data count
            "OFF 8 6 0\n1 2 3",  # invalid data count
            "OFF 3 1 0\n0 0 0\n0 1 0\n1 1 0\n",  # missing face line
            "OFF\n3 1 0\n0 0 0\n1 0 0\n0 1 0\n\t\n",  # tab-only line instead of face
            "OFF 3 1 0\n0 0 0\n0 1 0\n",  # missing vertex and face lines
            "OFF\n-1 0 0\n",  # negative vertex count
            "OFF\n0 -1 0\n",  # negative face count
            "OFF3 1 0\n0 0 0\n0 1 0\n1 1 0\n3 0 1 2\n",  # missing header separator
            "OFF 3 1 0\n0 0 0\n 0 0 0\n0 0 Z\n3 0 1 2\n ",  # vertex parsing error
            "OFF 3 1 0\n0 0 0\n 0 0 0\n0 0\n3 0 1 2\n ",  # vertex parsing error
            "OFF 1 1 0\n0 0 0\n0\n",  # zero-vertex face
            "OFF 1 1 0\n0 0 0\n1 0\n",  # one-vertex face
            "OFF 2 1 0\n0 0 0\n0 1 0\n2 0 1\n",  # two-vertex face
            "OFF 3 1 0\n0 0 0\n0 1 0\n1 1 0\n3 -1 1 2\n",  # negative face index
            "OFF 3 1 0\n0 0 0\n0 1 0\n1 1 0\n3 0 1 9\n",  # index out of range
            "OFF 3 1 0\n0 0 0\n0 1 0\n1 1 0\n4 0 1 2\n",  # too few indices
            "OFF 3 1 0\n0 0 0\n 0 0 0\n0 0 0\n-1\n ",  # negative face vertex count
            "OFF 3 1 0\n0 0 0\n 0 0 0\n0 0 0\n3 0 1\n ",  # face parsing error
            "OFF 3 1 0\n0 0 0\n 0 0 0\n0 0 0\n3 0 1 z\n ",  # face parsing error
        ],
    )
    def test_parsing_error_invalid_data_raises_parsing_error(self, data):
        with pytest.raises(meshex.ParsingError):
            meshex.off_loads(data)


class TestOBJLoader:
    def test_empty_file_returns_empty_mesh(self):
        meshes = meshex.obj_loads("")
        assert len(meshes) == 0

    @pytest.mark.parametrize(
        "s",
        [
            "v 0 0 0\nv 1 0 0\nv 1 1 0\nf 1 2 3\n",
            "g\nv 0 0 0\nv 1 0 0\nv 1 1 0\ng\nf 1 2 3\n",
        ],
    )
    def test_load_a_single_face(self, s):
        meshes = meshex.obj_loads(s)  # OBJ is 1-indexed
        mesh = meshes[0]
        assert mesh.vertices[0] == (0, 0, 0)
        assert mesh.vertices[1] == (1, 0, 0)
        assert mesh.vertices[2] == (1, 1, 0)
        assert mesh.faces[0] == (0, 1, 2)

    @pytest.mark.parametrize("index", [0, -4, 4])
    def test_invalid_vertex_index(self, index):
        data = f"v 1 0 0\nv 0 1 0\nv 0 0 1\nf 1 2 {index}\n"
        with pytest.raises(meshex.ParsingError, match="OBJ face index error.*line 4"):
            meshex.obj_loads(data)

    def test_relative_indices_use_vertices_so_far(self):
        data = "v 1 0 0\nv 0 1 0\nv 0 0 1\nf -3 -2 -1\nv 2 2 2\n"
        mesh = meshex.obj_loads(data)[0]
        assert mesh.vertices == [(1, 0, 0), (0, 1, 0), (0, 0, 1)]

    def test_parsing_error_too_few_axis(self):
        with pytest.raises(meshex.ParsingError):
            meshex.obj_loads("v 0 0")

    def test_parsing_error_invalid_coordinate_format(self):
        with pytest.raises(meshex.ParsingError):
            meshex.obj_loads("v 0, 0, 0")

    def test_parsing_error_invalid_floats(self):
        with pytest.raises(meshex.ParsingError):
            meshex.obj_loads("v 0 0 z")

    def test_ignores_texture_coordinates(self):
        # "vt" (texture coordinate) lines are valid OBJ data and must be
        # ignored, not parsed as "v" (vertex) lines
        meshes = meshex.obj_loads(
            "v 0 0 0\nv 1 0 0\nv 1 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nf 1 2 3\n"
        )
        mesh = meshes[0]
        assert mesh.vertices[0] == (0, 0, 0)
        assert mesh.vertices[1] == (1, 0, 0)
        assert mesh.vertices[2] == (1, 1, 0)
        assert mesh.faces[0] == (0, 1, 2)

    def test_ignores_vertex_normals(self):
        # "vn" (vertex normal) lines must not be counted as geometry vertices,
        # otherwise they shift the 1-based vertex index and corrupt the faces
        meshes = meshex.obj_loads(
            "v 0 0 0\nvn 0 0 1\nv 1 0 0\nvn 0 0 1\nv 1 1 0\nvn 0 0 1\nf 1 2 3\n"
        )
        mesh = meshes[0]
        assert mesh.vertices[0] == (0, 0, 0)
        assert mesh.vertices[1] == (1, 0, 0)
        assert mesh.vertices[2] == (1, 1, 0)
        assert mesh.faces[0] == (0, 1, 2)


STL_SINGLE_TRIANGLE = f"""solid STL generated by ezdxf {__version__}
  facet normal 0.0 0.0 1.0
    outer loop
      vertex 0.0 0.0 0.0
      vertex 1.0 0.0 0.0
      vertex 1.0 1.0 0.0
    endloop
  endfacet
endsolid
"""


class TestSTLDumpString:
    def test_single_face(self):
        mesh = MeshBuilder()
        mesh.add_face([(0, 0), (1, 0), (1, 1)])
        result = meshex.stl_dumps(mesh)
        assert result == STL_SINGLE_TRIANGLE

    def test_dump_and_load_cube_ascii(self):
        mesh = meshex.stl_loads(meshex.stl_dumps(cube()))
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 12

    def test_dump_and_load_cube_binary(self):
        mesh = meshex.stl_loadb(meshex.stl_dumpb(cube()))
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 12


OFF_SINGLE_TRIANGLE = """OFF
3 1 0
0.0 0.0 0.0
1.0 0.0 0.0
1.0 1.0 0.0
3 0 1 2
"""


class TestOFFDumpString:
    def test_single_face(self):
        mesh = MeshBuilder()
        mesh.add_face([(0, 0), (1, 0), (1, 1)])
        result = meshex.off_dumps(mesh)
        assert result == OFF_SINGLE_TRIANGLE

    def test_dump_and_load_cube(self):
        mesh = meshex.off_loads(meshex.off_dumps(cube()))
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 6

    def test_dump_roundtrip_with_two_vertex_faces(self):
        mesh = meshex.off_loads(meshex.off_dumps(cylinder(1, 1, 8)))
        assert len(mesh.faces) == 1

    def test_dump_header_matches_written_faces(self):
        mesh = cylinder(1, 1, 8)
        data = meshex.off_dumps(mesh)
        lines = data.strip().split("\n")
        n_vertices = int(lines[1].split()[0])
        n_faces = int(lines[1].split()[1])
        assert n_vertices == len(mesh.vertices)
        assert n_faces == len(lines) - 2 - n_vertices

    def test_dump_empty_mesh_roundtrip(self):
        mesh = meshex.off_loads(meshex.off_dumps(MeshVertexMerger()))
        assert len(mesh.vertices) == 0
        assert len(mesh.faces) == 0

    def test_dump_skips_degenerate_closed_face(self):
        mesh = MeshVertexMerger()
        mesh.add_face([(0, 0, 0), (1, 0, 0), (0, 0, 0)])
        data = meshex.off_dumps(mesh)
        assert "2 0 1" not in data
        result = meshex.off_loads(data)
        assert len(result.faces) == 0


OBJ_SINGLE_TRIANGLE = f"""# OBJ generated by ezdxf {__version__}
v 0.0 0.0 0.0
v 1.0 0.0 0.0
v 1.0 1.0 0.0
f 1 2 3
"""


class TestOBJDumpString:
    def test_single_face(self):
        mesh = MeshBuilder()
        mesh.add_face([(0, 0), (1, 0), (1, 1)])
        result = meshex.obj_dumps(mesh)
        assert result == OBJ_SINGLE_TRIANGLE

    def test_dump_and_load_cube(self):
        mesh = meshex.obj_loads(meshex.obj_dumps(cube()))[0]
        assert len(mesh.vertices) == 8
        assert len(mesh.faces) == 6


OPENSCAD_SINGLE_TRIANGLE = """polyhedron(points = [
  [0.0, 0.0, 0.0],
  [1.0, 0.0, 0.0],
  [1.0, 1.0, 0.0],
], faces = [
  [0, 1, 2],
], convexity = 10);
"""

OPENSCAD_INVERTED_CUBE = """polyhedron(points = [
  [-0.5, -0.5, -0.5],
  [0.5, -0.5, -0.5],
  [0.5, 0.5, -0.5],
  [-0.5, 0.5, -0.5],
  [-0.5, -0.5, 0.5],
  [0.5, -0.5, 0.5],
  [0.5, 0.5, 0.5],
  [-0.5, 0.5, 0.5],
], faces = [
  [1, 2, 3, 0],
  [5, 6, 2, 1],
  [2, 6, 7, 3],
  [3, 7, 4, 0],
  [4, 5, 1, 0],
  [7, 6, 5, 4],
], convexity = 10);
"""


class TestOpenSCADDumpString:
    def test_single_face(self):
        mesh = MeshBuilder()
        mesh.add_face([(0, 0), (1, 0), (1, 1)])
        result = meshex.scad_dumps(mesh)
        assert result == OPENSCAD_SINGLE_TRIANGLE

    def test_inverted_cube(self):
        """OpenSCAD expects inward pointing normals, make sure to flip normals
        before exporting to OpenSCAD! The import by OpenSCAD works also with
        outwards pointing normals but boolean operations will fail.
        """
        mesh = cube()
        mesh.flip_normals()
        result = meshex.scad_dumps(mesh)
        assert result == OPENSCAD_INVERTED_CUBE


def test_ifc_guid_compression():
    guid_hex = "a1207e36d39f4c629e6544dc9d6e27c9"
    ifc_guid = meshex._guid_compress(guid_hex)
    assert len(ifc_guid) == 22
    assert ifc_guid == "2X87usqvzCOfvbHDoTRYV9"


@pytest.mark.parametrize(
    "layer, expected",
    [
        ("MeshExport", "MeshExport"),
        ("Bob's", "Bob''s"),
        ("A\\B", "A\\\\B"),
        ("Wände", "W\\X2\\00E4\\X0\\nde"),
        ("壁 1", "\\X2\\58C1\\X0\\ 1"),
        ("😀ä", "\\X4\\0001F600\\X0\\\\X2\\00E4\\X0\\"),
        ("\udcfc", "\\X2\\003F\\X0\\"),
    ],
)
def test_ifc_layer_name_encoding(layer, expected):
    result = meshex.ifc4_dumps(cube(), layer=layer)
    assert f"IFCPRESENTATIONLAYERWITHSTYLE('{expected}'," in result


class TestRecords:
    @pytest.fixture
    def records(self):
        return meshex.Records()

    def test_add_record_returns_record_number(self, records):
        rec = records.add("IFCSHAPEREPRESENTATION(#31,'Body','Brep',#32);")
        assert rec == "#1"
        assert records.prev_num == 0
        assert records.last_num == 1
        assert records.next_num == 2

    def test_add_record_check_expected_record_number(self, records):
        with pytest.raises(ValueError):
            records.add("IFCSHAPEREPRESENTATION(#31,'Body','Brep',#32);", 7)

    def test_update_one_tag(self, records):
        records.add("IFCSHAPEREPRESENTATION($ENTITY$);")
        rec = records.add("IFCENTITY();")
        records.update_all("$ENTITY$", rec)
        assert records.get(1) == "IFCSHAPEREPRESENTATION(#2);"

    def test_update_multiple_tags(self, records):
        records.add("IFCSHAPEREPRESENTATION($ENTITY$,$XREF$);")
        rec1 = records.add("IFCENTITY();")
        rec2 = records.add("IFCXREF();")
        records.update_all("$ENTITY$", rec1)
        records.update_all("$XREF$", rec2)
        assert records.get(1) == "IFCSHAPEREPRESENTATION(#2,#3);"

    def test_dumps(self, records):
        records.add("IFCTAG1();")
        records.add("IFCTAG2();")
        assert records.dumps() == "#1= IFCTAG1();\n#2= IFCTAG2();"


if __name__ == "__main__":
    pytest.main([__file__])
