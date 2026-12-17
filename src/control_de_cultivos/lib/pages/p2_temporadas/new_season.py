import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go


from lib.PAC.checkers import NOT_IN_PAC_CROP, PAC_2023_2027


from st_aggrid import AgGrid, GridUpdateMode, JsCode
from st_aggrid.grid_options_builder import GridOptionsBuilder
from st_aggrid import JsCode



crop_list = ['Ajo', 'Barbecho', 'Barbecho semillado', 'Cebada', 'Centeno', 'Colza', 'Garbanzo', 'Girasol',
             'Guisante', 'Lenteja' , 'Maiz', 'Patata', 'Remolacha', 'Trigo', 'Triticale', NOT_IN_PAC_CROP, None]

up_crops = ['Colza' , 'Garbanzo' , 'Girasol' , 'Guisante' , 'Lenteja']
leguminous_crops = ['Garbanzo' , 'Guisante' , 'Lenteja']

## https://medium.com/@nikolayryabykh/enhancing-your-streamlit-tables-with-aggrid-advanced-tips-and-tricks-250d4b57903


    


def display_data(data):
    st.write(data)
    

def check_for_past_seasons(field_info):
    
    if 'temporadas' in list(field_info.keys()):
        return field_info['temporadas']
    
    return {}


def display_fields_pop_up(file_data):
    
    #modal = Modal(key="Datos catastrales",title="Datos catastrales", padding=10, max_width=600)
    #with modal.container():

    @st.dialog(title="Datos catastrales", width="medium")
    def display_fields():
        st.write(" | ".join(['Nombre de parcela', 'Municipio', 'Poligono', 'Parcela']))
        for field, data in file_data.items():
            location = data['localizacion']
            st.write(field, "|", location['municipio'][:3], ',', location['poligono'], ' ', location['parcela'])
    display_fields()
        
    

