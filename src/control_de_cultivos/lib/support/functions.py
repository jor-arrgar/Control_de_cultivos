import requests 
import os

from lib.PAC.checkers import NOT_IN_PAC_CROP
        
def traduce_booleans(bool_):
    
    if bool_:
        return 'SI'
    return 'NO'




def merge_by_field(subfields_df):
    
    fields = set([subfield_name.split('-')[0] for subfield_name in subfields_df['Parcela']])
    
    fields_merged = {k: v for k, v in zip(fields, [{} for i in range(len(fields))])}
    
    crop_columns = ['Parcela', 'Superficie', 'Cultivo']
    if 'No incluida en la PAC' in subfields_df.columns:
        crop_rows = subfields_df[crop_columns + ['No incluida en la PAC']].values
    else:
        crop_rows = ((*row, False) for row in subfields_df[crop_columns].values)

    for subfield, surface, crop, excluded in crop_rows:
        
        field = subfield.split('-')[0]
        if excluded or crop == NOT_IN_PAC_CROP:
            crop = NOT_IN_PAC_CROP
        fields_merged[field].update({crop:surface})
        
    return fields_merged



def check_fastapi_status():
    if int(os.getenv('SIMPLIFY_ARCHITECTURE', 0)) > 0:
        return False
    FASTAPI_URL = os.getenv("FASTAPI_URL", "http://127.0.0.1:8001").rstrip("/")
    try:
        response = requests.get(
            f"{FASTAPI_URL}/health",
            params={"level": 0},
            timeout=(2, 4),
        )
        response.raise_for_status()
        return response.status_code == 200
    except requests.exceptions.RequestException:
        return False