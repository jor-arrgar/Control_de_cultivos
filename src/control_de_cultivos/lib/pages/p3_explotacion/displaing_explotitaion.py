import streamlit as st
import matplotlib.pyplot as plt
import seaborn as sns
import plotly.graph_objects as go
import pandas as pd
import numpy as np

from lib.pages.p1_parcelas.new_field import display_all_fields
from lib.support.classes import InteractiveMap
from lib.support.functions import traduce_booleans
from lib.PAC.checkers import NOT_IN_PAC_CROP


CROP_COLORS = {
    'Ajo': '#8c564b',
    'Barbecho': '#bcbd22',
    'Barbecho semillado': '#dbdb8d',
    'Cebada': '#1f77b4',
    'Centeno': '#aec7e8',
    'Colza': '#ff7f0e',
    'Garbanzo': '#2ca02c',
    'Girasol': '#f1c40f',
    'Guisante': '#17becf',
    'Lenteja': '#9467bd',
    'Maiz': '#e377c2',
    'Patata': '#d62728',
    'Remolacha': '#7f7f7f',
    'Trigo': '#4c78a8',
    'Triticale': '#59a14f',
    NOT_IN_PAC_CROP: '#6b7280',
}
UNSELECTED_CROP_COLOR = '#bdbdbd'
UNKNOWN_CROP_COLOR = '#737373'


def group_by(df, groups_column, column_to_be_grouped, rent_column):
    
        # Group by town_column and sum surface_column
    merged_data = pd.DataFrame(df.groupby([groups_column, rent_column])[column_to_be_grouped].sum())
   
    # Reset the index and assign it to a new column called 'Town'
    merged_data.reset_index(inplace=True)
    merged_data.rename(columns={groups_column: groups_column}, inplace=True)
    
    return merged_data

def surface_by_town(fields_dataframe, town_column, rent_column, surface_column):
    
    
    
    # Merge by town
    st.subheader('Por municipio')
    fields_dataframe_own = fields_dataframe[fields_dataframe[rent_column]=='NO']
    fields_dataframe_rent = fields_dataframe[fields_dataframe[rent_column]=='SI']
    merged_surface_by_town_own = group_by(fields_dataframe_own, town_column, surface_column, rent_column)
    merged_surface_by_town_rent = group_by(fields_dataframe_rent, town_column, surface_column, rent_column)
    fig = go.Figure(data=[go.Bar(x=merged_surface_by_town_own[town_column],
                                 y=merged_surface_by_town_own[surface_column],
                                 name='Propias'),
                          go.Bar(x=merged_surface_by_town_rent[town_column],
                                 y=merged_surface_by_town_rent[surface_column],
                                 name='En renta'),
                          ])
    fig.update_layout(barmode='stack')
    st.plotly_chart(fig)
    
    
    




def surface_by_poligono(fields_dataframe,  town_column, poligono_column, rent_column, surface_column):
    
    
    towns = list(set(fields_dataframe['Municipio']))
    towns.sort()
    # Merge by "poligono"
    st.subheader('Por municipio y polígono')
    town = st.selectbox('Municipio', towns)
    town_dataframe = fields_dataframe[fields_dataframe[town_column]==town]
    
    town_dataframe_own = town_dataframe[town_dataframe[rent_column]=='NO']
    town_dataframe_rent = town_dataframe[town_dataframe[rent_column]=='SI']
    
    merged_surface_by_poligono_own = group_by(town_dataframe_own, poligono_column, surface_column, rent_column)
    merged_surface_by_poligono_rent = group_by(town_dataframe_rent, poligono_column, surface_column, rent_column)
    
    fig_2 = go.Figure(data=[go.Bar(x=merged_surface_by_poligono_own[poligono_column],
                                   y=merged_surface_by_poligono_own[surface_column],
                                   name='Propias'),
                            go.Bar(x=merged_surface_by_poligono_rent[poligono_column],
                                   y=merged_surface_by_poligono_rent[surface_column],
                                   name='En renta')
                            ])
    fig_2.update_layout(barmode='stack')
    st.plotly_chart(fig_2)
    

def display_all_field_crops(file_data):
    
    crop_data = []
    for field, info in file_data.items():
        
        if 'temporadas' in info.keys():
            years = info['temporadas'].keys()
            
            crops_and_surfaces = [info['temporadas'][year] for year in years]

            for year_dict, year in zip(crops_and_surfaces, years):
                
                for crop, surface in year_dict.items():
                    if crop == NOT_IN_PAC_CROP:
                        continue
                    crop_data.append([field, crop, surface, year])
            
        else:
            crop_data.append([field, None, None, None])


    crop_df = pd.DataFrame(np.array(crop_data), columns=['Parcela', 'Cultivo', 'Superficie', 'Año'])
    
    crop_df['Superficie'] = crop_df['Superficie'].astype('float16')
    
    return crop_df
        
            


    

