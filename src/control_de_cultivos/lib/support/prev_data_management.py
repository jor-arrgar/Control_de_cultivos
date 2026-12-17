import json 
import random
from typing import Literal
import requests
import os

import streamlit as st


@st.cache_data(ttl=300, max_entries=64)
def download_exploitation_json(
    user_email: str,
    auth_time: int,
    exploitation_name: str,
    api_base_url: str,
) -> dict:
    response = requests.get(
        f"{api_base_url.rstrip('/')}/proxy/user_data/explotation",
        params={
            "user": "test",
            "userKey": "test123",
            "explotation": exploitation_name,
            "check": 0,
        },
        timeout=(3.05, 35),
    )
    response.raise_for_status()
    file_data = response.json()
    if not isinstance(file_data, dict):
        raise ValueError("The API returned exploitation data in an invalid format.")
    return file_data


def _format_api_error(error: requests.exceptions.RequestException) -> str:
    response = error.response
    if response is None:
        return type(error).__name__

    try:
        body = response.json()
    except ValueError:
        detail = response.text
    else:
        if isinstance(body, dict):
            detail = body.get("detail") or body.get("message") or str(body)
        else:
            detail = str(body)

    detail = " ".join(str(detail).split())
    if len(detail) > 500:
        detail = f"{detail[:500]}..."
    return f"HTTP {response.status_code}: {detail or response.reason}"


def save_exploitation_json(file_data: dict) -> bool:
    user_email = st.session_state.get('user_info', {}).get('email')
    auth_time = st.session_state.get('auth_time')
    exploitation_name = st.session_state.get('file_name')
    if not user_email or auth_time is None or not exploitation_name:
        st.error("No se pudo identificar la sesión o la explotación que se va a guardar.")
        return False

    fastapi_url = os.getenv("FASTAPI_URL", "http://127.0.0.1:8001")
    try:
        response = requests.post(
            f"{fastapi_url.rstrip('/')}/proxy/user_data/explotation",
            json={
                "check": 0,
                "user": "test",
                "userKey": "test123",
                "explotation": exploitation_name,
                "file_data": file_data,
            },
            timeout=(3.05, 35),
        )
        response.raise_for_status()
        result = response.json()
    except requests.exceptions.Timeout:
        st.error("Se agotó el tiempo de espera al guardar la explotación en la nube.")
        return False
    except ValueError as e:
        st.error(f"La API devolvió una respuesta de guardado no válida: {e}")
        return False
    except requests.exceptions.RequestException as e:
        st.error(f"Error al guardar la explotación en la nube ({_format_api_error(e)}).")
        return False

    if not isinstance(result, dict) or result.get("saved") is not True:
        st.error("La API no confirmó el guardado de la explotación.")
        return False

    download_exploitation_json.clear()
    st.session_state.setdefault("rerun_seed", random.randint(0, 1000000))
    st.session_state.rerun_seed += 1
    st.toast("Cambios guardados en la nube.")
    return True


def activate_campaign(
    exploitation_name: str,
    season_year: int,
    file_data: dict,
) -> dict | None:
    user_email = st.session_state.get('user_info', {}).get('email')
    auth_time = st.session_state.get('auth_time')
    if not user_email or auth_time is None or not exploitation_name:
        st.error("No se pudo identificar la sesión o la explotación que se va a activar.")
        return None

    fastapi_url = os.getenv("FASTAPI_URL", "http://127.0.0.1:8001")
    try:
        response = requests.post(
            f"{fastapi_url.rstrip('/')}/proxy/parcels/activate_campaign",
            json={
                "user_id": "test",
                "explotation": exploitation_name,
                "season_year": season_year,
                "file_data": file_data,
            },
            timeout=(3.05, 180),
        )
        response.raise_for_status()
        result = response.json()
    except requests.exceptions.Timeout:
        st.error("Se agotó el tiempo de espera al activar la campaña.")
        return None
    except ValueError as e:
        st.error(f"La API devolvió una respuesta de activación no válida: {e}")
        return None
    except requests.exceptions.RequestException as e:
        st.error(f"Error al activar la campaña ({_format_api_error(e)}).")
        return None

    if not isinstance(result, dict) or result.get("status") not in {"complete", "partial"}:
        st.error("La API devolvió un resultado de activación no válido.")
        return None
    return result


