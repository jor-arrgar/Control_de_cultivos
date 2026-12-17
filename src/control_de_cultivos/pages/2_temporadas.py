import streamlit as st
st.set_page_config(
    page_title="Control de cultivos",
    layout="wide",
    page_icon="🌱",
    )
import random
st.session_state.setdefault("rerun_seed", random.randint(0, 1000000))

import pandas as pd
from copy import deepcopy

from lib.support.pages_control import navigation_menu
from lib.support.accesibility import accesibility
from lib.support.functions import merge_by_field
from lib.support.prev_data_management import (
    activate_campaign,
    download_file_with_data,
    manage_previous_data,
    save_exploitation_json,
)
from lib.support.functions import check_fastapi_status
from lib.support.classes import UserManager

from lib.pages.p0_inicio.welcome_texts import welcome_message, help_messages
from lib.pages.p2_temporadas.new_season import set_field_divisions, set_crops, field_exchange, checker, check_for_bypasses, add_new_season, display_fields_pop_up



# MARK: Page initialization
navigation_menu()
accesibility(show_strings=False)
st.session_state.last_page = "pages/2_temporadas.py"
UserManager()


working_fastapi = check_fastapi_status()
#working_fastapi = False  # Temporary disable cloud saving due to API issues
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
c1.title("Temporadas de cultivo - Nueva temporada 🗓️")
help_messages('nueva temporada', c2)

file_data = st.session_state.get('file_data', None)

if file_data is not None and file_data != {}:
    c3, c4 = st.columns(2)
    
    #display_data(file_data)


    show = c4.selectbox('Mostrar en tabla', ('Cultivo', 'Superficie'))

    division_tab, crops_tab = st.tabs(['1. División de parcelas', '2. Asignación de cultivos a cada parcela/división'])

    with division_tab:
        field_divisions, last_years, year = set_field_divisions(file_data, show, c3)

    with crops_tab:
        if field_divisions is not None:
            c1, c2 = st.columns((3, 1))
            c2.write('<p style=font-size:10px;color:red;font-weight:bold>Por alguna razón, si se quiere establecer \
                    un intercambio tiene que hacerse antes de cualquier cultivo</p>',
                        unsafe_allow_html=True)
            
            
            new_crops_df = set_crops(field_divisions, last_years, file_data)
            exchanged = field_exchange(new_crops_df)
            if exchanged is not None:
                exchanged_df = pd.DataFrame(exchanged)
            else:
                exchanged_df = None

            merged_fields = merge_by_field(new_crops_df)
            st.caption(
                "Puedes activar la campaña con asignaciones parciales o sin cultivos; "
                "podrás completarlas más adelante."
            )
            activate_clicked = st.button(
                'Guardar y activar campaña en SQL',
                type='primary',
                disabled=not working_fastapi,
            )

            # función de checkeo de condiciones PAC

            check_ = checker(new_crops_df, exchanged_df)
            save_clicked = False
            if check_ is not None:
                bypass, replace, not_assigned = check_for_bypasses(new_crops_df, year, file_data, check_)

                if st.sidebar.button('Relacion catastral'):
                    display_fields_pop_up(file_data)
                    
                #file_data_ = add_new_season(file_data, exchanged_df, merged_fields, year)
                #st.write(file_data_)
                st.write(bypass, replace, not_assigned)
                if bypass and replace and not_assigned:
                    save_clicked = st.button('Guardar temporada')

            if save_clicked or activate_clicked:
                original_file_data = deepcopy(file_data)
                file_data_ = add_new_season(
                    file_data,
                    exchanged_df,
                    merged_fields,
                    year,
                )
                st.session_state.file_data = file_data_

                changed = file_data_ != original_file_data
                saved = not changed
                if changed and working_fastapi:
                    saved = save_exploitation_json(file_data_)
                    if not saved:
                        st.error("Error al guardar los datos en la nube. Por favor, inténtelo de nuevo más tarde.")
                elif changed:
                    saved = True

                if save_clicked and saved and changed:
                    st.rerun()

                if activate_clicked and saved:
                    result = activate_campaign(
                        st.session_state.file_name,
                        int(year),
                        file_data_,
                    )
                    if result is not None:
                        st.success(
                            f"Campaña {result['season_year']} activada: "
                            f"{result['synced']} de {result['total']} parcelas sincronizadas."
                        ) if result["status"] == "complete" else st.warning(
                            f"Activación parcial: {result['synced']} de "
                            f"{result['total']} parcelas sincronizadas."
                        )
                        if result.get("province_defaulted"):
                            st.info(
                                "Se asumió Valladolid como provincia para estas parcelas "
                                "antiguas: "
                                + ", ".join(result["province_defaulted"])
                            )
                        not_found = [
                            parcel["parcel_name"]
                            for parcel in result.get("parcels", [])
                            if parcel.get("cadastral_status") == "not_found"
                        ]
                        if not_found:
                            st.error(
                                "Catastro no encontró estas parcelas. Comprueba sus "
                                "datos catastrales: "
                                + ", ".join(not_found)
                            )
                        lookup_errors = [
                            parcel["parcel_name"]
                            for parcel in result.get("parcels", [])
                            if parcel.get("cadastral_status") == "lookup_error"
                        ]
                        if lookup_errors:
                            st.warning(
                                "No se pudo consultar Catastro para estas parcelas; "
                                "inténtalo de nuevo: "
                                + ", ".join(lookup_errors)
                            )
                        for parcel_result in result.get("parcels", []):
                            if parcel_result.get("status") == "database_error":
                                st.error(
                                    "No se pudo sincronizar la parcela "
                                    f"'{parcel_result['parcel_name']}' en SQL."
                                )
                #st.experimental_rerun()
        else:
            st.warning('Revise la tabla de divisiones de parcelas. Puede que la configuración establecida sea incorrecta o que no haya marcado \
                       casilla de verificación "Continuar con los datos introducidos"')
else:
    st.warning('Cargue datos o genere una nueva explotación')

        

# MARK:DOWNLOAD FILE BUTTON
download_file_with_data()
