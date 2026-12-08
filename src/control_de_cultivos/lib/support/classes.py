import os
import requests
import json
import time
from typing import Literal


import streamlit as st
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
        response.raise_for_status()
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
