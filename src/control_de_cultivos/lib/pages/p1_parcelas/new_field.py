import streamlit as st
import pandas as pd
import numpy as np
import json
import os
import hashlib

import requests


from lib.support.functions import traduce_booleans
from lib.support.cadastre_lookup import CadastreServiceError, get_parcel_info
from lib.support.classes import InteractiveMap
    
  

def _geometry_center(geometry):
    coordinates = []

    def collect(value):
        if not isinstance(value, (list, tuple)):
            return
        if (
            len(value) >= 2
            and isinstance(value[0], (int, float))
            and isinstance(value[1], (int, float))
        ):
            coordinates.append((float(value[0]), float(value[1])))
            return
        for item in value:
            collect(item)

    collect(geometry.get('coordinates') if isinstance(geometry, dict) else None)
    if not coordinates:
        return None

    longitudes, latitudes = zip(*coordinates)
    return [
        (min(latitudes) + max(latitudes)) / 2,
        (min(longitudes) + max(longitudes)) / 2,
    ]


def new_field(
    working_api: bool,
    existing_name: str | None = None,
    existing_field: dict | None = None,
):
    """Display the parcel form for either a new parcel or an existing one."""
    edit_mode = existing_field is not None
    initial_location = (
        (existing_field.get('localizacion') or {}) if existing_field else {}
    )
    initial_coordinates = (
        (existing_field.get('coordenadas') or {}) if existing_field else {}
    )
    saved_geometry = initial_coordinates.get('poligono')
    saved_geometry_is_valid = (
        isinstance(saved_geometry, dict)
        and saved_geometry.get('type') in ('Polygon', 'MultiPolygon')
    )
    form_suffix = hashlib.sha256(
        f'{existing_name or "new"}-{st.session_state.rerun_seed}'.encode('utf-8')
    ).hexdigest()[:12]

    info_col, map_col = st.columns([2,2])
    with info_col:
        # Parcel cadaster identification
        c1_, c2_, c3_, c4_ = st.columns((2, 2, 1, 1))
        province = c1_.text_input(
            'Provincia',
            value=initial_location.get('provincia', ''),
            key=f'province {form_suffix}',
        ).strip().lower()
        town = c2_.text_input(
            'Municipio',
            value=initial_location.get('municipio', ''),
            key=f'town {form_suffix}',
        ).strip().lower()
        poligono = c3_.number_input(
            'Polígono',
            min_value=0,
            value=int(initial_location.get('poligono') or 0),
            key=f'poligono {form_suffix}',
        )
        parcela = c4_.number_input(
            'Parcela',
            min_value=0,
            value=int(initial_location.get('parcela') or 0),
            key=f'parcela {form_suffix}',
        )

        # Official parcel data extraction
        parcel_data = None
        identifiers_are_complete = bool(
            province and town and poligono > 0 and parcela > 0
        )
        original_identifier = (
            str(initial_location.get('provincia', '')).strip().lower(),
            str(initial_location.get('municipio', '')).strip().lower(),
            int(initial_location.get('poligono') or 0),
            int(initial_location.get('parcela') or 0),
        )
        current_identifier = (
            province,
            town.strip().lower(),
            int(poligono),
            int(parcela),
        )
        identifier_changed = edit_mode and current_identifier != original_identifier
        lookup_required = (
            not edit_mode or not saved_geometry_is_valid or identifier_changed
        )
        use_saved_geometry = (
            edit_mode and saved_geometry_is_valid and not identifier_changed
        )
        if identifiers_are_complete and lookup_required:
            parcel_data = get_parcel_data(
                province=province,
                municipality=town,
                poligon=poligono,
                parcel=parcela,
                working_api=working_api,
            )
        official_data_found = (
            isinstance(parcel_data, dict)
            and parcel_data.get('status', 'found' if parcel_data.get('polygon') else None)
            == 'found'
        )
        if (
            edit_mode
            and identifiers_are_complete
            and lookup_required
            and not official_data_found
        ):
            st.error(
                'No se pudo obtener la geometría oficial para esta parcela. '
                'Compruebe sus identificadores antes de guardar.'
            )
            return None, info_col

        # Parcel map hashing
        polygon = (
            parcel_data.get('polygon')
            if lookup_required and official_data_found
            else saved_geometry
            if use_saved_geometry
            else None
        )
        reference_point = (
            parcel_data.get('referencePoint')
            if lookup_required and official_data_found
            else initial_coordinates.get('referencePoint')
            if use_saved_geometry
            else None
        )
        map_identity = '|'.join(
            (province, town, str(poligono), str(parcela))
        )
        map_suffix = hashlib.sha256(map_identity.encode('utf-8')).hexdigest()[:16]
        official_area_ha = (
            float(parcel_data['areaValue']) / 10000
            if official_data_found and parcel_data.get('areaValue') is not None
            else 0.0
        )
        original_area_ha = (
            float(existing_field.get('superficie') or 0)
            if edit_mode and not lookup_required
            else official_area_ha
        )
        maximum_surface_ha = official_area_ha
        if edit_mode and not lookup_required:
            try:
                maximum_surface_ha = max(
                    original_area_ha,
                    _polygon_area_hectares(polygon),
                )
            except ValueError as exc:
                st.error(f'La geometría guardada no es válida: {exc}')
                return None, info_col
        surface_key = f'field surface {form_suffix} {map_suffix}'

        # Parcel customization
        c1, c2, c3, c4 = st.columns((2, 2, 1, 1))
        field_name = c1.text_input(
            'Nombre de parcela',
            value=existing_name or '',
            key=f'field name {form_suffix}',
        ).lower()
        #c3.write('·'*25); c4.write('·'*25)
        pozo = c3.segmented_control(
            'select',
            ['Pozo'],
            default='Pozo' if existing_field and existing_field.get('pozo') else None,
            label_visibility='hidden',
            help='Marcar si dispone de pozo',
            key=f'pozo_selector {form_suffix}',
        )
        pozo = True if pozo == 'Pozo' else False
        rent = c4.segmented_control(
            'select',
            ['En renta'],
            default='En renta' if existing_field and existing_field.get('renta') else None,
            label_visibility='hidden',
            key=f'rent_selector {form_suffix}',
        )
        rent = True if rent == 'En renta' else False

    #map_col = st.container()
    with map_col:
        extracted_geometry = polygon
        reference_point_is_valid = (
            isinstance(reference_point, dict)
            and reference_point.get('type') == 'Point'
            and isinstance(reference_point.get('coordinates'), (list, tuple))
            and len(reference_point['coordinates']) == 2
        )
        map_center = (
            [
                reference_point['coordinates'][1],
                reference_point['coordinates'][0],
            ]
            if reference_point_is_valid
            else _geometry_center(polygon)
        )
        # Parcel plotting
        if (
            isinstance(polygon, dict)
            and polygon.get('type') in ('Polygon', 'MultiPolygon')
            and map_center is not None
        ):
            map_features = [
                {
                    'type': 'Feature',
                    'id': 'parcel-boundary',
                    'geometry': polygon,
                    'properties': {'name': 'Límite de parcela'},
                    'editable': True,
                    'style': {
                        'color': '#1f6e43',
                        'weight': 3,
                        'fillColor': '#55a868',
                        'fillOpacity': 0.25,
                    },
                    #'tooltip': 'name',
                },
            ]
            if reference_point_is_valid:
                map_features.append(
                    {
                        'type': 'Feature',
                        'id': 'reference-point',
                        'geometry': reference_point,
                        'properties': {'Parcela': field_name},
                        'tooltip': 'Parcela',
                    }
                )
            parcel_map = InteractiveMap(
                map_key=f'new_field_{form_suffix}_{map_suffix}',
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
                        'overlay': False,
                        'show': True,
                    },
                    {
                        'name': 'OSM',
                        'tiles': 'OpenStreetMap',
                        'overlay': False,
                        'show': False,
                    }
                ],
                zoom_start=15,
                min_zoom=5,
                max_zoom=19,
                map_bounds=[[27.5, -18.5], [44.2, 5.5]],
                center=map_center,
                draw_tools={
                    'draw_options': {
                        'marker': False,
                        'polyline': False,
                        'polygon': False,
                        'rectangle': False,
                        'circle': False,
                        'circlemarker': False,
                    },
                    'edit_options': {'edit': {}, 'remove': False},
                },
                height=500,
                use_container_width=True,
            )
            st.caption(
                'Para modificar el límite, pulsa el lápiz en la barra izquierda del mapa (bajo el zoom), '
                'arrastra los vértices y guarda con la marca de verificación ("Save"). Seleccione la capa "OSM" ' \
                '(OpenStreetMap) para mostrar los caminos (callejero oficial). Si necesita resetear la figura ' \
                'dibujada, puede cambiar el valor de los campos "Polígono" ó "Parcela" y volver a escribir los ' \
                'valores correctos (ej. 4 -> 5 -> 4).'
            )
            parcel_map.plotter(map_features)
            extracted_features = parcel_map.extractor()
            extracted_parcel = next(
                (
                    feature for feature in extracted_features
                    if feature.get('id') == 'parcel-boundary'
                ),
                None,
            )
            extracted_geometry = (
                extracted_parcel.get('geometry')
                if extracted_parcel is not None
                else polygon
            )

            geometry_state_key = f'_new_field_geometry_{form_suffix}_{map_suffix}'
            previous_geometry = st.session_state.get(geometry_state_key)
            if previous_geometry is None:
                st.session_state[geometry_state_key] = extracted_geometry
            elif previous_geometry != extracted_geometry:
                if extracted_geometry == polygon:
                    updated_area_ha = original_area_ha
                else:
                    updated_area_ha = _polygon_area_hectares(extracted_geometry)
                st.session_state[surface_key] = updated_area_ha
                st.session_state[geometry_state_key] = extracted_geometry


        else:
            st.info('Complete los campos de identificación de la parcela ("Provincia", "Municipio", ' \
            '"Polígono" y "Parcela") para localizarla en el mapa.')

    st.session_state.setdefault(surface_key, original_area_ha)
    field_surface = c2.number_input(
        'Superficie (hectareas)',
        min_value=0.0,
        step=0.1,
        key=surface_key,
    )

    if field_surface > maximum_surface_ha:
        with info_col:
            st.error('La superficie asignada al polígono geométrico es mayor que la superficie asignada por el ' \
            'Catastro. No se pueden crear parcelas más grandes que su valor oficial en el catastro, solo se pueden ' \
            'crear de menor tamaño para casos en los que se quiere dividir una parcela en varias explotaciones ' \
            'distintas (ej. secano vs regadío)')
        return None, info_col
    
    new_field_data = {field_name: {'superficie':field_surface,
                          'localizacion':{'provincia':province,
                                          'municipio':town,
                                          'poligono':poligono,
                                          'parcela':parcela},
                          'coordenadas':{'poligono':extracted_geometry,
                                         'referencePoint':reference_point},
                          'pozo':pozo,
                          'renta':rent}}

    return new_field_data, info_col


    

    
