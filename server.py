from flask import Flask, request, jsonify, render_template, session, redirect, url_for
from flask_bcrypt import Bcrypt
from pymongo import MongoClient
from dotenv import load_dotenv
load_dotenv()
import os
import pandas as pd
import subprocess
import qrcode, json
import io
import base64
from flask_cors import CORS
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from bson.objectid import ObjectId
import re
import razorpay
import hmac
import hashlib

app = Flask(__name__)
app.secret_key = os.getenv("APP_SECRET")
bcrypt = Bcrypt(app)

# Initialize Razorpay client
razorpay_key_id = os.getenv("RAZORPAY_KEY_ID")
razorpay_key_secret = os.getenv("RAZORPAY_KEY_SECRET")
razorpay_client = razorpay.Client(auth=(razorpay_key_id, razorpay_key_secret)) if razorpay_key_id and razorpay_key_secret else None

client = MongoClient(os.getenv("MONGO_URI"))
db=client[os.getenv("MONGO_CLIENT")]
users_collection=db["users"]
lots=db["lots"]
bookings=db["bookings"]
locations={
            '1':'A2B Restaurant, Chrompet',
            '2':'Pothys, T. Nagar',
            '3':'Jeyachandiran, Tambaram'
        }

@app.before_request
def require_login():
    scannerroutes = {"/scan","/logout"}
    if request.endpoint is None:
        return
    if request.endpoint.startswith("static"):
        return
    open_routes=["login","register"]
    if "user_id" not in session and request.endpoint not in open_routes:
        return redirect(url_for("login"))
    if "user_id" in session and request.endpoint in open_routes:
        return redirect(url_for("home")) 
    user_is_scanner = session.get("scanner", False)
    path = request.path
    if user_is_scanner:
        if path not in scannerroutes:
            return redirect(url_for("scan"))
    else:
        if request.endpoint=="scan":
            return redirect(url_for("home"))
    
@app.route('/')
def land():
    return redirect(url_for("login"))

import cv2 as open_cv
import numpy as np
import logging
from drawing_utils import draw_contours
from colors import COLOR_GREEN, COLOR_WHITE, COLOR_BLUE
import csv
import os
import time

class MotionDetector:
    LAPLACIAN = 1.4
    DETECT_DELAY = 1

    def __init__(self, video, coordinates, start_frame):
        self.video = video
        self.coordinates_data = coordinates
        self.start_frame = start_frame
        self.contours = []
        self.bounds = []
        self.mask = []

    def detect_motion(self):
        # Extract lot number from video path
        try:
            lot_number = os.path.basename(self.video).split('_')[-1].split('.')[0]
            output_dir = os.path.join('backend', 'output')
            os.makedirs(output_dir, exist_ok=True)
            output_path = os.path.join(output_dir, f'slot_status_log_{lot_number}.csv')
            
            # Clear previous data
            if os.path.exists(output_path):
                os.remove(output_path)

            capture = open_cv.VideoCapture(self.video)
            if not capture.isOpened():
                raise Exception(f"Could not open video {self.video}")
            
            capture.set(open_cv.CAP_PROP_POS_FRAMES, self.start_frame)

            # Initialize data structures
            for p in self.coordinates_data:
                coordinates = np.array(p["coordinates"])
                rect = open_cv.boundingRect(coordinates)
                new_coordinates = coordinates.copy()
                new_coordinates[:, 0] -= rect[0]
                new_coordinates[:, 1] -= rect[1]
                
                self.contours.append(coordinates)
                self.bounds.append(rect)
                
                mask = open_cv.drawContours(
                    np.zeros((rect[3], rect[2]), dtype=np.uint8),
                    [new_coordinates],
                    contourIdx=-1,
                    color=255,
                    thickness=-1,
                    lineType=open_cv.LINE_8)
                
                self.mask.append(mask == 255)

            statuses = [False] * len(self.coordinates_data)
            times = [None] * len(self.coordinates_data)

            with open(output_path, 'w', newline='') as csvfile:
                writer = csv.writer(csvfile)
                writer.writerow(['Slot ID', 'Status'])
                
                start_time = time.time()
                while True:
                    ret, frame = capture.read()
                    if not ret:
                        break

                    blurred = open_cv.GaussianBlur(frame, (5, 5), 3)
                    grayed = open_cv.cvtColor(blurred, open_cv.COLOR_BGR2GRAY)
                    display_frame = frame.copy()

                    for index, p in enumerate(self.coordinates_data):
                        rect = self.bounds[index]
                        roi = grayed[rect[1]:rect[1]+rect[3], rect[0]:rect[0]+rect[2]]
                        laplacian = open_cv.Laplacian(roi, open_cv.CV_64F)
                        current_status = np.mean(np.abs(laplacian * self.mask[index])) < self.LAPLACIAN

                        if times[index] is None and current_status != statuses[index]:
                            times[index] = time.time()
                        elif times[index] is not None and time.time() - times[index] > self.DETECT_DELAY:
                            statuses[index] = current_status
                            times[index] = None

                        color = COLOR_GREEN if statuses[index] else COLOR_BLUE
                        draw_contours(display_frame, self.contours[index], str(p["id"] + 1), COLOR_WHITE, color)

                    # Write status every second
                    if time.time() - start_time >= 1:
                        csvfile.seek(0)
                        csvfile.truncate()
                        writer.writerow(['Slot ID', 'Status'])
                        for idx, status in enumerate(statuses):
                            writer.writerow([self.coordinates_data[idx]['id'] + 1, 
                                           "Available" if status else "Occupied"])
                        start_time = time.time()

                    open_cv.imshow(f"Parking Lot {lot_number}", display_frame)
                    if open_cv.waitKey(1) & 0xFF == ord('q'):
                        break

            capture.release()
            open_cv.destroyAllWindows()
            
            # Verify file was created with content
            if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
                raise Exception("Failed to generate valid output file")

        except Exception as e:
            logging.error(f"Error in motion detection: {str(e)}")
            raise

