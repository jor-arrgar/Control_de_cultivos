import streamlit as st
st.set_page_config(
    page_title="Control de cultivos",
    layout="wide",
    page_icon="🌱",
    )

import random
st.session_state.setdefault("rerun_seed", random.randint(0, 1000000))

from lib.support.classes import UserManager

# Authentication variables


def main():

    # @NOTE: Implement user auth system here
    UserManager()

    

    if 'last_page' not in st.session_state:
        st.switch_page("pages/0_inicio.py")

    else:
        st.switch_page(st.session_state.last_page)



if __name__ == "__main__":
    main()