def set_field_divisions(file_data, show, col):

    # SETTING DATAFRAME WITH PAST VALUES

    available_years = {
        int(year)
        for info in file_data.values()
        for year in check_for_past_seasons(info)
    }
    last_years = [str(year) for year in sorted(available_years)[-3:]]
    last_years = [
        *[f'Año sin establecer {year + 1}' for year in range(3 - len(last_years))],
        *last_years,
    ]

    new_file_data_lists = []
    for field, info in file_data.items():
        last_seasons = check_for_past_seasons(info)

        seasons_by_year = {int(year): season for year, season in last_seasons.items()}
        historical_values = []
        for year in last_years:
            if year.startswith('Año sin establecer'):
                season = None
            else:
                season = seasons_by_year.get(int(year))

            if season is None:
                historical_values.append(None)
            elif show == 'Cultivo':
                historical_values.append(list(season.keys()))
            else:
                historical_values.append(list(season.values()))

        new_file_data_lists.append([
            field,
            info['superficie'],
            *historical_values,
            info['superficie'],
        ])

    latest_year = max(available_years, default=1999)
    season_year = col.number_input(
        'Año',
        value=latest_year+1,
        min_value=2000,
        max_value=2100,
        step=1,
        help='Año de la temporada administrativa de la PAC. Ej: Temporada septiembre 2023 - agosto 2024 => año 2024',
        key=f'season year {st.session_state.file_name} {st.session_state.rerun_seed}',
    )
    year_columns = [str(year) for year in last_years]
    new_file_data_df = pd.DataFrame(
        new_file_data_lists,
        columns=['Parcela', 'Superficie', *year_columns, 'Dividir'],
    )


    # MOUNTING AG GRID WITH DIVISIONS COLUMN EDITABLE TO SET THE NUMBER OF DIVISIONS IN THE FIELD
    for year in last_years:
        if str(year).startswith('Año sin establecer'):
            continue
        new_file_data_df.loc[:, str(year)] = new_file_data_df[str(year)].apply(lambda x: ', '.join(x) if isinstance(x, list) else None)

    #new_file_data_df.loc[:, 'Dividir'] = new_file_data_df.loc[:, 'Dividir'].astype(str)
    new_file_data_df['Dividir'] = (
    new_file_data_df['Dividir']
    .fillna('')
    .astype(str)
)
    gd = GridOptionsBuilder.from_dataframe(new_file_data_df)
    
    gd.configure_pagination(enabled=True)
    gd.configure_default_column(groupable=True)
    gd.configure_column('Parcela', editable=False)
    gd.configure_column('Superficie', editable=False)
    gd.configure_column(str(last_years[-3]), editable=False)
    gd.configure_column(str(last_years[-2]), editable=False)
    gd.configure_column(str(last_years[-1]), editable=False)
    
    gd.configure_column('Dividir', editable=True, cellDataType='text', type=['textColumn'])
    
    gd.configure_auto_height()
    
    gridOptions = gd.build()
    
    

    grid_table = AgGrid(new_file_data_df,
                        gridOptions=gridOptions,
                        fit_columns_on_grid_load=True,
                        height=500,
                        width='100%',
                        theme='streamlit',
                        update_mode=GridUpdateMode.GRID_CHANGED,
                        reload_data=False,
                        allow_unsafe_jscode=True,
                        editable=True,
                        key=f'split parcels table {st.session_state.file_name}-{season_year}-{st.session_state.rerun_seed}')
    
    

    # CHECKING FOR DIVISION COLUMN VALUES INTEGRITY

    new_df = grid_table['data']
    expected_columns = [
        'Parcela',
        'Superficie',
        *year_columns,
        'Dividir',
    ]
    new_df = new_df.reindex(columns=expected_columns)

    historical_values_by_field = (
        new_file_data_df.set_index('Parcela')[year_columns].to_dict('index')
    )
    new_fields_list = []

    correct = True
    for field, divide in new_df[['Parcela', 'Dividir']].itertuples(index=False, name=None):
        historical_values = historical_values_by_field[field]
        historical_values = [
            None if pd.isna(value) else value
            for value in historical_values.values()
        ]

        divisions = str(divide).replace(' ', '').split(',')

        
        for pos, div in enumerate(divisions):
            
            try:
                [float(val) for val in div if val != '.']
            except:
                st.warning(f'Error => {field} ({div}) <=')
                correct = False
                
            if correct:
                
                if len(divisions) > 1:
                
                    if pos > 27:
                        letter_pos = pos % 27 + 1
                    else:
                        letter_pos = pos + 1
                    
                    new_subfield_name = f'{field}-{chr(letter_pos+96)}'

                else:
                    new_subfield_name = field
                    
                new_surface = float(div)
                
                new_fields_list.append([
                    new_subfield_name,
                    new_surface,
                    *historical_values,
                ])

    # RETURNING DATA
    
    proceed = st.checkbox('Continuar con los datos introducidos', key=f'proceed {st.session_state.file_name}-{season_year}-{st.session_state.rerun_seed}',
                          disabled=not correct)
    if correct:
                    
        new_fields_df = pd.DataFrame(
            new_fields_list,
            columns=['Parcela', 'Superficie', *year_columns],
        )

        if proceed:
            return new_fields_df, last_years, season_year
        else:
            return None, None, None
    
    else:
        
        st.error('Compruebe los valores de división de parcelas. Deben cumplir con la estructura establecida. (Pulse botón "Ayuda" para más información)')
        
        return None, None, None  
                

