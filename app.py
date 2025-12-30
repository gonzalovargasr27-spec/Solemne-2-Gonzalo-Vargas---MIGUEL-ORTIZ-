import io
import json
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

from api_client import package_search, package_show, resource_show, fetch_all_datastore
from analysis import clean_dataframe, infer_datetime_column, add_datetime, kpis, numeric_summary, top_counts, time_aggregate

st.set_page_config(page_title="Solemne II - DataViz (USS)", layout="wide")

st.title("Solemne II – DataViz Python (USS)")
st.caption("Datos desde datos.gob.cl (API REST pública, método GET) + pandas + matplotlib + Streamlit")

with st.sidebar:
    st.header("1) Buscar en datos.gob.cl")
    q = st.text_input("Palabra clave (ej: salud, educación, transporte)", value="salud")
    rows = st.slider("Resultados", 5, 20, 10)
    do_search = st.button("Buscar datasets")

    st.divider()
    st.header("2) Opciones de análisis")
    max_rows = st.number_input("Máx. filas a cargar (seguridad)", min_value=500, max_value=200000, value=20000, step=500)

def load_resource_dataframe(res_id: str, max_rows: int) -> pd.DataFrame:
    """
    Intenta cargar desde DataStore. Si no hay registros, descarga el archivo del recurso.
    Todo por GET.
    """
    # 1) DataStore
    records = fetch_all_datastore(res_id, page_size=min(5000, max_rows), max_pages=max(1, max_rows // 5000 + 1))
    if records:
        df = pd.DataFrame(records)
        return df

    # 2) Descarga directa del recurso (CSV/XLSX/JSON)
    res = resource_show(res_id)
    url = res.get("url")
    if not url:
        raise RuntimeError("El recurso no tiene URL de descarga.")
    import requests
    r = requests.get(url, timeout=60, headers={"User-Agent": "USS-SolemneII-DataViz/1.0"})
    r.raise_for_status()

    # Determinar formato por mimetype / extensión
    fmt = (res.get("format") or "").lower().strip()
    name = (res.get("name") or "").lower()
    content_type = (r.headers.get("Content-Type") or "").lower()

    data = r.content
    # CSV
    if "csv" in fmt or url.lower().endswith(".csv") or "text/csv" in content_type:
        return pd.read_csv(io.BytesIO(data))
    # Excel
    if "xls" in fmt or "xlsx" in fmt or url.lower().endswith((".xls", ".xlsx")):
        return pd.read_excel(io.BytesIO(data))
    # JSON
    if "json" in fmt or url.lower().endswith(".json") or "application/json" in content_type:
        obj = json.loads(data.decode("utf-8", errors="replace"))
        # intenta normalizar listas
        if isinstance(obj, list):
            return pd.DataFrame(obj)
        if isinstance(obj, dict):
            # si viene con clave 'data' u otra estructura
            for key in ("data", "result", "records"):
                if key in obj and isinstance(obj[key], list):
                    return pd.DataFrame(obj[key])
            return pd.json_normalize(obj)
    # Fallback: intentar CSV
    return pd.read_csv(io.BytesIO(data))

if do_search:
    try:
        result = package_search(q, rows=rows)
        st.session_state["search_result"] = result
    except Exception as e:
        st.error(f"No se pudo buscar en la API: {e}")

result = st.session_state.get("search_result")

if not result:
    st.info("Usa la barra lateral para buscar un dataset en datos.gob.cl.")
    st.stop()

datasets = result.get("results", [])
if not datasets:
    st.warning("No se encontraron datasets con esa palabra clave.")
    st.stop()

# Selector de dataset
ds_titles = [f'{d.get("title","(sin título)")} | id={d.get("id","")}' for d in datasets]
sel = st.selectbox("Selecciona un dataset", options=list(range(len(ds_titles))), format_func=lambda i: ds_titles[i])

ds = datasets[sel]
st.subheader(ds.get("title", "Dataset"))
st.write(ds.get("notes", "")[:800] + ("…" if ds.get("notes","") and len(ds.get("notes",""))>800 else ""))

# Cargar recursos
try:
    full = package_show(ds["id"])
except Exception as e:
    st.error(f"No se pudo abrir el dataset: {e}")
    st.stop()

resources = full.get("resources", [])
if not resources:
    st.warning("Este dataset no tiene recursos descargables.")
    st.stop()

res_labels = []
for r in resources:
    fmt = (r.get("format") or "").upper()
    res_labels.append(f'{r.get("name","(recurso)")} [{fmt}] | resource_id={r.get("id","")}')
res_idx = st.selectbox("Selecciona un recurso (tabla/archivo)", options=list(range(len(res_labels))), format_func=lambda i: res_labels[i])
res = resources[res_idx]
res_id = res["id"]

col1, col2 = st.columns([1,1])
with col1:
    st.code(f"GET https://datos.gob.cl/api/3/action/datastore_search?resource_id={res_id}&limit=5", language="text")
with col2:
    st.write("Si el recurso no tiene DataStore, la app descarga el archivo (CSV/XLSX/JSON) igualmente por GET.")

if st.button("Cargar datos"):
    try:
        with st.spinner("Cargando datos..."):
            df_raw = load_resource_dataframe(res_id, max_rows=int(max_rows))
            st.session_state["df_raw"] = df_raw
    except Exception as e:
        st.error(f"No se pudo cargar el recurso: {e}")

df_raw = st.session_state.get("df_raw")
if df_raw is None:
    st.stop()

df_raw = df_raw.head(int(max_rows))  # seguridad
df = clean_dataframe(df_raw)

st.divider()
st.header("Exploración y análisis")

# KPIs
k = kpis(df)
c1, c2, c3 = st.columns(3)
c1.metric("Filas", k["filas"])
c2.metric("Columnas", k["columnas"])
c3.metric("Nulos", k["nulos"])

# Vista previa
with st.expander("Ver datos (primeras 200 filas)"):
    st.dataframe(df.head(200), use_container_width=True)

# Selección de columnas
st.subheader("Filtros")
cols = list(df.columns)

cat_col = st.selectbox("Columna categórica (para conteos)", options=["(ninguna)"] + cols)
df_f = df.copy()

if cat_col != "(ninguna)":
    vals = sorted([v for v in df_f[cat_col].dropna().unique().tolist()])[:2000]
    chosen = st.multiselect("Filtrar valores", options=vals, default=vals[:5] if len(vals)>5 else vals)
    if chosen:
        df_f = df_f[df_f[cat_col].isin(chosen)]

date_guess = infer_datetime_column(df_f)
date_col = st.selectbox("Columna de fecha (para series)", options=["(ninguna)"] + cols, index=(cols.index(date_guess)+1 if date_guess in cols else 0))

if date_col != "(ninguna)":
    df_f = add_datetime(df_f, date_col)
    min_d, max_d = df_f[date_col].min(), df_f[date_col].max()
    if pd.notna(min_d) and pd.notna(max_d):
        rng = st.slider("Rango de fechas", min_value=min_d.to_pydatetime(), max_value=max_d.to_pydatetime(),
                        value=(min_d.to_pydatetime(), max_d.to_pydatetime()))
        df_f = df_f[(df_f[date_col] >= pd.Timestamp(rng[0])) & (df_f[date_col] <= pd.Timestamp(rng[1]))]

st.subheader("Datos filtrados")
st.dataframe(df_f.head(300), use_container_width=True)

# Gráfico 1: Top categorías
st.subheader("Gráfico 1: Top categorías")
if cat_col != "(ninguna)":
    s = top_counts(df_f, cat_col, n=15)
    fig = plt.figure()
    s.plot(kind="bar")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    st.pyplot(fig)
else:
    st.info("Selecciona una columna categórica para ver este gráfico.")

# Gráfico 2: Serie de tiempo (conteo por periodo)
st.subheader("Gráfico 2: Serie de tiempo (conteo de registros)")
if date_col != "(ninguna)":
    freq = st.selectbox("Frecuencia", options=[("Diaria","D"), ("Semanal","W"), ("Mensual","M")], format_func=lambda x: x[0])[1]
    ts = time_aggregate(df_f, date_col, freq=freq)
    fig2 = plt.figure()
    ts.plot()
    plt.tight_layout()
    st.pyplot(fig2)
else:
    st.info("Selecciona una columna de fecha para ver este gráfico.")

# Gráfico 3: Distribución de una variable numérica (si existe)
st.subheader("Gráfico 3: Histograma de variable numérica")
num_cols = df_f.select_dtypes(include="number").columns.tolist()
if num_cols:
    num = st.selectbox("Variable numérica", options=num_cols)
    fig3 = plt.figure()
    df_f[num].dropna().plot(kind="hist", bins=20)
    plt.tight_layout()
    st.pyplot(fig3)
else:
    st.info("El recurso cargado no contiene columnas numéricas detectables.")

# Resumen numérico
st.subheader("Resumen numérico (pandas describe)")
summary = numeric_summary(df_f)
if not summary.empty:
    st.dataframe(summary, use_container_width=True)
else:
    st.caption("No hay columnas numéricas para resumir.")

st.divider()
st.subheader("Conclusiones (plantilla)")
st.write(
    "- **Hallazgo 1:** (Describe tendencia principal observada en la serie de tiempo o top categorías)\n"
    "- **Hallazgo 2:** (Describe diferencias entre categorías o cambios por periodo)\n"
    "- **Hallazgo 3:** (Describe outliers, comportamiento de variable numérica o calidad de datos)\n"
)