@app.route('/home')
def home():
    return render_template("index.html")

@app.route('/booking')
def booking():
    lot = request.args.get('lot', '1')
    """output_path = f'backend/output/slot_status_log_{lot}.csv'
    available_slots = 0
    
    if os.path.exists(output_path):
        try:
            df = pd.read_csv(output_path)
            available_slots = len(df[df['Status'] == 'Available'])
        except:
            pass"""
    return render_template('booking.html', 
                         lot=lot,
                         location=locations.get(lot, 'Unknown Location'))

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="GET":
        return render_template("register.html")

    if request.method=="POST":
        name=request.form.get("name")
        email=request.form.get("email")
        number=request.form.get("phone")
        pattern=r"^[6-9]\d{9}$"
        if number and not re.match(pattern,number) or users_collection.find_one({"number": number}):
            return redirect(url_for("register"))
        password=request.form.get("password")
        if users_collection.find_one({"email": email}):
            return redirect(url_for("register"))
        hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")
        user_id = users_collection.insert_one({
            "name": name,
            "email": email,
            "number": number,
            "password": hashed_pw,
            "scanner" : False
        }).inserted_id
        session["user_id"] = str(user_id)
        session["email"] = email
        session["scanner"] = False
        return redirect(url_for("home"))
    
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        user = users_collection.find_one({"email": email})
        if user and bcrypt.check_password_hash(user["password"], password):
            session["user_id"] = str(user["_id"])
            session["email"] = user["email"]
            session["scanner"] = user["scanner"]
            return redirect(url_for("home"))
        else:
            return redirect(url_for("home"))
        
@app.route("/logout", methods=["GET"])
def logout():
    session.clear()
    return redirect(url_for("home"))  