def set_crops(field_divisons_df, last_years, file_data=None):
    excluded_by_last_season = pd.Series(False, index=field_divisons_df.index)
    latest_years = [year for year in last_years if not str(year).startswith('Año sin establecer')]
    if file_data and latest_years:
        latest_year = str(latest_years[-1])
        for index, field in field_divisons_df['Parcela'].items():
            parent_field = field.split('-')[0]
            seasons = check_for_past_seasons(file_data.get(parent_field, {}))
            latest_season = seasons.get(latest_year, seasons.get(int(latest_year), {}))
            excluded_by_last_season.loc[index] = set(latest_season) == {NOT_IN_PAC_CROP}

    field_divisons_df['Cultivo'] = excluded_by_last_season.map(
        lambda excluded: NOT_IN_PAC_CROP if excluded else None
    )
    field_divisons_df['No incluida en la PAC'] = field_divisons_df['Cultivo'].eq(NOT_IN_PAC_CROP)
    field_divisons_df['Intercambio'] = False#np.nan
    
    
    gd_2 = GridOptionsBuilder.from_dataframe(field_divisons_df)
    
    gd_2.configure_pagination(enabled=True)
    gd_2.configure_default_column(groupable=True)
    gd_2.configure_column('Parcela', editable=False)
    gd_2.configure_column('Superficie', editable=False)

    
    
    checkbox_renderer = JsCode("""
                                class CheckboxRenderer{

                                    init(params) {
                                        this.params = params;

                                        this.eGui = document.createElement('input');
                                        this.eGui.type = 'checkbox';
                                        this.eGui.checked = params.value;

                                        this.checkedHandler = this.checkedHandler.bind(this);
                                        this.eGui.addEventListener('click', this.checkedHandler);
                                    }

                                    checkedHandler(e) {
                                        let checked = e.target.checked;
                                        let colId = this.params.column.colId;
                                        this.params.node.setDataValue(colId, checked);
                                    }

                                    getGui(params) {
                                        return this.eGui;
                                    }

                                    destroy(params) {
                                    this.eGui.removeEventListener('click', this.checkedHandler);
                                    }
                                }//end class
                                """)
    gd_2.configure_column('Intercambio', editable=True, cellEditor=checkbox_renderer)
    gd_2.configure_column('No incluida en la PAC', editable=True, cellEditor=checkbox_renderer)
    
    gd_2.configure_column('Cultivo', editable=True, cellEditor='agSelectCellEditor', cellEditorParams={'values': crop_list })

    gd_2.configure_auto_height()
    
    gridOptions = gd_2.build()
    

    grid_table_2 = AgGrid(field_divisons_df,
                        gridOptions=gridOptions,
                        fit_columns_on_grid_load=True,
                        height=250,
                        width='100%',
                        theme='streamlit',
                        update_mode=GridUpdateMode.GRID_CHANGED,
                        reload_data=False,
                        allow_unsafe_jscode=True,
                        editable=True)
    
    
    df = grid_table_2['data']

    historical_columns = [str(year) for year in last_years]
    df = df[['Parcela', 'Superficie', *historical_columns, 'Cultivo', 'No incluida en la PAC', 'Intercambio']].copy()

    df['Intercambio'].fillna(False, inplace=True)
    df['Intercambio'][df['Intercambio'] == 1]
    df['Intercambio'].replace(1, True)
    excluded = df['No incluida en la PAC'].fillna(False).astype(bool) | df['Cultivo'].eq(NOT_IN_PAC_CROP)
    df.loc[excluded, 'Cultivo'] = NOT_IN_PAC_CROP
    df.loc[excluded, 'Intercambio'] = False
    df['No incluida en la PAC'] = excluded
    
    return df


def field_exchange(new_crops_df):
    
    exchanged = new_crops_df[new_crops_df['Intercambio'] == 1]
    values = []
    if len(exchanged) > 0:
        for field, tab in zip(exchanged.values, st.tabs(list(exchanged['Parcela']))):
            with tab:
                st.write('-- Indique la parcela y cultivo por el que se va a intercambiar')

                c1, c2, c3, c4, c5, c6 = st.columns((3, 1, 1, 3, 1,1))
                
                municipality = c1.text_input('Municipio', key=f'{field}_municipio')
                field_polygon = c2.number_input('Polígono', 0, key=f'{field}_poligono')
                field_number = c3.number_input('Parcela', 0, key=f'{field}_parcela')
                owner = c4.text_input('Dueño', key=f'{field}_dueño')
                crop = c5.selectbox('Cultivo',['']+ crop_list, key=f'{field}_cultivo')
                surface = c6.number_input('Superficie', min_value=0.00, value=float(field[1]), key=f'{field}_superficie')
                values.append({'municipio':municipality, 'poligono':field_polygon, 'parcela':field_number, 'dueño':owner, 'cultivo':crop, 'parcela original':field[0], 'superficie':surface})
        
        #st.table(pd.DataFrame(values))
        return values
    else:
        return None
            
               
            
def plot_crop_surfaces(crops):
    
    labels = list(crops.keys())
    values = list(crops.values())

    fig = go.Figure(data=[go.Pie(labels=labels, values=values)])

    fig.update_traces(
        texttemplate='%{label}<br>%{percent}<br>%{value:.3f} ha',
        pull=[0.1, 0, 0],
        hole=0.2,
    )
    fig.update_layout(width=300 , height=300)
    
    st.sidebar.plotly_chart(fig, alt='Crop distribution by hectares and percentage')



