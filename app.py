from pathlib import Path
import sqlite3, time
import pandas as pd
import plotly.express as px
import streamlit as st
from src import pipeline as p

st.set_page_config(page_title="Smart Campus Data Platform",page_icon="🎓",layout="wide")
st.title("🎓 Smart Campus Data Engineering Platform")
st.caption("Local teaching demonstrator | Synthetic data")
pages=["Dashboard","Data Sources & Ingestion","Data Profiling & Quality","Data Transformation",
"Database & Warehouse","Analytics & Visualisation","Pipeline Orchestration","Monitoring & Logs","Documentation & Governance"]
page=st.sidebar.radio("Navigate",pages)
st.sidebar.caption("Project storage")
st.sidebar.code(str(p.ROOT/"data"))

def files(folder): return sorted(Path(folder).glob("*.csv"))
def tables():
    if not p.DB.exists(): return []
    with sqlite3.connect(p.DB) as c:
        return pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",c).name.tolist()
def table(name):
    with sqlite3.connect(p.DB) as c: return pd.read_sql_query(f'SELECT * FROM "{name}" LIMIT 5000',c)
def metrics(vals):
    cols=st.columns(len(vals))
    for col,(a,b) in zip(cols,vals): col.metric(a,b)

if page=="Dashboard":
    st.subheader("Lifecycle dashboard")
    metrics([("Source datasets",len(files(p.SOURCE))),("Raw datasets",len(files(p.RAW))),
      ("Processed datasets",len(files(p.PROCESSED))),("SQLite tables",len(tables()))])
    for title,desc in [("1. Generate / acquire","Create academic, facilities, meter and weather records."),
      ("2. Ingest","Move source files into raw storage."),("3. Profile / validate","Inspect missing values, duplicates and invalid measurements."),
      ("4. Transform","Standardise fields, remove duplicates and filter invalid energy values."),
      ("5. Store / model","Load tables and analytical summaries into SQLite."),
      ("6. Analyse / serve","Query, visualise and export campus insights."),("7. Monitor / govern","Review logs, lineage, documentation and privacy controls.")]:
        st.markdown(f"**{title}** — {desc}")
    st.info("Begin in Data Sources & Ingestion, or run the complete pipeline from Pipeline Orchestration.")

elif page=="Data Sources & Ingestion":
    st.subheader("Manage data sources")
    a,b=st.columns(2)
    with a:
        seed=st.number_input("Random seed",0,999999,42); days=st.slider("Simulated days",3,60,14)
        if st.button("Generate synthetic campus data",type="primary"):
            st.success("Generated datasets"); st.json(p.generate(int(seed),int(days)))
    with b:
        uploads=st.file_uploader("Upload CSV files",type="csv",accept_multiple_files=True)
        if uploads and st.button("Save uploaded files"):
            for f in uploads: (p.SOURCE/Path(f.name).name).write_bytes(f.getvalue())
            st.success(f"Saved {len(uploads)} file(s)")
    fs=files(p.SOURCE)
    st.markdown("#### Source files")
    if fs:
        selected=st.selectbox("Preview source",fs,format_func=lambda x:x.name)
        st.dataframe(pd.read_csv(selected).head(30),use_container_width=True)
    else: st.warning("No source data. Generate or upload CSV files.")
    if st.button("Ingest source files into raw storage"):
        st.json(p.ingest())

elif page=="Data Profiling & Quality":
    st.subheader("Data profiling and quality")
    fs=files(p.RAW)
    if not fs: st.warning("Ingest data first.")
    else:
        f=st.selectbox("Dataset",fs,format_func=lambda x:x.name); d,detail=p.profile(f)
        metrics([("Rows",len(d)),("Columns",len(d.columns)),("Missing cells",int(d.isna().sum().sum())),("Duplicate rows",int(d.duplicated().sum()))])
        st.markdown("#### Column profile"); st.dataframe(detail,use_container_width=True)
        st.markdown("#### Sample records"); st.dataframe(d.head(30),use_container_width=True)
        if st.button("Run quality checks for all raw datasets",type="primary"):
            st.session_state.quality=p.quality()
        if "quality" in st.session_state:
            st.dataframe(st.session_state.quality,use_container_width=True)
            st.download_button("Download quality report",st.session_state.quality.to_csv(index=False),"quality_report.csv")

elif page=="Data Transformation":
    st.subheader("Transform and validate data")
    st.write("Standardises attendance status, parses timestamps, removes exact duplicates and excludes negative energy readings.")
    if st.button("Run transformations",type="primary"):
        try: st.success("Transformation complete"); st.json(p.transform())
        except Exception as e: st.error(f"Transformation failed: {e}. Check that pyarrow is installed.")
    fs=files(p.PROCESSED)
    if fs:
        f=st.selectbox("Preview processed dataset",fs,format_func=lambda x:x.name)
        st.dataframe(pd.read_csv(f).head(50),use_container_width=True)
    st.warning("Teaching simplification: rejected rows are excluded here. A robust production pipeline should retain them in a quarantine area with reason codes.")

elif page=="Database & Warehouse":
    st.subheader("SQLite explorer")
    ts=tables()
    if ts:
        name=st.selectbox("Database table",ts); d=table(name)
        st.write(f"{len(d):,} rows shown (up to 5,000)."); st.dataframe(d,use_container_width=True)
        st.download_button("Export table CSV",d.to_csv(index=False),f"{name}.csv")
        with sqlite3.connect(p.DB) as c: schema=pd.read_sql_query(f'PRAGMA table_info("{name}")',c)
        with st.expander("Table schema"): st.dataframe(schema,use_container_width=True)
    else: st.warning("Run the pipeline to create the database.")
    st.markdown("#### Read-only SQL console")
    sql=st.text_area("SELECT query","SELECT building_id, date, total_kwh FROM fact_daily_energy LIMIT 20;")
    if st.button("Execute SQL"):
        if not sql.strip().lower().startswith("select"): st.error("Only SELECT queries are allowed.")
        else:
            try:
                with sqlite3.connect(p.DB) as c: st.dataframe(pd.read_sql_query(sql,c),use_container_width=True)
            except Exception as e: st.error(str(e))

