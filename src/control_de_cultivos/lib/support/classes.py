import os
import requests
import json
import time
import copy
from collections.abc import Mapping, Sequence
from typing import Any


import folium
from branca.element import MacroElement
from folium.template import Template
import streamlit as st
from streamlit_folium import st_folium
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient

################################################################################################################
# MEMORY MANAGEMENT


# MARK: Singleton
class SingletonMeta(type):
    """
    The Singleton class can be implemented in different ways in Python. Some
    possible methods include: base class, decorator, metaclass. We will use the
    metaclass because it is best suited for this purpose.
    """

    _instances = {}

    def __call__(cls, *args, **kwargs):
        """
        Possible changes to the value of the `__init__` argument do not affect
        the returned instance.
        """
        if cls not in cls._instances:
            instance = super().__call__(*args, **kwargs)
            cls._instances[cls] = instance
        return cls._instances[cls]


################################################################################################################

################################################################################################################
# AUTHENTICATION & SECRETS

# Streamlit secrets manager
def StreamlitSecretsManager(secret_name:str) -> str:
    """
    Get secret from Streamlit secrets manager.
    """
    try:
        return st.secrets[secret_name]
    except KeyError:
        raise KeyError(f"Secret '{secret_name}' not found in Streamlit secrets manager.")


# Azure Key Vault secrets Manager
class AzureKVSecretsManager(metaclass=SingletonMeta):
    
    def __init__(self):

        self.vault_url = os.getenv("AZURE_KEY_VAULT_URL")
        self.credential = DefaultAzureCredential()

        self.secret_client = SecretClient(vault_url=self.vault_url, credential=self.credential)


    def get_secret(self, secret_name:str) -> str:

        secret_name_parsed = secret_name.lower().replace("_", "-")

        secret = self.secret_client.get_secret(secret_name_parsed)
        return secret.value

# MARK: SecretsManager
class SecretsManager(metaclass=SingletonMeta):

    def __init__(self):

        self.mode = os.getenv("SECRETS_MODE", "env")
        if self.mode not in ['env', 'streamlit', 'AzKV']:
            raise ValueError(f"Invalid SECRETS_MODE: {self.mode}. Must be one of ['env', 'streamlit', 'AzKV'].")


    def get_secret(self, secret_name:str) -> str:

        secret_name_parsed = secret_name.lower().replace(" ", "_")

        if self.mode == "streamlit":
            return StreamlitSecretsManager(secret_name_parsed)

        elif self.mode == "env":
            return os.getenv(secret_name_parsed)

        elif self.mode == "AzKV":
            return AzureKVSecretsManager().get_secret(secret_name_parsed)

        else:
            raise ValueError(f"Invalid SECRETS_MODE: {self.mode}. Must be one of ['env', 'streamlit', 'AzKV'].")

        
# MARK: UserManager
class UserManager():

    def __init__(self):

        self.oidc_authentication()

    def oidc_authentication(self):

        if not st.user.is_logged_in:
            st.session_state.pop('auth_time', None)
            st.session_state.pop('user_info', None)
            st.login()  # Takes values from secrets.toml
            st.stop()

        else:
            user_info = st.user.to_dict()
            email = user_info.get('email')
            current_user_info = st.session_state.get('user_info', {})

            if (
                current_user_info.get('email') != email
                or 'auth_time' not in st.session_state
            ):
                self.set_up_user_info()


    def set_up_user_info(self):

        st.session_state.user_info = {
            'email': st.user.to_dict().get('email'),
            'name': st.user.to_dict().get('name'),
            'oid': st.user.to_dict().get('oid')
        }
        st.session_state.auth_time = time.time_ns()

################################################################################################################

################################################################################################################
# GUI+DB MANAGEMENT

