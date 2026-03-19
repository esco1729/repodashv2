import streamlit as st
import pandas as pd
import numpy as np
import io
import hmac
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(page_title="Reportería RTE", layout="wide")

# ══════════════════════════════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════════════════════════════
def check_password():
    if st.session_state.get("authenticated"):
        return True
    st.title("🔒 Reportería RTE")
    st.markdown("Acceso restringido. Ingrese la contraseña para continuar.")
    pwd = st.text_input("Contraseña:", type="password", key="pwd_input")
    if st.button("Ingresar"):
        if hmac.compare_digest(pwd, st.secrets["APP_PASSWORD_RTE"]):
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Contraseña incorrecta.")
    return False

if not check_password():
    st.stop()

# ══════════════════════════════════════════════════════════════════════════════
# ETL
# ══════════════════════════════════════════════════════════════════════════════
COLUMN_NAMES = [
    "Fecha", "Número de cuenta", "Característica de la transacción",
    "Tipo cuenta", "Tipo de transacción", "Tipo de moneda",
    "Monto en moneda original", "Monto en dólares",
    "Municipio donde se realiza la transacción", "Código de agencia",
    "Procedencia de los fondos", "Finalidad de la transacción",
    "Tipo del cliente", "Razón social",
    "Primer apellido cliente", "Segundo apellido cliente",
    "Apellido casada cliente", "Primer nombre cliente", "Segundo nombre cliente",
    "Origen persona", "Tipo de identificación del cliente",
    "Otro tipo de identificación del cliente",
    "Número de identificación del cliente",
    "Primer apellido persona física", "Segundo apellido persona física",
    "Apellido casada persona física", "Primer nombre persona física",
    "Segundo nombre persona física", "Tipo de identificación persona física",
    "Número de identificación persona física", "Nacionalidad",
]

LABEL_MAPS = {
    "Característica de la transacción": {"TM": "Transferencia Múltiple", "TU": "Transferencia Única"},
    "Tipo cuenta":                       {"AF": "Alto Flujo", "CC": "Cuenta Colectora", "OT": "Otras Cuentas"},
    "Tipo del cliente":                  {"I": "Individual", "J": "Jurídica"},
    "Origen persona":                    {"N": "Nacional", "E": "Extranjera"},
    "Tipo de identificación del cliente": {"D": "DPI", "P": "Pasaporte", "N": "NIT", "O": "Otro"},
}

NUMERIC_COLS = ["Monto en moneda original", "Monto en dólares"]


def process_raw_file(uploaded_file) -> pd.DataFrame:
    df = pd.read_csv(
        uploaded_file,
        sep="&&",
        engine="python",
        encoding="macintosh",
        header=None,
        names=COLUMN_NAMES,
        dtype=str,
        on_bad_lines="warn",
    )
    # Espacios blancos de las columnas string
    df = df.apply(lambda col: col.str.strip() if col.dtype == object else col)

    # Aplicar mapeo a las etiquetas 
    for col, mapping in LABEL_MAPS.items():
        if col in df.columns:
            df[col] = df[col].replace(mapping)

    # Conversiones numéricas
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Fechas
    df["Fecha"] = pd.to_datetime(df["Fecha"], format="%Y%m%d", errors="coerce")
    df["Año"]   = df["Fecha"].dt.year
    df["Mes"]   = df["Fecha"].dt.month
    df["Año_Mes"] = df["Año"].astype(str) + "-" + df["Mes"].astype(str).str.zfill(2)
    df["Código de agencia"] = df["Código de agencia"].astype(str)

    # Mostrar el nombre para clientes individuales
    name_cols = ["Primer nombre cliente", "Segundo nombre cliente",
                 "Primer apellido cliente", "Segundo apellido cliente", "Apellido casada cliente"]
    df["Nombre completo"] = (
        df[name_cols].fillna("").agg(
            lambda r: " ".join(p for p in r if p).strip(), axis=1
        )
    )
    # Para Jurídica usar Razón social
    mask_j = df["Tipo del cliente"] == "Jurídica"
    df.loc[mask_j, "Nombre completo"] = df.loc[mask_j, "Razón social"].fillna("")

    return df


