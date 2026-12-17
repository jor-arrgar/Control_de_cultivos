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
from lib.support.classes import UserManager

from lib.pages.p0_inicio.welcome_texts import welcome_message, help_messages
from lib.support.functions import check_fastapi_status
from lib.pages.p4_usuarios.register import User


navigation_menu()
accesibility(show_strings=False)
st.session_state.last_page = "pages/4_usuarios.py"
UserManager()



working_fastapi = check_fastapi_status()
if not working_fastapi:
    st.warning("La API no está disponible. La funcionalidad de almacenamiento en la nube no está disponible y por tanto el \
               control de usuarios, tampoco.", icon="⚠️")
    st.info("Puede trabajar con la aplicación cargando y descargando los archivos de explotación manualmente desde el resto de menús.", icon="ℹ️")
else:
    c1, c2 = st.columns((8, 2))
    c1.title("Perfil de usuario 👥")

    user = User(added_stkey = "1")
    #user.display_form_info()
    user.form()

    check, values = user.check_form_entry_values()
    if not check:
        st.warning(values.get('message', "Error en los datos del formulario"), icon="⚠️")