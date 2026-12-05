from pathlib import Path
import logging, shutil, sqlite3
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCE, RAW, PROCESSED, REPORTS = [DATA / n for n in ("source","raw","processed","reports")]
DB, LOGS = ROOT / "database" / "campus.db", ROOT / "logs"
for p in (SOURCE, RAW, PROCESSED, REPORTS, DB.parent, LOGS): p.mkdir(parents=True, exist_ok=True)

def logger():
    x = logging.getLogger("campus")
    x.setLevel(logging.INFO)
    if not x.handlers:
        h = logging.FileHandler(LOGS / "pipeline.log", encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        x.addHandler(h)
    return x

def generate(seed=42, days=14):
    r = np.random.default_rng(seed)
    dept = pd.DataFrame({"department_id":["D01","D02","D03","D04"],
      "department_name":["Computer Engineering","Electrical Engineering","Mechanical Engineering","Civil Engineering"]})
    students = pd.DataFrame({"student_id":[f"S{i:04}" for i in range(1,121)],
      "department_id":r.choice(dept.department_id,120),"level":r.choice([200,300,400,500],120)})
    courses = pd.DataFrame({"course_id":[f"C{i:03}" for i in range(1,13)],
      "department_id":r.choice(dept.department_id,12),"course_title":[f"Engineering Course {i}" for i in range(1,13)]})
    buildings = pd.DataFrame({"building_id":["B01","B02","B03","B04"],
      "building_name":["Engineering Complex","Library","Administration","Workshop"]})
    registrations = pd.DataFrame({"registration_id":[f"R{i:05}" for i in range(360)],
      "student_id":r.choice(students.student_id,360),"course_id":r.choice(courses.course_id,360)})
    start = pd.Timestamp.today().normalize()-pd.Timedelta(days=days-1)
    times = pd.date_range(start, periods=days*24, freq="h")
    attendance = pd.DataFrame({"attendance_id":[f"A{i:06}" for i in range(days*24*3)],
      "student_id":r.choice(students.student_id,days*24*3),"course_id":r.choice(courses.course_id,days*24*3),
      "attendance_time":r.choice(times,days*24*3),"status":r.choice(["Present","Absent","Late"],days*24*3,p=[.78,.16,.06])})
    meter = pd.DataFrame([(f"M{i:07}",b,t,round(float(r.uniform(8,45)),2))
      for i,(t,b) in enumerate(((t,b) for t in times for b in buildings.building_id),1)],
      columns=["reading_id","building_id","reading_time","energy_kwh"])
    weather = pd.DataFrame({"observation_time":pd.date_range(start,periods=days*4,freq="6h"),
      "temperature_c":r.normal(28,3,days*4).round(1),"rainfall_mm":r.gamma(1.2,2,days*4).round(1),
      "humidity_pct":r.uniform(55,95,days*4).round(1)})
    attendance.loc[0,"student_id"] = None
    attendance.loc[1,"status"] = "PRESENT "
    attendance = pd.concat([attendance,attendance.iloc[[2]]],ignore_index=True)
    meter.loc[0,"energy_kwh"] = -5
    data = {"departments":dept,"students":students,"courses":courses,"buildings":buildings,
      "registrations":registrations,"attendance":attendance,"meter_readings":meter,"weather":weather}
    for name,df in data.items(): df.to_csv(SOURCE/f"{name}.csv",index=False)
    logger().info("Generated synthetic datasets")
    return {k:len(v) for k,v in data.items()}

def ingest():
    result={}
    for f in SOURCE.glob("*.csv"):
        shutil.copy2(f,RAW/f.name); result[f.stem]=len(pd.read_csv(f))
    logger().info("Ingested %d files",len(result))
    return result

def profile(path):
    d=pd.read_csv(path)
    detail=pd.DataFrame({"column":d.columns,"dtype":d.dtypes.astype(str).values,
      "missing":d.isna().sum().values,"unique":[d[c].nunique() for c in d.columns]})
    return d,detail

def quality():
    rows=[]
    for f in RAW.glob("*.csv"):
        d=pd.read_csv(f)
        rows.append({"dataset":f.stem,"rows":len(d),"missing_cells":int(d.isna().sum().sum()),
          "duplicate_rows":int(d.duplicated().sum()),
          "negative_energy":int((d.energy_kwh<0).sum()) if "energy_kwh" in d else 0})
    out=pd.DataFrame(rows); out.to_csv(REPORTS/"quality_report.csv",index=False)
    logger().info("Completed quality checks")
    return out

def transform():
    result={}
    for f in RAW.glob("*.csv"):
        d=pd.read_csv(f)
        for c in ("attendance_time","reading_time","observation_time"):
            if c in d: d[c]=pd.to_datetime(d[c],errors="coerce")
        if "status" in d: d["status"]=d.status.astype("string").str.strip().str.title()
        d=d.drop_duplicates()
        if "energy_kwh" in d: d=d[d.energy_kwh.notna() & (d.energy_kwh>=0)]
        d.to_csv(PROCESSED/f.name,index=False)
        d.to_parquet(PROCESSED/f"{f.stem}.parquet",index=False)
        result[f.stem]=len(d)
    logger().info("Transformed datasets")
    return result

def load_db():
    with sqlite3.connect(DB) as con:
        for f in PROCESSED.glob("*.csv"):
            pd.read_csv(f).to_sql(f.stem,con,if_exists="replace",index=False)
        if (PROCESSED/"meter_readings.csv").exists():
            pd.read_sql_query("""SELECT building_id, substr(reading_time,1,10) date,
              SUM(energy_kwh) total_kwh FROM meter_readings GROUP BY building_id,date""",con).to_sql(
              "fact_daily_energy",con,if_exists="replace",index=False)
        if (PROCESSED/"attendance.csv").exists():
            pd.read_sql_query("""SELECT course_id,status,COUNT(*) attendance_count
              FROM attendance GROUP BY course_id,status""",con).to_sql(
              "attendance_summary",con,if_exists="replace",index=False)
    logger().info("Loaded SQLite database")
    return str(DB)

def run_all():
    a=generate(); b=ingest(); c=quality().to_dict("records"); d=transform(); e=load_db()
    logger().info("Pipeline completed")
    return {"generated":a,"ingested":b,"quality":c,"transformed":d,"database":e}