def finalize_df(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values("Año_Mes").reset_index(drop=True)

st.title("Reportería RTE")
st.subheader("Reporte de Transacciones en Efectivo — análisis mensual y detección de nuevos clientes")

with st.expander("📂 Cargar archivos de reporte", expanded="df" not in st.session_state):
    st.markdown(
        "Suba uno o varios archivos mensuales RTE (`&&` delimitado). "
        "Los archivos se **acumulan en la sesión** — puede agregar meses nuevos sin perder los anteriores."
    )
    uploaded_files = st.file_uploader(
        "Seleccione archivos:", accept_multiple_files=True, key="rte_uploader"
    )

    if uploaded_files:
        already_loaded = st.session_state.get("rte_loaded_filenames", set())
        new_files = [f for f in uploaded_files if f.name not in already_loaded]

        if new_files:
            with st.spinner(f"Procesando {len(new_files)} archivo(s)..."):
                new_frames, errors = [], []
                for f in new_files:
                    try:
                        new_frames.append(process_raw_file(f))
                        already_loaded.add(f.name)
                    except Exception as e:
                        errors.append(f"❌ `{f.name}`: {e}")

                if new_frames:
                    existing = st.session_state.get("rte_df", pd.DataFrame())
                    combined = pd.concat([existing] + new_frames, ignore_index=True)
                    st.session_state["rte_df"] = finalize_df(combined)
                    st.session_state["rte_loaded_filenames"] = already_loaded

                for err in errors:
                    st.warning(err)

            st.success(
                f"✅ {len(new_files)} archivo(s) cargado(s). "
                f"Total registros: **{len(st.session_state['rte_df']):,}**"
            )

    if "rte_df" in st.session_state:
        st.caption(f"Archivos en sesión: {', '.join(sorted(st.session_state.get('rte_loaded_filenames', set())))}")
        if st.button("🗑️ Limpiar sesión"):
            st.session_state.pop("rte_df", None)
            st.session_state.pop("rte_loaded_filenames", None)
            st.rerun()

if "rte_df" not in st.session_state:
    st.info("👆 Cargue al menos un archivo para ver el dashboard.")
    st.stop()

df = st.session_state["rte_df"]

# ══════════════════════════════════════════════════════════════════════════════
# SIDEBAR FILTERS
# ══════════════════════════════════════════════════════════════════════════════
st.sidebar.header("Filtros globales")

all_periods = sorted(df["Año_Mes"].unique())

period_range = st.sidebar.select_slider(
    "Rango de períodos:",
    options=all_periods,
    value=(all_periods[0], all_periods[-1]),
)
selected_periods = all_periods[
    all_periods.index(period_range[0]): all_periods.index(period_range[1]) + 1
]
df_f = df[df["Año_Mes"].isin(selected_periods)].copy()

st.sidebar.markdown("---")

tipo_cliente_opts = sorted(df_f["Tipo del cliente"].dropna().unique())
sel_tipo_cliente  = st.sidebar.multiselect("Tipo de cliente:", tipo_cliente_opts, default=tipo_cliente_opts)

tipo_cuenta_opts = sorted(df_f["Tipo cuenta"].dropna().unique())
sel_tipo_cuenta  = st.sidebar.multiselect("Tipo de cuenta:", tipo_cuenta_opts, default=tipo_cuenta_opts)

origen_opts = sorted(df_f["Origen persona"].dropna().unique())
sel_origen  = st.sidebar.multiselect("Origen persona:", origen_opts, default=origen_opts)

df_f = df_f[
    df_f["Tipo del cliente"].isin(sel_tipo_cliente) &
    df_f["Tipo cuenta"].isin(sel_tipo_cuenta) &
    df_f["Origen persona"].isin(sel_origen)
]
def fmt(v):
    if pd.isna(v): return "—"
    if abs(v) >= 1_000_000: return f"Q {v/1_000_000:,.2f}M"
    if abs(v) >= 1_000:     return f"Q {v/1_000:,.1f}K"
    return f"Q {v:,.2f}"

def kpi_row(cur, prev=None):
    amount  = cur["Monto en moneda original"].sum()
    count   = len(cur)
    avg     = amount / count if count else 0
    clients = cur["Número de identificación del cliente"].nunique()

    pa = prev["Monto en moneda original"].sum() if prev is not None and not prev.empty else None
    pc = len(prev) if prev is not None and not prev.empty else None

    mom_a = ((amount - pa) / pa * 100) if pa else None
    mom_c = ((count  - pc) / pc * 100) if pc else None

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Monto Total", fmt(amount),
              delta=f"{mom_a:+.1f}% vs período ant." if mom_a is not None else None)
    c2.metric("N° Transacciones", f"{count:,}",
              delta=f"{mom_c:+.1f}% vs período ant." if mom_c is not None else None)
    c3.metric("Monto Promedio / Tx", fmt(avg))
    c4.metric("Clientes únicos", f"{clients:,}")