# MARK: Form
class Form():

    FASTAPI_URL = os.getenv("FASTAPI_URL", "http://127.0.0.1:8001")

    # Main form (table) attributes
    table_name = None
    datetime_columns = []
    integer_columns = []
    float_columns = []
    allowed_empty_columns = []

    columns = {}


    # Table columns
    code = None
    updatedDate = None
    createdDate = None


    # Table columns user names
    user_code = "Código"
    user_updatedDate = "Fecha de actualización"
    user_createdDate = "Fecha de creación"


    # State control attributes
    loaded = False
    st_key = table_name


    # Controlled lists for widgets
    controlled_lists = {}

    # On-change callbacks for widgets
    callbacks = {}


    # Predefined widgets ready to fast deploy. Do not set up manually!
    form_widgets = {}


    # Inheritance checks
    def inheritance_checker(self):
        if self.table_name is None:
            return False, 1

        elif self.form_widgets != {}:
            return False, 2

        return True, 0


    # Initialization
    def __init__(self, table_entry:dict|None=None, added_stkey:str=""):

        inherit_check, code = self.inheritance_checker()
        if not inherit_check:
            raise AttributeError(f"'Form' inherited class ('{self.__class__}') incorrectly coded (code= {code}).")
        if table_entry is not None:
            for key in table_entry.keys():
                setattr(self, key, table_entry[key])

            self.loaded = True

        self.st_key = f"{self.table_name}_{self.loaded}_{self.code}_{added_stkey}"

        self.table_properties = self._load_table_properties()


    def _load_table_properties(self):

        
        url = self.FASTAPI_URL + f"/proxy/generaldb/get_table_struct"

        @st.cache_data(ttl=60*5)
        def get_data(request_url, table_name):
            response = requests.get(
                request_url,
                params={"table_name": table_name},
                timeout=(3.05, 35),
            )
            response.raise_for_status()
            return response.json()

        try:
            response_data = get_data(url, self.table_name)
            if isinstance(response_data, dict):
                st.error(f'Error al descargar las propiedades de tabla "{self.table_name}":')
                st.write(response_data)
                columns = []
            elif (
                not isinstance(response_data, list)
                or not response_data
                or not isinstance(response_data[0], dict)
            ):
                st.error(f'Error al descargar las propiedades de tabla "{self.table_name}": Result not "list" or len=0 or no "dict" in list')
                st.write(response_data)
                columns = []
            else:
                columns = response_data

        except requests.exceptions.Timeout:
            columns = []
            st.error(f'Timeout al descargar las propiedades de tabla "{self.table_name}".')
        except requests.exceptions.RequestException as e:
            columns = []
            status = e.response.status_code if e.response is not None else type(e).__name__
            st.error(
                f'Error al descargar las propiedades de tabla "{self.table_name}" '
                f'({status}).'
            )
        except ValueError as e:
            columns = []
            st.error(f'Error al descargar las propiedades de tabla "{self.table_name}"')
            st.write(e)

        
        for column in columns:
            col_name = column['ColumnName']
            if col_name in ['id', 'createdDate', 'updatedDate']:
                continue

            self.columns.update({col_name:{}})
            self.columns[col_name].update({'DataType':column.get('DataType')})
            self.columns[col_name].update({'DataTypeSize':column.get('DataTypeSize')})
            self.columns[col_name].update({'MaxLengthBytes':column.get('MaxLengthBytes')})
            self.columns[col_name].update({'NumericPrecision':column.get('NumericPrecision')})
            self.columns[col_name].update({'NumericScale':column.get('NumericScale')})
            self.columns[col_name].update({'IsNullable':column.get('IsNullable')})
            self.columns[col_name].update({'IsRequired':column.get('IsRequired')})
            self.columns[col_name].update({'DefaultValue':column.get('DefaultValue')})
            self.columns[col_name].update({'Description':column.get('Description')})




    # Info displaying
    def display_form_info(self):

        @st.dialog(f'"{self.table_name}" form info')
        def display():

            hardcoded_data_tab, database_tab = st.tabs(['Hardcoded', 'Database (auto)'])

            with hardcoded_data_tab:

                st.markdown(f"**- Table:** {self.table_name}")

                st.markdown(f'**- User attributes name**:')
                _, c = st.columns((1,9))
                t = []
                for column in self.columns.keys():
                    t.append(f"- {column}: {getattr(self, f'user_{column}')}")# + "br"#"\n\n"
                c.markdown('\n\n'.join(t))

                st.markdown("**- Controlled lists:**")
                st.write(self.controlled_lists)

                st.markdown("**- Callbacks:**")
                st.write(self.callbacks)


            with database_tab:

                st.markdown(f"**Database config for:** {self.table_name}")
                st.write(self.columns)


        if st.button(f'Display "{self.table_name}" form class info'):
            display()


    def __str__(self):

        form_values = {getattr(self, f"user_{c}"):getattr(self, f"new_{c}", None) for c in self.columns.keys()}
        jsonified_string = json.dumps(form_values, indent=4, ensure_ascii=False).encode('utf8').decode('utf8')
        return str(jsonified_string)



    # GUI
    def form(self):

        raise AttributeError('Inherited class does not have a "form" method')

    def none_indexer_unique_selection(self, value:int|str, list_to_check:list, column:str) -> int|None:
        if value is None:
            return None

        elif value in list_to_check:
            return list_to_check.index(value)

        else:
            raise ValueError(f'Unique values check incorrect for {self.table_name}.{column}. Not located in list')


    # Database calls
    @st.cache_data(ttl=60*5)
    def get_unique_values(_self, column):

        url = _self.FASTAPI_URL + "/proxy/generaldb/get_column_uniques"
        response = requests.get(
            url,
            params={"table_name": _self.table_name, "column_name": column},
            timeout=(3.05, 35),
        )
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            
            raise ConnectionError(f"Error consulting database for unique values in table")
        try:
            options = response.json()
            if not isinstance(options, list):
                raise ValueError(
                    f"Result for '{_self.table_name}.{column}' is not a list"
                )
        except ValueError as e:
            raise ValueError(
                f"Error when loading unique values for "
                f"'{_self.table_name}.{column}': {e}"
            ) from e

        options.append('NUEVO')
        return options


    def check_form_entry_values(self) -> tuple[bool, dict]:

        
        # Get raw values from form
        raw_values = {c:getattr(self, f"new_{c}", None) for c in self.columns.keys()}

        # Check for empty values in required columns
        empty_required_columns = [c for c in self.columns.keys() if (raw_values.get(c) in [None, ""] and self.columns.get(c, {}).get('IsRequired', False))]
        if len(empty_required_columns) > 0:
            user_friendly_names = [getattr(self, f"user_{c}", c) for c in empty_required_columns]
            return False, {"message": f"Los siguientes campos son obligatorios y no pueden estar vacíos: {', '.join(user_friendly_names)}"}

        # Convert values to correct data types

        st.write(self.columns)
        converted_values = {}
        for c in self.columns.keys():
            value = raw_values.get(c)
            data_type = self.columns.get(c, {}).get('DataType')

            if value in [None, ""]:
                converted_values[c] = None
                continue

            try:
                if data_type == 'int':
                    converted_values[c] = int(value)
                elif data_type == 'float':
                    converted_values[c] = float(value)
                elif data_type == 'str':
                    converted_values[c] = str(value)
                else:
                    converted_values[c] = value  # Keep as is for unknown types
            except Exception as e:
                return False, {"message": f"Error al convertir el valor del campo '{c}' a su tipo de dato esperado '{data_type}': {e}"}




# GEOGRAPHY

# MARK: InteractiveMap