elif page=="Analytics & Visualisation":
    st.subheader("Campus analytics")
    if "fact_daily_energy" not in tables(): st.warning("Run the pipeline first.")
    else:
        d=table("fact_daily_energy"); d["date"]=pd.to_datetime(d.date,errors="coerce")
        choices=["All"]+sorted(d.building_id.dropna().unique())
        building=st.selectbox("Building filter",choices)
        v=d if building=="All" else d[d.building_id==building]
        metrics([("Total energy",f"{v.total_kwh.sum():,.1f} kWh"),
          ("Daily average",f"{v.groupby('date').total_kwh.sum().mean():,.1f} kWh"),
          ("Buildings",v.building_id.nunique())])
        daily=v.groupby("date",as_index=False).total_kwh.sum()
        st.plotly_chart(px.line(daily,x="date",y="total_kwh",markers=True,title="Daily electricity consumption"),use_container_width=True)
        st.plotly_chart(px.bar(v.groupby("building_id",as_index=False).total_kwh.sum(),x="building_id",y="total_kwh",title="Energy by building"),use_container_width=True)
        if "attendance_summary" in tables():
            st.markdown("#### Attendance by course and status")
            a=table("attendance_summary")
            st.plotly_chart(px.bar(a,x="course_id",y="attendance_count",color="status",barmode="group"),use_container_width=True)
            st.dataframe(a,use_container_width=True)

elif page=="Pipeline Orchestration":
    st.subheader("Pipeline orchestration")
    if st.button("▶ Run complete pipeline",type="primary",use_container_width=True):
        t=time.time()
        try:
            with st.spinner("Running generation → ingestion → quality → transformation → database load..."):
                result=p.run_all()
            st.session_state.last=result; st.session_state.elapsed=round(time.time()-t,2)
            st.success(f"Pipeline completed in {st.session_state.elapsed} seconds.")
        except Exception as e:
            p.logger().exception("Pipeline failed"); st.error(f"Pipeline failed: {e}")
    if "last" in st.session_state: st.json(st.session_state.last)
    st.markdown("#### Run one stage")
    actions={"Generate":p.generate,"Ingest":p.ingest,"Quality checks":p.quality,"Transform":p.transform,"Load SQLite":p.load_db}
    action=st.selectbox("Select stage",list(actions))
    if st.button("Run selected stage"):
        try:
            result=actions[action](); st.success(f"{action} completed")
            st.dataframe(result) if isinstance(result,pd.DataFrame) else st.write(result)
        except Exception as e: st.error(str(e))

elif page=="Monitoring & Logs":
    st.subheader("Monitoring and logs")
    log=p.LOGS/"pipeline.log"
    if log.exists():
        lines=log.read_text(encoding="utf-8",errors="replace").splitlines()
        metrics([("Log entries",len(lines)),("Errors",sum("ERROR" in x for x in lines)),("Warnings",sum("WARNING" in x for x in lines))])
        content="\n".join(lines[-250:])
        st.text_area("Latest log entries",content,height=350)
        st.download_button("Download log",content,"pipeline.log")
    else: st.info("No logs yet. Run a pipeline stage.")
    inventory=[]
    for label,folder in [("Source",p.SOURCE),("Raw",p.RAW),("Processed",p.PROCESSED),("Reports",p.REPORTS)]:
        inventory += [{"area":label,"file":f.name,"size_kb":round(f.stat().st_size/1024,2)} for f in folder.iterdir() if f.is_file()]
    if inventory: st.dataframe(pd.DataFrame(inventory),use_container_width=True)

else:
    st.subheader("Documentation and governance")
    st.markdown("""
**Purpose:** Demonstrate an end-to-end data platform for fictional campus operations.

**Data flow:** `source/ → raw/ → processed/ → SQLite / Parquet → reports/`

**Data sources:** Synthetic students, departments, courses, registrations, attendance, buildings,
electricity-meter readings and weather.

**Governance requirements**
- Use synthetic or properly anonymised academic records.
- Do not upload identifiable student, staff, health or financial information.
- Preserve raw inputs for audit and reproducibility.
- Document source, ingestion time, transformation rules and rejected-record reasons.
- Define access control and retention policies before real deployment.

**Limitations:** This is a local, batch-oriented teaching example. SQLite is not a production multi-user warehouse.
The pipeline rebuilds tables rather than performing incremental upserts. Live streaming, authentication,
role-based access, production lineage and robust quarantine handling are not implemented.
""")
    dictionary=pd.DataFrame([
      ["student_id","students / attendance / registrations","Synthetic student key"],
      ["department_id","departments / students / courses","Department reference"],
      ["attendance_time","attendance","Attendance event timestamp"],
      ["status","attendance","Present, Absent or Late"],
      ["building_id","buildings / meter_readings","Campus building key"],
      ["energy_kwh","meter_readings","Energy consumed in kWh"],
      ["temperature_c","weather","Ambient temperature in °C"]],
      columns=["Field","Dataset","Description"])
    st.markdown("#### Selected data dictionary"); st.dataframe(dictionary,use_container_width=True)
