from django.shortcuts import render, redirect
from django.http import HttpResponse
from django.contrib import messages
from django.core.cache import cache
from datetime import datetime, timedelta
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import io
from openpyxl.utils import get_column_letter

from .data_loader import get_processed_data

def home_redirect(request):
    return redirect('dashboard')

def dashboard_view(request):
    start_date_str = request.GET.get('start_date')
    end_date_str = request.GET.get('end_date')

    context = {
        'start_date': start_date_str,
        'end_date': end_date_str,
        'chart_html': '<p class="text-center p-4">Por favor, seleccione un rango de fechas (máximo 7 días) para generar las visualizaciones.</p>',
        'supervisor_chart_html': '',
        'line_breakdown_chart_html': '',
        'pie_chart_html': '',
        'unassigned_chart_html': '',
        'tiempo_punto_chart_html': ''
    }

    if not (start_date_str and end_date_str):
        request.session.pop('start_date', None)
        request.session.pop('end_date', None)
        return render(request, 'dashboard/dashboard.html', context)

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        if (end_date - start_date).days > 7:
            messages.error(request, "El rango de fechas no puede ser mayor a 7 días.")
            return render(request, 'dashboard/dashboard.html', context)
    except ValueError:
        messages.error(request, "Formato de fecha inválido. Utilice AAAA-MM-DD.")
        return render(request, 'dashboard/dashboard.html', context)

    request.session['start_date'] = start_date_str
    request.session['end_date'] = end_date_str

    cache_key = f"processed_data_{start_date_str}_{end_date_str}"
    df = cache.get(cache_key)

    if df is None:
        df = get_processed_data(start_date=start_date_str, end_date=end_date_str)
        cache.set(cache_key, df, 300)

    if df.empty:
        context['chart_html'] = '<p class="text-center p-4">No se encontraron datos para el rango de fechas seleccionado.</p>'
        return render(request, 'dashboard/dashboard.html', context)

    category_order = ['Correcta', 'Moderada', 'Crítica', 'Sin Datos']
    render_category_order = ['Correcta', 'Moderada', 'Crítica']
    color_map = {'Correcta': 'green', 'Moderada': 'orange', 'Crítica': 'red', 'Sin Datos': 'grey'}

    counts = df['TiempoEstimado'].value_counts().reset_index()
    counts.columns = ['TiempoEstimado', 'Cantidad']
    fig1 = px.bar(counts, x='TiempoEstimado', y='Cantidad', title='Distribución de la Puntualidad', category_orders={'TiempoEstimado': category_order}, color='TiempoEstimado', color_discrete_map=color_map, text_auto=True)
    context['chart_html'] = fig1.to_html(full_html=False, include_plotlyjs=False)

    context['supervisor_chart_html'] = "<p>No hay datos de supervisores asignados para mostrar.</p>"
    context['line_breakdown_chart_html'] = "<p>No hay datos de desglose por línea para mostrar.</p>"
    if 'Supervisor' in df.columns:
        df_supervisor = df.copy()
        df_supervisor['Supervisor'] = df_supervisor['Supervisor'].str.split(', ')
        df_exploded = df_supervisor.explode('Supervisor')
        df_assigned = df_exploded[df_exploded['Supervisor'] != 'No Asignado'].copy()
        if not df_assigned.empty:
            supervisor_performance = pd.crosstab(index=df_assigned['Supervisor'], columns=df_assigned['TiempoEstimado'])
            fig2 = go.Figure()
            for cat in render_category_order:
                if cat in supervisor_performance.columns and supervisor_performance[cat].sum() > 0:
                    fig2.add_trace(go.Bar(name=cat, x=supervisor_performance.index, y=supervisor_performance[cat], marker_color=color_map.get(cat), text=[str(y) if y > 0 else None for y in supervisor_performance[cat]], textposition='auto'))
            fig2.update_layout(barmode='group', title_text='Rendimiento por Supervisor', xaxis_tickangle=-45)
            context['supervisor_chart_html'] = fig2.to_html(full_html=False, include_plotlyjs=False)

            line_perf_data = df_assigned.groupby(['Supervisor', 'Linea', 'TiempoEstimado']).size().unstack(fill_value=0)
            if not line_perf_data.empty:
                flat_data = line_perf_data.reset_index()
                fig5 = go.Figure()
                for cat in render_category_order:
                    if cat in flat_data.columns:
                        fig5.add_trace(go.Bar(name=cat, y=[flat_data['Supervisor'], flat_data['Linea']], x=flat_data[cat], orientation='h', marker_color=color_map.get(cat), text=[str(val) if val > 0 else '' for val in flat_data[cat]], textposition='inside'))
                fig5.update_layout(title_text='Desglose por Supervisor y Línea', barmode='stack', yaxis=dict(autorange="reversed"), margin=dict(l=150))
                context['line_breakdown_chart_html'] = fig5.to_html(full_html=False, include_plotlyjs=False)

    total_viajes = len(df)
    df_unassigned = df[df['Supervisor'] == 'No Asignado']
    unassigned_count = len(df_unassigned)
    pie_data = pd.DataFrame({'Tipo': ['Asignados', 'No Asignados'], 'Cantidad': [total_viajes - unassigned_count, unassigned_count]})
    fig_pie = px.pie(pie_data, values='Cantidad', names='Tipo', title='Proporción Asignados vs. No Asignados')
    context['pie_chart_html'] = fig_pie.to_html(full_html=False, include_plotlyjs=False)

    context['unassigned_chart_html'] = "<p>No hay viajes no asignados en este período.</p>"
    if not df_unassigned.empty:
        unassigned_counts = df_unassigned['TiempoEstimado'].value_counts().reset_index()
        # LA LÍNEA QUE FALTABA: Renombrar las columnas para que coincida con la gráfica
        unassigned_counts.columns = ['TiempoEstimado', 'Cantidad']
        fig4 = px.bar(unassigned_counts, x='TiempoEstimado', y='Cantidad', title='Detalle de Viajes No Asignados', category_orders={'TiempoEstimado': category_order}, color='TiempoEstimado', color_discrete_map=color_map, text_auto=True)
        context['unassigned_chart_html'] = fig4.to_html(full_html=False, include_plotlyjs=False)

    context['tiempo_punto_chart_html'] = "<p>No hay datos de tiempo en punto para mostrar.</p>"
    if 'Tiemp.Punto' in df.columns and 'Ruta' in df.columns:
        agg_data = df.groupby('Ruta')['Tiemp.Punto'].agg(['sum', 'mean']).reset_index()
        agg_data['sum_hours'] = agg_data['sum'] / 60
        agg_data.rename(columns={'mean': 'mean_minutes'}, inplace=True)
        agg_data = agg_data[agg_data['sum_hours'] > 0].sort_values(by='sum_hours', ascending=False).head(30).sort_values(by='sum_hours', ascending=True)

        if not agg_data.empty:
            fig_tp = go.Figure()
            fig_tp.add_trace(go.Bar(y=agg_data['Ruta'], x=agg_data['sum_hours'], name='Total Horas', orientation='h', text=agg_data['sum_hours'].apply(lambda x: f'{x:.2f} hrs'), textposition='outside', marker_color='#1f77b4'))
            fig_tp.add_trace(go.Scatter(y=agg_data['Ruta'], x=agg_data['mean_minutes'], name='Promedio Minutos', mode='markers', marker=dict(color='red', size=8), xaxis='x2'))
            fig_tp.update_layout(
                title_text='Top 30 Rutas por Tiempo Total en Punto (Horas) y Promedio (Minutos)',
                height=max(500, len(agg_data) * 25), margin=dict(l=350), yaxis=dict(showticklabels=True),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                xaxis=dict(title_text="Total Horas Acumuladas (Barras)", side='bottom'),
                xaxis2=dict(title_text="Promedio Minutos en Punto (Puntos)", side='top', overlaying='x', showgrid=False)
            )
            context['tiempo_punto_chart_html'] = fig_tp.to_html(full_html=False, include_plotlyjs=False)

    return render(request, 'dashboard/dashboard.html', context)

