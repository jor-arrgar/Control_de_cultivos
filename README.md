# Control de Cultivos

Control de Cultivos is a digital system for managing farm and campaign information in the context of the European Common Agricultural Policy (CAP). Its user interface is built with Streamlit, and its application API and Azure integration are separate services.

## Architecture and cloud access boundary

**Azure cloud resources must be accessed exclusively through the Azure Functions proxy.** The Streamlit application and the FastAPI service send requests to that proxy; they must not connect directly to Azure Storage or Azure SQL or hold credentials for those services. The Function app owns the cloud connection configuration and uses its Azure identity to access the resources.

This is the application's access design. Enforce it in each deployment with appropriate Azure identity permissions and, where required, network restrictions; the application code alone does not impose a network-level boundary.

```mermaid
flowchart LR
    Farmer[Farmer / browser] -->|Uses web interface| UI[Streamlit GUI]
    UI -->|HTTP requests<br/>FASTAPI_URL| API[FastAPI service<br/>src/control_de_cultivos/api.py]
    API -->|User-data requests<br/>AZURE_FUNCTIONS_BASE_URL| UserManager[Azure Functions<br/>src/user_data_manager]
    API -->|Parcel and campaign requests<br/>PARCELS_MANAGER_BASE_URL| ParcelManager[Azure Functions<br/>src/parcels_manager]
    UserManager -->|DefaultAzureCredential<br/>ACCOUNT_URL| Blob[(Azure Blob Storage<br/>user exploitation JSON)]
    UserManager -->|Entra ID token<br/>SQL_CONNSTRING| SQL[(Azure SQL<br/>user records)]
    ParcelManager -->|Entra ID token<br/>SQL_CONNSTRING| SQL
    ParcelManager -->|Consulta_DNPPP| Cadastre[Spanish Cadastre]
    Blob -. responses .-> UserManager
    SQL -. responses .-> UserManager
    SQL -. responses .-> ParcelManager
    Cadastre -. lookup result .-> ParcelManager
    UserManager -. response .-> API
    ParcelManager -. response .-> API
    API -. response .-> UI
```

In a typical request:

1. The farmer interacts with the Streamlit GUI.
2. The GUI's server sends an HTTP request to FastAPI (by default, `http://127.0.0.1:8001`).
3. FastAPI forwards user-data requests to `user_data_manager` and parcel/campaign requests to `parcels_manager`.
4. The user-data Function accesses Blob Storage and user records in SQL. The parcels Function receives user/exploitation data from FastAPI, writes campaign parcels to SQL, and checks their cadastral references without accessing Blob Storage.

Both Function apps use `DefaultAzureCredential` for Azure identity and read `SQL_CONNSTRING` from their environments. Only `user_data_manager` reads `ACCOUNT_URL`. FastAPI uses separate base URLs and function keys for the two Function apps. Keep cloud credentials out of the GUI and FastAPI environments.

## Components

| Component | Responsibility |
| --- | --- |
| `src/control_de_cultivos/` | Streamlit GUI, pages, shared application code, and the FastAPI service. |
| [`src/control_de_cultivos/api.py`](src/control_de_cultivos/api.py) | FastAPI endpoints for health checks and proxying requests to Azure Functions. It does not access Azure Storage or Azure SQL directly. |
| `src/user_data_manager/src/user_data_manager/function_app.py` | Azure Functions HTTP triggers for exploitation JSON, user data, and user database metadata. |
| `src/user_data_manager/src/user_data_manager/support/cloud.py` | Azure Blob Storage and user SQL clients used by `user_data_manager`. |
| `src/parcels_manager/function_app.py` | Separate Azure Function app for campaign activation and parcel management. It receives data from FastAPI and writes only to SQL. |
| `src/parcels_manager/support/` | SQL procedures, campaign validation, and cadastral reference lookup used by `parcels_manager`. |
| `src/database/` | Azure SQL schema, stored procedure, and query scripts (described below). |
| `pyproject.toml` | Main Python project and `uv` configuration. |

## Communication interfaces

The GUI talks to FastAPI, not directly to the Azure Function or Azure resources. FastAPI's proxy routes below make the corresponding Function app calls.

