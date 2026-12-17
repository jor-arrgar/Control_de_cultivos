# Parcels Manager

Separate Azure Functions app for parcel and campaign operations. FastAPI sends
the user ID, exploitation JSON, filename, and season; this Function app writes
campaign parcels to Azure SQL and checks cadastral references using Catastro's
`Consulta_DNPPP` service. It does not access Blob Storage.

Set `SQL_CONNSTRING` for Azure SQL access. Local development uses the Azure
identity available through `DefaultAzureCredential` and Azure Functions Core
Tools:

```bash
uv sync --locked
uv run func start --port 7072
```

The database scripts in `../database/` must be applied before activating
campaigns. Legacy parcel JSON without a province uses `Valladolid` for SQL and
the cadastral lookup only; no province or geometry is added to the JSON.

## Look up a cadastral reference

The `GET /api/lookup_cadastral_reference` endpoint queries Catastro directly.
Provide `province`, `municipality`, `polygon`, and `parcel` as query parameters:

```bash
curl --get "http://localhost:7072/api/lookup_cadastral_reference" \
  --data-urlencode "province=Valladolid" \
  --data-urlencode "municipality=Medina del Campo" \
  --data-urlencode "polygon=1" \
  --data-urlencode "parcel=1"
```

Replace the example location with the parcel's cadastral location. A successful
response has `status` set to `found` and includes `cadastral_reference`, or has
`status` set to `not_found` with a `null` reference. Invalid parameters return
HTTP 400; failures communicating with Catastro return HTTP 502.

## Get parcel geometry

The `GET /api/get_cadastral_polygon` endpoint returns the cadastral polygon and
reference point as GeoJSON geometries in WGS84 (EPSG:4326). Provide the full
reference as `refcat`:

```bash
curl --get "http://localhost:7072/api/get_cadastral_polygon" \
  --data-urlencode "refcat=47086A00100001"
```

The JSON response contains `areaValue` (in square metres), `polygon`, and
`referencePoint`. Invalid references return HTTP 400, parcels not found return
HTTP 404, and failures communicating with Catastro return HTTP 502.
