
import pandas as pd
import os

CSV_PATH = 'mysite/data/via.csv'

df = pd.read_csv(
    CSV_PATH,
    encoding='latin1',
    sep=';',
    decimal=',',
)

df['Fecha'] = pd.to_datetime(df['Fecha'], format='%d/%m/%Y', errors='coerce')

statuses_to_exclude = ['No Realizado', 'Cancelada']
df = df[~df['Desc. Status del Viaje'].isin(statuses_to_exclude)]

df = df[~df['Ruta'].str.startswith('C', na=False)]

df['Pasajero'] = pd.to_numeric(df['Pasajero'], errors='coerce').fillna(0)

df.dropna(subset=['Fecha'], inplace=True)

df['Pasajero'] = df['Pasajero'].astype(int)

print(len(df))