@app.route('/slots')
def view_slots():
    lot = request.args.get('lot', '1')
    vehicle = request.args.get('vehicle', 'car')
    start_time = request.args.get('start_time')
    end_time = request.args.get('end_time')
    print(lot,vehicle, start_time, end_time)
    if lot not in ['1', '2', '3']:
        return render_template('slots.html', lot=lot, error="Invalid lot selected")
    if not start_time or not end_time:
        return render_template('slots.html', lot=lot, error="Start and end time are required")
    try:
        ist = ZoneInfo("Asia/Kolkata")
        today = datetime.now(ist).date()
        start_dt = datetime.strptime(f"{today} {start_time}", "%Y-%m-%d %H:%M").replace(tzinfo=ist)
        end_dt = datetime.strptime(f"{today} {end_time}", "%Y-%m-%d %H:%M").replace(tzinfo=ist)
        lot_slots=list(lots.find({"lot": lot}, {"_id": 0}))
        active_bookings=list(bookings.find({"lot": lot,"start_time": {"$lte": end_dt},"end_time":{"$gte": start_dt},"status":{"$in": ["Booked", "Occupied"]}}))
        occupied_status=set()
        booked_status=set()

        now = datetime.now(ist)
        for b in active_bookings:
            slot_id=b["slot"]
            start_time_booking=b["start_time"]
            if start_time_booking.tzinfo is None:
                start_time_booking=start_time_booking.replace(tzinfo=ZoneInfo("UTC")).astimezone(ist)
            if now>=start_time_booking+timedelta(minutes=30) and b["status"]!="Occupied":
                bookings.update_one({"_id":b["_id"]},{"$set":{"status":"Cancelled"}})
                #booked_slots.remove(slot_id)
            else:
                if b["status"]=="Booked":
                    booked_status.add(slot_id)
                elif b["status"]=="Occupied":
                    occupied_status.add(slot_id)

        slots_data=[]
        for slot in lot_slots:
            slot_id=slot["slot"]
            if slot_id in occupied_status:
                slot["Status"]="Occupied" 
            elif slot_id in booked_status:
                slot["Status"]="Booked"
            else:
                slot["Status"]="Available" 
            slots_data.append(slot)
        return render_template('slots.html',
                               lot=lot,
                               slots=slots_data,
                               vehicle=vehicle,
                               start_time=start_time,
                               end_time=end_time,
                               location=locations.get(lot,'Unknown Location'))

    except Exception as e:
        return render_template('slots.html',
                               lot=lot,
                               error=f"Error fetching slots: {str(e)}")

@app.route('/profile',methods=["GET"])
def profile():
    user = users_collection.find_one({"email":session["email"]})
    #print(session["user_id"])
    #print(user)
    return render_template('profile.html', user=user, user_id=session["user_id"])

