from __future__ import annotations

from typing import Any, Mapping

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from support.cloud import AzureSQLManager


def _call_active_parcel_procedure(
    procedure_name: str,
    statement: str,
    parameters: Mapping[str, Any],
) -> list[dict[str, Any]]:
    try:
        with AzureSQLManager().engine.begin() as connection:
            result = connection.execute(text(statement), dict(parameters))
            return [dict(row) for row in result.mappings().all()]
    except SQLAlchemyError as exc:
        raise RuntimeError(
            f"Failed to execute active-parcel procedure '{procedure_name}': {exc}"
        ) from exc


def sync_active_parcel_from_json(
    user_id: str,
    exploitation_filename: str,
    season_year: int,
    province: str,
    municipality: str,
    polygon: int,
    parcel: int,
    parcel_name: str,
    surface_ha: float,
    well: bool,
    rented: bool,
    crop_assigned: bool,
    crop_details: str | None,
) -> dict[str, Any]:
    """Synchronize parcel and crop data without changing field operations or geometry."""
    rows = _call_active_parcel_procedure(
        "sp_sync_active_parcel_from_json",
        """
        EXEC dbo.sp_sync_active_parcel_from_json
            @user_id = :user_id,
            @exploitation_filename = :exploitation_filename,
            @season_year = :season_year,
            @province = :province,
            @municipality = :municipality,
            @polygon = :polygon,
            @parcel = :parcel,
            @parcel_name = :parcel_name,
            @surface_ha = :surface_ha,
            @well = :well,
            @rented = :rented,
            @crop_assigned = :crop_assigned,
            @crop_details = :crop_details
        """,
        {
            "user_id": user_id,
            "exploitation_filename": exploitation_filename,
            "season_year": season_year,
            "province": province,
            "municipality": municipality,
            "polygon": polygon,
            "parcel": parcel,
            "parcel_name": parcel_name,
            "surface_ha": surface_ha,
            "well": well,
            "rented": rented,
            "crop_assigned": crop_assigned,
            "crop_details": crop_details,
        },
    )
    if len(rows) != 1:
        raise RuntimeError("The parcel sync procedure returned an unexpected result.")
    return rows[0]


def get_active_parcels(
    user_id: str,
    exploitation_filename: str,
    season_year: int,
) -> list[dict[str, Any]]:
    """Read active parcels for one user, exploitation and season."""
    return _call_active_parcel_procedure(
        "sp_get_active_parcels",
        """
        EXEC dbo.sp_get_active_parcels
            @user_id = :user_id,
            @exploitation_filename = :exploitation_filename,
            @season_year = :season_year
        """,
        {
            "user_id": user_id,
            "exploitation_filename": exploitation_filename,
            "season_year": season_year,
        },
    )


def refresh_active_parcel_geometry(
    user_id: str,
    code: str,
    geometry_wkt: str,
) -> dict[str, Any]:
    """Persist refreshed cadastral geometry for a parcel."""
    rows = _call_active_parcel_procedure(
        "sp_refresh_active_parcel_geometry",
        """
        EXEC dbo.sp_refresh_active_parcel_geometry
            @user_id = :user_id,
            @code = :code,
            @geometry_wkt = :geometry_wkt
        """,
        {
            "user_id": user_id,
            "code": code,
            "geometry_wkt": geometry_wkt,
        },
    )
    if len(rows) != 1:
        raise RuntimeError("The geometry refresh procedure returned an unexpected result.")
    return rows[0]


def update_active_parcel_work_state(
    user_id: str,
    code: str,
    expected_row_version: bytes,
    plowed: bool,
    fertilizer_1_done: bool,
    fertilizer_1_details: str | None,
    fertilizer_2_done: bool,
    fertilizer_2_details: str | None,
    roller_done: bool,
    phytosanitary_done: bool,
    phytosanitary_details: str | None,
    crop_assigned: bool,
    crop_details: str | None,
) -> dict[str, Any]:
    """Update field operations with optimistic concurrency protection."""
    rows = _call_active_parcel_procedure(
        "sp_update_active_parcel_work_state",
        """
        EXEC dbo.sp_update_active_parcel_work_state
            @user_id = :user_id,
            @code = :code,
            @expected_row_version = :expected_row_version,
            @plowed = :plowed,
            @fertilizer_1_done = :fertilizer_1_done,
            @fertilizer_1_details = :fertilizer_1_details,
            @fertilizer_2_done = :fertilizer_2_done,
            @fertilizer_2_details = :fertilizer_2_details,
            @roller_done = :roller_done,
            @phytosanitary_done = :phytosanitary_done,
            @phytosanitary_details = :phytosanitary_details,
            @crop_assigned = :crop_assigned,
            @crop_details = :crop_details
        """,
        {
            "user_id": user_id,
            "code": code,
            "expected_row_version": expected_row_version,
            "plowed": plowed,
            "fertilizer_1_done": fertilizer_1_done,
            "fertilizer_1_details": fertilizer_1_details,
            "fertilizer_2_done": fertilizer_2_done,
            "fertilizer_2_details": fertilizer_2_details,
            "roller_done": roller_done,
            "phytosanitary_done": phytosanitary_done,
            "phytosanitary_details": phytosanitary_details,
            "crop_assigned": crop_assigned,
            "crop_details": crop_details,
        },
    )
    if len(rows) != 1:
        raise RuntimeError("The work-state procedure returned an unexpected result.")
    return rows[0]
