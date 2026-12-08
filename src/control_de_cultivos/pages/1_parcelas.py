from copy import deepcopy

import streamlit as st
st.set_page_config(
    page_title="Control de cultivos",
    layout="wide",
    page_icon="🌱",
    )



from lib.support.pages_control import navigation_menu
from lib.support.accesibility import accesibility
from lib.support.prev_data_management import (
    download_file_with_data,
    manage_previous_data,
    save_exploitation_json,
)
from lib.support.functions import check_fastapi_status
from lib.support.classes import UserManager

from lib.pages.p0_inicio.welcome_texts import help_messages
from lib.pages.p1_parcelas.new_field import new_field, display_new_field, update_new_field, display_all_fields
from lib.pages.p1_parcelas.delete_field import delete_field




# MARK: Page initialization
navigation_menu()
accesibility(show_strings=False)
st.session_state.last_page = "pages/1_parcelas.py"
UserManager()

working_fastapi = check_fastapi_status()
if not working_fastapi:
    st.warning("La API no está disponible. La funcionalidad de almacenamiento en la nube no está disponible.", icon="⚠️")
    manage_previous_data(mode='local')
else:
    #st.success("La API está disponible.", icon="✅")
    manage_previous_data(mode='cloud')


# MARK: Page content
c1, c2 = st.columns((8, 2))
st.title("Gestión de parcelas 🚜")

file_data = st.session_state.get('file_data', {})
tab = st.segmented_control("Acción", ["Listado de parcelas", "Nueva parcela", "Eliminar parcela"],
                           default="Listado de parcelas", key="parcels_action_selector")


if file_data is not None:
    if tab == "Listado de parcelas":
        st.header("Listado de parcelas")
        display_all_fields(file_data)

    elif tab == "Nueva parcela":
        st.header("Nueva parcela")
        help_messages('nueva parcela', c2)

        new_field_ = new_field()
        
        new_field_df = display_new_field(new_field_)
        original_file_data = deepcopy(file_data)
        file_data_ = update_new_field(new_field_, file_data, new_field_df)
        st.session_state.file_data = file_data_

        if working_fastapi and file_data_ != original_file_data:
            correct = save_exploitation_json(file_data_)
            if correct:
                st.rerun()
            else:
                st.error("Error al guardar los datos en la nube. Por favor, inténtelo de nuevo más tarde.")


    elif tab == "Eliminar parcela":
        st.header("Eliminar parcela")
        help_messages('eliminar parcela', c2)

        file_data_, removed = delete_field(file_data)

else:
    st.warning('Por favor, cargue el archivo de datos o cree uno (en memoria) asignándole el nombre en la barra lateral izquierda.')

# MARK:DOWNLOAD FILE BUTTON
download_file_with_data()