@app.route('/update_profile', methods=['PUT'])
def update_profile():
    try:
        data = request.json
        user_data={
            "name": data["name"],
            "email": data["email"],
            "number": data["number"],
            "address": data["address"],
            "city": data["city"],
            "state": data["state"],
            "pincode": data["pincode"],
            "country": data["country"]
        }
        result = users_collection.update_one({"email": session.get("email")},{"$set": user_data})
        if result.modified_count>0:
            return jsonify({"success":True,"message":"Profile updated successfully"})
        else:
            return jsonify({"success":False,"message":"No changes made or user not found"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 400
    
@app.route("/viewbookings",methods=["GET"])
def viewbookings():
    user_id = ObjectId(session["user_id"])
    now = datetime.utcnow()
    current_bookings = list(bookings.find({"user_id":user_id,"end_time":{"$gt":now}}))
    previous_bookings = list(bookings.find({"user_id":user_id,"end_time":{"$lte":now}}))
    ist = ZoneInfo("Asia/Kolkata")
    for b in current_bookings:
        now = datetime.now(ist)
        slot_id=b["slot"]
        start_time_booking=b["start_time"]
        if start_time_booking.tzinfo is None:
            start_time_booking=start_time_booking.replace(tzinfo=ZoneInfo("UTC")).astimezone(ist)
        if now>=start_time_booking+timedelta(minutes=30) and b["status"]!="Occupied":
            bookings.update_one({"_id":b["_id"]},{"$set":{"status":"Cancelled"}})
    for b in previous_bookings:
        if b["status"]=="Booked":
            bookings.update_one({"_id":b["_id"]},{"$set":{"status":"Cancelled"}})

    current_bookings = list(bookings.find({"user_id":user_id,"end_time":{"$gt":now}}))
    previous_bookings = list(bookings.find({"user_id":user_id,"end_time":{"$lte":now}}))
    for b in current_bookings+previous_bookings:
        start=b["start_time"]
        end=b["end_time"]
        if start.tzinfo is None:
            start = start.replace(tzinfo=ZoneInfo("UTC"))
        if end.tzinfo is None:
            end = end.replace(tzinfo=ZoneInfo("UTC"))
        b["start_time"] = start.astimezone(ist)
        b["end_time"] = end.astimezone(ist)
        b["location"] = locations.get(b["lot"])
        #print(b["location"])
        #reversed to show the recents in the top
    return render_template("viewbookings.html",current_bookings=current_bookings[::-1],previous_bookings=previous_bookings[::-1])

@app.route('/receipt')
def receipt():
    booking_id = request.args.get("ref")
    booking = bookings.find_one({"_id": ObjectId(booking_id)})
    print("booking_id",booking_id)
    qrdata= {
        "Location": locations[booking["lot"]],
        "ReferenceID": booking_id,
        "Lot": booking["lot"],
        "Slot": booking["slot"],
        "Vehicle": booking["vehicle"],
        "StartTime": booking["timestamps"][0],
        "EndTime": booking["timestamps"][1],
        "BookingTime": booking["timestamps"][2],
        "Amount": "₹50"
    }
    qr_text = json.dumps(qrdata,ensure_ascii=False)
    qr=qrcode.make(qr_text)
    buffer=io.BytesIO()
    qr.save(buffer,format="PNG")
    qr_b64=base64.b64encode(buffer.getvalue()).decode("utf-8")
    return render_template(
        'receipt.html',
        booking_ref=booking["_id"],
        lot=booking["lot"],
        slot=booking["slot"],
        vehicle=booking["vehicle"],
        start_time=booking["timestamps"][0],
        end_time=booking["timestamps"][1],
        amount="50",
        location=locations[booking["lot"]],
        booking_time=booking["timestamps"][2],
        qr_code=qr_b64
    )

@app.route('/scan',methods=["GET","POST"])
def scan():
    if request.method=="GET":
        return render_template("qrcode.html")
    elif request.method=="POST":
        bookingdata=request.get_json()
        ref_id=bookingdata.get("ReferenceID")
        data=list(bookings.find({"_id":ObjectId(ref_id)}))
        print(data)
        ist = ZoneInfo("Asia/Kolkata")
        now = datetime.now(ist)
        start_time_booking=data[0]["start_time"]
        if start_time_booking.tzinfo is None:
            start_time_booking=start_time_booking.replace(tzinfo=ZoneInfo("UTC")).astimezone(ist)
        if now<start_time_booking and data[0]["status"]=="Booked":
            return jsonify({"data":"Booking time not started yet!"})
        elif now>=start_time_booking+timedelta(minutes=30) and data[0]["status"]=="Booked":
            bookings.update_one({"_id":data[0]["_id"]},{"$set":{"status":"Cancelled"}})
            return jsonify({"data":"Booking auto-cancelled due to time-policy!"})
        elif now<start_time_booking+timedelta(minutes=30) and data[0]["status"]=="Booked":
            bookings.update_one({"_id":data[0]["_id"]},{"$set":{"status":"Occupied"}})
            return jsonify({"data":"Slot marked as Occupied!"})
        elif data[0]["status"]=="Occupied":
            return jsonify({"data":"Already Occupied!"})
        elif data[0]["status"]=="Cancelled":
            return jsonify({"data":"Booking auto-cancelled due to time-policy!"})

@app.route('/get_user_info', methods=['GET'])
def get_user_info():
    """Get user information for payment"""
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "User not logged in"}), 401
    
    try:
        user = users_collection.find_one({"_id": ObjectId(session["user_id"])})
        if user:
            return jsonify({
                "success": True,
                "name": user.get("name", "User"),
                "email": user.get("email", ""),
                "number": user.get("number", "")
            })
        else:
            return jsonify({"success": False, "message": "User not found"}), 404
    except Exception as e:
        return jsonify({"success": False, "message": f"Error: {str(e)}"}), 500

