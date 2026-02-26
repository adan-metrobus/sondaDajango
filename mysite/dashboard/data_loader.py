
import pandas as pd
import os
from functools import lru_cache
import numpy as np
import gspread
from google.auth import default
import google.auth.exceptions
from datetime import timedelta

# --- CONFIGURACIÓN ---
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/cloud-platform"]
CSV_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'via.csv')
COLUMNA_LINEAS_ASIGNADAS = 'lineaAsignada'

# ==============================================================================
# 1. CAPA DE EXTRACCIÓN DE DATOS
# ==============================================================================

def _authenticate_gspread():
    """Helper para la autenticación de Google Sheets."""
    try:
        creds, _ = default(scopes=SCOPES)
        return gspread.authorize(creds)
    except google.auth.exceptions.DefaultCredentialsError:
        print("\nADVERTENCIA: No se encontraron credenciales de Google.")
        return None
    except Exception as e:
        print(f"ERROR INESPERADO durante la autenticación: {e}")
        return None

def load_viajes_from_csv(path=CSV_PATH):
    """Carga los datos de viajes desde el archivo CSV local."""
    print("Cargando datos de viajes desde CSV...")
    try:
        df = pd.read_csv(path, encoding='latin1', sep=';', decimal=',', na_values=['-'])
        df.rename(columns={'Desc. Status Viaje': 'Desc. Status del Viaje'}, inplace=True)
        return df
    except FileNotFoundError:
        print(f"ERROR: No se encontró el archivo CSV en la ruta: {path}")
        return pd.DataFrame()

def load_asistencia_from_g_sheet():
    """Carga los datos de asistencia desde la hoja de Google "Historico"."""
    print("Cargando datos de asistencia desde Google Sheets...")
    gc = _authenticate_gspread()
    if gc is None:
        return pd.DataFrame()
    try:
        spreadsheet = gc.open("inicioActividadesJUDRO 2025")
        worksheet = spreadsheet.worksheet("Historico")
        data = worksheet.get_all_records()
        return pd.DataFrame(data)
    except gspread.exceptions.SpreadsheetNotFound:
        print("ERROR: No se encontró la hoja de cálculo 'inicioActividadesJUDRO 2025'.")
        return pd.DataFrame()
    except Exception as e:
        print(f"ERROR INESPERADO al cargar datos de Google Sheets: {e}")
        return pd.DataFrame()

# ==============================================================================
# 2. CAPA DE PROCESAMIENTO Y LÓGICA DE NEGOCIO
# ==============================================================================

