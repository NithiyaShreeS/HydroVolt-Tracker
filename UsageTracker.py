import pymongo
from pymongo import MongoClient
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app) 

# --- DATABASE SETUP ---
try:
    client = MongoClient("mongodb://localhost:27017/", serverSelectionTimeoutMS=2000)
    db = client["usageTracker"]
    users = db["users"]
    usage_collection = db["usage_records"]
    # Test connection
    client.server_info() 
except pymongo.errors.ServerSelectionTimeoutError:
    print("ERROR: Could not connect to MongoDB. Is it running?")

# --- HELPER LOGIC ---
def get_average(user_id, utype):
    records = list(usage_collection.find({"user_id": user_id, "type": utype}))
    if not records:
        return 0
    total = sum(r["amount"] for r in records)
    return total / len(records)

# --- API ROUTES ---

@app.route('/api/register', methods=['POST'])
def register():
    try:
        data = request.json
        users.insert_one(data)
        return jsonify({"message": "User registered successfully"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/logs', methods=['POST'])
def add_log():
    try:
        data = request.json
        if not data:
            return jsonify({"error": "No data provided"}), 400

        # Extract data with defaults to prevent crashes
        # Note: Frontend sends 'Water', we convert to 'water' for consistency
        raw_type = data.get("type", "Water")
        utype = raw_type.lower() 
        amount = float(data.get("amount", 0))
        uid = data.get("user_id", "guest_user")
        
        # Calculate average for the alert system
        avg = get_average(uid, utype)
        unit = "L" if utype == "water" else "kWh"
        
        # Build the record exactly as MongoDB should store it
        record = {
            "user_id": uid,
            "type": raw_type, # Keep original casing for your Frontend's UI logic
            "amount": amount,
            "unit": unit,
            "date": data.get("date", datetime.now().strftime("%d/%m/%Y")),
            "time": data.get("time", datetime.now().strftime("%H:%M")),
            "month": data.get("month", datetime.now().month),
            "created_at": datetime.now() # Useful for sorting
        }
        
        # SAVE TO MONGODB
        usage_collection.insert_one(record)
        
        # Alert logic
        alert = False
        if avg > 0 and amount > avg:
            alert = True

        print(f"✅ Saved {utype} record: {amount}{unit}")

        return jsonify({
            "status": "success", 
            "alert": alert, 
            "average": round(avg, 2),
            "unit": unit
        }), 201

    except Exception as e:
        print(f"❌ Error saving log: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/logs', methods=['GET'])
def get_logs():
    try:
        # Sort by latest first, remove _id for JSON serializing
        logs = list(usage_collection.find({}, {"_id": 0}).sort("created_at", -1))
        return jsonify(logs), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/analytics', methods=['GET'])
def get_analytics():
    try:
        # Use case-insensitive search for totals
        water_records = usage_collection.find({"type": {"$regex": "water", "$options": "i"}})
        power_records = usage_collection.find({"type": {"$regex": "electricity", "$options": "i"}})
        
        total_water = sum(i["amount"] for i in water_records)
        total_electricity = sum(i["amount"] for i in power_records)
        count = usage_collection.count_documents({})
        
        return jsonify({
            "total_water": total_water,
            "total_electricity": total_electricity,
            "total_records": count
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    print("--- HydroVolt Backend Running ---")
    print("URL: http://127.0.0.1:5000")
    app.run(debug=True, port=5000)