def download_excel(request):
    start_date_str = request.session.get('start_date')
    end_date_str = request.session.get('end_date')

    if not (start_date_str and end_date_str):
        messages.error(request, "No hay un rango de fechas seleccionado para descargar.")
        return redirect('dashboard')

    cache_key = f"processed_data_{start_date_str}_{end_date_str}"
    df = cache.get(cache_key)

    if df is None:
        messages.warning(request, "La sesión de datos expiró. Se realizó una nueva consulta para generar el Excel.")
        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            if (end_date - start_date).days > 7:
                messages.error(request, "El rango de fechas no puede ser mayor a 7 días.")
                return redirect('dashboard')
        except (ValueError, TypeError):
            messages.error(request, "Las fechas en sesión son inválidas.")
            return redirect('dashboard')
        
        df = get_processed_data(start_date=start_date_str, end_date=end_date_str)
        if not df.empty:
            cache.set(cache_key, df, 300)

    if df.empty:
        messages.info(request, "No hay datos para generar el archivo Excel.")
        return redirect('dashboard')

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Datos de Viajes')
        worksheet = writer.sheets['Datos de Viajes']
        for i, col in enumerate(df.columns):
            try:
                max_len = max(len(str(col)), df[col].astype(str).apply(len).max())
                worksheet.column_dimensions[get_column_letter(i + 1)].width = max_len + 2
            except (ValueError, TypeError):
                worksheet.column_dimensions[get_column_letter(i + 1)].width = len(str(col)) + 2

    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="datos_viajes.xlsx"'
    return response
