import streamlit as st
st.set_page_config(
    page_title="Control de cultivos",
    layout="wide",
    page_icon="🌱",
    )
import random
st.session_state.setdefault("rerun_seed", random.randint(0, 1000000))

from copy import deepcopy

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
from lib.pages.p1_parcelas.update_field import (
    update_all_parcel_geometries,
    update_parcel,
    update_season,
)
from lib.pages.p1_parcelas.delete_field import delete_field


def save_updated_file_data(updated_file_data, original_file_data, working_fastapi):
    if updated_file_data == original_file_data:
        return

    st.session_state.file_data = updated_file_data
    if working_fastapi:
        if save_exploitation_json(updated_file_data):
            st.rerun()
        else:
            st.error("Error al guardar los datos en la nube. Por favor, inténtelo de nuevo más tarde.")
        return

    st.session_state.setdefault("rerun_seed", random.randint(0, 1000000))
    st.session_state.rerun_seed += 1
    st.rerun()




# MARK: Page initialization
navigation_menu()
accesibility(show_strings=False)
st.session_state.last_page = "pages/1_parcelas.py"
UserManager()

working_fastapi = check_fastapi_status()
#working_fastapi = False  # Temporary disable cloud saving to test no-API workflow
if not working_fastapi:
    st.warning("La API no está disponible. La funcionalidad de almacenamiento en la nube no está \
               disponible. Puede generar datos y descargarlos en formato .json. Puede cargar un \
               archivo ya generado con datos guardados para seguir trabajando sobre ellos.", icon="⚠️")
    data_mode = 'local'
else:
    data_mode = 'cloud'
    #st.success("La API está disponible.", icon="✅")
manage_previous_data(mode=data_mode)


# MARK: Page content
c1, c2 = st.columns((8, 2))
st.title("Gestión de parcelas 🚜")

file_data = st.session_state.get('file_data', {})
tab = st.segmented_control(
    "Acción",
    [
        "Listado de parcelas",
        "Nueva parcela",
        "Actualizar parcela",
        "Actualizar geometrías oficiales",
        "Actualizar temporada",
        "Eliminar parcela",
    ],
                           default="Listado de parcelas", key="parcels_action_selector")


if file_data is not None:
    if tab == "Listado de parcelas":
        st.header("Listado de parcelas")
        display_all_fields(file_data)

    elif tab == "Nueva parcela":
        st.header("Nueva parcela")
        help_messages('nueva parcela', c2)

        new_field_, info_col = new_field(working_api=working_fastapi)

        with info_col:
            new_field_df = display_new_field(new_field_)
            if not new_field_df.empty:
                original_file_data = deepcopy(file_data)
                file_data_ = update_new_field(new_field_, file_data, new_field_df)
                st.session_state.file_data = file_data_

                st.write(st.session_state.file_data)
                if working_fastapi and file_data_ != original_file_data:
                    correct = save_exploitation_json(file_data_)
                    if correct:
                        st.rerun()
                    else:
                        st.error("Error al guardar los datos en la nube. Por favor, inténtelo de nuevo más tarde.")
                elif file_data != original_file_data:
                    st.session_state.setdefault("rerun_seed", random.randint(0, 1000000))
                    st.session_state.rerun_seed += 1
                    st.rerun()

    elif tab == "Actualizar parcela":
        st.header("Actualizar parcela")
        original_file_data = deepcopy(file_data)
        updated_file_data = update_parcel(file_data, working_fastapi)
        save_updated_file_data(
            updated_file_data,
            original_file_data,
            working_fastapi,
        )

    elif tab == "Actualizar geometrías oficiales":
        st.header("Actualizar geometrías oficiales")
        original_file_data = deepcopy(file_data)
        updated_file_data = update_all_parcel_geometries(
            file_data,
            working_fastapi,
        )
        save_updated_file_data(
            updated_file_data,
            original_file_data,
            working_fastapi,
        )

    elif tab == "Actualizar temporada":
        st.header("Actualizar temporada")
        original_file_data = deepcopy(file_data)
        updated_file_data = update_season(file_data)
        save_updated_file_data(
            updated_file_data,
            original_file_data,
            working_fastapi,
        )

    elif tab == "Eliminar parcela":
        st.header("Eliminar parcela")
        help_messages('eliminar parcela', c2)

        file_data_, removed = delete_field(file_data)

else:
    st.warning('Por favor, cargue el archivo de datos o cree uno (en memoria) asignándole el nombre en la barra lateral izquierda.')

# MARK:DOWNLOAD FILE BUTTON
download_file_with_data()