def display_new_field(field_name_data, new_field_info=None, display=True):
    '''Generates a dataframe with the new field values. Two modes:
    - display=True: displays the dataframe in the streamlit GUI. Returns nothing.
    - display=False: returns the dataframe'''
    
    field_name_ = 'Nombre de parcela'
    field_surface = 'Superficie'
    province = 'Provincia'
    town = 'Municipio'
    poligono = 'Polígono'
    parcela = 'Parcela'
    pozo = 'Pozo'
    rent = 'Renta'
    
    columns_ = [field_name_, field_surface, province, town, poligono, parcela, pozo, rent]
    
    if not display and (new_field_info is not None):
        field_name = field_name_data
        info = new_field_info
        
        
    elif new_field_info is not None:
        field_name = list(field_name_data.keys())[0]
        info = field_name_data[field_name]

    else:
        field_name = None
        info = None

    if info is not None:
    
        values = [field_name,
                info['superficie'],
                info['localizacion'].get('provincia', ''),
                info['localizacion'].get('municipio', ''),
                info['localizacion'].get('poligono', ''),
                info['localizacion'].get('parcela', ''),
                traduce_booleans(info.get('pozo', False)),
                traduce_booleans(info.get('renta', False))]


        df = pd.DataFrame(np.array([values]), columns=columns_)

    else:
        df = pd.DataFrame(data=None, columns=columns_)
    
    if display:
        st.table(df)
        
    
    return df
    

    
    
