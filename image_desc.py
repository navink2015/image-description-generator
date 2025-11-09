from flask import Flask, request , jsonify , make_response , render_template
from flask_cors import CORS
from dotenv import load_dotenv
load_dotenv()
import google.generativeai as genai
import os
from PIL import Image
import requests
from io import BytesIO
import base64
import io

# Import AI libraries conditionally
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

app = Flask(__name__)
CORS(app)

api_secret_key = os.getenv("api_secret_key")

# API Keys
CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# Initialize clients based on available API keys
claude_client = None
openai_client = None
gemini_model = None

# Initialize available services
if CLAUDE_API_KEY and ANTHROPIC_AVAILABLE:
    try:
        claude_client = anthropic.Anthropic(api_key=CLAUDE_API_KEY)
        print("✅ Claude (Anthropic) client initialized")
    except Exception as e:
        print(f"❌ Claude initialization failed: {e}")
        claude_client = None

if OPENAI_API_KEY and OPENAI_AVAILABLE:
    try:
        openai_client = openai.OpenAI(api_key=OPENAI_API_KEY)
        print("✅ OpenAI client initialized")
    except Exception as e:
        print(f"❌ OpenAI initialization failed: {e}")
        openai_client = None

if GOOGLE_API_KEY:
    try:
        genai.configure(api_key=GOOGLE_API_KEY)
        gemini_model = genai.GenerativeModel('gemini-1.5-flash')
        print("✅ Google Gemini client initialized")
    except Exception as e:
        print(f"❌ Gemini initialization failed: {e}")
        gemini_model = None

def image_to_base64(image):
    """Convert PIL image to base64 string"""
    buffered = io.BytesIO()
    image.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    return img_str

def get_ai_response(prompt, image):
    """Get response from available AI service with proper fallback"""
    
    # List of available services to try in preferred order: Gemini > OpenAI > Claude
    services_to_try = []
    
    if gemini_model:
        services_to_try.append(("Gemini", gemini_model))
    if openai_client:
        services_to_try.append(("OpenAI", openai_client))
    if claude_client:
        services_to_try.append(("Claude", claude_client))
    
    if not services_to_try:
        return "No AI services are available. Please configure your API keys in the .env file."
    
    print(f"🔍 Available services to try: {[service[0] for service in services_to_try]}")
    
    # Try each service in order
    for service_name, client in services_to_try:
        try:
            print(f"🔄 Attempting to use {service_name}...")
            
            if service_name == "Gemini":
                if prompt and prompt.strip():
                    response = client.generate_content([prompt, image])
                else:
                    response = client.generate_content(image)
                print(f"✅ {service_name} response successful")
                return f"{response.text}"
            
            elif service_name == "OpenAI":
                img_base64 = image_to_base64(image)
                content = [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{img_base64}"
                        }
                    }
                ]
                
                if prompt and prompt.strip():
                    content.insert(0, {"type": "text", "text": prompt})
                else:
                    content.insert(0, {"type": "text", "text": "Describe this image in detail."})
                
                response = client.chat.completions.create(
                    model="gpt-4o",
                    messages=[{"role": "user", "content": content}],
                    max_tokens=1000
                )
                print(f"✅ {service_name} response successful")
                return f"{response.choices[0].message.content}"
            
            elif service_name == "Claude":
                img_base64 = image_to_base64(image)
                message_content = [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": img_base64,
                        },
                    }
                ]
                
                if prompt and prompt.strip():
                    message_content.append({"type": "text", "text": prompt})
                else:
                    message_content.append({"type": "text", "text": "Describe this image in detail."})
                
                response = client.messages.create(
                    model="claude-3-haiku-20240307",
                    max_tokens=1000,
                    messages=[{"role": "user", "content": message_content}]
                )
                print(f"✅ {service_name} response successful")
                return f"{response.content[0].text}"
                
        except Exception as e:
            print(f"❌ {service_name} API failed: {e}")
            # Check if there are more services to try
            remaining_services = [s[0] for s in services_to_try[services_to_try.index((service_name, client)) + 1:]]
            if remaining_services:
                print(f"🔄 Falling back to: {', '.join(remaining_services)}")
            else:
                print("❌ No more services available to try")
    
    # All services failed
    tried_services = [service[0] for service in services_to_try]
    print(f"❌ All AI services failed. Tried: {', '.join(tried_services)}")
    return f"All configured AI services failed. Tried: {', '.join(tried_services)}. Please check your API keys and try again."

@app.route("/")
def index():
    return render_template('index.html')

@app.route("/image_description_generator", methods=['GET','POST'])
def image_description_generator():
    try:
        if request.method == "POST" or request.method == "GET":
            if 'image' in request.files and request.files['image'].filename != '':
                # If an image file is uploaded directly
                uploaded_file = request.files['image']
                # if uploaded_file.filename == '':
                #     return jsonify({"error": "No file provided"}), 400
                image = Image.open(uploaded_file)
            elif 'url' in request.form:
                # If an S3 URL is provided
                url = request.form['url']
                response = requests.get(url)
                if response.status_code != 200:
                    return jsonify({"error": "Failed to fetch image from provided URL"}), 400
                image = Image.open(BytesIO(response.content))
            else:
                return jsonify({"error": "No image or URL provided"}), 400
            
            prompt = request.form.get("prompt")
            res = get_ai_response(prompt, image)
            return jsonify({"product_description": res})
            
        return render_template('index.html')
    except Exception as e:
        return jsonify({"error": str(e)}), 500     
    
@app.route("/text_description_generator", methods=['GET', 'POST'])
def text_description_generator():
    try:
        if request.method == "POST" or request.method == "GET":
            prompt = request.form.get("prompt")  

            if not prompt:
                return jsonify({"error": "No text prompt provided"}), 400

            # For text-only requests, we'll use Gemini if available
            if gemini_model:
                try:
                    response = gemini_model.generate_content(prompt)
                    return jsonify({"product_description": response.text})
                except Exception as e:
                    return jsonify({"error": f"Gemini API failed: {str(e)}"}), 500
            else:
                return jsonify({"error": "No AI service available for text generation"}), 500

        return render_template('index.html')
    except Exception as e:
        return jsonify({"error": str(e)}), 500


    
@app.route('/health')
def health_checkup():
    """
    Return: json
    """
    return jsonify({ 'status': 'UP' }), 200

@app.route('/ai-status')
def ai_status():
    """
    Return available AI services
    """
    status = {
        'gemini': gemini_model is not None,
        'openai': openai_client is not None, 
        'claude': claude_client is not None,
        'active_services': []
    }
    
    if gemini_model:
        status['active_services'].append('Google Gemini')
    if openai_client:
        status['active_services'].append('OpenAI GPT-4o')
    if claude_client:
        status['active_services'].append('Claude (Anthropic)')
        
    if not status['active_services']:
        status['message'] = 'No AI services configured. Please add API keys to your .env file.'
    else:
        status['message'] = f"Using AI service priority: {' > '.join(status['active_services'])}"
        
    return jsonify(status), 200
    
if __name__ == "__main__":
    app.run(host="0.0.0.0" , port = 5556, debug = True)