def checker(fields_df, exchange_df):

    excluded = fields_df['Cultivo'].eq(NOT_IN_PAC_CROP)
    if 'No incluida en la PAC' in fields_df.columns:
        excluded |= fields_df['No incluida en la PAC'].fillna(False).astype(bool)
    included_fields = fields_df.loc[~excluded]

    if included_fields.empty:
        st.warning('No hay parcelas incluidas en la PAC para comprobar.')
        return True

    if included_fields['Cultivo'].isna().any():
        st.warning('Hay parcelas sin asignar cultivos. Aseguresé de que no han sido incluidas en la PAC de este año.')
        return None

    if exchange_df is None:
        st.write('-- No hay ningún intercambio de superficie')

    if len(included_fields) > 0:
        st.warning("Hay parcelas de la lista que no están incluidas en la PAC de esta temporada.")



    checker_ = PAC_2023_2027(included_fields, exchange_df)
    
    #crops, crops_percent, wrong_fields = checker_.return_info()    
    pac_check_conditionality = checker_.check_conditionality()
    if pac_check_conditionality != 0:
        st.error(f'INCOMPATIBILIDADES CON LA CONDICIONALIDAD:')
        for error in pac_check_conditionality:
            error_message_conditionality = PAC_2023_2027.error_code_translator(error)
            st.error(f'   --{error_message_conditionality[0]}: {error_message_conditionality[1]}')
    else:
        st.write('-- CONDICIONALIDAD "BCAM7" y "BCAM8" CORRECTAS')
            
    ecoregimen = st.number_input('Ecoregimen', min_value=3, max_value=5, value=3) # Hay del 1 al 8, pero a agricultura se aplican estos
    
    pac_check_ecoregimen = checker_.check_ecoregimen(ecoregimen)
    if pac_check_ecoregimen != 0:
        ecoregimen_name = PAC_2023_2027.error_code_translator(pac_check_ecoregimen[0])[0]
        st.error(f'INCOMPATIBILIDADES CON: {ecoregimen_name}')
        for error in pac_check_ecoregimen:
            error_message_ecoregimen = PAC_2023_2027.error_code_translator(error)
            st.error(f'   -- {error_message_ecoregimen[1]} - {error_message_ecoregimen[2]}')
    else:
        st.write(f'-- ECORREGIMEN "{checker_.eco345}" CORRECTO')

    
    st.sidebar.write('Hc totales: ', checker_.total_surface)
    st.sidebar.write('Hc barbecho minimo: ', checker_.barbecho_surface)
    plot_crop_surfaces(checker_.crops)

    if pac_check_conditionality == 0 and pac_check_ecoregimen == 0:
        return True
    
    else:
        if pac_check_conditionality == 6:
            error_message = error_message + f'\n\nEn {checker_.wrong_crop_series}'
    
        return False
    

    
def check_for_bypasses(new_crops_df, year, file_data, check_):
    
    bypass, replace, not_assigned = True, True, True
    
    if not check_:
        bypass = st.checkbox('Permitir incumplir condiciones')
        
    for parcela in new_crops_df['Parcela']:

            
        if 'temporadas' not in file_data[parcela.split('-')[0]].keys():
            continue

        if year in file_data[parcela.split('-')[0]]['temporadas'].keys():
            st.warning('Se va a reemplazar una entrada existente')
            replace = st.checkbox('Remplazar')
            break


    if any([crop == 'None' or pd.isna(crop) for crop in new_crops_df['Cultivo']]):
        st.warning('Parcelas sin asignar cultivos')
        not_assigned = st.checkbox('Continuar sin asignar')
        
    return replace, bypass, not_assigned

def add_new_season(file_data, exchange_df, merged_fields, year):
    
    new_file_data = file_data.copy()

    
    for field in merged_fields.keys():
        if 'temporadas' not in list(new_file_data[field].keys()):
            new_file_data[field].update({'temporadas':{}})
        if 'temporadas intercambio' not in list(new_file_data[field].keys()):
            new_file_data[field].update({'temporadas intercambio':{}})
            
        if year in new_file_data[field]['temporadas'].keys():
            new_file_data[field]['temporadas'].pop(year, None)
        if year in new_file_data[field]['temporadas intercambio'].keys():
            new_file_data[field]['temporadas intercambio'].pop(year, None)
            
        new_file_data[field]['temporadas'].update({year:merged_fields[field]})
        if exchange_df is not None:
            if field in exchange_df['parcela original']:
                exchanged_field = list(exchange_df[exchange_df['parcela original']==field].values)
                exchanged_field.pop(-2)
                exchanged_keys = list(exchange_df.columns)
                exchanged_keys.pop(-2)
                
                exchanged_field_dict = {}
                [exchanged_field_dict.update({key, val}) for key, val in zip(exchanged_keys, exchanged_field)]
                new_file_data[field]['temporadas intercambio'].update({year:exchanged_field_dict})
            
        
    return new_file_data





    
    
                
                