class _EditableGeoJsonTransfer(MacroElement):
    _template = Template(
        """
        {% macro script(this, kwargs) %}
        var editable_layers = [];
        {{ this.geojson_name }}.eachLayer(function(layer) {
            editable_layers.push(layer);
        });
        {{ this.feature_group_name }}.removeLayer({{ this.geojson_name }});
        editable_layers.forEach(function(layer) {
            {{ this.feature_group_name }}.addLayer(layer);
        });
        {% endmacro %}
        """
    )

    def __init__(self, geojson_name: str, feature_group_name: str):
        super().__init__()
        self.geojson_name = geojson_name
        self.feature_group_name = feature_group_name


class _GeoJsonPatternFill(MacroElement):
    _template = Template(
        """
        {% macro script(this, kwargs) %}
        (function() {
            const mapObject = {{ this.map_name }};
            const patterns = {{ this.patterns_json }};
            mapObject.whenReady(function() {
                const svg = mapObject.getPanes().overlayPane.querySelector("svg");
                if (!svg) {
                    return;
                }
                let defs = svg.querySelector("defs");
                if (!defs) {
                    defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
                    svg.insertBefore(defs, svg.firstChild);
                }
                patterns.forEach(function(patternData) {
                    const pattern = document.createElementNS(
                        "http://www.w3.org/2000/svg", "pattern"
                    );
                    pattern.setAttribute("id", patternData.id);
                    pattern.setAttribute("patternUnits", "userSpaceOnUse");
                    pattern.setAttribute("width", patternData.colors.length * 8);
                    pattern.setAttribute("height", "12");
                    pattern.setAttribute("patternTransform", "rotate(45)");
                    patternData.colors.forEach(function(color, index) {
                        const stripe = document.createElementNS(
                            "http://www.w3.org/2000/svg", "rect"
                        );
                        stripe.setAttribute("x", index * 8);
                        stripe.setAttribute("y", "0");
                        stripe.setAttribute("width", "8");
                        stripe.setAttribute("height", "12");
                        stripe.setAttribute("fill", color);
                        pattern.appendChild(stripe);
                    });
                    defs.appendChild(pattern);
                });
            });
        })();
        {% endmacro %}
        """
    )

    def __init__(self, map_name: str, patterns: Sequence[Mapping[str, Any]]):
        super().__init__()
        self.map_name = map_name
        self.patterns_json = json.dumps(patterns)


