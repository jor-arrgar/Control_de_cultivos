# Control de Cultivos database

## General information

### Basic info

- **Technology**: Azure SQL (tSQL)
- **Region**: UK South
- **Tier**: Free tier (32 GB & 100000 vCore seconds per month)
- **Collation**: Modern_Spanish_100_CI_AS_KS_WS_SC_UTF8

### Bussiness description

Database for project "ControlDeCultivos". This DB contains user-management data and active parcel records. Exploitation JSON files remain the synchronization/export format; active parcel state and cadastral geometry are stored in Azure SQL.

## Database sections

### User authentication management

> 0_users.sql

The users must be able to register into the application and set a security password so their information can be stored in the cloud. The complexity of the infrastucture architecture of this solutions requires not just save the hashed password, but a complex cryptographic system.

### Active parcel management

> 1_active_parcels.sql
> procedures.sql

`11_active_parcels` stores each parcel for a user, exploitation JSON filename and season year. Its UUID `code` is the primary key; a unique index on the user/exploitation/year/province/municipality/polygon/parcel columns enforces the business key and supports campaign reads. Campaign activation also synchronizes the season's crop assignments into `crop_assigned` and `crop_details`, while leaving field-operation state and geometry unchanged.

Cadastral geometry is stored only in SQL as `geography` (SRID 4326). The JSON synchronization flow must not export this geometry. Work-state updates use `row_version` for optimistic concurrency and archive changed records in `02_active_parcels_history`.

Apply `1_active_parcels.sql` before `procedures.sql`. The `parcels_manager` Function App uses the wrappers in `src/parcels_manager/support/procedures_calls.py`. Parcel writes must use the dedicated `sp_*_active_parcel*` procedures; the generic update/restore procedures do not handle the `row_version` column's concurrency semantics.

The Streamlit campaign activation action saves the selected season to the exploitation JSON and then calls the FastAPI/Azure Functions backend to synchronize its parcels with SQL. It checks each cadastral reference through the official Catastro `Consulta_DNPPP` service and reports parcels not found separately from service errors. For legacy JSON without a province, activation uses `Valladolid` in SQL and the Catastro lookup only; it does not add the default to JSON. Cadastral geometry is not fetched during activation: it remains a live lookup when a field card is opened and is never written to exploitation JSON. The current backend temporarily uses the `test` user until Entra ID identity is wired into these endpoints.