# DEPRECATED
def read_previous_data():
    '''Check for previous data each time the code runs for any reason.
    - If data present: returns the data
    - If data not present:
        - Check for uploaded data, returns them if uploaded
        - If not uploaded data, launch warnings and displays button for start new exploitation, returns empty data'''
        
    
    try:
        saved_data = st.session_state.loaded_data
    except:
        saved_data = False

    st.write('saved', saved_data)

    if not saved_data:
        file = st.sidebar.file_uploader('Archivo temporal', type=['.json'])
        if file is not None:
            file_name = file.name.replace('.json', '')
        else:
            file_name = st.sidebar.text_input('Nombre de archivo')
            if not len(file_name) > 0:
                file_name = None
            else:
                st.session_state.file_name = file_name
    
    if saved_data:
        if 'file_name' in st.session_state:
            file_name = st.session_state.file_name
        else:
            file_name = st.sidebar.text_input('Nombre de archivo')
        
        return st.session_state.file_data, file_name

    

    if file is None:
        
        #st.warning(MayConv('Ningún archivo de explotación* disponible.').all_mayus(mayus=mayus_))
        
        if st.sidebar.button('Nueva explotación'):
            file_data = {}
            st.session_state.file_data = {}
            st.session_state.loaded_data = True
        else:
            if "loaded_data" not in st.session_state:
                file_data = {}
                st.session_state.file_data = {}
                st.session_state.loaded_data = False
            else:
                file_data = st.session_state.file_data
    else:
        file_data = json.load(file)
        st.session_state.file_data = file_data
        st.session_state.loaded_data = True
        
    if not st.session_state.loaded_data:
        #st.text(MayConv('* "explotación" como archivo de conjunto de parcelas, no como elemento de la PAC').all_mayus(mayus=mayus_))
        st.sidebar.error('No hay datos cargados')
        
        
        
    return file_data, file_name




