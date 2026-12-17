import math

import pandas as pd
import streamlit as st

from lib.pages.p1_parcelas.new_field import (
    display_new_field,
    get_parcel_data,
    new_field,
)
from lib.pages.p2_temporadas.new_season import crop_list


def _file_key() -> str:
    return str(st.session_state.get('file_name') or 'explotacion')


def _parcel_identifier(field: dict) -> tuple[str, str, str, str]:
    location = field.get('localizacion') or {}
    return tuple(
        str(location.get(key, '')).strip().lower()
        for key in ('provincia', 'municipio', 'poligono', 'parcela')
    )


def update_parcel(file_data: dict, working_api: bool) -> dict:
    """Edit one existing parcel while preserving its season history."""
    field_names = list(file_data)
    if not field_names:
        st.info('No hay parcelas para actualizar.')
        return file_data

    selected_name = st.selectbox(
        'Seleccione una parcela',
        field_names,
        key=f'update parcel selection {_file_key()}',
    )
    existing_field = file_data[selected_name]
    edited_field, info_col = new_field(
        working_api=working_api,
        existing_name=selected_name,
        existing_field=existing_field,
    )

    if edited_field is None:
        return file_data

    with info_col:
        st.subheader('Revisar datos')
        edited_name, edited_values = next(iter(edited_field.items()))
        st.dataframe(
            display_new_field(edited_name, edited_values, display=False),
            hide_index=True,
            use_container_width=True,
        )
        save_clicked = st.button(
            'Guardar cambios de parcela',
            key=f'save parcel update {_file_key()} {selected_name}',
        )

    if not save_clicked:
        return file_data

    new_name, edited_values = next(iter(edited_field.items()))
    location = edited_values.get('localizacion', {})
    if (
        not new_name
        or not location.get('provincia')
        or not location.get('municipio')
        or not location.get('poligono')
        or not location.get('parcela')
        or edited_values.get('superficie', 0) <= 0
    ):
        st.error('Complete el nombre, la localización y una superficie mayor que cero.')
        return file_data

    if new_name != selected_name and new_name in file_data:
        st.error(f'Ya existe una parcela con el nombre "{new_name}".')
        return file_data

    updated_identifier = _parcel_identifier(edited_values)
    for other_name, other_field in file_data.items():
        other_identifier = _parcel_identifier(other_field)
        if (
            other_name != selected_name
            and (
                other_identifier == updated_identifier
                or (
                    not other_identifier[0]
                    and other_identifier[1:] == updated_identifier[1:]
                )
            )
        ):
            st.error(
                f'Los identificadores catastrales ya pertenecen a la parcela '
                f'"{other_name}".'
            )
            return file_data

    updated_record = dict(existing_field)
    updated_record.update(edited_values)
    updated_file_data = {}
    for name, field in file_data.items():
        if name == selected_name:
            updated_file_data[new_name] = updated_record
        else:
            updated_file_data[name] = field
    return updated_file_data


def update_all_parcel_geometries(file_data: dict, working_api: bool) -> dict:
    """Refresh official geometry for every parcel in the loaded exploitation."""
    st.write(
        'Se consultará Catastro para todas las parcelas. Las consultas fallidas '
        'se dejarán sin cambios y se mostrarán al finalizar. '
        'Si previamente tenía una parcela con la geometŕia modificada (por querer dividirla en ' \
        'varias explotaciones diferentes), tiene que ir a la sección "Actualizar parcela" y volver ' \
        'a dibujar la geometría ajustada a la explotación actual.\n\n'
        'Por defecto, si la parcela no tenía asignada una provincia, se establece "Valladolid". Salvo ' \
        'que la mayoria de sus parcelas se localicen aquí, se recomienda hacer el proceso una por una ' \
        'desde la sección "Actualizar parcela".'
    )
    if not st.button(
        'Actualizar geometrías oficiales',
        type='primary',
        key=f'update all geometries {_file_key()}',
    ):
        return file_data

    total = len(file_data)
    if not total:
        st.info('No hay parcelas para actualizar.')
        return file_data

    updated_file_data = {name: dict(field) for name, field in file_data.items()}
    failures: list[str] = []
    updated_names: list[str] = []
    progress = st.progress(0)

    for index, (name, field) in enumerate(file_data.items()):
        location = field.get('localizacion') or {}
        province = location.get('provincia', 'Valladolid')
        municipality = location.get('municipio')
        polygon = location.get('poligono')
        parcel = location.get('parcela')
        if not province or not municipality or not polygon or not parcel:
            failures.append(f'{name}: faltan identificadores catastrales')
            progress.progress((index + 1) / total)
            continue
        try:
            polygon_number = int(polygon)
            parcel_number = int(parcel)
        except (TypeError, ValueError):
            failures.append(f'{name}: identificadores catastrales no válidos')
            progress.progress((index + 1) / total)
            continue

        parcel_data = get_parcel_data(
            province=str(province),
            municipality=str(municipality),
            poligon=polygon_number,
            parcel=parcel_number,
            working_api=working_api,
        )
        if (
            not isinstance(parcel_data, dict)
            or parcel_data.get('status') != 'found'
            or not isinstance(parcel_data.get('polygon'), dict)
        ):
            status = (
                parcel_data.get('status', 'sin respuesta')
                if isinstance(parcel_data, dict)
                else 'sin respuesta'
            )
            failures.append(f'{name}: Catastro devolvió {status}')
            progress.progress((index + 1) / total)
            continue

        updated_record = updated_file_data[name]
        coordinates = dict(updated_record.get('coordenadas') or {})
        coordinates['poligono'] = parcel_data['polygon']
        if isinstance(parcel_data.get('referencePoint'), dict):
            coordinates['referencePoint'] = parcel_data['referencePoint']
        updated_record['coordenadas'] = coordinates
        updated_names.append(name)
        progress.progress((index + 1) / total)

    progress.empty()
    if updated_names:
        st.success(f'Geometría oficial actualizada en {len(updated_names)} parcelas.')
    else:
        st.warning('No se actualizó ninguna geometría.')
    if failures:
        st.warning('Parcelas sin actualizar:\n\n' + '\n'.join(f'- {item}' for item in failures))
    return updated_file_data