def dl_button(df_dl, filename, label="Descargar Excel"):
    buf = io.BytesIO()
    df_dl.to_excel(buf, index=False)
    buf.seek(0)
    st.download_button(label, buf, filename,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ══════════════════════════════════════════════════════════════════════════════
# TABS
# ══════════════════════════════════════════════════════════════════════════════
tab1, tab2, tab3, tab4 = st.tabs([
    "RESUMEN",
    "CLIENTES NUEVOS",
    "ANÁLISIS",
    "GEOGRAFÍA",
])

# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 · RESUMEN
# ─────────────────────────────────────────────────────────────────────────────
with tab1:
    last_p = selected_periods[-1]
    prev_p = selected_periods[-2] if len(selected_periods) > 1 else None
    cur_df  = df_f[df_f["Año_Mes"] == last_p]
    prev_df = df_f[df_f["Año_Mes"] == prev_p] if prev_p else pd.DataFrame()

    st.markdown(f"#### KPIs — último período cargado: **{last_p}**")
    kpi_row(cur_df, prev_df)
    st.markdown("---")

    # Serie del tiempo
    ts = (
        df_f.groupby("Año_Mes")
        .agg(Monto=("Monto en moneda original", "sum"),
             Transacciones=("Monto en moneda original", "count"),
             Clientes=("Número de identificación del cliente", "nunique"))
        .reset_index()
    )

    fig_ts = make_subplots(specs=[[{"secondary_y": True}]])
    fig_ts.add_trace(go.Bar(x=ts["Año_Mes"], y=ts["Monto"], name="Monto Total",
                             marker_color="#1f77b4", opacity=0.75), secondary_y=False)
    fig_ts.add_trace(go.Scatter(x=ts["Año_Mes"], y=ts["Transacciones"], name="N° Transacciones",
                                 mode="lines+markers", line=dict(color="#ff7f0e", width=2.5)),
                     secondary_y=True)
    fig_ts.update_layout(title="Evolución mensual: Monto y Volumen de Transacciones",
                          hovermode="x unified", height=380, legend=dict(orientation="h", y=1.08))
    fig_ts.update_yaxes(title_text="Monto (Q)", secondary_y=False)
    fig_ts.update_yaxes(title_text="N° Transacciones", secondary_y=True)
    st.plotly_chart(fig_ts, use_container_width=True)

    # ── Clientes únicos por mes ──────────────────────────────────────────────
    fig_cli = px.bar(ts, x="Año_Mes", y="Clientes",
                      title="Clientes únicos por mes",
                      color="Clientes", color_continuous_scale="Blues",
                      labels={"Año_Mes": "Período", "Clientes": "Clientes únicos"}, height=300)
    fig_cli.update_layout(coloraxis_showscale=False)
    st.plotly_chart(fig_cli, use_container_width=True)

    st.markdown("---")

    # ── Breakdown donut charts ───────────────────────────────────────────────
    st.markdown("#### Composición de transacciones (período completo)")
    d1, d2, d3 = st.columns(3)

    for col_name, title, col_widget in [
        ("Tipo del cliente",                  "Tipo de Cliente",           d1),
        ("Característica de la transacción",  "Característica (TU / TM)", d2),
        ("Tipo cuenta",                       "Tipo de Cuenta",            d3),
    ]:
        grp = df_f.groupby(col_name)["Monto en moneda original"].sum().reset_index()
        fig = px.pie(grp, names=col_name, values="Monto en moneda original",
                     title=title, hole=0.45,
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_traces(textposition="inside", textinfo="percent+label")
        fig.update_layout(showlegend=False, height=300, margin=dict(t=40, b=10, l=10, r=10))
        col_widget.plotly_chart(fig, use_container_width=True)

    # ── Alto flujo ─────────────────────────────────────────────────
    af_pct = (df_f[df_f["Tipo cuenta"] == "Alto Flujo"]["Monto en moneda original"].sum()
              / df_f["Monto en moneda original"].sum() * 100) if not df_f.empty else 0
    st.info(f"💡 Las cuentas **Alto Flujo** concentran el **{af_pct:.1f}%** del monto total en el período.")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 · CLIENTES NUEVOS
# ─────────────────────────────────────────────────────────────────────────────
with tab2:
    st.markdown("### 🆕 Detección de Clientes Nuevos por Período")
    st.caption(
        "Un cliente se considera **nuevo** si su número de identificación aparece por primera vez "
        "en el período seleccionado y no existía en ningún mes anterior dentro de los datos cargados."
    )

    if len(all_periods) < 2:
        st.warning("Se necesitan al menos 2 períodos cargados para detectar clientes nuevos.")
        st.stop()

    selected_month = st.selectbox("Seleccione el período de análisis:", all_periods[1:],
                                   index=len(all_periods) - 2)

    # All transactions BEFORE the selected month (using full df, not filtered)
    df_before = df[df["Año_Mes"] < selected_month]
    df_target = df[df["Año_Mes"] == selected_month]

    ids_before = set(df_before["Número de identificación del cliente"].dropna().unique())
    ids_target = set(df_target["Número de identificación del cliente"].dropna().unique())
    new_ids    = ids_target - ids_before

    st.markdown("---")

    # KPI boxes for new clients
    n1, n2, n3, n4 = st.columns(4)
    n1.metric("Clientes nuevos detectados", f"{len(new_ids):,}")
    n2.metric("Clientes totales en el mes", f"{len(ids_target):,}")
    pct_new = len(new_ids) / len(ids_target) * 100 if ids_target else 0
    n3.metric("% Clientes nuevos", f"{pct_new:.1f}%")
    monto_new = df_target[df_target["Número de identificación del cliente"].isin(new_ids)]["Monto en moneda original"].sum()
    n4.metric("Monto transado (nuevos)", fmt(monto_new))

    st.markdown("---")

    # ── Trend: new clients per month ─────────────────────────────────────────
    st.markdown("#### Tendencia de clientes nuevos por mes")
    st.caption("Picos inusuales pueden indicar incorporación masiva atípica de nuevos clientes.")

    new_per_month = []
    seen_ids: set = set()
    for period in all_periods:
        ids_this = set(df[df["Año_Mes"] == period]["Número de identificación del cliente"].dropna().unique())
        new_this  = ids_this - seen_ids
        new_per_month.append({"Año_Mes": period, "Nuevos": len(new_this), "Total": len(ids_this)})
        seen_ids |= ids_this

    trend_df = pd.DataFrame(new_per_month)
    trend_df["% Nuevos"] = trend_df["Nuevos"] / trend_df["Total"].replace(0, np.nan) * 100

    fig_trend = make_subplots(specs=[[{"secondary_y": True}]])
    fig_trend.add_trace(go.Bar(x=trend_df["Año_Mes"], y=trend_df["Nuevos"],
                                name="Clientes nuevos", marker_color="#2ca02c", opacity=0.8),
                         secondary_y=False)
    fig_trend.add_trace(go.Scatter(x=trend_df["Año_Mes"], y=trend_df["% Nuevos"],
                                    name="% del total", mode="lines+markers",
                                    line=dict(color="#d62728", width=2)),
                         secondary_y=True)
    # Highlight selected month
    fig_trend.add_vrect(x0=selected_month, x1=selected_month,
                         fillcolor="gold", opacity=0.3, layer="below", line_width=2,
                         annotation_text="Mes seleccionado", annotation_position="top left")
    fig_trend.update_layout(title="Clientes nuevos por mes", hovermode="x unified", height=360,
                             legend=dict(orientation="h", y=1.08))
    fig_trend.update_yaxes(title_text="N° Clientes nuevos", secondary_y=False)
    fig_trend.update_yaxes(title_text="% del total de clientes", secondary_y=True)
    st.plotly_chart(fig_trend, use_container_width=True)

    st.markdown("---")

    # ── Profile of new clients ────────────────────────────────────────────────
    st.markdown(f"#### Perfil de los {len(new_ids):,} clientes nuevos en **{selected_month}**")

    df_new = df_target[df_target["Número de identificación del cliente"].isin(new_ids)].copy()

    if df_new.empty:
        st.success("No se detectaron clientes nuevos en este período.")
    else:
        p1, p2, p3 = st.columns(3)

        for col_name, title, col_widget in [
            ("Tipo del cliente",                  "Tipo de Cliente",   p1),
            ("Origen persona",                    "Origen",            p2),
            ("Tipo de identificación del cliente","Tipo de ID",        p3),
        ]:
            grp = df_new.groupby(col_name)["Monto en moneda original"].sum().reset_index()
            fig = px.pie(grp, names=col_name, values="Monto en moneda original",
                         title=title, hole=0.4,
                         color_discrete_sequence=px.colors.qualitative.Pastel)
            fig.update_traces(textinfo="percent+label")
            fig.update_layout(showlegend=False, height=280, margin=dict(t=40, b=10, l=10, r=10))
            col_widget.plotly_chart(fig, use_container_width=True)

        # Tipo cuenta
        fig_tc = px.bar(
            df_new.groupby("Tipo cuenta")["Monto en moneda original"].sum().reset_index()
                  .sort_values("Monto en moneda original", ascending=True),
            x="Monto en moneda original", y="Tipo cuenta", orientation="h",
            title="Monto de clientes nuevos por Tipo de Cuenta",
            color="Tipo cuenta", color_discrete_sequence=px.colors.qualitative.Set2,
            text="Monto en moneda original",
        )
        fig_tc.update_traces(texttemplate="%{x:,.0f}", textposition="outside")
        fig_tc.update_layout(showlegend=False, height=300, xaxis_title="Monto (Q)", yaxis_title="")
        st.plotly_chart(fig_tc, use_container_width=True)

        # Procedencia / Finalidad
        pf1, pf2 = st.columns(2)
        for col_name, title, col_widget in [
            ("Procedencia de los fondos", "Procedencia de fondos (nuevos)", pf1),
            ("Finalidad de la transacción", "Finalidad (nuevos)", pf2),
        ]:
            grp = (df_new.groupby(col_name)["Monto en moneda original"]
                   .sum().reset_index()
                   .sort_values("Monto en moneda original", ascending=False)
                   .head(10))
            fig = px.bar(grp, x="Monto en moneda original", y=col_name, orientation="h",
                         title=title, color="Monto en moneda original",
                         color_continuous_scale="Greens",
                         text="Monto en moneda original")
            fig.update_traces(texttemplate="%{x:,.0f}", textposition="outside")
            fig.update_layout(coloraxis_showscale=False, height=350, yaxis_title="",
                               xaxis_title="Monto (Q)")
            col_widget.plotly_chart(fig, use_container_width=True)

        st.markdown("---")
        st.markdown("#### Detalle de clientes nuevos")

        # Build summary table per new client
        summary = (
            df_new.groupby("Número de identificación del cliente")
            .agg(
                Nombre=("Nombre completo", "first"),
                Tipo_cliente=("Tipo del cliente", "first"),
                Tipo_ID=("Tipo de identificación del cliente", "first"),
                Origen=("Origen persona", "first"),
                Tipo_cuenta=("Tipo cuenta", "first"),
                Municipio=("Municipio donde se realiza la transacción", "first"),
                Agencia=("Código de agencia", "first"),
                Procedencia=("Procedencia de los fondos", "first"),
                Finalidad=("Finalidad de la transacción", "first"),
                N_transacciones=("Monto en moneda original", "count"),
                Monto_total=("Monto en moneda original", "sum"),
                Monto_promedio=("Monto en moneda original", "mean"),
            )
            .reset_index()
            .rename(columns={
                "Número de identificación del cliente": "No. ID",
                "Tipo_cliente": "Tipo Cliente",
                "Tipo_ID": "Tipo ID",
                "Tipo_cuenta": "Tipo Cuenta",
                "N_transacciones": "# Tx",
                "Monto_total": "Monto Total (Q)",
                "Monto_promedio": "Promedio Tx (Q)",
            })
            .sort_values("Monto Total (Q)", ascending=False)
        )

        # Flag: alto flujo + extranjero + pasaporte (triple risk flag)
        summary["⚠️ Alerta"] = (
            (summary["Tipo Cuenta"] == "Alto Flujo") &
            (summary["Origen"] == "Extranjera") &
            (summary["Tipo ID"] == "Pasaporte")
        )

        st.dataframe(
            summary.style
                .format({"Monto Total (Q)": "{:,.2f}", "Promedio Tx (Q)": "{:,.2f}"})
                .apply(lambda row: ["background-color: #fff3cd" if row["⚠️ Alerta"] else "" for _ in row], axis=1),
            use_container_width=True,
            height=400,
        )

        flagged_count = summary["⚠️ Alerta"].sum()
        if flagged_count > 0:
            st.warning(
                f"⚠️ **{flagged_count} cliente(s) nuevo(s)** combinan: cuenta Alto Flujo + "
                f"origen Extranjera + identificación Pasaporte. Revisión recomendada."
            )

        dl_button(summary.drop(columns=["⚠️ Alerta"]), f"clientes_nuevos_{selected_month}.xlsx",
                  "Descargar detalle de clientes nuevos")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 · ANÁLISIS
# ─────────────────────────────────────────────────────────────────────────────
with tab3:
    st.markdown("### 🔍 Análisis por Categoría")

    # ── Procedencia de fondos ─────────────────────────────────────────────────
    st.markdown("#### Procedencia de los fondos")
    proc = (df_f.groupby("Procedencia de los fondos")
            .agg(Monto=("Monto en moneda original", "sum"),
                 Transacciones=("Monto en moneda original", "count"))
            .reset_index().sort_values("Monto", ascending=False))

    a1, a2 = st.columns([2, 1])
    with a1:
        fig_proc = px.bar(proc.sort_values("Monto", ascending=True),
                           x="Monto", y="Procedencia de los fondos", orientation="h",
                           color="Monto", color_continuous_scale="Blues",
                           title="Monto total por Procedencia de fondos",
                           text="Monto")
        fig_proc.update_traces(texttemplate="%{x:,.0f}", textposition="outside")
        fig_proc.update_layout(coloraxis_showscale=False, yaxis_title="", height=max(350, len(proc)*35))
        st.plotly_chart(fig_proc, use_container_width=True)
    with a2:
        st.dataframe(proc.style.format({"Monto": "{:,.0f}", "Transacciones": "{:,}"}),
                     use_container_width=True)

    st.markdown("---")

    # ── Finalidad de la transacción ───────────────────────────────────────────
    st.markdown("#### Finalidad de la transacción")
    fin = (df_f.groupby("Finalidad de la transacción")
           .agg(Monto=("Monto en moneda original", "sum"),
                Transacciones=("Monto en moneda original", "count"))
           .reset_index().sort_values("Monto", ascending=False))

    b1, b2 = st.columns([2, 1])
    with b1:
        fig_fin = px.bar(fin.sort_values("Monto", ascending=True),
                          x="Monto", y="Finalidad de la transacción", orientation="h",
                          color="Monto", color_continuous_scale="Oranges",
                          title="Monto total por Finalidad",
                          text="Monto")
        fig_fin.update_traces(texttemplate="%{x:,.0f}", textposition="outside")
        fig_fin.update_layout(coloraxis_showscale=False, yaxis_title="", height=max(350, len(fin)*35))
        st.plotly_chart(fig_fin, use_container_width=True)
    with b2:
        st.dataframe(fin.style.format({"Monto": "{:,.0f}", "Transacciones": "{:,}"}),
                     use_container_width=True)

    st.markdown("---")

    # ── TU vs TM  ────────────────────────────────────────────────────
    st.markdown("#### Transferencia Única vs Múltiple — evolución mensual")
    st.caption(
        "Un incremento sostenido en Transferencias Múltiples (TM) puede indicar "
        "**estructuración**: mismos fondos divididos en múltiples operaciones para evadir umbrales."
    )
    tutm = (df_f.groupby(["Año_Mes", "Característica de la transacción"])
            ["Monto en moneda original"].sum().reset_index())
    fig_tutm = px.bar(tutm, x="Año_Mes", y="Monto en moneda original",
                       color="Característica de la transacción", barmode="stack",
                       title="Monto TU vs TM por mes",
                       labels={"Monto en moneda original": "Monto (Q)", "Año_Mes": "Período"},
                       color_discrete_map={"Transferencia Única": "#1f77b4",
                                            "Transferencia Múltiple": "#ff7f0e"})
    fig_tutm.update_layout(hovermode="x unified", height=360, legend_title="")
    st.plotly_chart(fig_tutm, use_container_width=True)

    # TM ratio trend
    tm_ratio = (
        tutm.pivot(index="Año_Mes", columns="Característica de la transacción",
                   values="Monto en moneda original").fillna(0)
    )
    if "Transferencia Múltiple" in tm_ratio.columns and "Transferencia Única" in tm_ratio.columns:
        tm_ratio["Ratio TM/(TU+TM)"] = (
            tm_ratio["Transferencia Múltiple"] /
            (tm_ratio["Transferencia Múltiple"] + tm_ratio["Transferencia Única"]) * 100
        )
        fig_ratio = px.line(tm_ratio.reset_index(), x="Año_Mes", y="Ratio TM/(TU+TM)",
                             title="% del monto que corresponde a Transferencias Múltiples",
                             markers=True, labels={"Año_Mes": "Período",
                                                   "Ratio TM/(TU+TM)": "% Transferencia Múltiple"})
        fig_ratio.add_hline(y=tm_ratio["Ratio TM/(TU+TM)"].mean(), line_dash="dash",
                             line_color="gray", annotation_text="Media histórica")
        fig_ratio.update_layout(height=300)
        st.plotly_chart(fig_ratio, use_container_width=True)

    st.markdown("---")

    # ── Tipo de moneda ────────────────────────────────────────────────────────
    st.markdown("#### Tipo de moneda")
    mon = (df_f.groupby(["Año_Mes", "Tipo de moneda"])
           ["Monto en moneda original"].sum().reset_index())
    fig_mon = px.bar(mon, x="Año_Mes", y="Monto en moneda original", color="Tipo de moneda",
                      barmode="stack", title="Monto por tipo de moneda",
                      labels={"Monto en moneda original": "Monto", "Año_Mes": "Período"})
    fig_mon.update_layout(hovermode="x unified", height=320)
    st.plotly_chart(fig_mon, use_container_width=True)

    st.markdown("---")

    # ── Distribución de montos ────────────────────────────────────────────────
    st.markdown("#### Distribución de montos por transacción")
    st.caption("Colas gruesas o bimodalidad pueden indicar agrupación artificial cerca de umbrales.")
    max_monto = df_f["Monto en moneda original"].quantile(0.99)
    df_hist = df_f[df_f["Monto en moneda original"] <= max_monto]
    fig_hist = px.histogram(df_hist, x="Monto en moneda original",
                             color="Tipo del cliente", nbins=60, barmode="overlay",
                             title="Distribución de montos (percentil 99)",
                             labels={"Monto en moneda original": "Monto (Q)"},
                             opacity=0.7, color_discrete_sequence=["#1f77b4", "#ff7f0e"])
    fig_hist.update_layout(height=360)
    st.plotly_chart(fig_hist, use_container_width=True)

    dl_button(proc, "procedencia_fondos.xlsx", "Descargar Procedencia")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 · GEOGRAFÍA
# ─────────────────────────────────────────────────────────────────────────────
with tab4:
    st.markdown("### 🗺️ Análisis Geográfico")

    # ── Top municipios ────────────────────────────────────────────────────────
    st.markdown("#### Top municipios por monto")
    top_n_mun = st.slider("Mostrar top N municipios:", 5, 30, 15, key="top_mun")
    mun = (df_f.groupby("Municipio donde se realiza la transacción")
           .agg(Monto=("Monto en moneda original", "sum"),
                Transacciones=("Monto en moneda original", "count"),
                Clientes=("Número de identificación del cliente", "nunique"))
           .reset_index().sort_values("Monto", ascending=False).head(top_n_mun))

    fig_mun = px.bar(mun.sort_values("Monto", ascending=True),
                      x="Monto", y="Municipio donde se realiza la transacción", orientation="h",
                      color="Monto", color_continuous_scale="Blues",
                      text="Monto", title=f"Top {top_n_mun} municipios por monto")
    fig_mun.update_traces(texttemplate="%{x:,.0f}", textposition="outside")
    fig_mun.update_layout(coloraxis_showscale=False, yaxis_title="",
                           height=max(400, top_n_mun * 35))
    st.plotly_chart(fig_mun, use_container_width=True)

    st.markdown("---")

    # ── Top agencias ──────────────────────────────────────────────────────────
    st.markdown("#### Top agencias por monto")
    top_n_ag = st.slider("Mostrar top N agencias:", 5, 30, 15, key="top_ag")
    ag = (df_f.groupby("Código de agencia")
          .agg(Monto=("Monto en moneda original", "sum"),
               Transacciones=("Monto en moneda original", "count"),
               Clientes=("Número de identificación del cliente", "nunique"))
          .reset_index().sort_values("Monto", ascending=False).head(top_n_ag))

    fig_ag = px.bar(ag.sort_values("Monto", ascending=True),
                     x="Monto", y="Código de agencia", orientation="h",
                     color="Monto", color_continuous_scale="Purples",
                     text="Monto", title=f"Top {top_n_ag} agencias por monto")
    fig_ag.update_traces(texttemplate="%{x:,.0f}", textposition="outside")
    fig_ag.update_layout(coloraxis_showscale=False, yaxis_title="",
                          height=max(400, top_n_ag * 35))
    st.plotly_chart(fig_ag, use_container_width=True)

    st.markdown("---")

    # ── Municipio × Tipo cuenta heatmap ──────────────────────────────────────
    st.markdown("#### Heatmap: Municipio × Tipo de Cuenta")
    top_mun_hm = st.slider("N° de municipios:", 5, 20, 10, key="mun_hm")
    top_muns = mun.head(top_mun_hm)["Municipio donde se realiza la transacción"].tolist()
    hm_df = (
        df_f[df_f["Municipio donde se realiza la transacción"].isin(top_muns)]
        .groupby(["Municipio donde se realiza la transacción", "Tipo cuenta"])
        ["Monto en moneda original"].sum()
        .unstack(fill_value=0)
    )
    if not hm_df.empty:
        fig_hm = px.imshow(hm_df, text_auto=".3s", color_continuous_scale="YlOrRd",
                            title="Monto por Municipio y Tipo de Cuenta",
                            labels={"color": "Monto (Q)"}, aspect="auto", height=420)
        st.plotly_chart(fig_hm, use_container_width=True)

    dl_button(mun, "geografia_municipios.xlsx", "Descargar datos municipios")