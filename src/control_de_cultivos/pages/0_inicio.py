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
from lib.support.prev_data_management import  (read_previous_data, 
                                               manage_previous_data, 
                                               download_file_with_data)
from lib.support.functions import check_fastapi_status
from lib.support.classes import UserManager

from lib.pages.p0_inicio.welcome_texts import (welcome_message, 
                                               help_messages)




# MARK: Page initialization
navigation_menu()
accesibility(show_strings=False)
st.session_state.last_page = "pages/0_inicio.py"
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
c1.title("Control de cultivos 🌱")
help_messages('inicio', c2)
welcome_message()


# MARK:DOWNLOAD FILE BUTTON
download_file_with_data()










# FILE DOWNLOAD
#if (file_name is not None) and (file_data is not None) and (file_name != ''): 
#    
#    # Check for incorrect crops
#    for field, data in file_data.items():
#        for season, crop_surface in data['temporadas'].items():
#            for crop, surface in tuple(crop_surface.items()):
#                if crop == '':
#                    file_data[field]['temporadas'][season].pop(crop, None)
#                    
#                    file_data[field]['temporadas'][season][None] = surface
#
#    # Check for all season keys as integers
#    for field, data in file_data.items():
#        for season, crop_surface in tuple(data['temporadas'].items()):
#            if type(season) == str:
#                file_data[field]['temporadas'].pop(season, None)
#                
#                file_data[field]['temporadas'][int(season)] = crop_surface
#
#
#    file_data_json = json.dumps(file_data, indent=5, sort_keys=True)
#    st.sidebar.download_button(label='Descargar datos',
#                       data=file_data_json,
#                       file_name=file_name+'.json',
#                       mime='application/json')
