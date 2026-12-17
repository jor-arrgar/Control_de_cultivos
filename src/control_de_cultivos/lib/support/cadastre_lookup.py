import json
import math
import xml.etree.ElementTree as ET
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


CADASTRE_DNPPP_URL = (
    "https://ovc.catastro.meh.es/OVCServWeb/OVCWcfCallejero/"
    "COVCCallejero.svc/json/Consulta_DNPPP"
)
CADASTRE_WFS_URL = "https://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx"
MAX_CADASTRE_RESPONSE_SIZE = 2_000_000


class CadastreServiceError(RuntimeError):
    pass


def _read_response(request: Request, timeout: int, max_size: int) -> bytes:
    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read(max_size + 1)
    except (URLError, TimeoutError, OSError) as exc:
        raise CadastreServiceError("Catastro could not be reached.") from exc

    if len(body) > max_size:
        raise CadastreServiceError("Catastro returned an oversized response.")
    return body


def _extract_reference(payload: dict[str, Any]) -> str | None:
    result = payload.get("consulta_dnpppResult")
    if not isinstance(result, dict) or not isinstance(result.get("control"), dict):
        raise CadastreServiceError("Catastro returned an invalid reference response.")

    control = result["control"]
    if str(control.get("cuerr", 0)).strip() not in {"", "0"}:
        raise CadastreServiceError("Catastro reported an error for the parcel lookup.")

    bico = result.get("bico")
    if not isinstance(bico, dict):
        return None
    bi_items = bico.get("bi")
    if isinstance(bi_items, dict):
        bi_items = [bi_items]
    if not isinstance(bi_items, list):
        return None

    references: set[str] = set()
    for item in bi_items:
        idbi = item.get("idbi") if isinstance(item, dict) else None
        rc = idbi.get("rc") if isinstance(idbi, dict) else None
        if not isinstance(rc, dict):
            continue
        first_part = rc.get("pc1")
        second_part = rc.get("pc2")
        if isinstance(first_part, str) and isinstance(second_part, str):
            reference = (first_part + second_part).strip().upper()
            if len(reference) == 14:
                references.add(reference)

    if len(references) > 1:
        raise CadastreServiceError(
            "Catastro returned multiple references for the same parcel."
        )
    return next(iter(references), None)


def lookup_cadastral_reference(
    province: str,
    municipality: str,
    polygon: int,
    parcel: int,
) -> str | None:
    query = urlencode(
        {
            "Provincia": province,
            "Municipio": municipality,
            "Poligono": polygon,
            "Parcela": parcel,
        }
    )
    request = Request(
        f"{CADASTRE_DNPPP_URL}?{query}",
        headers={"Accept": "application/json", "User-Agent": "ControlDeCultivos/1.0"},
    )
    body = _read_response(request, timeout=5, max_size=MAX_CADASTRE_RESPONSE_SIZE)
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CadastreServiceError("Catastro returned invalid JSON.") from exc
    if not isinstance(payload, dict):
        raise CadastreServiceError("Catastro returned an invalid response.")
    return _extract_reference(payload)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _coordinates(value: str | None, dimension: int) -> list[list[float]]:
    if not value:
        raise CadastreServiceError("Catastro returned empty geometry coordinates.")
    if dimension != 2:
        raise CadastreServiceError("Catastro returned unsupported geometry dimensions.")

    try:
        values = [float(coordinate) for coordinate in value.split()]
    except ValueError as exc:
        raise CadastreServiceError(
            "Catastro returned invalid geometry coordinates."
        ) from exc
    if (
        not values
        or len(values) % dimension
        or any(not math.isfinite(coordinate) for coordinate in values)
        or any(
            not -90 <= values[index] <= 90
            or not -180 <= values[index + 1] <= 180
            for index in range(0, len(values), dimension)
        )
    ):
        raise CadastreServiceError("Catastro returned invalid geometry coordinates.")
    return [
        [values[index + 1], values[index]]
        for index in range(0, len(values), dimension)
    ]


def _position_dimension(element: ET.Element) -> int:
    try:
        return int(element.get("srsDimension", "2"))
    except ValueError as exc:
        raise CadastreServiceError(
            "Catastro returned invalid geometry dimensions."
        ) from exc