class _SeasonCropFilterControl(MacroElement):
    _template = Template(
        """
        {% macro script(this, kwargs) %}
        (function() {
            const mapObject = {{ this.map_name }};
            const seasonProperty = {{ this.season_property_json }};
            const cropColors = {{ this.crop_colors_json }};
            const unselectedColor = {{ this.unselected_color_json }};
            const unknownColor = {{ this.unknown_color_json }};
            const records = [];
            mapObject.eachLayer(function(layer) {
                if (!(layer instanceof L.GeoJSON)) {
                    return;
                }
                layer.eachLayer(function(featureLayer) {
                    const properties = featureLayer.feature
                        ? featureLayer.feature.properties
                        : null;
                    if (properties && properties[seasonProperty]) {
                        records.push({layer: featureLayer, properties: properties});
                    }
                });
            });

            const control = L.control({position: "topright"});
            control.onAdd = function() {
                const container = L.DomUtil.create("div", "leaflet-control");
                container.style.cssText =
                    "background:#fff;padding:10px;width:230px;max-height:300px;" +
                    "overflow:auto;border-radius:4px;box-shadow:0 1px 5px #999;" +
                    "font:13px/1.4 sans-serif;color:#222";
                L.DomEvent.disableClickPropagation(container);
                L.DomEvent.disableScrollPropagation(container);

                const title = document.createElement("strong");
                title.textContent = "Filtros de explotación";
                container.appendChild(title);

                const yearLabel = document.createElement("label");
                yearLabel.textContent = "Año";
                yearLabel.style.cssText = "display:block;margin-top:8px";
                const yearSelect = document.createElement("select");
                yearSelect.style.width = "100%";
                yearLabel.appendChild(yearSelect);
                container.appendChild(yearLabel);

                const cropLabel = document.createElement("label");
                cropLabel.textContent = "Cultivos (Ctrl/Cmd para varios)";
                cropLabel.style.cssText = "display:block;margin-top:8px";
                const cropSelect = document.createElement("select");
                cropSelect.multiple = true;
                cropSelect.size = 5;
                cropSelect.style.width = "100%";
                cropLabel.appendChild(cropSelect);
                container.appendChild(cropLabel);

                const legend = document.createElement("div");
                legend.style.cssText = "margin-top:8px;border-top:1px solid #ddd;padding-top:6px";
                container.appendChild(legend);

                const allYears = new Set();
                records.forEach(function(record) {
                    Object.keys(record.properties[seasonProperty] || {}).forEach(
                        function(year) { allYears.add(year); }
                    );
                });
                const years = Array.from(allYears).sort(function(a, b) {
                    const aNumber = Number(a);
                    const bNumber = Number(b);
                    if (Number.isFinite(aNumber) && Number.isFinite(bNumber)) {
                        return aNumber - bNumber;
                    }
                    return a.localeCompare(b);
                });
                if (years.length === 0) {
                    const option = document.createElement("option");
                    option.value = "";
                    option.textContent = "Sin temporada registrada";
                    yearSelect.appendChild(option);
                } else {
                    years.forEach(function(year) {
                        const option = document.createElement("option");
                        option.value = year;
                        option.textContent = year;
                        yearSelect.appendChild(option);
                    });
                    yearSelect.value = years[years.length - 1];
                }

                function currentCrops() {
                    const crops = new Set();
                    records.forEach(function(record) {
                        const season = record.properties[seasonProperty][yearSelect.value] || {};
                        Object.keys(season).forEach(function(crop) { crops.add(crop); });
                    });
                    return Array.from(crops).sort();
                }

                function populateCropOptions(selectAll) {
                    const previous = new Set(
                        Array.from(cropSelect.selectedOptions).map(function(option) {
                            return option.value;
                        })
                    );
                    cropSelect.replaceChildren();
                    currentCrops().forEach(function(crop) {
                        const option = document.createElement("option");
                        option.value = crop;
                        option.textContent = crop;
                        option.selected = selectAll || previous.has(crop);
                        cropSelect.appendChild(option);
                    });
                }

                const patternCache = {};
                let patternIndex = 0;
                function patternFor(colors) {
                    const cacheKey = JSON.stringify(colors);
                    if (patternCache[cacheKey]) {
                        return patternCache[cacheKey];
                    }
                    const svg = mapObject.getPanes().overlayPane.querySelector("svg");
                    if (!svg) {
                        return colors[0] || unselectedColor;
                    }
                    let defs = svg.querySelector("defs");
                    if (!defs) {
                        defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
                        svg.insertBefore(defs, svg.firstChild);
                    }
                    const patternId = mapObject.getContainer().id +
                        "_season_crop_pattern_" + patternIndex++;
                    const pattern = document.createElementNS(
                        "http://www.w3.org/2000/svg", "pattern"
                    );
                    pattern.setAttribute("id", patternId);
                    pattern.setAttribute("patternUnits", "userSpaceOnUse");
                    pattern.setAttribute("width", colors.length * 8);
                    pattern.setAttribute("height", "12");
                    pattern.setAttribute("patternTransform", "rotate(45)");
                    colors.forEach(function(color, index) {
                        const stripe = document.createElementNS(
                            "http://www.w3.org/2000/svg", "rect"
                        );
                        stripe.setAttribute("x", index * 8);
                        stripe.setAttribute("y", "0");
                        stripe.setAttribute("width", "8");
                        stripe.setAttribute("height", "12");
                        stripe.setAttribute("fill", color);
                        pattern.appendChild(stripe);
                    });
                    defs.appendChild(pattern);
                    patternCache[cacheKey] = "url(#" + patternId + ")";
                    return patternCache[cacheKey];
                }

                function escapeHtml(value) {
                    const span = document.createElement("span");
                    span.textContent = String(value);
                    return span.innerHTML;
                }

                function updateLegend(crops) {
                    legend.replaceChildren();
                    crops.forEach(function(crop) {
                        const row = document.createElement("div");
                        const swatch = document.createElement("span");
                        swatch.style.cssText =
                            "display:inline-block;width:10px;height:10px;margin-right:5px";
                        swatch.style.backgroundColor = cropColors[crop] || unknownColor;
                        row.appendChild(swatch);
                        const label = document.createElement("span");
                        label.textContent = crop;
                        row.appendChild(label);
                        legend.appendChild(row);
                    });
                    const grayRow = document.createElement("div");
                    const graySwatch = document.createElement("span");
                    graySwatch.style.cssText =
                        "display:inline-block;width:10px;height:10px;margin-right:5px";
                    graySwatch.style.backgroundColor = unselectedColor;
                    grayRow.appendChild(graySwatch);
                    const grayLabel = document.createElement("span");
                    grayLabel.textContent = "No seleccionado / sin cultivo";
                    grayRow.appendChild(grayLabel);
                    legend.appendChild(grayRow);
                }

                function applyFilters() {
                    const selectedCrops = new Set(
                        Array.from(cropSelect.selectedOptions).map(function(option) {
                            return option.value;
                        })
                    );
                    const year = yearSelect.value;
                    const crops = currentCrops();
                    records.forEach(function(record) {
                        const season = record.properties[seasonProperty][year] || {};
                        const parcelCrops = Object.keys(season).sort();
                        const colors = parcelCrops.map(function(crop) {
                            return selectedCrops.has(crop)
                                ? (cropColors[crop] || unknownColor)
                                : unselectedColor;
                        });
                        let fillColor = unselectedColor;
                        if (colors.length === 1) {
                            fillColor = colors[0];
                        } else if (colors.length > 1 && new Set(colors).size > 1) {
                            fillColor = patternFor(colors);
                        }
                        record.layer.setStyle({
                            fillColor: fillColor,
                            fillOpacity: 0.7
                        });

                        const cropDetails = parcelCrops.length
                            ? parcelCrops.map(function(crop) {
                                return escapeHtml(crop) + " (" +
                                    escapeHtml(season[crop]) + " ha)";
                            }).join(", ")
                            : "Sin cultivo registrado";
                        const tooltip = "<strong>" +
                            escapeHtml(record.properties.Parcela || "") +
                            "</strong><br>Año: " + escapeHtml(year || "Sin temporada") +
                            "<br>Cultivo(s): " + cropDetails +
                            "<br>Pozo: " + escapeHtml(record.properties.Pozo || "NO") +
                            "<br>Renta: " + escapeHtml(record.properties.Renta || "NO");
                        record.layer.unbindTooltip();
                        record.layer.bindTooltip(tooltip, {sticky: true});
                    });
                    updateLegend(crops);
                }

                yearSelect.addEventListener("change", function() {
                    populateCropOptions(true);
                    applyFilters();
                });
                cropSelect.addEventListener("change", applyFilters);
                populateCropOptions(true);
                applyFilters();
                return container;
            };
            control.addTo(mapObject);
        })();
        {% endmacro %}
        """
    )

    def __init__(
        self,
        map_name: str,
        season_property: str,
        crop_colors: Mapping[str, str],
        unselected_color: str,
        unknown_color: str,
    ):
        super().__init__()
        self.map_name = map_name
        self.season_property_json = json.dumps(season_property)
        self.crop_colors_json = json.dumps(crop_colors)
        self.unselected_color_json = json.dumps(unselected_color)
        self.unknown_color_json = json.dumps(unknown_color)