@app.route('/create_order', methods=['POST'])
def create_order():
    """Create a Razorpay order for payment"""
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "User not logged in"}), 401
    
    if not razorpay_client:
        return jsonify({"success": False, "message": "Payment gateway not configured"}), 500
    
    try:
        data = request.json
        amount = data.get("amount", 50)
        
        # Create order in Razorpay (amount in paise)
        order_amount = int(amount * 100)
        order_currency = 'INR'
        order_receipt = f"booking_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        order = razorpay_client.order.create({
            'amount': order_amount,
            'currency': order_currency,
            'receipt': order_receipt,
            'notes': {
                'user_id': session["user_id"],
                'lot': data.get("lot"),
                'slot': data.get("slot"),
                'vehicle': data.get("vehicle"),
                'start_time': data.get("start_time"),
                'end_time': data.get("end_time")
            }
        })
        
        return jsonify({
            "success": True,
            "order_id": order['id'],
            "amount": order_amount,
            "currency": order_currency,
            "key_id": razorpay_key_id
        })
    except Exception as e:
        return jsonify({"success": False, "message": f"Error creating order: {str(e)}"}), 500

@app.route('/process_payment', methods=['POST'])
def process_payment():
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "User not logged in"}), 401
    if not razorpay_client:
        return jsonify({"success": False, "message": "Payment gateway not configured"}), 500
    try:
        data = request.json
        razorpay_order_id = data.get("razorpay_order_id")
        razorpay_payment_id = data.get("razorpay_payment_id")
        razorpay_signature = data.get("razorpay_signature")
        lot = data.get("lot")
        slot = data.get("slot")
        vehicle = data.get("vehicle")
        start_time = data.get("start_time")
        end_time = data.get("end_time")
        
        if not all([lot, slot, vehicle, start_time, end_time, razorpay_order_id, razorpay_payment_id, razorpay_signature]):
            return jsonify({"success": False, "message": "Incomplete payment or booking details"}), 400

        message = f"{razorpay_order_id}|{razorpay_payment_id}"
        generated_signature = hmac.new(
            razorpay_key_secret.encode('utf-8'),
            message.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        if generated_signature != razorpay_signature:
            return jsonify({"success": False, "message": "Payment verification failed"}), 400
        try:
            payment = razorpay_client.payment.fetch(razorpay_payment_id)
            if payment['status'] != 'captured' and payment['status'] != 'authorized':
                return jsonify({"success": False, "message": f"Payment not successful. Status: {payment['status']}"}), 400
        except Exception as e:
            return jsonify({"success": False, "message": f"Error verifying payment: {str(e)}"}), 400
        
        ist = ZoneInfo("Asia/Kolkata")
        today = datetime.now(ist).date()
        start_dt = datetime.strptime(f"{today} {start_time}", "%Y-%m-%d %H:%M").replace(tzinfo=ist)
        end_dt = datetime.strptime(f"{today} {end_time}", "%Y-%m-%d %H:%M").replace(tzinfo=ist)
        overlap = bookings.find_one({
            "lot": lot,
            "slot": slot,
            "$or": [
                {"start_time": {"$lt": end_dt}, "end_time": {"$gt": start_dt}}
            ]
        })
        if overlap:
            return jsonify({"success": False, "message": "This slot is already booked for the given time."})
        booking = {
            "lot": lot,
            "slot": slot,
            "vehicle": vehicle,
            "user_id": ObjectId(session["user_id"]),
            "status": "Booked",
            "start_time": start_dt,
            "end_time": end_dt,
            "created_at": datetime.now(ist),
            "timestamps": [start_dt.strftime("%H:%M"), end_dt.strftime("%H:%M"), datetime.now(ist).strftime("%Y-%m-%d %H:%M:%S") ],
            "payment": {
                "order_id": razorpay_order_id,
                "payment_id": razorpay_payment_id,
                "amount": payment.get('amount',0)/100, 
                "status": payment['status'],
                "method": payment.get('method','unknown')
            }
        }
        result = bookings.insert_one(booking)
        return jsonify({
            "success": True,
            "booking_ref": str(result.inserted_id)
        })
    except Exception as e:
        return jsonify({"success": False, "message": f"Server error: {str(e)}"}), 500
    
if __name__ == '__main__':
    app.run(debug=True,port=os.getenv("PORT"))