def fields_distributions(file_data):
    
    
    
    fields_dataframe = display_all_fields(file_data, display=False)
    
    if fields_dataframe is not None:
        #merged_surface_by_town = pd.group_by(fields_dataframe)['Municipio'].sum()
        town_column = 'Municipio'
        surface_column = 'Superficie'
        poligono_column = 'Polígono'
        rent_column = 'Renta'

        fields_dataframe[surface_column] = fields_dataframe[surface_column].astype('float')

            
        
        surface_by_town(fields_dataframe, town_column, rent_column, surface_column)
        surface_by_poligono(fields_dataframe, town_column, poligono_column, rent_column, surface_column)
    else:
        st.warning('explotacion vacia')
        
        
def display_crops_by_season(crops_df):
    
    crops_by_season = crops_df.groupby(['Cultivo', 'Año']).sum()
    

    
    if st.checkbox('Agrupar cultivos'):
        groups = st.multiselect('Grupos de cultivos', ('Cereales', 'Leguminosas', 'Tubérculos', 'Mejorantes',
                                                       'Otras hortalizas', 'Barbecho', 'Añadir individual'))
        st.write(groups)
        st.error('Funcionalidad no operativa todavia')
        df_to_display = None
           
    else:
        df_to_display = crops_df
    
    if df_to_display is not None:
        if len(set(df_to_display['Año'])) > 10:
            max_ = 10
        else:
            max_ = None
        
        data = [go.Bar(name=year, x=df_to_display[df_to_display['Año'] == year]['Cultivo'],
                                y=df_to_display[df_to_display['Año'] == year]['Superficie']) \
                                    for year in sorted(list(set(df_to_display['Año'])))[:max_]]

        layout = dict(title='Superficie de cultivos por temporada',
                    xaxis = dict(title='Cultivo'),
                    yaxis= dict(title='Hectáreas'))
        
        fig = go.Figure(data=data, layout=layout)
        
        # Change the bar mode
        fig.update_layout(barmode='group')
        
        st.plotly_chart(fig)
    
def display_crops_by_field(crops_df):
    
    crops_by_field_count = crops_df.groupby(['Parcela', 'Cultivo']).count()
    
    if st.checkbox('Agrupar cultivos'):
        st.error('Funcionalidad no operativa todavia')
        df_to_display = None
    else:
        df_to_display = crops_by_field_count
        
    if df_to_display is not None:
        
        take_first = lambda x: x[0]    
        data = [go.Bar(name=field, x=df_to_display.loc[field].index,
                                y=df_to_display.loc[field]['Superficie']) \
                                    for field in sorted(list(set([take_first(x) for x in df_to_display.index])))]

        layout = dict(title='Superficie de cultivos por parcela',
                    xaxis = dict(title='Cultivo'),
                    yaxis= dict(title='Hectáreas'))
        
        fig = go.Figure(data=data, layout=layout)
        
        # Change the bar mode
        fig.update_layout(barmode='group')
        
        st.plotly_chart(fig)
    
def display_crops_by_crops(crops_df):

    crops_by_field_count = crops_df.groupby(['Cultivo', 'Año']).count()
    crops_by_field_sum = crops_df.groupby(['Cultivo', 'Año']).sum()
    
    
    
    if st.checkbox('Agrupar cultivos'):
        st.error('Funcionalidad no operativa todavia')
        df_to_display = None
        title = None; y_title = None
    else:
        df_to_display = crops_by_field_sum
        title = 'Superficie'; y_title = 'Hectáreas'
        if st.checkbox('Número de parcelas'):
            df_to_display = crops_by_field_count
            title= 'Parcelas' ; y_title = 'Número de parcelas'
    
    if df_to_display is not None:
        take_first = lambda x: x[0]    
        data = [go.Bar(name=field, x=df_to_display.loc[field].index,
                                y=df_to_display.loc[field]['Superficie']) \
                                    for field in sorted(list(set([take_first(x) for x in df_to_display.index])))]

        layout = dict(title=f'{title} de cultivos por temporada',
                    xaxis = dict(title='Cultivo'),
                    yaxis= dict(title=y_title))
        
        fig = go.Figure(data=data, layout=layout)
        
        # Change the bar mode
        fig.update_layout(barmode='group')
        
        st.plotly_chart(fig)
    
    
    
def crops_distribution(file_data):
     
    
    crops_df = display_all_field_crops(file_data)
    
    grouping = st.selectbox('Selección interactiva', ('Por temporada', 'Por parcela', 'Por cultivo'))
    
    grouping_dict = {'por temporada': display_crops_by_season,
                     'por parcela': display_crops_by_field,
                     'por cultivo': display_crops_by_crops}
    
    grouping_dict[grouping.lower()](crops_df)