| FastAPI method and path | Parameters | Purpose |
| --- | --- | --- |
| `GET /health?level=0` | Optional `level` (defaults to `1`) | Basic FastAPI health response. `level=1` checks both Function apps' `/health` endpoints. |
| `GET /api/status` | — | Returns service and configured port information. |
| `GET /proxy/user_data/explotations` | `user`, `userKey`, optional `check` (defaults to `0`) | Lists a user's exploitation blobs. |
| `GET /proxy/user_data/explotation` | `user`, `userKey`, `explotation`, optional `check` (defaults to `0`) | Reads one exploitation JSON blob. |
| `POST /proxy/user_data/explotation` | JSON body with `user`, `userKey`, `explotation`, `file_data`, and optional `check` (defaults to `0`) | Overwrites the selected exploitation JSON blob. |
| `POST /proxy/parcels/activate_campaign` | JSON body with `user_id`, `explotation`, `season_year`, and `file_data` | Saves/activates the season's parcels in SQL and reports missing cadastral references. |
| `GET /proxy/user_data/user_info` | `user` | Retrieves a user's SQL record. |
| `POST /proxy/user_data/insert_new_user` | JSON body containing `user_data` | Inserts a user record. |
| `GET /proxy/generaldb/get_table_struct` | `table_name` | Retrieves SQL table/column metadata. |
| `GET /proxy/generaldb/get_column_uniques` | `table_name`, `column_name` | Retrieves distinct values for a table column. |

The FastAPI service forwards user-data requests to `user_data_manager` routes such as `/get_explotations_list`, `/get_explotation_data`, and `/save_explotation_data`. Campaign activation is sent to `/activate_campaign` in `parcels_manager`. Local Azure Functions Core Tools endpoints are typically prefixed with `/api`.

## Database scripts and data

The scripts in [`src/database/`](src/database/) target Azure SQL:

| File | Purpose |
| --- | --- |
| [`0_users.sql`](src/database/0_users.sql) | Creates `01_users` and `01_users_history`. The current user table includes identity and timestamp fields, a unique `code`, unique `email`, name, province, exploitation count, blocked-account fields, and data-processing-permission (DPP) fields. The history table stores timestamped user snapshots. **This script drops and recreates both tables; back up any data before running it.** |
| [`1_active_parcels.sql`](src/database/1_active_parcels.sql) | Creates active parcel and history tables with campaign keys, field state, and SQL `geography`. |
| [`procedures.sql`](src/database/procedures.sql) | Defines generic user-data procedures and parcel synchronization, read, geometry-refresh, and work-state procedures. Updates archive prior parcel versions where appropriate. |
| [`consulting.sql`](src/database/consulting.sql) | Example query that selects rows from `01_users`. |
| [`db_README.md`](src/database/db_README.md) | Additional database purpose and configuration notes. |

User and application records are stored in Azure SQL. Exploitation JSON files are stored separately in Azure Blob Storage, in a per-user container (`user-{user}`) under the `exploitations/` path. `user_data_manager` owns Blob Storage access; `parcels_manager` uses SQL and the Catastro reference service, without reading Blob Storage. To initialize a new database, review the SQL files first, run `0_users.sql`, `1_active_parcels.sql`, and then `procedures.sql`.

Adding or editing a parcel and updating a season automatically saves the changed exploitation JSON through Streamlit, FastAPI, and Azure Functions to the existing blob. A successful save invalidates the Streamlit data cache so subsequent page loads read the updated JSON.

## Local development

### Prerequisites

- Python version and dependencies declared in the root and Function app `pyproject.toml` files.
- `uv` for dependency management.
- Azure Functions Core Tools for running the local Function app.
- Azure SQL and Azure Storage resources, with appropriate permissions for the identity used by the Function app.

Install the main project's dependencies:

```bash
uv sync
```

Configure the environment variables for the appropriate services:

| Variable | Used by | Default / purpose |
| --- | --- | --- |
| `FASTAPI_URL` | Streamlit GUI | `http://127.0.0.1:8001` |
| `FASTAPI_PORT` | FastAPI launcher | `8001` |
| `STREAMLIT_PORT` | Streamlit launcher | `8000` |
| `AZURE_FUNCTIONS_BASE_URL` | FastAPI | `http://127.0.0.1:7071/api` for `user_data_manager`. |
| `AZURE_FUNCTIONS_KEY` | FastAPI | Function key for `user_data_manager`, sent in the `x-functions-key` header. |
| `PARCELS_MANAGER_BASE_URL` | FastAPI | `http://127.0.0.1:7072/api` for `parcels_manager`. |
| `PARCELS_MANAGER_FUNCTION_KEY` | FastAPI | Function key for `parcels_manager`, sent in the `x-functions-key` header. |
| `ACCOUNT_URL` | `user_data_manager` | Azure Storage account URL. |
| `SQL_CONNSTRING` | Both Function apps | Azure SQL connection string; authentication uses each Function app's Azure identity. |
| `SIMPLIFY_ARCHITECTURE` | Combined launcher (launch.sh/.ps1) | Launch only Streamlit with json file data management (blocked APIs & no cloud saving) |

For local Function development, authenticate the Azure identity used by `DefaultAzureCredential` (for example, with Azure CLI) and provide each Function app's configuration in its local environment. Grant `user_data_manager` its Storage and SQL permissions and `parcels_manager` only the SQL permissions it needs. Do not put cloud credentials in the Streamlit or FastAPI configuration.

### Run the application

For a one-command local startup, run `launch.bat` on Windows or `bash launch.sh`
on Linux/macOS. The launcher checks for `uv`, the required Python versions, and
Azure Functions Core Tools; installs missing tools (Core Tools via npm), syncs
the projects' locked dependencies, and opens separate shells for the GUI/API
and both Function apps. If no Linux terminal emulator is available, services run
in the background and write output to `logs/main.log` and `logs/functions.log`.
Before starting the main app, the launcher checks the configured FastAPI port
(default `8001`): it reuses a responding API and reports the listener if another
or unhealthy service occupies the port. It does not kill processes automatically;
stop only a confirmed stale project process.
Set `SIMPLIFY_ARCHITECTURE` to a positive integer to launch only the Streamlit
application; FastAPI and both Azure Functions are skipped. For example, on
Linux/macOS run `SIMPLIFY_ARCHITECTURE=1 bash launch.sh`. An unset value or `0`
keeps the normal full-service startup. In PowerShell, set
`$env:SIMPLIFY_ARCHITECTURE = '1'` before running `.\launch.bat`.

The launchers honor an exact uv CLI pin configured as
`[tool.uv] required-version = "==x.y.z"` in the root `pyproject.toml`. This
project currently does not define a uv CLI version, so a missing uv installation
uses the latest release.

Start the Streamlit GUI and FastAPI service:

```bash
uv run cultivos
```

The GUI defaults to port `8000`; FastAPI defaults to port `8001`.
The launcher writes rotating logs to the ignored local `logs/` directory:
`launcher.log`, `streamlit.log`, and `fastapi.log`. FastAPI request logs include
the route, status, and duration, but omit query parameters.
Cloud exploitation JSON is cached for five minutes per authenticated email and
authentication session.

In separate terminals, start each Azure Functions app:

```bash
cd src/user_data_manager
uv run user-manager
```

`user_data_manager` defaults to port `7071`. For the parcels service:

```bash
cd src/parcels_manager
uv sync --locked
uv run func start --port 7072
```

Set `AZURE_FUNCTIONS_BASE_URL` or `PARCELS_MANAGER_BASE_URL` if either service runs at a different address.

## Further documentation

- [`src/control_de_cultivos/api_README.MD`](src/control_de_cultivos/api_README.MD) — FastAPI endpoint examples.
- [`src/user_data_manager/README.md`](src/user_data_manager/README.md) — Azure Function endpoint examples.
- [`src/parcels_manager/README.md`](src/parcels_manager/README.md) — parcel and campaign Function app.

---

Contributions are welcome through issues and pull requests. Please follow the existing project style and the CI workflow in `.github/workflows/main_controldecultivos.yml`.