def process_and_merge_data(df_viajes_raw, df_asistencia_raw):
    """
    Toma los dataframes crudos de viajes y asistencia, los limpia,
    transforma y fusiona, aplicando la lógica de negocio.
    """
    if df_viajes_raw.empty:
        return pd.DataFrame()

    # --- Pre-procesamiento de DF de Viajes ---
    df = df_viajes_raw.copy()
    df['Fecha'] = pd.to_datetime(df['Fecha'], errors='coerce', dayfirst=True).dt.normalize()
    df['Llegada Real'] = pd.to_datetime(df['Llegada Real'], format='%H:%M:%S', errors='coerce').dt.time
    df['Partida Real'] = pd.to_datetime(df['Partida Real'], format='%H:%M:%S', errors='coerce').dt.time

    # Convertir "Tiemp.Punto" de formato HH:MM:SS a minutos decimales
    if 'Tiemp.Punto' in df.columns:
        df['Tiemp.Punto'] = pd.to_timedelta(df['Tiemp.Punto'].astype(str), errors='coerce').dt.total_seconds() / 60
        df['Tiemp.Punto'] = df['Tiemp.Punto'].fillna(0)

    numeric_cols = ['KM Planeada', 'KM Realizado', 'Vel. promedio Km', 'I.P.K']
    for col in numeric_cols:
        if col in df.columns and df[col].dtype == 'object':
            df[col] = pd.to_numeric(df[col].str.replace(',', '.', regex=False), errors='coerce')

    df = df[~df['Desc. Status del Viaje'].isin(['No Realizado', 'Cancelada'])]
    df = df[~df['Ruta'].str.startswith('C', na=False)]
    df['Pasajero'] = pd.to_numeric(df['Pasajero'], errors='coerce').fillna(0).astype(int)
    df.dropna(subset=['Fecha', 'Llegada Real', 'Partida Real'], inplace=True)
    
    # --- CREACIÓN DE NUEVAS COLUMNAS ---
    df['Flujo'] = df['Ruta'].str[7]

    # Extraer Origen y Destino con regex para manejar separadores inconsistentes
    regex_pattern = r'^\S+\s+(.*?)\s*-\s*(.*?)$'
    origen_destino_parts = df['Ruta'].str.extract(regex_pattern)
    df['Origen'] = origen_destino_parts[0].str.strip()
    df['Destino'] = origen_destino_parts[1].str.strip()

    df['ClaveRuta'] = df['Ruta'].str.slice(0, 8)
    
    df['Linea'] = (df['ClaveRuta']
               .str.get(1)
               .where(df['ClaveRuta'].str.get(1) != '0', df['ClaveRuta'].str.get(2))
               .fillna('0')
               .astype(int)
               .astype(str)
               .str.strip())
    
    # --- LÓGICA DE DÍA OPERATIVO (PARA ASIGNACIÓN DE SUPERVISOR) ---
    df['FechaOperativa'] = df['Fecha']
    partida_real_hour = pd.to_datetime(df['Partida Real'].astype(str), errors='coerce').dt.hour
    conditions = [
        (partida_real_hour >= 6) & (partida_real_hour < 14),
        (partida_real_hour >= 14) & (partida_real_hour < 22),
        (partida_real_hour >= 22) | (partida_real_hour < 6)
    ]
    choices = ['matutino', 'vespertino', 'nocturno']
    df['Turno'] = np.select(conditions, choices, default='sin turno')

    condicion_ajuste_viajes = (df['Turno'] == 'nocturno') & (partida_real_hour < 6)
    df.loc[condicion_ajuste_viajes, 'FechaOperativa'] = df.loc[condicion_ajuste_viajes, 'FechaOperativa'] - timedelta(days=1)

    # --- FUSIÓN CON DATOS DE ASISTENCIA (USANDO DÍA OPERATIVO) ---
    if not df_asistencia_raw.empty:
        df_asistencia = df_asistencia_raw[df_asistencia_raw['Movimiento'] == 'ENTRADA'].copy()
        required_cols = ['Fecha', 'Nombre', 'Turno', COLUMNA_LINEAS_ASIGNADAS]
        
        if all(col in df_asistencia.columns for col in required_cols):
            df_asistencia['FechaOperativa'] = pd.to_datetime(df_asistencia['Fecha'], errors='coerce').dt.normalize()
            df_asistencia.rename(columns={'Nombre': 'Supervisor'}, inplace=True)
            df_asistencia['Turno'] = df_asistencia['Turno'].astype(str).str.lower().str.strip()
            df_asistencia.dropna(subset=['FechaOperativa', 'Turno', 'Supervisor', COLUMNA_LINEAS_ASIGNADAS], inplace=True)

            df_asistencia['Lineas_list'] = df_asistencia[COLUMNA_LINEAS_ASIGNADAS].str.split(',')
            df_asistencia_exploded = df_asistencia.explode('Lineas_list')
            df_asistencia_exploded['Linea'] = df_asistencia_exploded['Lineas_list'].str.extract(r'(\d+)')
            df_asistencia_exploded.dropna(subset=['Linea'], inplace=True)
            df_asistencia_exploded['Linea'] = pd.to_numeric(df_asistencia_exploded['Linea'], errors='coerce').fillna(0).astype(int).astype(str).str.strip()
            
            supervisores_por_linea = df_asistencia_exploded.groupby(['FechaOperativa', 'Turno', 'Linea'])['Supervisor'].apply(lambda x: ', '.join(sorted(x.unique()))).reset_index()

            df['Turno'] = df['Turno'].astype(str).str.strip()
            df['Linea'] = df['Linea'].astype(str).str.strip()
            supervisores_por_linea['Turno'] = supervisores_por_linea['Turno'].astype(str).str.strip()
            supervisores_por_linea['Linea'] = supervisores_por_linea['Linea'].astype(str).str.strip()

            df = pd.merge(df, supervisores_por_linea, on=['FechaOperativa', 'Turno', 'Linea'], how='left')
            df['Supervisor'] = df['Supervisor'].fillna('No Asignado')
        else:
            df['Supervisor'] = 'No Asignado'
    else:
        df['Supervisor'] = 'No Asignado'

    # --- LÓGICA DE ANÁLISIS (USANDO DÍA DE CALENDARIO) ---
    # Se ordena de forma cronológica estricta para el cálculo de la métrica.
    df = df.sort_values(by=['ClaveRuta', 'Fecha', 'Llegada Real'])

    # El cálculo de la diferencia se agrupa por el día de calendario ('Fecha')
    df['LlegadaAnterior'] = df.groupby(['ClaveRuta', 'Fecha'])['Llegada Real'].shift(1)

    if not df.empty:
        llegada_real_td = pd.to_timedelta(df['Llegada Real'].astype(str), errors='coerce')
        llegada_anterior_td = pd.to_timedelta(df['LlegadaAnterior'].astype(str), errors='coerce')
        df['DiferenciaViaje'] = (llegada_real_td - llegada_anterior_td).dt.total_seconds() / 60
        conditions_tiempo = [df['DiferenciaViaje'] <= 2, (df['DiferenciaViaje'] > 2) & (df['DiferenciaViaje'] <= 5), df['DiferenciaViaje'] > 5]
        choices_tiempo = ['Correcta', 'Moderada', 'Crítica']
        df['TiempoEstimado'] = np.select(conditions_tiempo, choices_tiempo, default='Sin Datos')
    else:
        df['DiferenciaViaje'], df['TiempoEstimado'] = None, None

    return df


# ==============================================================================
# 3. CAPA DE ORQUESTACIÓN Y ACCESO
# ==============================================================================

def get_processed_data(start_date=None, end_date=None):
    """
    Orquesta la carga de datos de las fuentes y su procesamiento.
    Esta es la función principal que debe ser consumida por el resto de la app.
    """
    df_viajes = load_viajes_from_csv()
    df_asistencia = load_asistencia_from_g_sheet()

    df_processed = process_and_merge_data(df_viajes, df_asistencia)

    # El filtro del usuario se aplica sobre la fecha de calendario ('Fecha').
    if start_date and end_date and not df_processed.empty:
        # Es importante filtrar ANTES de convertir las fechas a string.
        df_processed = df_processed[(df_processed['Fecha'] >= pd.to_datetime(start_date)) & (df_processed['Fecha'] <= pd.to_datetime(end_date))]
    
    # Aplicar formato de fecha final para la visualización.
    if not df_processed.empty:
        if 'Fecha' in df_processed.columns:
            df_processed['Fecha'] = df_processed['Fecha'].dt.strftime('%d/%m/%Y')
        if 'FechaOperativa' in df_processed.columns:
            df_processed['FechaOperativa'] = df_processed['FechaOperativa'].dt.strftime('%d/%m/%Y')

    return df_processed