def check_for_existing_field(file_data, new_field):
    '''Checks for existing fields using province, town, "poligono" and "parcela". If true, returns "True" and the\
elements needed later if updating is confirmed in another function.

*That function MUST be outside this becouse I can't make the code fluildly working with the dialog box'''

    
    all_fields = display_all_fields(file_data, display=False)
    if all_fields is None:
        return False, None, None, None
    
    all_fields.reset_index(inplace=True)
    
    codes = [
        tuple(
            '' if pd.isna(value) else str(value).strip().lower()
            for value in location
        )
        for location in all_fields[
            ['Provincia', 'Municipio', 'Polígono', 'Parcela']
        ].itertuples(index=False, name=None)
    ]
    new_location = list(new_field.values())[0]['localizacion']
    new_field_loc = tuple(
        str(new_location[key]).strip().lower()
        for key in ('provincia', 'municipio', 'poligono', 'parcela')
    )
    

    if new_field_loc in codes:
        return True, codes, new_field_loc, all_fields

    legacy_matches = [
        code for code in codes
        if not code[0] and code[1:] == new_field_loc[1:]
    ]
    if len(legacy_matches) == 1:
        return True, codes, legacy_matches[0], all_fields
    if len(legacy_matches) > 1:
        st.error(
            'Hay varias parcelas antiguas con los mismos identificadores y sin '
            'provincia. No se puede determinar de forma segura cuál actualizar.'
        )
        return True, codes, None, all_fields

    return False, None, None, None
    

