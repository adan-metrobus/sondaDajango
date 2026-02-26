
import pandas as pd

def normalize_column_names(df):
    """
    Normaliza los nombres de las columnas de un DataFrame de una manera robusta:
    1. Elimina espacios en blanco al principio y al final.
    2. Reemplaza guiones bajos por espacios.
    3. Convierte todo a mayúsculas para tener un formato estándar.
    """
    standardized_columns = [col.strip().replace('_', ' ').upper() for col in df.columns]
    df.columns = standardized_columns
    return df

def clean_and_normalize_data(df):
    """
    Limpia y normaliza los valores en columnas de negocio clave 
    para asegurar la consistencia antes de cualquier fusión o procesamiento.
    """
    # Normalizar la columna 'TURNO' a minúsculas y sin espacios
    if 'TURNO' in df.columns:
        df['TURNO'] = df['TURNO'].astype(str).str.lower().str.strip()
    
    # Normalizar la columna 'LINEA' para que contenga solo el número
    if 'LINEA' in df.columns:
        # Extrae solo la parte numérica de la línea para estandarizarla.
        # Esto hace que 'Linea 1' y '1' se traten como iguales.
        df['LINEA'] = df['LINEA'].astype(str).str.extract(r'(\d+)').fillna('0')
    
    return df