def update_season(file_data: dict) -> dict:
    """Edit the stored crop/area rows for one parcel and season."""
    field_names = [
        name
        for name, field in file_data.items()
        if isinstance(field.get('temporadas'), dict) and field['temporadas']
    ]
    if not field_names:
        st.info('No hay temporadas guardadas para actualizar.')
        return file_data

    selected_name = st.selectbox(
        'Seleccione una parcela',
        field_names,
        key=f'update season parcel {_file_key()}',
    )
    seasons = file_data[selected_name]['temporadas']
    seasons_by_year = {}
    for year_key, season in seasons.items():
        try:
            seasons_by_year[int(year_key)] = (year_key, season)
        except (TypeError, ValueError):
            continue

    if not seasons_by_year:
        st.warning('La parcela seleccionada no contiene años de temporada válidos.')
        return file_data

    selected_year = st.selectbox(
        'Seleccione una temporada',
        sorted(seasons_by_year, reverse=True),
        format_func=str,
        key=f'update season year {_file_key()} {selected_name}',
    )
    year_key, season_data = seasons_by_year[selected_year]
    if not isinstance(season_data, dict):
        st.error('Los datos guardados para esta temporada no tienen un formato válido.')
        return file_data

    st.caption(
        'Se editan las superficies y cultivos guardados. El formato actual agrupa '
        'las divisiones por cultivo; no permite distinguir dos divisiones con el mismo cultivo.'
    )
    rows = []
    for crop, surface in season_data.items():
        try:
            surface_value = float(surface)
        except (TypeError, ValueError):
            st.error(f'La superficie guardada para "{crop}" no es válida.')
            return file_data
        rows.append({'Cultivo': crop, 'Superficie': surface_value})

    season_df = pd.DataFrame(rows, columns=['Cultivo', 'Superficie'])
    crop_options = list(dict.fromkeys([*crop_list, *season_df['Cultivo'].dropna().tolist()]))
    edited_df = st.data_editor(
        season_df,
        hide_index=True,
        num_rows='fixed',
        use_container_width=True,
        column_config={
            'Cultivo': st.column_config.SelectboxColumn(
                'Cultivo',
                options=crop_options,
            ),
            'Superficie': st.column_config.NumberColumn(
                'Superficie (hectáreas)',
                min_value=0.0,
                step=0.001,
                format='%.3f',
            ),
        },
        key=f'update season data {_file_key()} {selected_name} {selected_year}',
    )

    st.write(edited_df)
    st.write(selected_name)
    st.write(file_data[selected_name])
    parcel_surface = float(file_data[selected_name].get('superficie') or 0)
    total_surface = float(pd.to_numeric(edited_df['Superficie'], errors='coerce').sum())
    st.caption(
        f'Superficie asignada: {total_surface:.3f} ha · '
        f'Superficie de la parcela: {parcel_surface:.3f} ha'
    )

    invalid_crop = edited_df['Cultivo'].isna().any()
    duplicate_crops = edited_df['Cultivo'].duplicated().any()
    numeric_surfaces = pd.to_numeric(edited_df['Superficie'], errors='coerce')
    invalid_surface = numeric_surfaces.isna().any() or (numeric_surfaces < 0).any()
    area_matches = math.isclose(
        total_surface,
        parcel_surface,
        rel_tol=0.0,
        abs_tol=0.000001,
    )
    if duplicate_crops:
        st.error('Cada cultivo debe aparecer una sola vez en el formato de temporada actual.')
    if invalid_crop:
        st.error('Asigne un cultivo a cada fila antes de guardar.')
    if invalid_surface:
        st.error('Las superficies deben ser números iguales o mayores que cero.')
    if not area_matches:
        st.error('La suma de las divisiones debe coincidir con la superficie de la parcela.')

    save_clicked = st.button(
        'Guardar cambios de temporada',
        type='primary',
        disabled=invalid_crop or duplicate_crops or invalid_surface or not area_matches,
        key=f'save season update {_file_key()} {selected_name} {selected_year}',
    )
    if not save_clicked:
        return file_data

    updated_season = {
        crop: float(surface)
        for crop, surface in edited_df[['Cultivo', 'Superficie']].itertuples(
            index=False,
            name=None,
        )
    }
    updated_file_data = {
        name: dict(field)
        for name, field in file_data.items()
    }
    updated_record = updated_file_data[selected_name]
    updated_record['temporadas'] = dict(seasons)
    updated_record['temporadas'][year_key] = updated_season
    return updated_file_data