from flask import Flask, jsonify, request, send_from_directory
from pathlib import Path
from datetime import datetime, timezone
import sqlite3, json, random, os

BASE = Path(__file__).resolve().parent
DB = BASE / "ecotwin.db"
app = Flask(__name__, static_folder="static")

BUILDINGS = [
    {"id":"library","name":"Library","type":"Academic","water":6200,"energy":175,"health":94,"status":"normal","x":18,"y":30},
    {"id":"science","name":"Science Block","type":"Laboratory","water":12800,"energy":310,"health":61,"status":"critical","x":48,"y":28},
    {"id":"hostel","name":"Hostel","type":"Residential","water":15400,"energy":290,"health":78,"status":"attention","x":76,"y":34},
    {"id":"admin","name":"Admin Block","type":"Office","water":4100,"energy":120,"health":91,"status":"normal","x":28,"y":63},
    {"id":"cafeteria","name":"Cafeteria","type":"Food Services","water":9800,"energy":245,"health":72,"status":"attention","x":55,"y":58},
    {"id":"sports","name":"Sports Complex","type":"Recreation","water":9950,"energy":140,"health":96,"status":"normal","x":80,"y":69},
]

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, building TEXT NOT NULL,
            severity TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL, action TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS interventions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, alert_id INTEGER, action TEXT NOT NULL,
            water_saved REAL DEFAULT 0, energy_saved REAL DEFAULT 0, cost_saved REAL DEFAULT 0,
            notes TEXT, created_at TEXT NOT NULL
        )""")
        if con.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0:
            now = datetime.now().astimezone().isoformat(timespec="minutes")
            seeds = [
                ("High Water Flow Detected","Science Block","Critical","Unusual flow rate during non-peak hours.","Water","Inspect washrooms and pipeline areas"),
                ("High Energy Consumption","Cafeteria","Medium","Usage is higher than the expected baseline.","Energy","Inspect HVAC and kitchen equipment"),
                ("Waste Bin Nearly Full","Hostel","Medium","Bin estimated at 90% capacity.","Waste","Schedule waste collection"),
                ("Abnormal Power Usage","Admin Block","Low","A minor power usage spike was detected.","Energy","Check lighting and idle devices"),
                ("Possible Overnight Leak","Hostel","Critical","Simulated flow continued outside normal operating hours.","Water","Inspect valves and water meters"),
            ]
            con.executemany("INSERT INTO alerts(title,building,severity,description,category,status,created_at,action) VALUES(?,?,?,?,?,?,?,?)",
                [(a,b,s,d,c,"open",now,act) for a,b,s,d,c,act in seeds])

@app.get("/")
def index():
    return send_from_directory("static", "index.html")

@app.get("/api/summary")
def summary():
    with db() as con:
        rows = con.execute("SELECT severity, COUNT(*) n FROM alerts WHERE status='open' GROUP BY severity").fetchall()
        counts = {r["severity"]: r["n"] for r in rows}
        open_count = con.execute("SELECT COUNT(*) FROM alerts WHERE status='open'").fetchone()[0]
        interventions = con.execute("SELECT COALESCE(SUM(water_saved),0) w, COALESCE(SUM(energy_saved),0) e, COALESCE(SUM(cost_saved),0) c FROM interventions").fetchone()
    return jsonify({
        "water_l_day": 48250, "water_change": -12, "energy_kwh_day": 1280, "energy_change": -8,
        "active_issues": open_count, "critical": counts.get("Critical",0), "medium": counts.get("Medium",0),
        "low": counts.get("Low",0), "health": 82, "health_change": 6,
        "water_saved": round(interventions["w"] + 12500, 1),
        "energy_saved": round(interventions["e"] + 3200, 1),
        "cost_saved": round(interventions["c"] + 24000, 1),
        "co2_reduced": 2.4, "data_mode":"SIMULATED DEMO DATA"
    })

@app.get("/api/buildings")
def buildings():
    return jsonify(BUILDINGS)

@app.get("/api/alerts")
def alerts():
    with db() as con:
        rows = con.execute("SELECT * FROM alerts ORDER BY CASE severity WHEN 'Critical' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, id DESC").fetchall()
    return jsonify([dict(r) for r in rows])

@app.post("/api/alerts")
def create_alert():
    data = request.get_json(silent=True) or {}
    required = ["title","building","severity","description","category"]
    if any(not str(data.get(k,"")).strip() for k in required):
        return jsonify({"error":"Please provide title, building, severity, description and category."}), 400
    now = datetime.now().astimezone().isoformat(timespec="minutes")
    with db() as con:
        cur = con.execute("INSERT INTO alerts(title,building,severity,description,category,status,created_at,action) VALUES(?,?,?,?,?,?,?,?)",
            (data["title"],data["building"],data["severity"],data["description"],data["category"],"open",now,data.get("action","Investigate the issue")))
        alert_id = cur.lastrowid
    return jsonify({"ok":True,"id":alert_id}), 201

@app.post("/api/alerts/<int:alert_id>/resolve")
def resolve_alert(alert_id):
    with db() as con:
        cur = con.execute("UPDATE alerts SET status='resolved' WHERE id=?", (alert_id,))
    if not cur.rowcount:
        return jsonify({"error":"Alert not found"}), 404
    return jsonify({"ok":True})

@app.post("/api/interventions")
def intervention():
    data = request.get_json(silent=True) or {}
    action = str(data.get("action","")).strip()
    if not action:
        return jsonify({"error":"Action is required"}), 400
    with db() as con:
        cur = con.execute("INSERT INTO interventions(alert_id,action,water_saved,energy_saved,cost_saved,notes,created_at) VALUES(?,?,?,?,?,?,?)",
            (data.get("alert_id"),action,float(data.get("water_saved",0)),float(data.get("energy_saved",0)),
             float(data.get("cost_saved",0)),data.get("notes",""),datetime.now().astimezone().isoformat(timespec="minutes")))
        intervention_id = cur.lastrowid
        if data.get("alert_id"):
            con.execute("UPDATE alerts SET status='resolved' WHERE id=?", (data["alert_id"],))
    return jsonify({"ok":True,"id":intervention_id}), 201

@app.post("/api/recommendations")
def recommendations():
    data = request.get_json(silent=True) or {}
    category = data.get("category","Water")
    building = data.get("building","Science Block")
    severity = data.get("severity","Medium")
    recipes = {
      "Water":["Check the meter for continuous flow when the building is unoccupied.","Inspect valves, flush systems and visible pipe joints.","Record a 15-minute follow-up reading after repair."],
      "Energy":["Compare the current load with the same hour on a typical day.","Inspect HVAC schedules, lighting and equipment left on after hours.","Recheck the meter after the change and record the baseline comparison."],
      "Waste":["Arrange collection and inspect the bin's placement and capacity.","Check whether nearby bins are overflowing or contaminated.","Log the collection time and confirm the bin level afterward."]
    }
    actions = recipes.get(category, recipes["Water"])
    return jsonify({"title":f"{severity} priority: {building}", "summary":f"Based on the selected {category.lower()} issue, start with a low-risk inspection before changing equipment settings.", "actions":actions,
                    "impact":"Potential savings are estimates until post-action readings are entered.", "source":"Rule-based demo assistant; connect an LLM API for generated recommendations."})

@app.post("/api/scenarios")
def scenarios():
    data = request.get_json(silent=True) or {}
    reduction = max(0, min(80, float(data.get("reduction",20))))
    category = data.get("category","Energy")
    if category == "Water":
        baseline, unit, cost_factor = 48250, "L/day", 0.08
    else:
        baseline, unit, cost_factor = 1280, "kWh/day", 8.0
    saved = baseline * reduction / 100
    return jsonify({"baseline":baseline,"unit":unit,"reduction":reduction,"saved":round(saved,1),"projected":round(baseline-saved,1),
                    "daily_cost":round(saved*cost_factor,2),"note":"Projection only — not measured savings."})

@app.get("/api/report")
def report():
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
        open_count = con.execute("SELECT COUNT(*) FROM alerts WHERE status='open'").fetchone()[0]
        resolved = con.execute("SELECT COUNT(*) FROM alerts WHERE status='resolved'").fetchone()[0]
        actions = con.execute("SELECT COUNT(*) FROM interventions").fetchone()[0]
    return jsonify({"generated_at":datetime.now().astimezone().isoformat(timespec="seconds"),"mode":"SIMULATED DEMO DATA",
                    "total_alerts":total,"open_alerts":open_count,"resolved_alerts":resolved,"recorded_interventions":actions,
                    "buildings":len(BUILDINGS),"disclaimer":"Prototype estimates are not verified environmental measurements."})

@app.post("/api/detect-image")
def detect_image():
    # Honest demo endpoint: does not pretend to run a vision model.
    return jsonify({"error":"Image inference is not configured yet. This prototype currently supports simulated alerts. Add a pretrained model in services/detection.py to enable real image detection."}), 501

if __name__ == "__main__":
    init_db()
    app.run(debug=True, host="127.0.0.1", port=5000)