class InteractiveMap:
    """Render and reconcile GeoJSON features in a Streamlit Folium map.

    Elements may be GeoJSON Features or dictionaries with ``type`` and
    ``coordinates`` (or a ``geometry`` mapping). Optional keys are ``id``,
    ``properties``, ``editable``, ``style``, ``border_color``, ``fill_color``,
    ``pattern_colors``, ``popup``, and ``tooltip``. ``pattern_colors`` adds
    deterministic alternating stripes to a polygon fill. Popup and tooltip
    values can be booleans, field names, mappings, or lists of property names.
    """

    _INTERNAL_ID = "__interactive_map_internal_id"
    _INTERNAL_PART_INDEX = "__interactive_map_part_index"
    _LAYER_OPTIONS = {
        "attr",
        "control",
        "detect_retina",
        "max_zoom",
        "min_zoom",
        "no_wrap",
        "opacity",
        "overlay",
        "show",
        "subdomains",
        "tms",
    }
    _WMS_LAYER_OPTIONS = {"fmt", "layers", "styles", "transparent", "version"}
    _STYLE_KEYS = {
        "color",
        "dashArray",
        "fill",
        "fillColor",
        "fillOpacity",
        "lineCap",
        "lineJoin",
        "opacity",
        "weight",
    }

    def __init__(
        self,
        gui: Any = None,
        *,
        map_key: str,
        layers: Sequence[Mapping[str, Any]] | None = None,
        draw_tools: bool | Mapping[str, Any] = True,
        zoom_start: int = 2,
        min_zoom: int = 0,
        max_zoom: int = 18,
        map_bounds: str | Sequence[Sequence[float]] = "world",
        center: Sequence[float] | None = None,
        width: int | None = 900,
        height: int = 700,
        use_container_width: bool = False,
        season_crop_filter: Mapping[str, Any] | None = None,
    ):
        if not isinstance(map_key, str) or not map_key.strip():
            raise ValueError("map_key must be a non-empty string.")
        if min_zoom > max_zoom:
            raise ValueError("min_zoom cannot be greater than max_zoom.")
        if not min_zoom <= zoom_start <= max_zoom:
            raise ValueError("zoom_start must be between min_zoom and max_zoom.")
        if gui is not None and gui is not st and not (
            hasattr(gui, "__enter__") and hasattr(gui, "__exit__")
        ):
            raise TypeError("gui must be a Streamlit container or None.")
        if not isinstance(draw_tools, (bool, Mapping)):
            raise TypeError("draw_tools must be a bool or a configuration mapping.")
        if season_crop_filter is not None:
            if not isinstance(season_crop_filter, Mapping):
                raise TypeError("season_crop_filter must be a configuration mapping.")
            crop_colors = season_crop_filter.get("crop_colors")
            if not isinstance(crop_colors, Mapping):
                raise TypeError("season_crop_filter requires a crop_colors mapping.")
            if any(
                not isinstance(crop, str)
                or not isinstance(color, str)
                or len(color) != 7
                or not color.startswith("#")
                or any(
                    character not in "0123456789abcdefABCDEF"
                    for character in color[1:]
                )
                for crop, color in crop_colors.items()
            ):
                raise ValueError("season_crop_filter crop colors must be hexadecimal colors.")
            season_property = season_crop_filter.get(
                "season_property", "__season_data"
            )
            if not isinstance(season_property, str) or not season_property:
                raise ValueError("season_crop_filter season_property must be a string.")
            for color_key in ("unselected_color", "unknown_color"):
                color = season_crop_filter.get(color_key)
                if color is not None and (
                    not isinstance(color, str)
                    or len(color) != 7
                    or not color.startswith("#")
                    or any(
                        character not in "0123456789abcdefABCDEF"
                        for character in color[1:]
                    )
                ):
                    raise ValueError(
                        f"season_crop_filter {color_key} must be a hexadecimal color."
                    )

        self.gui = gui
        self.map_key = map_key.strip()
        if isinstance(layers, (str, bytes)) or (
            layers is not None and not isinstance(layers, Sequence)
        ):
            raise TypeError("layers must be a sequence of layer configuration mappings.")
        self.layers = list(layers or [])
        self.draw_tools = draw_tools
        self.zoom_start = zoom_start
        self.min_zoom = min_zoom
        self.max_zoom = max_zoom
        self.bounds = self._parse_bounds(map_bounds)
        self.center = self._parse_center(center)
        self.width = width
        self.height = height
        self.use_container_width = use_container_width
        self.season_crop_filter = (
            dict(season_crop_filter) if season_crop_filter is not None else None
        )
        self._state_key = f"_interactive_map_state_{self.map_key}"
        self._widget_key = f"interactive_map_{self.map_key}"

    @staticmethod
    def _parse_bounds(
        map_bounds: str | Sequence[Sequence[float]],
    ) -> tuple[float, float, float, float]:
        if isinstance(map_bounds, str):
            if map_bounds.lower() != "world":
                raise ValueError('map_bounds must be "world" or [[south, west], [north, east]].')
            return -90.0, -180.0, 90.0, 180.0

        if (
            len(map_bounds) != 2
            or len(map_bounds[0]) != 2
            or len(map_bounds[1]) != 2
        ):
            raise ValueError("map_bounds must be [[south, west], [north, east]].")

        south, west = map_bounds[0]
        north, east = map_bounds[1]
        bounds = (float(south), float(west), float(north), float(east))
        south, west, north, east = bounds
        if not (
            -90 <= south < north <= 90
            and -180 <= west < east <= 180
        ):
            raise ValueError("map_bounds coordinates are out of range or not ordered.")
        return bounds

    def _parse_center(self, center: Sequence[float] | None) -> list[float]:
        if center is None:
            south, west, north, east = self.bounds
            return [(south + north) / 2, (west + east) / 2]
        if len(center) != 2:
            raise ValueError("center must contain [latitude, longitude].")
        latitude, longitude = float(center[0]), float(center[1])
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("center coordinates are out of range.")
        return [latitude, longitude]

    def _create_map(self) -> tuple[folium.Map, folium.FeatureGroup]:
        south, west, north, east = self.bounds
        map_object = folium.Map(
            location=self.center,
            tiles=None,
            zoom_start=self.zoom_start,
            min_zoom=self.min_zoom,
            max_zoom=self.max_zoom,
            max_bounds=True,
            min_lat=south,
            min_lon=west,
            max_lat=north,
            max_lon=east,
        )

        layers = self.layers or [{"name": "OpenStreetMap", "tiles": "OpenStreetMap"}]
        for index, layer in enumerate(layers):
            if not isinstance(layer, Mapping):
                raise ValueError("Each layer must be a configuration mapping.")
            layer_type = layer.get("type", "tile")
            if layer_type not in ("tile", "wms"):
                raise ValueError("Layer type must be 'tile' or 'wms'.")
            if layer_type == "wms":
                if not {"url", "layers"}.issubset(layer):
                    raise ValueError("WMS layers require 'url' and 'layers' values.")
                layer_keys = {"name", "type", "url"}
                allowed_options = self._LAYER_OPTIONS | self._WMS_LAYER_OPTIONS
            else:
                if "tiles" not in layer:
                    raise ValueError("Tile layers require a 'tiles' value.")
                layer_keys = {"name", "type", "tiles"}
                allowed_options = self._LAYER_OPTIONS
            unknown_options = set(layer) - allowed_options - layer_keys
            if unknown_options:
                raise ValueError(
                    f"Unsupported layer options: {sorted(unknown_options)}."
                )
            options = {
                key: value
                for key, value in layer.items()
                if key in allowed_options
            }
            name = layer.get("name", f"Layer {index + 1}")
            if layer_type == "wms":
                folium.raster_layers.WmsTileLayer(
                    url=layer["url"],
                    name=name,
                    **options,
                ).add_to(map_object)
            else:
                folium.TileLayer(
                    tiles=layer["tiles"],
                    name=name,
                    **options,
                ).add_to(map_object)

        editable_group = folium.FeatureGroup(
            name="Editable features",
            overlay=True,
            control=False,
        ).add_to(map_object)
        return map_object, editable_group

    def _feature_from_element(
        self, element: Mapping[str, Any], index: int
    ) -> tuple[dict[str, Any], dict[str, Any], bool, dict[str, Any]]:
        source = copy.deepcopy(dict(element))
        feature_data = source if source.get("type") == "Feature" else {}
        geometry = feature_data.get("geometry", source.get("geometry"))
        if geometry is None and source.get("type") != "Feature":
            geometry = {
                "type": source.get("type"),
                "coordinates": source.get("coordinates"),
            }
        if (
            not isinstance(geometry, Mapping)
            or geometry.get("type")
            not in {
                "Point",
                "MultiPoint",
                "LineString",
                "MultiLineString",
                "Polygon",
                "MultiPolygon",
            }
            or "coordinates" not in geometry
        ):
            raise ValueError(f"Element at index {index} has an invalid GeoJSON geometry.")

        properties = feature_data.get("properties", {})
        source_properties = source.get("properties", {})
        if not isinstance(properties, Mapping) or not isinstance(
            source_properties, Mapping
        ):
            raise TypeError(f"Element at index {index} properties must be a mapping.")
        properties = copy.deepcopy(dict(properties))
        properties.update(source_properties)

        identifier = source.get("id")
        if identifier is None:
            identifier = feature_data.get("id")
        if identifier is None:
            identifier = f"{self.map_key}:{index}"
        identifier = str(identifier)
        properties[self._INTERNAL_ID] = identifier
        feature = {
            "type": "Feature",
            "id": identifier,
            "geometry": copy.deepcopy(dict(geometry)),
            "properties": properties,
        }

        raw_style = source.get("style", {})
        if not isinstance(raw_style, Mapping):
            raise TypeError(f"Element at index {index} style must be a mapping.")
        style = dict(raw_style)
        for source_key, style_key in (
            ("border_color", "color"),
            ("fill_color", "fillColor"),
            ("fill_opacity", "fillOpacity"),
        ):
            if source_key in source:
                style[style_key] = source[source_key]
        style.update({key: value for key, value in source.items() if key in self._STYLE_KEYS})
        unknown_style_keys = set(style) - self._STYLE_KEYS
        if unknown_style_keys:
            raise ValueError(f"Unsupported style options: {sorted(unknown_style_keys)}.")
        editable = source.get("editable", False)
        if not isinstance(editable, bool):
            raise TypeError(f"Element at index {index} editable must be a bool.")

        pattern_colors = source.get("pattern_colors")
        if pattern_colors is not None:
            if (
                isinstance(pattern_colors, (str, bytes))
                or not isinstance(pattern_colors, Sequence)
                or not pattern_colors
                or any(
                    not isinstance(color, str)
                    or not color.startswith("#")
                    or len(color) not in (4, 5, 7, 9)
                    or any(character not in "0123456789abcdefABCDEF" for character in color[1:])
                    for color in pattern_colors
                )
            ):
                raise ValueError(
                    f"Element at index {index} pattern_colors must be a sequence "
                    "of hexadecimal colors."
                )

        for display_key in ("popup", "tooltip"):
            display_spec = source.get(display_key)
            if isinstance(display_spec, Mapping):
                properties.update(display_spec)
            elif isinstance(display_spec, str) and display_spec not in properties:
                properties[f"_map_{display_key}"] = display_spec
        feature["properties"] = properties
        return feature, source, editable, style

    @staticmethod
    def _display_fields(
        display_spec: Any, properties: Mapping[str, Any], display_type: str
    ) -> list[str] | None:
        if display_spec is None or display_spec is False:
            return None
        if display_spec is True:
            fields = [
                key for key in properties
                if key not in {
                    InteractiveMap._INTERNAL_ID,
                    InteractiveMap._INTERNAL_PART_INDEX,
                }
                and not key.startswith("_map_")
            ]
        elif isinstance(display_spec, str):
            field = (
                display_spec
                if display_spec in properties
                else f"_map_{display_type}"
            )
            fields = [field] if field in properties else []
        elif isinstance(display_spec, (list, tuple)):
            fields = list(display_spec)
        elif isinstance(display_spec, Mapping):
            fields = list(display_spec)
        else:
            raise TypeError("popup and tooltip must be bools, strings, mappings, or field lists.")

        if any(not isinstance(field, str) for field in fields):
            raise TypeError("Display field names must be strings.")
        missing_fields = [field for field in fields if field not in properties]
        if missing_fields:
            raise ValueError(f"Display fields are missing from properties: {missing_fields}.")
        return fields or None

    def _add_feature(
        self,
        map_object: folium.Map,
        editable_group: folium.FeatureGroup,
        feature: dict[str, Any],
        source: Mapping[str, Any],
        editable: bool,
        style: Mapping[str, Any],
    ) -> None:
        properties = feature["properties"]
        popup_fields = self._display_fields(
            source.get("popup"), properties, "popup"
        )
        tooltip_fields = self._display_fields(
            source.get("tooltip"), properties, "tooltip"
        )
        geometry = feature["geometry"]
        geometry_type = geometry["type"]
        if editable and geometry_type.startswith("Multi"):
            part_type = geometry_type.removeprefix("Multi")
            render_features = []
            for part_index, coordinates in enumerate(geometry["coordinates"]):
                part_properties = dict(properties)
                part_properties[self._INTERNAL_PART_INDEX] = part_index
                render_features.append(
                    {
                        "type": "Feature",
                        "id": f"{feature['id']}:{part_index}",
                        "geometry": {
                            "type": part_type,
                            "coordinates": coordinates,
                        },
                        "properties": part_properties,
                    }
                )
        else:
            render_features = [feature]

        for render_feature in render_features:
            layer = folium.GeoJson(
                render_feature,
                name=str(render_feature["id"]),
                control=False,
                style_function=lambda _, feature_style=dict(style): feature_style,
                popup=folium.GeoJsonPopup(fields=popup_fields) if popup_fields else None,
                tooltip=folium.GeoJsonTooltip(fields=tooltip_fields) if tooltip_fields else None,
            )
            if editable:
                layer.add_to(editable_group)
                _EditableGeoJsonTransfer(
                    layer.get_name(),
                    editable_group.get_name(),
                ).add_to(map_object)
            else:
                layer.add_to(map_object)

    def _render(self, map_object: folium.Map) -> dict[str, Any]:
        if self.gui is None or self.gui is st:
            result = st_folium(
                map_object,
                key=self._widget_key,
                width=self.width,
                height=self.height,
                center=tuple(self.center),
                zoom=self.zoom_start,
                use_container_width=self.use_container_width,
                returned_objects=["all_drawings"],
            )
        else:
            with self.gui:
                result = st_folium(
                    map_object,
                    key=self._widget_key,
                    width=self.width,
                    height=self.height,
                    center=tuple(self.center),
                    zoom=self.zoom_start,
                    use_container_width=self.use_container_width,
                    returned_objects=["all_drawings"],
                )
        return result or {}

    def plotter(self, elements: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Plot GeoJSON-like dictionaries and return streamlit-folium interaction data."""
        if isinstance(elements, (str, bytes)) or not isinstance(elements, Sequence):
            raise TypeError("elements must be a sequence of mapping objects.")

        map_object, editable_group = self._create_map()
        records: dict[str, dict[str, Any]] = {}
        patterns_by_colors: dict[tuple[str, ...], str] = {}
        for index, element in enumerate(elements):
            if not isinstance(element, Mapping):
                raise TypeError(f"Element at index {index} must be a mapping.")
            feature, source, editable, style = self._feature_from_element(element, index)
            pattern_colors = source.get("pattern_colors")
            if pattern_colors is not None and len(pattern_colors) > 1:
                colors_key = tuple(pattern_colors)
                pattern_id = patterns_by_colors.get(colors_key)
                if pattern_id is None:
                    pattern_id = f"{map_object.get_name()}_pattern_{len(patterns_by_colors)}"
                    patterns_by_colors[colors_key] = pattern_id
                style["fillColor"] = f"url(#{pattern_id})"
            identifier = feature["properties"][self._INTERNAL_ID]
            if identifier in records:
                raise ValueError(f"Duplicate map feature id: {identifier}.")
            records[identifier] = {
                "source": source,
                "feature": feature,
                "editable": editable,
            }
            self._add_feature(
                map_object,
                editable_group,
                feature,
                source,
                editable,
                style,
            )

        if patterns_by_colors:
            _GeoJsonPatternFill(
                map_object.get_name(),
                [
                    {"id": pattern_id, "colors": list(colors)}
                    for colors, pattern_id in patterns_by_colors.items()
                ],
            ).add_to(map_object)

        if self.season_crop_filter is not None:
            season_crop_filter = self.season_crop_filter
            _SeasonCropFilterControl(
                map_object.get_name(),
                season_crop_filter.get("season_property", "__season_data"),
                season_crop_filter["crop_colors"],
                season_crop_filter.get("unselected_color", "#bdbdbd"),
                season_crop_filter.get("unknown_color", "#737373"),
            ).add_to(map_object)

        if self.draw_tools:
            draw_config = dict(self.draw_tools) if isinstance(self.draw_tools, Mapping) else {}
            allowed_draw_options = {
                "draw_options",
                "edit_options",
                "position",
                "export",
                "show_geometry_on_click",
            }
            unknown_draw_options = set(draw_config) - allowed_draw_options
            if unknown_draw_options:
                raise ValueError(
                    f"Unsupported draw tool options: {sorted(unknown_draw_options)}."
                )
            draw_options = draw_config.get(
                "draw_options",
                {
                    "marker": True,
                    "polyline": True,
                    "polygon": True,
                    "rectangle": True,
                    "circle": False,
                    "circlemarker": False,
                },
            )
            edit_options = draw_config.get("edit_options", {})
            if not isinstance(draw_options, Mapping) or not isinstance(
                edit_options, Mapping
            ):
                raise TypeError("draw_options and edit_options must be mappings.")
            folium.plugins.Draw(
                feature_group=editable_group,
                draw_options=draw_options,
                edit_options=edit_options,
                position=draw_config.get("position", "topleft"),
                export=draw_config.get("export", False),
                show_geometry_on_click=draw_config.get(
                    "show_geometry_on_click", False
                ),
            ).add_to(map_object)

        folium.LayerControl(collapsed=False).add_to(map_object)
        result = self._render(map_object)
        st.session_state[self._state_key] = {
            "baseline": records,
            "all_drawings": result.get("all_drawings"),
        }
        return result

    @staticmethod
    def _geometry_from_drawing(drawing: Mapping[str, Any]) -> dict[str, Any]:
        if drawing.get("type") != "Feature" or not isinstance(
            drawing.get("geometry"), Mapping
        ):
            raise ValueError("The map returned an invalid GeoJSON drawing.")
        return copy.deepcopy(dict(drawing["geometry"]))

    def extractor(self) -> list[dict[str, Any]]:
        """Return original features with edits applied, deletions removed, and new drawings added."""
        state = st.session_state.get(self._state_key)
        if not isinstance(state, Mapping) or not isinstance(state.get("baseline"), Mapping):
            raise RuntimeError("Call plotter() before extractor().")

        baseline = state["baseline"]
        all_drawings = state.get("all_drawings")
        if all_drawings is None:
            return [
                copy.deepcopy(record["source"])
                for record in baseline.values()
            ]
        if isinstance(all_drawings, Mapping):
            all_drawings = all_drawings.get("features")
        if not isinstance(all_drawings, list):
            raise ValueError("The map returned an invalid all_drawings value.")

        drawings_by_id: dict[str, list[dict[str, Any]]] = {}
        new_drawings: list[tuple[str, dict[str, Any]]] = []
        for index, drawing in enumerate(all_drawings):
            if not isinstance(drawing, Mapping):
                raise ValueError(f"Drawing at index {index} is not a mapping.")
            geometry = self._geometry_from_drawing(drawing)
            properties = drawing.get("properties") or {}
            if not isinstance(properties, Mapping):
                raise ValueError(f"Drawing at index {index} has invalid properties.")
            identifier = properties.get(self._INTERNAL_ID, drawing.get("id"))
            if identifier is None:
                identifier = f"{self.map_key}:new:{index}"
            identifier = str(identifier)
            if identifier in drawings_by_id and self._INTERNAL_PART_INDEX not in properties:
                raise ValueError(f"The map returned duplicate feature id: {identifier}.")
            if identifier not in baseline:
                new_drawings.append((identifier, dict(drawing)))
            drawings_by_id.setdefault(identifier, []).append(
                {
                    "geometry": geometry,
                    "properties": dict(properties),
                }
            )

        final_elements: list[dict[str, Any]] = []
        for identifier, record in baseline.items():
            if not record["editable"]:
                final_elements.append(copy.deepcopy(record["source"]))
                continue
            drawings = drawings_by_id.get(identifier)
            if not drawings:
                continue

            source = copy.deepcopy(record["source"])
            original_geometry = record["feature"]["geometry"]
            if original_geometry["type"].startswith("Multi"):
                drawings = sorted(
                    drawings,
                    key=lambda drawing: drawing["properties"].get(
                        self._INTERNAL_PART_INDEX, 0
                    ),
                )
                geometry = {
                    "type": original_geometry["type"],
                    "coordinates": [
                        drawing["geometry"]["coordinates"] for drawing in drawings
                    ],
                }
            elif len(drawings) == 1:
                geometry = drawings[0]["geometry"]
            else:
                raise ValueError(
                    f"The map returned multiple parts for feature {identifier}."
                )
            if source.get("type") == "Feature" or "geometry" in source:
                source["geometry"] = geometry
            else:
                source["type"] = geometry["type"]
                source["coordinates"] = geometry["coordinates"]
            final_elements.append(source)

        for identifier, drawing in new_drawings:
            properties = drawing.get("properties") or {}
            final_elements.append(
                {
                    "id": identifier,
                    "geometry": self._geometry_from_drawing(drawing),
                    "properties": {
                        key: value
                        for key, value in properties.items()
                        if key not in {
                            self._INTERNAL_ID,
                            self._INTERNAL_PART_INDEX,
                        }
                        and not key.startswith("_map_")
                    },
                    "editable": True,
                }
            )
        return final_elements
