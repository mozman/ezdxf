# Handling the optional height coordinate
- ## Current behavior:
- `GeoProxy.parse()` stores the optional third coordinate as `Vec3.z`.
- `GeoProxy.__geo_interface__` writes 3D positions when any vertex has a nonzero `z`. An all-zero `z` is written as 2D.
- `dxf_entities()` keeps `z` for `Point` entities as `POINT.dxf.location.z`.
- `dxf_entities()` ignores `z` for `LineString`, `Polygon` and `MultiPolygon` output. The output entities are 2D `LWPolyline`, `HATCH` or `MPOLYGON`.
- `dxfattribs={"elevation": ...}` sets the elevation of planar entities. This is the current way to place them at a height.
- `globe_to_map()` and `map_to_globe()` drop `z` because the projection helpers work in 2D.
- ## Background
- RFC 7946 section 3.1.1: the optional third coordinate is altitude or elevation. It is never a bulge or a measure value.
- RFC 7946 section 4: the optional third coordinate is height in meters above or below the WGS 84 ellipsoid. Missing height means local ground or sea level.
- DXF HATCH and MPOLYGON boundary paths contain 2D OCS points plus one elevation value. They cannot store a different height for each vertex.
- DXF LWPOLYLINE is also planar and has one elevation value.
- DXF POINT and 3D POLYLINE can store full 3D coordinates.
- ## Possible future handling
- Decide these points before adding height support to `dxf_entities()`:
- 1. Keep the default behavior safe and explicit.
	- Continue to ignore `z` by default, or add an opt-in option.
	- Do not silently convert GeoJSON height to DXF elevation if the drawing units or coordinate system may not match.
	- Document the behavior in `dxf_entities()` and `GeoProxy.to_dxf_entities()`.
	  
	  2. Handle constant height.
	- For a `LineString` or polygon with one shared `z` value, set the DXF `elevation` attribute when the caller did not provide one.
	- Keep boundary path vertices as `(x, y)`.
	- If the caller sets `dxfattribs["elevation"]`, let the caller value win, or define a clear rule for conflicts.
	- Remember that GeoJSON height uses the WGS 84 ellipsoid. Check that the drawing uses the same vertical reference and units before an automatic conversion.
	  
	  3. Handle varying height.
	- For a `LineString` with different `z` values, create a 3D POLYLINE instead of an LWPOLYLINE.
	- For a `Polygon` with different `z` values, do not create a HATCH or MPOLYGON. These entities cannot represent a non-planar boundary. Raise an error, warn, or convert the polygon rings to 3D POLYLINE outlines when the caller allows it.
	- The GDAL DXF writer follows this model. It writes LWPOLYLINE for constant elevation and 3D POLYLINE for varying elevation. It warns that HATCH cannot represent non-constant elevation.
	  
	  4. Keep projection helpers consistent.
	- `wgs84_4326_to_3395()` and `wgs84_3395_to_4326()` return 2D points.
	- If height must survive `globe_to_map()` or `map_to_globe()`, keep the input `z` value and set it on the result, or document that the projection removes height.
	- Do not treat the third coordinate as a bulge in any path conversion.
	  
	  5. Update documentation and tests.
	- Update the geo add-on tutorial. The line "Elevation is not supported by the geo add-on" is out of date because DXF elevations are exported as GeoJSON height since PR #1329.
	- Add tests for:
		- constant height lines and polygons,
		- varying height lines and polygons,
		- mixed 2D and 3D coordinates,
		- caller-provided `dxfattribs["elevation"]`,
		- `Point` height preservation,
		- `globe_to_map()` and `map_to_globe()` height behavior.
- ## References
- RFC 7946, section 3.1.1: https://www.rfc-editor.org/rfc/rfc7946/#section-3.1.1
- RFC 7946, section 4: https://www.rfc-editor.org/rfc/rfc7946/#section-4
- GDAL DXF driver: https://gdal.org/en/stable/drivers/vector/dxf.html
- DXF boundary path data: https://help.autodesk.com/view/OARX/2024/ENU/?guid=GUID-DC5215D6-E73F-4DFF-8BE9-01CA9610FAEE