import json
import logging

import azure.functions as func

from support.campaign_activation import activate_campaign_from_json
from support.cadastre_lookup import (
    CadastreServiceError,
    is_valid_cadastral_reference,
    lookup_cadastral_geometry,
    lookup_cadastral_reference,
)


app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.route(route="health")
def health(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"status": "healthy", "code": 200}),
        status_code=200,
        mimetype="application/json",
    )


@app.route(route="lookup_cadastral_reference", methods=["GET"])
def lookup_cadastral_reference_route(req: func.HttpRequest) -> func.HttpResponse:
    province = req.params.get("province")
    municipality = req.params.get("municipality")
    polygon_value = req.params.get("polygon")
    parcel_value = req.params.get("parcel")

    if not province or not province.strip():
        return func.HttpResponse("Missing or invalid 'province'.", status_code=400)
    if not municipality or not municipality.strip():
        return func.HttpResponse("Missing or invalid 'municipality'.", status_code=400)

    try:
        polygon = int(polygon_value) if polygon_value is not None else 0
        parcel = int(parcel_value) if parcel_value is not None else 0
    except ValueError:
        return func.HttpResponse(
            "Missing or invalid 'polygon' or 'parcel'.",
            status_code=400,
        )
    if polygon <= 0 or parcel <= 0:
        return func.HttpResponse(
            "Missing or invalid 'polygon' or 'parcel'.",
            status_code=400,
        )

    try:
        cadastral_reference = lookup_cadastral_reference(
            province=province.strip(),
            municipality=municipality.strip(),
            polygon=polygon,
            parcel=parcel,
        )
    except CadastreServiceError:
        logging.exception("Cadastre lookup endpoint failed.")
        return func.HttpResponse(
            "Catastro could not complete the parcel lookup.",
            status_code=502,
        )

    return func.HttpResponse(
        json.dumps(
            {
                "status": "found" if cadastral_reference else "not_found",
                "cadastral_reference": cadastral_reference,
            },
            ensure_ascii=False,
        ),
        status_code=200,
        mimetype="application/json",
    )


@app.route(route="get_cadastral_polygon", methods=["GET"])
def get_cadastral_polygon_route(req: func.HttpRequest) -> func.HttpResponse:
    cadastral_reference = req.params.get("refcat")
    if not cadastral_reference or not is_valid_cadastral_reference(
        cadastral_reference.strip().upper()
    ):
        return func.HttpResponse(
            "Missing or invalid 'refcat'.",
            status_code=400,
        )

    try:
        geometry = lookup_cadastral_geometry(cadastral_reference.strip().upper())
    except CadastreServiceError:
        logging.exception("Cadastre geometry endpoint failed.")
        return func.HttpResponse(
            "Catastro could not complete the parcel geometry lookup.",
            status_code=502,
        )

    if geometry is None:
        return func.HttpResponse("Cadastral parcel not found.", status_code=404)

    return func.HttpResponse(
        json.dumps(geometry, ensure_ascii=False),
        status_code=200,
        mimetype="application/json",
    )


@app.route(route="activate_campaign", methods=["POST"])
def activate_campaign_route(req: func.HttpRequest) -> func.HttpResponse:
    try:
        body = req.get_json()
    except ValueError:
        return func.HttpResponse("Invalid JSON request body.", status_code=400)

    if not isinstance(body, dict):
        return func.HttpResponse("Request body must be a JSON object.", status_code=400)
    check = body.get("check")
    if isinstance(check, bool) or check not in (0, "0"):
        return func.HttpResponse("Invalid request.", status_code=401)

    user_id = body.get("user_id")
    exploitation_name = body.get("explotation")
    season_year = body.get("season_year")
    exploitation_data = body.get("file_data")
    if not isinstance(user_id, str) or not user_id.strip():
        return func.HttpResponse("Missing or invalid 'user_id'.", status_code=400)
    if (
        not isinstance(exploitation_name, str)
        or not exploitation_name.endswith(".json")
        or "/" in exploitation_name
        or "\\" in exploitation_name
        or exploitation_name in {".json", "..json"}
    ):
        return func.HttpResponse("Missing or invalid 'explotation'.", status_code=400)
    if isinstance(season_year, bool) or not isinstance(season_year, int):
        return func.HttpResponse("Missing or invalid 'season_year'.", status_code=400)
    if not isinstance(exploitation_data, dict):
        return func.HttpResponse(
            "Invalid 'file_data'. Expected a JSON object.",
            status_code=400,
        )

    try:
        result = activate_campaign_from_json(
            exploitation_data=exploitation_data,
            exploitation_filename=exploitation_name,
            season_year=season_year,
            user_id=user_id.strip(),
        )
    except ValueError as exc:
        return func.HttpResponse(str(exc), status_code=400)

    logging.info(
        "Campaign activation finished for user '%s', exploitation '%s', season %s: %s.",
        user_id,
        exploitation_name,
        season_year,
        result["status"],
    )
    return func.HttpResponse(
        json.dumps(result, ensure_ascii=False),
        status_code=200,
        mimetype="application/json",
    )
