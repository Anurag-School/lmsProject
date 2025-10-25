import os
import json
import requests
from io import BytesIO
from PyPDF2 import PdfReader

# --- MOCK FIRESTORE & USER DATA ---
# This dictionary simulates your Firestore collection for quick hackathon use.
MOCK_FIRESTORE = {} 
def get_user_data(user_id):
    """Retrieves mock user data or initializes a new profile."""
    return MOCK_FIRESTORE.get(user_id, {
        "learning_style": "default", 
        "notes_context": "",         
        "performance_log": [],      
    })

def update_user_data(user_id, data):
    """Updates mock user data."""
    current_data = get_user_data(user_id)
    current_data.update(data)
    MOCK_FIRESTORE[user_id] = current_data
    return current_data

# --- PDF UTILITY ---

def get_text_from_pdf(file_stream):
    """Extracts text from a PDF file stream using PyPDF2."""
    try:
        reader = PdfReader(file_stream)
        text = ""
        for page in reader.pages:
            text += page.extract_text() or ""
        return text
    except Exception as e:
        print(f"PDF Extraction Error: {e}")
        return "ERROR: Could not extract text from PDF."

# --- GEMINI API CORE UTILITY ---

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "") 

def call_gemini_api(prompt, system_instruction, response_mime_type=None, response_schema=None):
    """Helper to call the Gemini API for text generation."""
    if not GEMINI_API_KEY:
        return f"ERROR: GEMINI_API_KEY not set. Check your environment variables."

    headers = {'Content-Type': 'application/json'}
    api_url = f"{GEMINI_API_URL}?key={GEMINI_API_KEY}"
    
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "systemInstruction": {"parts": [{"text": system_instruction}]},
    }

    if response_mime_type and response_schema:
        payload["generationConfig"] = {
            "responseMimeType": response_mime_type,
            "responseSchema": response_schema
        }

    try:
        response = requests.post(api_url, headers=headers, json=payload)
        response.raise_for_status() 
        result = response.json()
        
        candidate = result.get('candidates', [{}])[0]
        part = candidate.get('content', {}).get('parts', [{}])[0]
        
        if response_mime_type == "application/json":
            # The JSON text is returned as a string that needs parsing
            return json.loads(part.get('text', '{}'))
        else:
            return part.get('text', 'AI failed to generate text content.')
            
    except requests.exceptions.RequestException as e:
        return f"API Request Failed: {e}"
    except json.JSONDecodeError:
        return f"API returned invalid JSON. Response: {response.text}"
    except Exception as e:
        return f"An unexpected error occurred: {e}"

# --- JSON SCHEMA DEFINITION ---
# Defined here so it's easily reusable for the quiz generation route.
QUIZ_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "question": {"type": "STRING", "description": "The multiple-choice question."},
        "options": {
            "type": "ARRAY",
            "items": {"type": "STRING", "description": "A possible answer choice."},
            "description": "Exactly four unique multiple-choice options."
        },
        "correct_answer": {"type": "STRING", "description": "The exact text of the correct answer option from the 'options' array."},
        "explanation": {"type": "STRING", "description": "A short explanation of why the answer is correct."}
    },
    "required": ["question", "options", "correct_answer", "explanation"]
}