def _coordinates_center(geometries):
    positions = []

    def collect(value):
        if not isinstance(value, (list, tuple)):
            return
        if (
            len(value) >= 2
            and isinstance(value[0], (int, float))
            and isinstance(value[1], (int, float))
        ):
            positions.append((float(value[0]), float(value[1])))
            return
        for item in value:
            collect(item)

    for geometry in geometries:
        collect(geometry.get('coordinates'))

    if not positions:
        return [40.0, -3.7]

    longitudes, latitudes = zip(*positions)
    return [
        (min(latitudes) + max(latitudes)) / 2,
        (min(longitudes) + max(longitudes)) / 2,
    ]


def _reference_points_center(parcel_data):
    reference_points = []
    geometries = []

    for _, geometry, _, coordinates in parcel_data:
        geometries.append(geometry)
        reference_point = (
            coordinates.get('referencePoint')
            if isinstance(coordinates, dict)
            else None
        )
        point_coordinates = (
            reference_point.get('coordinates')
            if isinstance(reference_point, dict)
            and reference_point.get('type') == 'Point'
            else None
        )
        if (
            isinstance(point_coordinates, (list, tuple))
            and len(point_coordinates) == 2
            and all(
                isinstance(value, (int, float)) and not isinstance(value, bool)
                for value in point_coordinates
            )
        ):
            longitude, latitude = map(float, point_coordinates)
            if -180 <= longitude <= 180 and -90 <= latitude <= 90:
                reference_points.append((latitude, longitude))

    if not reference_points:
        return _coordinates_center(geometries)

    return [
        sum(latitude for latitude, _ in reference_points) / len(reference_points),
        sum(longitude for _, longitude in reference_points) / len(reference_points),
    ]


def exploitation_map(file_data):
    parcel_data = []
    missing_geometry_count = 0

    for field_name, info in file_data.items():
        coordinates = info.get('coordenadas')
        geometry = coordinates.get('poligono') if isinstance(coordinates, dict) else None
        if not isinstance(geometry, dict) or geometry.get('type') not in ('Polygon', 'MultiPolygon'):
            missing_geometry_count += 1
            continue

        raw_seasons = info.get('temporadas')
        season_data = {}
        if isinstance(raw_seasons, dict):
            for year, crops in raw_seasons.items():
                if isinstance(crops, dict):
                    season_data[str(year)] = {
                        str(crop): surface
                        for crop, surface in crops.items()
                        if crop not in (None, '')
                    }

        parcel_data.append((field_name, geometry, season_data, coordinates))

    if missing_geometry_count:
        st.warning(
            f'{missing_geometry_count} parcelas no se muestran porque no tienen '
            'una geometría poligonal guardada.'
        )

    if not parcel_data:
        if not missing_geometry_count:
            st.warning('No hay parcelas con geometría guardada para mostrar en el mapa.')
        return

    map_features = []
    for field_name, geometry, season_data, _ in parcel_data:
        feature = {
            'type': 'Feature',
            'id': f'parcel-{field_name}',
            'geometry': geometry,
            'properties': {
                'Parcela': field_name,
                '__season_data': season_data,
                'Pozo': traduce_booleans(info.get('pozo', False)),
                'Renta': traduce_booleans(info.get('renta', False)),
            },
            'editable': False,
            'style': {
                'color': '#333333',
                'weight': 1,
                'fillColor': UNSELECTED_CROP_COLOR,
                'fillOpacity': 0.7,
            },
        }
        map_features.append(feature)

    center = _reference_points_center(parcel_data)
    exploitation_map = InteractiveMap(
        map_key='exploitation_view',
        layers=[
            {
                'type': 'wms',
                'name': 'Satélite / PNOA',
                'url': 'https://www.ign.es/wms-inspire/pnoa-ma',
                'layers': 'OI.OrthoimageCoverage',
                'fmt': 'image/jpeg',
                'version': '1.3.0',
                'attr': (
                    '<a href="https://www.scne.es">Sistema Cartográfico '
                    'Nacional</a> · <a '
                    'href="https://www.ign.es/wms-inspire/pnoa-ma">'
                    'PNOA / IGN-CNIG</a> · <a '
                    'href="https://creativecommons.org/licenses/by/4.0/">'
                    'CC BY 4.0</a>'
                ),
                'overlay': True,
                'show': True,
            },
            {
                'name': 'OSM',
                'tiles': 'OpenStreetMap',
                'overlay': True,
                'opacity': 0.6,
                'show': False,
            },
        ],
        center=center,
        zoom_start=13,
        min_zoom=5,
        max_zoom=19,
        map_bounds=[[27.5, -18.5], [44.2, 5.5]],
        draw_tools=False,
        height=600,
        use_container_width=True,
        season_crop_filter={
            'season_property': '__season_data',
            'crop_colors': CROP_COLORS,
            'unselected_color': UNSELECTED_CROP_COLOR,
            'unknown_color': UNKNOWN_CROP_COLOR,
        },
    )
    exploitation_map.plotter(map_features)