def _parse_cadastral_geometry(root: ET.Element) -> dict[str, Any] | None:
    if _local_name(root.tag) != "FeatureCollection":
        raise CadastreServiceError("Catastro returned an invalid WFS response.")

    feature = next(
        (node for node in root.iter() if _local_name(node.tag) == "CadastralParcel"),
        None,
    )
    if feature is None:
        if root.get("numberMatched") == "0" or root.get("numberReturned") == "0":
            return None
        raise CadastreServiceError("Catastro returned no cadastral parcel feature.")

    spatial_elements = [
        node
        for node in feature.iter()
        if _local_name(node.tag) in {"MultiSurface", "Surface", "Point"}
    ]
    if not spatial_elements or any(
        not (
            (srs_name := node.get("srsName"))
            and (
                srs_name.upper().replace("::", ":").endswith(":4326")
                or srs_name.endswith("/4326")
            )
        )
        for node in spatial_elements
    ):
        raise CadastreServiceError(
            "Catastro returned geometry in an unsupported coordinate system."
        )

    patches = [
        node for node in feature.iter() if _local_name(node.tag) == "PolygonPatch"
    ]
    polygons: list[list[list[list[float]]]] = []
    for patch in patches:
        rings: list[list[list[float]]] = []
        for boundary in patch.iter():
            if _local_name(boundary.tag) not in {"exterior", "interior"}:
                continue
            pos_list = next(
                (node for node in boundary.iter() if _local_name(node.tag) == "posList"),
                None,
            )
            if pos_list is None:
                raise CadastreServiceError(
                    "Catastro returned a polygon without ring coordinates."
                )
            ring = _coordinates(
                pos_list.text,
                _position_dimension(pos_list),
            )
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise CadastreServiceError("Catastro returned an invalid polygon ring.")
            rings.append(ring)
        if not rings:
            raise CadastreServiceError("Catastro returned an empty polygon.")
        polygons.append(rings)

    point = next(
        (node for node in feature.iter() if _local_name(node.tag) == "Point"),
        None,
    )
    position = (
        next((node for node in point.iter() if _local_name(node.tag) == "pos"), None)
        if point is not None
        else None
    )
    if not polygons or position is None:
        raise CadastreServiceError(
            "Catastro returned an incomplete cadastral geometry."
        )
    reference_point = _coordinates(
        position.text,
        _position_dimension(position),
    )
    if len(reference_point) != 1:
        raise CadastreServiceError("Catastro returned an invalid reference point.")

    area_value_element = next(
        (node for node in feature.iter() if _local_name(node.tag) == "areaValue"),
        None,
    )
    if area_value_element is None or not area_value_element.text:
        raise CadastreServiceError("Catastro returned no parcel area value.")
    try:
        area_value = float(area_value_element.text)
    except ValueError as exc:
        raise CadastreServiceError("Catastro returned an invalid parcel area.") from exc
    if not math.isfinite(area_value) or area_value < 0:
        raise CadastreServiceError("Catastro returned an invalid parcel area.")
    if area_value.is_integer():
        area_value = int(area_value)

    if len(polygons) == 1:
        polygon: dict[str, Any] = {"type": "Polygon", "coordinates": polygons[0]}
    else:
        polygon = {"type": "MultiPolygon", "coordinates": polygons}

    return {
        "areaValue": area_value,
        "polygon": polygon,
        "referencePoint": {
            "type": "Point",
            "coordinates": reference_point[0],
        },
    }


def _lookup_geometry(cadastral_reference: str) -> dict[str, Any] | None:
    query = urlencode(
        {
            "service": "WFS",
            "version": "2",
            "request": "GetFeature",
            "STOREDQUERY_ID": "GetParcel",
            "refcat": cadastral_reference,
            "srsname": "EPSG::4326",
        }
    )
    request = Request(
        f"{CADASTRE_WFS_URL}?{query}",
        headers={
            "Accept": "application/gml+xml, application/xml",
            "User-Agent": "ControlDeCultivos/1.0",
        },
    )
    body = _read_response(
        request,
        timeout=10,
        max_size=MAX_CADASTRE_RESPONSE_SIZE,
    )
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise CadastreServiceError("Catastro returned invalid XML.") from exc
    return _parse_cadastral_geometry(root)


def get_parcel_info(
    province: str,
    municipality: str,
    polygon: int,
    parcel: int,
) -> dict[str, Any]:
    cadastral_reference = lookup_cadastral_reference(
        province,
        municipality,
        polygon,
        parcel,
    )
    if cadastral_reference is None:
        return {"status": "not_found", "cadastral_reference": None}

    geometry = _lookup_geometry(cadastral_reference)
    if geometry is None:
        return {
            "status": "geometry_not_found",
            "cadastral_reference": cadastral_reference,
        }
    return {
        "status": "found",
        "cadastral_reference": cadastral_reference,
        **geometry,
    }