def update_new_field(new_field, file_data, new_field_df):
    '''Adds a new field or confirms and applies an update to an existing field.'''

    
    if ('field_name') in st.session_state and (st.session_state.field_name != 'No name'):
        update = True
        field_name = st.session_state.field_name
        dialog_box = False
    else:
        dialog_box = True

    non_ceros_str = any([new_field_df.iloc[0][col] == '0' for col in ['Polígono', 'Parcela']])
    non_ceros = any([new_field_df.iloc[0][col] == 0 for col in ['Superficie']])
    non_empty = any([
        new_field_df.iloc[0][col] == ''
        for col in ['Nombre de parcela', 'Provincia', 'Municipio']
    ])
    c1, c2 = st.columns((1, 3))
    if non_ceros_str or non_ceros or non_empty:
        c2.warning('Por favor, rellene todos los campos de la parcela')
        disable = True
    else:
        disable = False
    
    #if not dialog_box or c1.button('Añadir parcela', disabled=disable):
    if c1.button('Añadir parcela', disabled=disable):


        update, codes, new_field_loc, all_fields = check_for_existing_field(file_data, new_field)
        if update and new_field_loc is None:
            return file_data

        if update and dialog_box:
            field_position = codes.index(new_field_loc)
            existing_name = all_fields['Nombre de parcela'].iloc[field_position]
            legacy_location = not new_field_loc[0]

            @st.dialog("Actualizar parcela")
            def confirm_field_update():
                if legacy_location:
                    st.warning(
                        'Esta parcela antigua no tiene provincia registrada. '
                        'Compruebe que los identificadores corresponden a la '
                        'misma parcela antes de continuar.'
                    )
                else:
                    st.warning('Esta parcela ya está incluida en los archivos.')

                if st.button('Actualizar parcela'):
                    st.session_state.pending_field_update = {
                        'existing_name': existing_name,
                        'new_field': new_field,
                    }
                    st.rerun()

            confirm_field_update()
            return file_data

        if not update:
            file_data.update(new_field)

        elif update:
            field_name = st.session_state.pop('field_name', None)
            if field_name is None:
                field_name = all_fields['Nombre de parcela'].iloc[
                    codes.index(new_field_loc)
                ]
            file_data[field_name]['superficie'] = list(new_field.values())[0]['superficie']
            file_data[field_name]['localizacion'] = list(new_field.values())[0]['localizacion']
            file_data[field_name]['pozo'] = list(new_field.values())[0]['pozo']
            file_data[field_name]['renta'] = list(new_field.values())[0]['renta']
            
            new_name =  list(new_field.keys())[0]
            if field_name != new_name:
                file_data[new_name] = file_data[field_name]
                del file_data[field_name]
        
        #st.session_state.field_name = 'No name'
        return file_data

    pending_update = st.session_state.pop('pending_field_update', None)
    if pending_update is not None:
        existing_name = pending_update['existing_name']
        updated_field = list(pending_update['new_field'].values())[0]
        file_data[existing_name].update(updated_field)
        new_name = next(iter(pending_update['new_field']))
        if existing_name != new_name:
            file_data[new_name] = file_data.pop(existing_name)
        return file_data
    
    return file_data
    
        
            
