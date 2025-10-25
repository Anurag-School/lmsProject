import os
import json
from io import BytesIO
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, g
# --- IMPORT CORE LOGIC FROM AI SERVICE ---
# We import all necessary functions and variables from the new module.
from ai_service import get_user_data, update_user_data, get_text_from_pdf, call_gemini_api, QUIZ_SCHEMA, GEMINI_API_KEY, MOCK_FIRESTORE

# --- CONFIGURATION & MOCK DATA ---

# Simple in-memory user store for login/password validation
users = {}
# MOCK Firestore setup (imported from ai_service, but included for context)

# --- FLASK APP SETUP ---

app = Flask(__name__)
app.secret_key = "supersecretkey"

# --- AUTHENTICATION & DATA LOADING ---

@app.before_request
def load_user_data():
    """Loads user data from mock store before each request and attaches it to global context (g)."""
    g.user_data = None
    if "username" in session:
        # Load user's profile, including notes context and learning style
        g.user_data = get_user_data(session["username"])

@app.route('/')
def home():
    if "username" in session:
        # Pass the user data (including context info) to the template
        return render_template("home.html", username=session["username"], user_data=g.user_data)
    return redirect(url_for("login"))

@app.route('/login', methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        if username in users and users[username] == password:
            session["username"] = username
            get_user_data(username) # Ensure mock data is loaded/initialized
            flash("Logged in successfully!", "success")
            return redirect(url_for("home"))
        else:
            flash("Invalid username or password", "danger")
            return redirect(url_for("login"))

    return render_template("login.html")

@app.route('/signup', methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        if username in users:
            flash("Username already exists!", "warning")
            return redirect(url_for("signup"))
        else:
            users[username] = password
            update_user_data(username, {}) # Create initial mock data on signup
            flash("Account created successfully! Please log in.", "success")
            return redirect(url_for("login"))

    return render_template("signup.html")

@app.route('/logout')
def logout():
    session.pop("username", None)
    flash("Logged out successfully!", "info")
    return redirect(url_for("login"))

# --- NEW AI-TUTOR ROUTES ---

@app.route('/upload_notes', methods=['POST'])
def upload_notes():
    """Handles PDF file upload, extracts text, and saves context to the user profile."""
    if "username" not in session:
        return jsonify({"error": "User not logged in"}), 401

    if 'notes_file' not in request.files:
        flash("No file part in the request.", "danger")
        return redirect(url_for("home"))
    
    notes_file = request.files['notes_file']
    if notes_file.filename == '':
        flash("No selected file.", "danger")
        return redirect(url_for("home"))

    if notes_file and notes_file.filename.endswith('.pdf'):
        # Read the file data into a BytesIO stream for PyPDF2
        file_stream = BytesIO(notes_file.read())
        
        # 1. Extract text from PDF (using imported function)
        extracted_text = get_text_from_pdf(file_stream)
        
        if extracted_text.startswith("ERROR"):
            flash(f"Error processing PDF: {extracted_text}", "danger")
            return redirect(url_for("home"))
            
        # 2. Save context to Mock Store (using imported function)
        update_user_data(session["username"], {"notes_context": extracted_text})
        
        flash(f"Successfully uploaded and processed {notes_file.filename}. Context loaded!", "success")
        return redirect(url_for("home"))
        
    flash("Invalid file type. Please upload a PDF file.", "danger")
    return redirect(url_for("login"))

@app.route('/get_lesson', methods=['POST'])
def get_lesson():
    """Generates a detailed lesson based on the user's notes context and requested concept."""
    if "username" not in session:
        return jsonify({"error": "User not logged in"}), 401

    concept = request.json.get('concept', '').strip()
    if not concept:
        return jsonify({"error": "Concept cannot be empty"}), 400

    # Get Context from global user data
    context = g.user_data["notes_context"]
    if not context:
        return jsonify({"error": "Please upload study notes before requesting a lesson."}), 400

    # 1. System instruction for Gemini (Grounded Generation)
    # The AI is instructed to use the provided notes as the sole source.
    system_prompt = (
        f"You are a professional academic tutor. Your task is to explain the concept '{concept}' "
        f"thoroughly and in depth. Use only the following provided study material as your primary source "
        f"for facts and details. Format the output using **Markdown**."
        f"\n\n--- STUDY MATERIAL ---\n{context}"
    )

    prompt = f"Provide a comprehensive, in-depth lesson on the concept: {concept}"
    
    # 2. Call the Gemini API (using imported function)
    lesson_text = call_gemini_api(prompt, system_prompt)

    if lesson_text.startswith("ERROR"):
         return jsonify({"error": lesson_text}), 500

    return jsonify({"lesson_text": lesson_text})

@app.route('/generate_quiz', methods=['POST'])
def generate_quiz():
    """Generates a multiple-choice quiz question with structured JSON output."""
    if "username" not in session:
        return jsonify({"error": "User not logged in"}), 401
    
    topic = request.json.get('topic', '').strip()
    if not topic:
        return jsonify({"error": "Topic cannot be empty"}), 400

    # Get Context from global user data
    context = g.user_data["notes_context"]
    if not context:
        return jsonify({"error": "Please upload study notes before requesting a quiz."}), 400

    # 1. System Instruction for Gemini (Structured Generation)
    # Instruct the AI to output JSON only, using the imported schema.
    system_prompt = (
        f"You are a test generator. Create one single-choice multiple-choice question on the topic of '{topic}' "
        f"based exclusively on the following study material. Output ONLY a valid JSON object matching the provided schema."
        f"\n\n--- STUDY MATERIAL ---\n{context}"
    )

    prompt = f"Generate one multiple choice question about: {topic}"
    
    # 2. Call the Gemini API using JSON output mode (using imported function and schema)
    quiz_data = call_gemini_api(
        prompt, 
        system_prompt, 
        response_mime_type="application/json", 
        response_schema=QUIZ_SCHEMA
    )

    if isinstance(quiz_data, str) and quiz_data.startswith("ERROR"):
         return jsonify({"error": quiz_data}), 500

    return jsonify(quiz_data)

if __name__ == '__main__':
    # Add dummy users for testing
    users['testuser'] = 'password'
    update_user_data('testuser', {})
    print("Testing user 'testuser' with password 'password' added to in-memory store.")

    # Check for API Key presence
    if not GEMINI_API_KEY:
         print("\nWARNING: GEMINI_API_KEY is not set. AI routes will fail.\n")

    app.run(debug=True)