def manage_previous_data(mode:Literal['local', 'cloud']='local'):

    if 'file_data' not in st.session_state:
        st.session_state.file_data = None
    if 'loaded_data' not in st.session_state:
        st.session_state.loaded_data = False
    if 'file_name' not in st.session_state:
        st.session_state.file_name = None
    if 'file_loader' not in st.session_state:
        st.session_state.file_loader = 0


    def local_file_management():
        if st.session_state.file_data is None or st.session_state.file_data == {}:


            uploaded_file = st.sidebar.file_uploader('Archivo temporal', type=['.json'], key=f'uploader {st.session_state.file_loader}')



        
        
            if uploaded_file is not None:
                file_data = json.load(uploaded_file)
                st.session_state.file_data = file_data
                st.session_state.loaded_data = True
                st.session_state.file_name = uploaded_file.name.replace('.json', '')

            new_file_name = st.sidebar.text_input('Nombre de archivo', disabled=uploaded_file is not None, 
                                                value=st.session_state.file_name if 'file_name' in st.session_state else None)
            st.session_state.file_name_to_save = new_file_name

            if uploaded_file is None:
                st.session_state.file_data = {}
                st.session_state.loaded_data = False
                st.session_state.file_name = new_file_name
                

            else:
                try:
                    st.session_state.file_data = json.load(uploaded_file)
                except:
                    st.rerun()
                st.session_state.loaded_data = True
                st.session_state.file_name = uploaded_file.name.replace('.json', '')

        else:
            st.session_state.file_name = st.sidebar.text_input('Nombre de archivo (explotación)',
                                                               help='Cada archivo es una  explotación diferente. Para facilitar ' \
                                                               'su identificación, se recomienda nombrar el archivo como se quiera ' \
                                                               'referenciar la explotación junto con las temporadas guardadas (ej. ' \
                                                               '"secano_20-24", "regadio_2020-2026")')
            c1, c2, c3 = st.sidebar.columns((3,1,1))
            c1.success(f"Archivo {mode}: {st.session_state.file_name}.json")
            del_ = c2.checkbox('Reset')
            if c3.button('🗑️', help="⚠️Elimine la explotación en pantalla. Aseguresé de haber descargado los datos generados " \
            "o perderá su trabajo.⚠️\n\n>Marque \"Reset\" para proceder.", disabled=not del_):
                st.session_state.file_loader += 1
                st.session_state.loaded_data = False
                st.session_state.file_data = None
                st.session_state.file_name = None
                st.rerun()


    def cloud_file_management():
        user_email = st.session_state.get('user_info', {}).get('email')
        auth_time = st.session_state.get('auth_time')
        if not user_email or auth_time is None:
            st.error("No se pudo identificar la sesión autenticada.")
            st.session_state.file_data = None
            st.session_state.loaded_data = False
            return

        fastapi_url = os.getenv("FASTAPI_URL", "http://127.0.0.1:8001")

        try:
            response = requests.get(
                f"{fastapi_url.rstrip('/')}/proxy/user_data/explotations",
                params={"user": "test", "userKey": "test123", "check": 0},
                timeout=(3.05, 35),
            )
            response.raise_for_status()
            exploitations = response.json()
        except ValueError as e:
            st.error(f"Error al procesar la respuesta de la API: {e}")
            st.session_state.file_data = None
            st.session_state.loaded_data = False
            return
        except requests.exceptions.RequestException as e:
            st.error(f"Error al conectar con la API ({_format_api_error(e)}).")
            st.session_state.file_data = None
            st.session_state.loaded_data = False

            return

        if not isinstance(exploitations, list) or not all(
            isinstance(name, str) for name in exploitations
        ):
            st.error("La API devolvió una lista de explotaciones con un formato no válido.")
            st.session_state.file_data = None
            st.session_state.loaded_data = False
            return

        if not exploitations:
            st.warning("No se encontraron explotaciones para el usuario.")
            st.session_state.file_data = None
            st.session_state.loaded_data = False
            return

        c1, c2 = st.sidebar.columns((4, 1))
        key = f'select exploitation {user_email}'
        selection_state_key = f'selected_exploitation {user_email}'
        selected_exploitation = c1.selectbox(
            'Seleccione una explotación',
            exploitations,
            index=(
                exploitations.index(st.session_state[selection_state_key])
                if st.session_state.get(selection_state_key) in exploitations
                else 0
            ),
            key=key,
        )
        st.session_state[selection_state_key] = selected_exploitation

        if selected_exploitation:
            try:
                file_data = download_exploitation_json(
                    user_email,
                    auth_time,
                    selected_exploitation,
                    fastapi_url,
                )
            except requests.exceptions.Timeout:
                st.error("La descarga de la explotación agotó el tiempo de espera.")
                st.session_state.file_data = None
                st.session_state.loaded_data = False
                return
            except ValueError as e:
                st.error(f"Error al procesar los datos de la explotación: {e}")
                st.session_state.file_data = None
                st.session_state.loaded_data = False
                return
            except requests.exceptions.RequestException as e:
                st.error(
                    "Error al descargar la explotación desde la API "
                    f"({_format_api_error(e)})."
                )
                st.session_state.file_data = None
                st.session_state.loaded_data = False
                return

            if file_data:
                c2.success('✅️')
            else:
                c2.error('❌️')
                st.sidebar.warning("No se encontraron datos para la explotación seleccionada.")
            st.session_state.file_data = file_data
            st.session_state.loaded_data = True
            st.session_state.file_name = selected_exploitation


    if mode == 'local':
        local_file_management()
    elif mode == 'cloud':
        cloud_file_management()



def download_file_with_data():

    if st.session_state.get('file_data') not in [None, {}] and st.session_state.get('file_name'):
        file_data_json = json.dumps(st.session_state.file_data, indent=5)
        st.sidebar.download_button(label='Descargar datos',
                                   data=file_data_json,
                                   file_name=st.session_state.file_name,#+'.json',
                                   mime='application/json')

    elif not st.session_state.get('file_name'):
        st.sidebar.warning('Intruduzca nombre de explotación para el archivo descargable.')

    else:
        st.sidebar.warning('No hay datos para descargar')