def display_all_fields(file_data, display=True):
    '''Generates the table with all fields in data. Two modes:
    - display=True: displays the table in streamlit GUI. Returns nothing
    - display=False: return the merged dataframe'''
    
    
    dataframes = [display_new_field(new_field_name, new_field_info, display=False)\
        for new_field_name, new_field_info in file_data.items()]
    try:
        all_fields = pd.concat(dataframes)
        if display:
            st.table(all_fields)
        else:
            return all_fields
    except:
        pass
    



    

def get_parcel_data(province:str, municipality:str, poligon:int, parcel:int, working_api:bool):
    if any([arg is None for arg in [province, municipality, poligon, parcel]]):
        return None
    if working_api:
        fastapi_url = os.getenv("FASTAPI_URL", "http://127.0.0.1:8001").rstrip("/")
        try:
            response = requests.get(
                f"{fastapi_url}/proxy/parcels/get_parcel_data",
                params={
                    "province": province,
                    "municipality": municipality,
                    "polygon": poligon,
                    "parcel": parcel,
                },
                timeout=30,
            )
            response.raise_for_status()
            result = response.json()
        except requests.exceptions.RequestException as exc:
            st.error(f"No se pudo consultar la parcela: {exc}")
            return None
        except ValueError as exc:
            st.error(f"La respuesta de la API no es válida: {exc}")
            return None
    else:
        try:
            result = _get_cadastre_parcel_info(
                province=province,
                municipality=municipality,
                polygon=poligon,
                parcel=parcel,
            )
        except CadastreServiceError as exc:
            st.error(f"No se pudo consultar Catastro: {exc}")
            return None

    if not isinstance(result, dict):
        st.error("La respuesta de la consulta de parcelas no es válida.")
        return None
    return result


@st.cache_data(ttl=300)
def _get_cadastre_parcel_info(
    province: str,
    municipality: str,
    polygon: int,
    parcel: int,
):
    return get_parcel_info(
        province=province,
        municipality=municipality,
        polygon=polygon,
        parcel=parcel,
    )


def _polygon_area_hectares(geometry):
    """Calculate Polygon or MultiPolygon area on a WGS84 authalic sphere."""
    earth_radius_m = 6371007.1809

    def ring_area(ring):
        if not isinstance(ring, (list, tuple)) or len(ring) < 4:
            raise ValueError('A polygon ring must contain at least four coordinates.')
        area = 0.0
        for index, coordinate in enumerate(ring):
            next_coordinate = ring[(index + 1) % len(ring)]
            if (
                not isinstance(coordinate, (list, tuple))
                or not isinstance(next_coordinate, (list, tuple))
                or len(coordinate) < 2
                or len(next_coordinate) < 2
            ):
                raise ValueError('Polygon coordinates must be longitude/latitude pairs.')
            longitude, latitude = map(float, coordinate[:2])
            next_longitude, next_latitude = map(float, next_coordinate[:2])
            if (
                not -180 <= longitude <= 180
                or not -180 <= next_longitude <= 180
                or not -90 <= latitude <= 90
                or not -90 <= next_latitude <= 90
            ):
                raise ValueError('Polygon coordinates are outside WGS84 bounds.')
            area += (
                (next_longitude - longitude)
                * np.pi / 180
                * (
                    2
                    + np.sin(latitude * np.pi / 180)
                    + np.sin(next_latitude * np.pi / 180)
                )
            )
        return abs(area * earth_radius_m**2 / 2)

    if not isinstance(geometry, dict):
        raise ValueError('The edited parcel geometry is invalid.')
    geometry_type = geometry.get('type')
    coordinates = geometry.get('coordinates')
    if geometry_type == 'Polygon':
        polygons = [coordinates]
    elif geometry_type == 'MultiPolygon':
        polygons = coordinates
    else:
        raise ValueError('The edited parcel must remain a Polygon or MultiPolygon.')
    if not isinstance(polygons, (list, tuple)) or not polygons:
        raise ValueError('The edited parcel has no polygon coordinates.')

    total_area_m2 = 0.0
    for polygon in polygons:
        if not isinstance(polygon, (list, tuple)) or not polygon:
            raise ValueError('The edited parcel contains an empty polygon.')
        total_area_m2 += ring_area(polygon[0])
        total_area_m2 -= sum(ring_area(hole) for hole in polygon[1:])
    if total_area_m2 <= 0:
        raise ValueError('The edited parcel must have a positive area.')
    return total_area_m2 / 10000