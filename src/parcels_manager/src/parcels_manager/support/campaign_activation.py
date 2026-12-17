from __future__ import annotations

import json
import logging
from decimal import Decimal, InvalidOperation
from typing import Any

from support.cadastre_lookup import (
    CadastreServiceError,
    lookup_cadastral_reference,
)
from support.procedures_calls import sync_active_parcel_from_json


LEGACY_DEFAULT_PROVINCE = "Valladolid"


def _positive_integer(value: Any, label: str, parcel_name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"'{label}' is invalid for parcel '{parcel_name}'.")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.strip().isdigit():
        parsed = int(value.strip())
    else:
        raise ValueError(f"'{label}' is invalid for parcel '{parcel_name}'.")

    if parsed <= 0:
        raise ValueError(f"'{label}' must be positive for parcel '{parcel_name}'.")
    return parsed


def _positive_surface(value: Any, parcel_name: str) -> float:
    try:
        surface = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Surface is invalid for parcel '{parcel_name}'.") from None

    if not surface.is_finite() or surface <= 0:
        raise ValueError(f"Surface must be positive for parcel '{parcel_name}'.")
    return float(surface)


def _campaign_crops(value: Any, parcel_name: str) -> tuple[bool, str | None]:
    if not isinstance(value, dict):
        raise ValueError(f"Campaign crop data is invalid for parcel '{parcel_name}'.")

    crops: dict[str, float] = {}
    for crop, raw_surface in value.items():
        if crop is None or str(crop).strip().lower() in {"", "none", "null"}:
            continue

        try:
            crop_surface = Decimal(str(raw_surface))
        except (InvalidOperation, ValueError):
            raise ValueError(
                f"Crop surface is invalid for parcel '{parcel_name}'."
            ) from None

        if not crop_surface.is_finite() or crop_surface < 0:
            raise ValueError(
                f"Crop surface is invalid for parcel '{parcel_name}'."
            )
        if crop_surface > 0:
            crops[str(crop).strip()] = float(crop_surface)

    if not crops:
        return False, None
    return False, json.dumps(crops, ensure_ascii=False, separators=(",", ":"))


def _campaign_records(
    exploitation_data: dict[str, Any],
    season_year: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    if not exploitation_data:
        raise ValueError("The exploitation contains no parcels.")

    records: list[dict[str, Any]] = []
    province_defaulted: list[str] = []
    business_keys: dict[tuple[str, str, int, int], str] = {}

    for parcel_name, parcel_data in exploitation_data.items():
        if not isinstance(parcel_data, dict):
            raise ValueError(f"Parcel data is invalid for '{parcel_name}'.")

        location = parcel_data.get("localizacion")
        if not isinstance(location, dict):
            raise ValueError(f"Cadastral location is missing for '{parcel_name}'.")

        municipality = location.get("municipio")
        if not isinstance(municipality, str) or not municipality.strip():
            raise ValueError(f"Municipality is missing for '{parcel_name}'.")

        province = location.get("provincia")
        if province is None or (isinstance(province, str) and not province.strip()):
            province = LEGACY_DEFAULT_PROVINCE
            province_defaulted.append(parcel_name)
        elif not isinstance(province, str):
            raise ValueError(f"Province is invalid for '{parcel_name}'.")
        province = province.strip()

        seasons = parcel_data.get("temporadas")
        if not isinstance(seasons, dict):
            raise ValueError(f"Season {season_year} is missing for '{parcel_name}'.")
        campaign = seasons.get(str(season_year), seasons.get(season_year))
        if not isinstance(campaign, dict):
            raise ValueError(f"Season {season_year} is missing for '{parcel_name}'.")

        crop_assigned, crop_details = _campaign_crops(campaign, parcel_name)
        well = parcel_data.get("pozo", False)
        rented = parcel_data.get("renta", False)
        if not isinstance(well, bool) or not isinstance(rented, bool):
            raise ValueError(f"Parcel flags are invalid for '{parcel_name}'.")

        polygon = _positive_integer(location.get("poligono"), "polygon", parcel_name)
        parcel = _positive_integer(location.get("parcela"), "parcel", parcel_name)
        municipality = municipality.strip()
        business_key = (
            province.casefold(),
            municipality.casefold(),
            polygon,
            parcel,
        )
        duplicate_name = business_keys.get(business_key)
        if duplicate_name is not None:
            raise ValueError(
                f"Parcels '{duplicate_name}' and '{parcel_name}' share the same "
                "cadastral location."
            )
        business_keys[business_key] = parcel_name

        records.append(
            {
                "parcel_name": parcel_name,
                "province": province,
                "municipality": municipality,
                "polygon": polygon,
                "parcel": parcel,
                "surface_ha": _positive_surface(
                    parcel_data.get("superficie"), parcel_name
                ),
                "well": well,
                "rented": rented,
                "crop_assigned": crop_assigned,
                "crop_details": crop_details,
            }
        )

    return records, province_defaulted


def activate_campaign_from_json(
    exploitation_data: dict[str, Any],
    exploitation_filename: str,
    season_year: int,
    user_id: str,
) -> dict[str, Any]:
    if not isinstance(exploitation_data, dict):
        raise ValueError("Exploitation data must be a JSON object.")
    if (
        not isinstance(exploitation_filename, str)
        or not exploitation_filename.endswith(".json")
        or "/" in exploitation_filename
        or "\\" in exploitation_filename
    ):
        raise ValueError("Exploitation filename must end with '.json'.")
    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("A user identifier is required.")
    if isinstance(season_year, bool) or not isinstance(season_year, int):
        raise ValueError("Season year must be an integer.")
    if not 2000 <= season_year <= 2100:
        raise ValueError("Season year must be between 2000 and 2100.")

    records, province_defaulted = _campaign_records(exploitation_data, season_year)
    parcel_results: list[dict[str, Any]] = []
    failed = 0

    for record in records:
        try:
            cadastral_reference = lookup_cadastral_reference(
                province=record["province"],
                municipality=record["municipality"],
                polygon=record["polygon"],
                parcel=record["parcel"],
            )
        except CadastreServiceError:
            logging.exception(
                "Catastro lookup failed for parcel '%s'.",
                record["parcel_name"],
            )
            cadastral_status = "lookup_error"
        else:
            cadastral_status = "found" if cadastral_reference else "not_found"

        try:
            result = sync_active_parcel_from_json(
                user_id=user_id,
                exploitation_filename=exploitation_filename,
                season_year=season_year,
                province=record["province"],
                municipality=record["municipality"],
                polygon=record["polygon"],
                parcel=record["parcel"],
                parcel_name=record["parcel_name"],
                surface_ha=record["surface_ha"],
                well=record["well"],
                rented=record["rented"],
                crop_assigned=record["crop_assigned"],
                crop_details=record["crop_details"],
            )
        except RuntimeError:
            logging.exception(
                "Failed to activate parcel '%s' for season %s.",
                record["parcel_name"],
                season_year,
            )
            failed += 1
            parcel_results.append(
                {
                    "parcel_name": record["parcel_name"],
                    "status": "database_error",
                    "cadastral_status": cadastral_status,
                }
            )
            continue

        parcel_results.append(
            {
                "parcel_name": record["parcel_name"],
                "status": result["result"],
                "code": result["code"],
                "province": record["province"],
                "cadastral_status": cadastral_status,
            }
        )

    return {
        "status": "partial" if failed else "complete",
        "season_year": season_year,
        "total": len(records),
        "synced": len(records) - failed,
        "failed": failed,
        "province_defaulted": province_defaulted,
        "parcels": parcel_results,
    }
