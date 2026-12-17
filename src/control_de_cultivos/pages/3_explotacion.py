import streamlit as st
st.set_page_config(
    page_title="Control de cultivos",
    layout="wide",
    page_icon="🌱",
    )
import random 
st.session_state.setdefault("rerun_seed", random.randint(0, 1000000))

from lib.support.pages_control import navigation_menu
from lib.support.accesibility import accesibility
from lib.support.prev_data_management import  manage_previous_data, download_file_with_data
from lib.support.functions import check_fastapi_status
from lib.support.classes import UserManager

from lib.pages.p0_inicio.welcome_texts import welcome_message, help_messages
from lib.pages.p3_explotacion.displaing_explotitaion import (
    crops_distribution,
    exploitation_map,
    fields_distributions,
)


# MARK: Page initialization
navigation_menu()
accesibility(show_strings=False)
st.session_state.last_page = "pages/3_explotacion.py"
UserManager()

working_fastapi = check_fastapi_status()
if not working_fastapi:
    st.warning("La API no está disponible. La funcionalidad de almacenamiento en la nube no está \
               disponible. Puede generar datos y descargarlos en formato .json. Puede cargar un \
               archivo ya generado con datos guardados para seguir trabajando sobre ellos.", icon="⚠️")
    manage_previous_data(mode='local')
else:
    #st.success("La API está disponible.", icon="✅")
    manage_previous_data(mode='cloud')


# MARK: Page content
c1, c2 = st.columns((8, 2))
c1.title("Visor de explotación 🌾")
help_messages('visualizar explotación', c2)

file_data = st.session_state.get('file_data', None)


if file_data is not None and file_data != {}:
    tab1, tab2, tab3 = st.tabs(
        ['Mapa de explotación', 'Cultivos por temporada', 'Parcelas catastrales']
    )

    with tab3:
        fields_distributions(file_data)
        
    with tab2:
        crops_distribution(file_data)

    with tab1:
        exploitation_map(file_data)

else:
    st.warning('Cargue datos o genere una nueva explotación')

# MARK:DOWNLOAD FILE BUTTON
download_file_with_data()